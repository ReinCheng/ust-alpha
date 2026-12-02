#!/usr/bin/env python3
"""XA-1 study (Gemini): cross-asset moves leading Treasury futures.

Usage: .venv/bin/python research/signals/XA-1/gemini/study.py

Reads only the XA-1 study extract (``ustalpha.studies.xa1``) and public calendars in ``configs/``.
Implements the pre-registration (``research/signals/XA-1/README.md``) verbatim, then runs a
clearly labelled, fully counted EXPLORATORY search selected on development (2010-06-07..2018-12-31)
only, reporting validation (2019-01-01..2022-12-31) once as confirmation. Holdout data
(>= 2023-01-01) is absent from the extract.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from ustalpha.eval import desk_cost
from ustalpha.studies import xa1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")

RATES_ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
FAMILY_TARGETS = ("ZF", "ZN", "UB")
CROSS_ROOTS = ("ES", "NQ", "CL", "GC", "6E", "6J")
BASKET4 = ("ZF", "ZN", "ZB", "UB")
BELLY2 = ("ZF", "ZN")

DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE: dict[str, int] = {
    "ZT": 200_000,
    "ZF": 100_000,
    "ZN": 100_000,
    "TN": 100_000,
    "ZB": 100_000,
    "UB": 100_000,
}
DEFAULT_TICK: dict[str, float] = {
    "ZT": 1 / 128,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
NORMAL_BETA_SIGN: dict[str, int] = {
    "ES": -1,
    "NQ": -1,
    "CL": -1,
    "GC": 1,
    "6E": 1,
    "6J": 1,
    "RISKOFF": 1,
    "EQ_AVG": -1,
}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0
N_MIN = 540  # 07:00 .. 15:59 New York
K0 = 95  # 08:35 New York
K1 = 475  # 14:55 New York
K_CLOSE = 480  # 15:00 New York
FOMC_SKIP_START = 419  # 13:59 New York
FOMC_SKIP_END = 451  # exclusive: skips 13:59 .. 14:30 inclusive

WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}

# Cumulative preliminary development-only screening variants run prior to the final grid in this
# script (recorded honestly for full multiple-testing accounting alongside the script's own count).
PRIOR_DEV_PROBE_VARIANTS = 8_940

F64 = npt.NDArray[np.float64]
BOOL_ARR = npt.NDArray[np.bool_]


def safe_nanmean(arrays: list[F64]) -> F64:
    """Element-wise mean ignoring NaNs, returning NaN where all inputs are NaN (no warnings)."""
    stack = np.stack(arrays, axis=0)
    ok = np.isfinite(stack)
    cnt = ok.sum(axis=0)
    tot = np.where(ok, stack, 0.0).sum(axis=0)
    return np.where(cnt > 0, tot / np.where(cnt > 0, cnt, 1.0), np.nan)


def window_of(d: dt.date) -> str | None:
    """Return 'development' or 'validation' for a session date, else None."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= d <= hi:
            return name
    return None


def trading_days() -> list[dt.date]:
    """Regular sessions trading to at least 14:59 on their own date inside the study windows."""
    s = xa1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "14:59")
    dates = sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)
    return [d for d in dates if window_of(d) is not None]


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month preceding the contract's delivery month (causal)."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def load_calendars() -> dict[str, set[dt.date]]:
    """Load scheduled/realized FOMC dates (C2), 08:30 BLS release dates, and auction dates."""
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    bls = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    auc = pd.read_csv(REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    dcol = next(c for c in auc.columns if "auction" in c.lower() and "date" in c.lower())
    dc = pd.read_parquet(xa1.study_dir() / "dataset_condition.parquet")
    return {
        "fomc_scheduled": set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date),
        "fomc_realized": set(pd.to_datetime(fomc["date"]).dt.date),
        "release": set(pd.to_datetime(bls["date"]).dt.date),
        "auction": set(pd.to_datetime(auc[dcol]).dt.date),
        "degraded": set(pd.to_datetime(dc.loc[dc["condition"] != "available", "date"]).dt.date),
    }


def make_fomc_exclusion(
    days: list[dt.date], fomc_sched: set[dt.date], end_k: int = FOMC_SKIP_END
) -> BOOL_ARR:
    """Boolean (n_days, N_MIN) mask True on scheduled FOMC days during 13:59..end_k-1."""
    excl = np.zeros((len(days), N_MIN), dtype=bool)
    for i, d in enumerate(days):
        if d in fomc_sched:
            excl[i, FOMC_SKIP_START:end_k] = True
    return excl


def _resolve_traded_contracts(
    root: str, days: list[dt.date], rolls: pd.DataFrame
) -> tuple[dict[dt.date, int], int]:
    """Return {session_date: instrument_id} (front, or second from front's first notice day)."""
    r = rolls[rolls["root"] == root].copy()
    r["d"] = pd.to_datetime(r["session_date"]).dt.date
    r = r.set_index("d")
    iid: dict[dt.date, int] = {}
    n_switches = 0
    for d in days:
        if root == "TN" and d < TN_FROM:
            continue
        if d not in r.index or pd.isna(r.loc[d, "front_id"]):
            continue
        sym = str(r.loc[d, "front_symbol"])
        cid = r.loc[d, "front_id"]
        if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
            cid = r.loc[d, "second_id"]
            n_switches += 1
        if not pd.isna(cid):
            iid[d] = int(cid)
    return iid, n_switches


def _resolve_ticks(
    root: str,
    days: list[dt.date],
    iid: dict[dt.date, int],
    instruments: pd.DataFrame,
) -> F64:
    """Resolve daily minimum price increment of the traded outright contract."""
    ins = instruments[instruments["root"] == root].copy()
    ins_fs = pd.to_datetime(ins["first_seen"]).dt.date
    ins_ls = pd.to_datetime(ins["last_seen"]).dt.date
    by_iid: dict[int, list[tuple[dt.date, dt.date, float]]] = {}
    for cid_val, fs_v, ls_v, tk_v in zip(
        ins["instrument_id"].to_numpy(),
        ins_fs.to_numpy(),
        ins_ls.to_numpy(),
        ins["min_price_increment"].to_numpy(),
        strict=True,
    ):
        if np.isfinite(tk_v):
            by_iid.setdefault(int(cid_val), []).append((fs_v, ls_v, float(tk_v)))
    ticks: list[float] = []
    for d in days:
        cid_d = iid.get(d)
        tk = DEFAULT_TICK[root]
        if cid_d is not None and cid_d in by_iid:
            for fs_v, ls_v, tk_v in by_iid[cid_d]:
                if fs_v <= d <= ls_v:
                    tk = tk_v
                    break
        ticks.append(tk)
    return np.array(ticks, dtype=np.float64)


class RateGrid:
    """Dense trading-day x minute open/close arrays of a rates future in its traded contract."""

    def __init__(
        self,
        root: str,
        days: list[dt.date],
        rolls: pd.DataFrame,
        instruments: pd.DataFrame,
    ) -> None:
        self.root = root
        self.days = days
        self.duration = DURATION[root]
        self.window = np.array([window_of(d) for d in days], dtype=object)
        self.iid, self.n_fnd_switches = _resolve_traded_contracts(root, days, rolls)
        self.tick = _resolve_ticks(root, days, self.iid, instruments)

        b = xa1.bars_1m(root)
        b["d"] = pd.to_datetime(b["session_date"]).dt.date
        b = b[b["d"].map(self.iid) == b["instrument_id"]]
        ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
        b["k"] = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
        b = b[(b["k"] >= 0) & (b["k"] < N_MIN) & (ny.dt.date == b["d"])]

        row = {d: i for i, d in enumerate(days)}
        b = b[b["d"].isin(row)]
        ri = b["d"].map(row).to_numpy()
        ci = b["k"].to_numpy()

        shape = (len(days), N_MIN)
        self.open: F64 = np.full(shape, np.nan)
        self.close: F64 = np.full(shape, np.nan)
        self.open[ri, ci] = b["open"].to_numpy(dtype=np.float64)
        self.close[ri, ci] = b["close"].to_numpy(dtype=np.float64)
        self.ffclose: F64 = pd.DataFrame(self.close).ffill(axis=1).to_numpy(dtype=np.float64)

    def past_bp(self, lb: int) -> F64:
        """Yield bp per unit long from last close of minute k-lb-1 to last close of minute k-1."""
        out = np.full(self.ffclose.shape, np.nan)
        out[:, lb + 1 :] = (
            1e4 * (self.ffclose[:, lb:-1] / self.ffclose[:, : -lb - 1] - 1.0) / self.duration
        )
        return out

    def forward_bp(self, h: int | None) -> F64:
        """Yield bp per unit long from open of minute k to open of minute k+h (or 15:00)."""
        if h is None:
            ex = np.where(
                np.isfinite(self.open[:, K_CLOSE]),
                self.open[:, K_CLOSE],
                self.ffclose[:, K_CLOSE - 1],
            )
            out = 1e4 * (ex[:, None] / self.open - 1.0) / self.duration
            out[:, K_CLOSE:] = np.nan
            return out
        nxt = np.full(self.ffclose.shape, np.nan)
        prv = np.full(self.ffclose.shape, np.nan)
        nxt[:, : N_MIN - h] = self.open[:, h:]
        prv[:, : N_MIN - h] = self.ffclose[:, h - 1 : N_MIN - 1]
        ex = np.where(np.isfinite(nxt), nxt, prv)
        return 1e4 * (ex / self.open - 1.0) / self.duration

    def exact_minute_forward_bp(self, h: int) -> F64:
        """Exact-minute mark sensitivity (C3): close of minute k-1 to close of minute k+h-1."""
        out = np.full(self.ffclose.shape, np.nan)
        out[:, 1 : N_MIN - h + 1] = (
            1e4 * (self.ffclose[:, h:N_MIN] / self.ffclose[:, 0 : N_MIN - h] - 1.0) / self.duration
        )
        return out

    def forward_bp_delayed(self, h: int, delay: int = 1, *, keep_exit_clock: bool = False) -> F64:
        """Yield bp per unit long entering at open[k + delay].

        If ``keep_exit_clock`` is False (default), holds for ``h`` minutes to open[k + delay + h]
        (else last close before it). If True, exits at the original clock open[k + h].
        """
        ent = np.full(self.ffclose.shape, np.nan)
        ent[:, : N_MIN - delay] = self.open[:, delay:]
        exit_shift = h if keep_exit_clock else delay + h
        nxt = np.full(self.ffclose.shape, np.nan)
        prv = np.full(self.ffclose.shape, np.nan)
        nxt[:, : N_MIN - exit_shift] = self.open[:, exit_shift:]
        prv[:, : N_MIN - exit_shift] = self.ffclose[:, exit_shift - 1 : N_MIN - 1]
        ex = np.where(np.isfinite(nxt), nxt, prv)
        return 1e4 * (ex / ent - 1.0) / self.duration

    def stress_bp(self) -> F64:
        """One tick + USD 2.50 per contract round trip, yield bp per unit, at entry open."""
        p = self.open
        return (
            1e4 * self.tick[:, None] / p + 1e4 * 2.5 / (p / 100.0 * FACE[self.root])
        ) / self.duration


class LeaderGrid:
    """Dense trading-day x minute close array of a cross-asset leader future."""

    def __init__(self, root: str, days: list[dt.date]) -> None:
        self.root = root
        self.days = days
        b = xa1.xbars_1m(root)
        b["d"] = pd.to_datetime(b["session_date"]).dt.date
        ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
        b["k"] = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
        row = {d: i for i, d in enumerate(days)}
        b = b[b["d"].isin(row) & (b["k"] >= 0) & (b["k"] < N_MIN) & (ny.dt.date == b["d"])]
        ri = b["d"].map(row).to_numpy()
        ci = b["k"].to_numpy()

        shape = (len(days), N_MIN)
        self.close: F64 = np.full(shape, np.nan)
        self.close[ri, ci] = b["close"].to_numpy(dtype=np.float64)
        self.ffclose: F64 = pd.DataFrame(self.close).ffill(axis=1).to_numpy(dtype=np.float64)

    def past_pbps(self, lb: int) -> F64:
        """Price bps return from last close of minute k-lb-1 to last close of minute k-1."""
        out = np.full(self.ffclose.shape, np.nan)
        out[:, lb + 1 :] = 1e4 * (self.ffclose[:, lb:-1] / self.ffclose[:, : -lb - 1] - 1.0)
        return out


@dataclass(frozen=True, slots=True)
class StudyContext:
    """Shared read-only grids, calendars, and cost tables for the XA-1 study."""

    days: list[dt.date]
    excl: BOOL_ARR
    cal: dict[str, set[dt.date]]
    cost_tbl: dict[str, desk_cost.DeskCost]
    rates: dict[str, RateGrid]
    leaders: dict[str, LeaderGrid]

    @property
    def window_arr(self) -> npt.NDArray[Any]:
        """Window label ('development' or 'validation') per trading day."""
        return self.rates["ZN"].window

    @property
    def dev_mask(self) -> BOOL_ARR:
        """Boolean mask of development trading days."""
        return np.asarray(self.window_arr == "development", dtype=bool)

    @property
    def val_mask(self) -> BOOL_ARR:
        """Boolean mask of validation trading days."""
        return np.asarray(self.window_arr == "validation", dtype=bool)


def roll_prior_sum(v: F64, window: int = 20, restart_idx: int | None = None) -> F64:
    """Sum of rows [max(lo_floor, i - window) : i] for every row i (strictly causal)."""
    z = np.zeros((1, *v.shape[1:]), dtype=np.float64)
    cs = np.concatenate([z, np.cumsum(v, axis=0)], axis=0)
    hi = np.arange(len(v))
    lo = np.clip(hi - window, 0, None)
    if restart_idx is not None:
        lo = np.where(hi >= restart_idx, np.maximum(lo, restart_idx), lo)
    return cs[hi] - cs[lo]


def rolling_beta_and_corr(
    rx: F64,
    ry: F64,
    lb: int,
    excl: BOOL_ARR | None,
    *,
    window: int = 20,
    min_days: int = 10,
    restart_idx: int | None = None,
) -> tuple[F64, F64]:
    """Causal trailing OLS slope (with intercept) and correlation of ry on rx.

    Uses non-overlapping lb-minute decision clocks of the previous ``window`` trading days,
    requiring at least ``min_days`` days with valid observations.
    """
    ks = np.arange(K0, K1 + 1, lb)
    x = rx[:, ks].copy()
    y = ry[:, ks].copy()
    if excl is not None:
        m = excl[:, ks]
        x[m] = np.nan
        y[m] = np.nan
    ok = np.isfinite(x) & np.isfinite(y)
    xf = np.where(ok, x, 0.0)
    yf = np.where(ok, y, 0.0)
    cnt = ok.sum(axis=1).astype(np.float64)
    has_day = (cnt > 0).astype(np.float64)

    n_obs = roll_prior_sum(cnt, window, restart_idx)
    n_days = roll_prior_sum(has_day, window, restart_idx)
    sx = roll_prior_sum(xf.sum(axis=1), window, restart_idx)
    sy = roll_prior_sum(yf.sum(axis=1), window, restart_idx)
    sxx = roll_prior_sum((xf * xf).sum(axis=1), window, restart_idx)
    syy = roll_prior_sum((yf * yf).sum(axis=1), window, restart_idx)
    sxy = roll_prior_sum((xf * yf).sum(axis=1), window, restart_idx)

    n_safe = np.where(n_obs > 0, n_obs, np.nan)
    cov = sxy - sx * sy / n_safe
    vx = sxx - sx * sx / n_safe
    vy = syy - sy * sy / n_safe
    valid = (n_days >= min_days) & (n_obs >= 20) & (vx > 0)
    beta = np.where(valid, cov / np.where(valid, vx, np.nan), np.nan)
    corr_valid = valid & (vy > 0)
    corr = np.where(corr_valid, cov / np.sqrt(np.where(corr_valid, vx * vy, np.nan)), np.nan)
    return beta, corr


def rolling_gap_sd(
    g: F64,
    excl: BOOL_ARR | None,
    *,
    window: int = 20,
    min_days: int = 10,
    restart_idx: int | None = None,
) -> F64:
    """Causal trailing std of g at decision clocks of the previous ``window`` trading days."""
    a = g[:, K0 : K1 + 1].copy()
    if excl is not None:
        a[excl[:, K0 : K1 + 1]] = np.nan
    ok = np.isfinite(a)
    af = np.where(ok, a, 0.0)
    cnt = ok.sum(axis=1).astype(np.float64)
    has_day = (cnt > 0).astype(np.float64)

    n_obs = roll_prior_sum(cnt, window, restart_idx)
    n_days = roll_prior_sum(has_day, window, restart_idx)
    s1 = roll_prior_sum(af.sum(axis=1), window, restart_idx)
    s2 = roll_prior_sum((af * af).sum(axis=1), window, restart_idx)

    n_safe = np.where(n_obs > 0, n_obs, np.nan)
    var = s2 / n_safe - (s1 / n_safe) ** 2
    valid = (n_days >= min_days) & (n_obs > 50) & (var > 0)
    return np.where(valid, np.sqrt(np.maximum(var, 0.0)), np.nan)


def rolling_current_beta_sd(
    beta: F64,
    rx: F64,
    ry: F64,
    excl: BOOL_ARR | None,
    *,
    window: int = 20,
    min_days: int = 10,
) -> F64:
    """Sensitivity variant: sd of (beta[i] * rx - ry) over the previous ``window`` days."""
    ax = rx[:, K0 : K1 + 1].copy()
    ay = ry[:, K0 : K1 + 1].copy()
    if excl is not None:
        m = excl[:, K0 : K1 + 1]
        ax[m] = np.nan
        ay[m] = np.nan
    ok = np.isfinite(ax) & np.isfinite(ay)
    xf = np.where(ok, ax, 0.0)
    yf = np.where(ok, ay, 0.0)
    n_obs = roll_prior_sum(ok.sum(axis=1).astype(np.float64), window)
    n_days = roll_prior_sum((ok.sum(axis=1) > 0).astype(np.float64), window)
    sx = roll_prior_sum(xf.sum(axis=1), window)
    sy = roll_prior_sum(yf.sum(axis=1), window)
    sxx = roll_prior_sum((xf * xf).sum(axis=1), window)
    syy = roll_prior_sum((yf * yf).sum(axis=1), window)
    sxy = roll_prior_sum((xf * yf).sum(axis=1), window)
    n_safe = np.where(n_obs > 0, n_obs, np.nan)
    eg = (beta * sx - sy) / n_safe
    eg2 = (beta * beta * sxx - 2.0 * beta * sxy + syy) / n_safe
    var = eg2 - eg * eg
    valid = np.isfinite(beta) & (n_days >= min_days) & (n_obs > 50) & (var > 0)
    return np.where(valid, np.sqrt(np.maximum(var, 0.0)), np.nan)


def simulate_one_at_a_time(pos: F64, h: int | None) -> F64:
    """Enforce one position at a time: entry at clock k blocks k+1..k+h-1 (or to 15:00)."""
    taken = np.zeros_like(pos)
    for i in range(pos.shape[0]):
        nxt = K0
        for k in np.flatnonzero(pos[i, K0 : K1 + 1]) + K0:
            if k >= nxt:
                taken[i, k] = pos[i, k]
                nxt = k + h if h is not None else K_CLOSE
    return taken


def summarize_window(day_net: F64, trades: F64) -> dict[str, float]:
    """Daily and per-trade statistics for a single window (yield bp and USD at USD 3k DV01)."""
    n_days = len(day_net)
    n_trades = len(trades)
    m = float(np.mean(day_net)) if n_days else math.nan
    sd = float(np.std(day_net, ddof=1)) if n_days > 1 else math.nan
    return {
        "n_days": float(n_days),
        "n_trades": float(n_trades),
        "trades_per_day": n_trades / n_days if n_days else math.nan,
        "mean_net_per_trade_bp": float(np.mean(trades)) if n_trades else math.nan,
        "hit_rate": float(np.mean(trades > 0)) if n_trades else math.nan,
        "daily_net_bp": m,
        "usd_per_day_3k": m * 1000.0 * SIZE_K,
        "nw_t": desk_cost.nw_t(day_net),
        "sharpe_annual": m / sd * math.sqrt(252.0) if sd and sd > 0 else math.nan,
    }


def concentration_lines(day_net: F64, days: list[dt.date]) -> dict[str, Any]:
    """Median day, 5% winsorised mean, largest abs day & mean without it, top-20 LOO NW t."""
    s = pd.Series(day_net, index=days)
    w = s.clip(s.quantile(0.05), s.quantile(0.95))
    top = s.abs().idxmax()
    loo = [desk_cost.nw_t(s.drop(d).to_numpy()) for d in s.abs().nlargest(20).index]
    loo_fin = [x for x in loo if np.isfinite(x)]
    return {
        "median_bp": float(s.median()),
        "winsorised_mean_5pct_bp": float(w.mean()),
        "largest_abs_day": str(top),
        "largest_abs_day_bp": float(s[top]),
        "mean_without_largest_bp": float(s.drop(top).mean()),
        "loo_t_range_top20": [float(min(loo_fin)), float(max(loo_fin))]
        if loo_fin
        else [math.nan, math.nan],
    }


def evaluate_positions(
    pos: F64,
    fwd: F64,
    cost_bp: float | F64,
    h: int | None,
    *,
    ctx: StudyContext,
) -> dict[str, Any]:
    """Simulate one-at-a-time trades and compute window stats + daily series."""
    taken = simulate_one_at_a_time(pos, h)
    gross_tr = taken * fwd
    net_tr = gross_tr - np.abs(taken) * cost_bp
    ok = (taken != 0) & np.isfinite(net_tr)
    day_net = np.where(ok, net_tr, 0.0).sum(axis=1)
    day_gross = np.where(ok, gross_tr, 0.0).sum(axis=1)

    stats_by_win: dict[str, dict[str, float]] = {}
    gross_by_win: dict[str, dict[str, float]] = {}
    conc_by_win: dict[str, dict[str, Any]] = {}
    day_arr = np.array(ctx.days, dtype=object)
    for w in WINDOWS:
        m = ctx.window_arr == w
        stats_by_win[w] = summarize_window(day_net[m], net_tr[m][ok[m]])
        gross_by_win[w] = summarize_window(day_gross[m], gross_tr[m][ok[m]])
        conc_by_win[w] = concentration_lines(day_net[m], list(day_arr[m]))

    return {
        "taken": taken,
        "ok": ok,
        "net_tr": net_tr,
        "gross_tr": gross_tr,
        "day_net": day_net,
        "day_gross": day_gross,
        "stats": stats_by_win,
        "gross_stats": gross_by_win,
        "concentration": conc_by_win,
    }


def holm(pvals: list[float]) -> list[float]:
    """Holm step-down adjusted p-values in input order."""
    p = [1.0 if not np.isfinite(v) else float(v) for v in pvals]
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m, dtype=np.float64)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[idx]))
        adj[idx] = running
    return adj.tolist()


def deflated_sharpe(daily_series: F64, trials: int, var_sr: float) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability on a daily series."""
    v = daily_series[np.isfinite(daily_series)]
    n = len(v)
    if n < 10 or trials < 2 or not (var_sr > 0):
        return math.nan
    sd = float(np.std(v, ddof=1))
    if not (sd > 0):
        return math.nan
    sr = float(np.mean(v)) / sd
    skew = float(stats.skew(v))
    kurt = float(stats.kurtosis(v, fisher=False))
    emc = 0.5772156649
    sr0 = math.sqrt(var_sr) * (
        (1.0 - emc) * stats.norm.ppf(1.0 - 1.0 / trials)
        + emc * stats.norm.ppf(1.0 - 1.0 / (trials * math.e))
    )
    den = math.sqrt(max(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def daily_sharpe_obs(v: F64) -> float:
    """Per-observation (daily) Sharpe ratio of a daily P&L array."""
    sd = float(np.std(v, ddof=1)) if len(v) > 1 else 0.0
    return float(np.mean(v)) / sd if sd > 0 else 0.0


def paired_diff_stats(a: F64, b: F64) -> dict[str, float]:
    """Paired daily difference (a - b) mean, NW t, and two-sided p-value."""
    diff = a - b
    t = desk_cost.nw_t(diff)
    p2 = float(2.0 * (1.0 - stats.norm.cdf(abs(t)))) if np.isfinite(t) else math.nan
    return {"mean_diff_daily_bp": float(np.mean(diff)), "nw_t": t, "p_two_sided": p2}


def by_year_table(
    days: list[dt.date],
    day_net: F64,
    day_gross: F64,
    ok: BOOL_ARR,
    beta: F64 | None = None,
) -> dict[str, dict[str, float]]:
    """Calendar-year summary of daily net, gross, NW t, Sharpe, trades/day, and beta."""
    years = sorted({d.year for d in days})
    out: dict[str, dict[str, float]] = {}
    for yr in years:
        m = np.array([d.year == yr for d in days])
        dn = day_net[m]
        dg = day_gross[m]
        n_d = int(m.sum())
        n_tr = int(ok[m].sum())
        sd = float(np.std(dn, ddof=1)) if n_d > 1 else math.nan
        entry: dict[str, float] = {
            "n_days": float(n_d),
            "n_trades": float(n_tr),
            "trades_per_day": n_tr / n_d if n_d else math.nan,
            "daily_net_bp": float(np.mean(dn)),
            "daily_gross_bp": float(np.mean(dg)),
            "nw_t": desk_cost.nw_t(dn),
            "sharpe_annual": float(np.mean(dn)) / sd * math.sqrt(252.0)
            if sd and sd > 0
            else math.nan,
        }
        if beta is not None:
            by = beta[m]
            bf = by[np.isfinite(by)]
            entry["beta_mean"] = float(np.mean(bf)) if len(bf) else math.nan
            entry["beta_pct_positive"] = float(100.0 * np.mean(bf > 0)) if len(bf) else math.nan
        out[str(yr)] = entry
    return out


def desk_view_single(
    root: str,
    gross_tr_dev: F64,
    gross_tr_val: F64,
    *,
    day_gross_dev: F64,
    day_trades_dev: F64,
    ctx: StudyContext,
) -> dict[str, Any]:
    """Confidential-safe desk view (P&L, max-P&L size, Sharpe across fitted DV01 sizes).

    Never emits c1, c2, per-size cost_bp, or fitted min/max bounds.
    """
    dc = ctx.cost_tbl[root]
    n_days_dev = int(ctx.dev_mask.sum())
    n_days_val = int(ctx.val_mask.sum())
    mean_gr_dev = float(np.mean(gross_tr_dev)) if len(gross_tr_dev) else 0.0
    mean_gr_val = float(np.mean(gross_tr_val)) if len(gross_tr_val) else 0.0
    k_opt, usd_tr_dev = dc.max_pnl_size(mean_gr_dev)
    tpd_dev = len(gross_tr_dev) / n_days_dev if n_days_dev else 0.0
    tpd_val = len(gross_tr_val) / n_days_val if n_days_val else 0.0
    usd_tr_val = dc.trade_pnl_usd(mean_gr_val, k_opt) if k_opt > 0 else 0.0

    sharpe_by_size: dict[str, float] = {}
    for k in (1.0, 2.0, 3.0, 5.0, 10.0):
        if dc.dv01_min_k <= k <= dc.dv01_max_k:
            rt_bp = dc.round_trip_bp(k)
            dn_k = day_gross_dev - day_trades_dev * rt_bp
            sd_k = float(np.std(dn_k, ddof=1)) if len(dn_k) > 1 else math.nan
            sharpe_by_size[f"{int(k)}k"] = (
                float(np.mean(dn_k)) / sd_k * math.sqrt(252.0) if sd_k and sd_k > 0 else math.nan
            )

    return {
        "max_pnl_size_k": float(k_opt),
        "usd_per_trade_at_k_dev": float(usd_tr_dev),
        "usd_per_day_at_k_dev": float(usd_tr_dev * tpd_dev),
        "usd_per_trade_at_k_val": float(usd_tr_val),
        "usd_per_day_at_k_val": float(usd_tr_val * tpd_val),
        "sharpe_annual_dev_by_dv01": sharpe_by_size,
    }


def compute_conditioners(h1: dict[str, Any], beta: F64, ctx: StudyContext) -> dict[str, Any]:
    """Two-sided Welch contrasts on H1 development trades (and beta-sign check on validation)."""
    dev = ctx.dev_mask
    ok_dev = h1["ok"] & dev[:, None]
    rows, cols = np.nonzero(ok_dev)
    v = h1["net_tr"][rows, cols]
    t_days = np.array(ctx.days, dtype=object)[rows]

    rx1 = ctx.leaders["ES"].past_pbps(1)[:, K0 : K1 + 1]
    day_std = np.array(
        [
            float(np.nanstd(rx1[i])) if np.isfinite(rx1[i]).sum() > 20 else np.nan
            for i in range(len(ctx.days))
        ],
        dtype=np.float64,
    )
    vol20 = pd.Series(day_std).shift(1).rolling(20, min_periods=10).mean()
    hi_vol_causal = (vol20 > vol20.expanding(min_periods=20).median()).to_numpy()
    hi_vol_devmed = (vol20 > float(vol20[dev].median())).to_numpy()

    masks: dict[str, BOOL_ARR] = {
        "beta_positive": beta[rows] > 0,
        "release_day": np.array([d in ctx.cal["release"] for d in t_days], dtype=bool),
        "fomc_day": np.array([d in ctx.cal["fomc_realized"] for d in t_days], dtype=bool),
        "tod_0835_1030": cols < 210,
        "tod_1030_1330": (cols >= 210) & (cols < 390),
        "tod_1330_1455": cols >= 390,
        "high_leader_vol": hi_vol_causal[rows],
    }

    contrasts: dict[str, dict[str, float]] = {}
    p_list: list[float] = []
    names = list(masks.keys())
    for name in names:
        m = masks[name]
        a, b_arr = v[m], v[~m]
        if len(a) > 2 and len(b_arr) > 2:
            t_val, p_val = stats.ttest_ind(a, b_arr, equal_var=False)
            t_f, p_f = float(t_val), float(p_val)
        else:
            t_f, p_f = math.nan, math.nan
        contrasts[name] = {
            "n_in": float(m.sum()),
            "n_out": float((~m).sum()),
            "mean_in_bp": float(np.mean(a)) if len(a) else math.nan,
            "mean_out_bp": float(np.mean(b_arr)) if len(b_arr) else math.nan,
            "t_welch": t_f,
            "p_two_sided": p_f,
        }
        p_list.append(p_f)

    for name, hp in zip(names, holm(p_list), strict=True):
        contrasts[name]["holm_p_conditioners"] = hp

    f_tod, p_tod = stats.f_oneway(
        v[masks["tod_0835_1030"]], v[masks["tod_1030_1330"]], v[masks["tod_1330_1455"]]
    )
    a_dm, b_dm = v[hi_vol_devmed[rows]], v[~hi_vol_devmed[rows]]
    t_dm, p_dm = stats.ttest_ind(a_dm, b_dm, equal_var=False)

    ok_val = h1["ok"] & ctx.val_mask[:, None]
    rv, cv = np.nonzero(ok_val)
    vv = h1["net_tr"][rv, cv]
    vp = beta[rv] > 0
    tv, pv = stats.ttest_ind(vv[vp], vv[~vp], equal_var=False)

    return {
        "development_contrasts": contrasts,
        "tod_anova_omnibus": {"f_stat": float(f_tod), "p_two_sided": float(p_tod)},
        "high_leader_vol_dev_median_check": {
            "n_in": float(len(a_dm)),
            "mean_in_bp": float(np.mean(a_dm)),
            "mean_out_bp": float(np.mean(b_dm)),
            "t_welch": float(t_dm),
            "p_two_sided": float(p_dm),
        },
        "validation_beta_positive_check": {
            "n_in": float(vp.sum()),
            "n_out": float((~vp).sum()),
            "mean_in_bp": float(np.mean(vv[vp])),
            "mean_out_bp": float(np.mean(vv[~vp])),
            "t_welch": float(tv),
            "p_two_sided": float(pv),
        },
    }


def run_data_audit(ctx: StudyContext) -> dict[str, Any]:
    """Factual data hygiene report (counts and dates only; zero raw prices)."""
    s = xa1.sessions()
    day_set = set(ctx.days)
    dev_days = [d for d in ctx.days if window_of(d) == "development"]
    val_days = [d for d in ctx.days if window_of(d) == "validation"]

    leader_audit: dict[str, Any] = {}
    for lx in CROSS_ROOTS:
        g = ctx.leaders[lx]
        has_any = np.isfinite(g.close).any(axis=1)
        miss_dates = [str(ctx.days[i]) for i in range(len(ctx.days)) if not has_any[i]]
        core_cov = np.isfinite(g.close[:, K0 - 5 : K1 + 1]).sum(axis=1)
        low_cov = {
            str(ctx.days[i]): int(core_cov[i])
            for i in range(len(ctx.days))
            if 0 < core_cov[i] < 300
        }
        leader_audit[lx] = {
            "missing_trading_days": len(miss_dates),
            "missing_dates": miss_dates,
            "low_coverage_days_under_300_of_386": len(low_cov),
            "low_coverage_sample": dict(sorted(low_cov.items(), key=lambda x: x[1])[:10]),
        }

    rates_audit: dict[str, Any] = {}
    for rt in RATES_ROOTS:
        rg = ctx.rates[rt]
        if rt == "TN":
            valid_days = sum(1 for d in ctx.days if d >= TN_FROM)
            tn_mask = np.array([d >= TN_FROM for d in ctx.days])
            miss_open_core = int(np.isnan(rg.open[tn_mask, K0 : K1 + 1]).sum())
        else:
            valid_days = len(ctx.days)
            miss_open_core = int(np.isnan(rg.open[:, K0 : K1 + 1]).sum())
        rates_audit[rt] = {
            "trading_days_active": valid_days,
            "fnd_switches_to_second": rg.n_fnd_switches,
            "missing_entry_opens_0835_1455": miss_open_core,
            "unique_outright_ticks_count": len(set(rg.tick[np.isfinite(rg.tick)].tolist())),
        }

    return {
        "total_sessions_in_extract": len(s),
        "excluded_nonregular_or_early_sessions": int(len(s) - len(ctx.days)),
        "trading_days_total": len(ctx.days),
        "trading_days_development": len(dev_days),
        "trading_days_validation": len(val_days),
        "degraded_trading_days_count": len(ctx.cal["degraded"] & day_set),
        "degraded_trading_days": [str(d) for d in sorted(ctx.cal["degraded"] & day_set)],
        "fomc_scheduled_in_sample": len(ctx.cal["fomc_scheduled"] & day_set),
        "fomc_realized_in_sample": len(ctx.cal["fomc_realized"] & day_set),
        "fomc_unscheduled_dates": [
            str(d) for d in sorted((ctx.cal["fomc_realized"] - ctx.cal["fomc_scheduled"]) & day_set)
        ],
        "bls_0830_release_days_in_sample": len(ctx.cal["release"] & day_set),
        "leaders": leader_audit,
        "rates": rates_audit,
    }


def multi_leader_ols(
    xs_ret: F64,
    ry: F64,
    lb: int,
    excl: BOOL_ARR,
    *,
    window: int = 20,
    ridge: float = 1e-3,
) -> tuple[F64, F64]:
    """Causal trailing rolling Ridge-OLS implied move of ry on all 6 cross-asset leaders."""
    ks = np.arange(K0, K1 + 1, lb)
    nd = ry.shape[0]
    p_dim = xs_ret.shape[0]
    x_sub = xs_ret[:, :, ks].transpose(1, 2, 0)
    y_sub = ry[:, ks]
    ok = (~excl[:, ks]) & np.isfinite(y_sub) & np.all(np.isfinite(x_sub), axis=2)

    cnt = ok.sum(axis=1).astype(np.float64)
    has_day = (cnt > 0).astype(np.float64)
    xf = np.where(ok[:, :, None], x_sub, 0.0)
    yf = np.where(ok, y_sub, 0.0)

    n_obs = roll_prior_sum(cnt, window)
    n_days = roll_prior_sum(has_day, window)
    sx = roll_prior_sum(xf.sum(axis=1), window)
    sy = roll_prior_sum(yf.sum(axis=1), window)
    sxx = roll_prior_sum(np.einsum("nkp,nkq->npq", xf, xf), window)
    sxy = roll_prior_sum(np.einsum("nkp,nk->np", xf, yf), window)
    sy2 = roll_prior_sum((yf * yf).sum(axis=1), window)

    betas = np.full((nd, p_dim), np.nan)
    r2 = np.full(nd, np.nan)
    for i in range(10, nd):
        if n_days[i] < 10 or n_obs[i] < 30:
            continue
        mx = sx[i] / n_obs[i]
        my = sy[i] / n_obs[i]
        cxx = sxx[i] / n_obs[i] - np.outer(mx, mx)
        cxy = sxy[i] / n_obs[i] - mx * my
        vy = sy2[i] / n_obs[i] - my * my
        diag = np.diag(cxx)
        if np.any(diag <= 0) or vy <= 0:
            continue
        try:
            b = np.linalg.solve(cxx + ridge * np.diag(diag), cxy)
        except np.linalg.LinAlgError:
            continue
        betas[i] = b
        r2[i] = float(np.clip((b @ cxy) / vy, 0.0, 1.0))
    imp = np.einsum("dp,pdk->dk", betas, xs_ret)
    return imp, r2


def session_beta_causal(rx: F64, ry: F64, window: int = 60, min_days: int = 20) -> F64:
    """Causal trailing OLS slope of 1D daily return ry on rx over the previous ``window`` days."""
    ok = np.isfinite(rx) & np.isfinite(ry)
    xf = np.where(ok, rx, 0.0)
    yf = np.where(ok, ry, 0.0)
    n = roll_prior_sum(ok.astype(np.float64), window)
    sx = roll_prior_sum(xf, window)
    sy = roll_prior_sum(yf, window)
    sxx = roll_prior_sum(xf * xf, window)
    sxy = roll_prior_sum(xf * yf, window)
    n_s = np.where(n > 0, n, np.nan)
    cov = sxy - sx * sy / n_s
    vx = sxx - sx * sx / n_s
    valid = (n >= min_days) & (vx > 0)
    return np.where(valid, cov / np.where(valid, vx, np.nan), np.nan)


def session_sd_causal(x: F64, window: int = 60, min_days: int = 20) -> F64:
    """Causal trailing standard deviation of a 1D daily series over previous ``window`` days."""
    ok = np.isfinite(x)
    xf = np.where(ok, x, 0.0)
    n = roll_prior_sum(ok.astype(np.float64), window)
    s1 = roll_prior_sum(xf, window)
    s2 = roll_prior_sum(xf * xf, window)
    n_s = np.where(n > 0, n, np.nan)
    var = s2 / n_s - (s1 / n_s) ** 2
    valid = (n >= min_days) & (var > 0)
    return np.where(valid, np.sqrt(np.maximum(var, 0.0)), np.nan)


def _h1_z_from_close(es_close: F64, zn_close: F64, excl: BOOL_ARR) -> tuple[F64, F64, F64]:
    """Compute (beta, sd, z) for H1 directly from raw close arrays."""
    es_ff = pd.DataFrame(es_close).ffill(axis=1).to_numpy(dtype=np.float64)
    zn_ff = pd.DataFrame(zn_close).ffill(axis=1).to_numpy(dtype=np.float64)
    rx = np.full_like(es_ff, np.nan)
    rx[:, 6:] = 1e4 * (es_ff[:, 5:-1] / es_ff[:, :-6] - 1.0)
    ry = np.full_like(zn_ff, np.nan)
    ry[:, 6:] = 1e4 * (zn_ff[:, 5:-1] / zn_ff[:, :-6] - 1.0) / DURATION["ZN"]
    beta = rolling_beta_and_corr(rx, ry, 5, excl)[0]
    g = beta[:, None] * rx - ry
    sd = rolling_gap_sd(g, excl)
    return beta, sd, g / sd[:, None]


def _sess_sig_from_close(j6_close: F64, zf_close: F64) -> F64:
    """Compute causal 08:35 6J->ZF leader-fade signal directly from raw close arrays."""
    j6_ff = pd.DataFrame(j6_close).ffill(axis=1).to_numpy(dtype=np.float64)
    zf_ff = pd.DataFrame(zf_close).ffill(axis=1).to_numpy(dtype=np.float64)
    rx = 1e4 * (j6_ff[:, K0 - 1] / j6_ff[:, 0] - 1.0)
    ry = 1e4 * (zf_ff[:, K0 - 1] / zf_ff[:, 0] - 1.0) / DURATION["ZF"]
    return -session_beta_causal(rx, ry, window=60, min_days=20) * rx


def causal_selfcheck(ctx: StudyContext) -> dict[str, bool]:
    """Prove causality for H1 and session-to-close leader fade via corruption and truncation."""
    es, zn = ctx.leaders["ES"], ctx.rates["ZN"]
    j6, zf = ctx.leaders["6J"], ctx.rates["ZF"]
    beta, sd, z = _h1_z_from_close(es.close, zn.close, ctx.excl)

    h1_corrupt_ok = True
    h1_trunc_ok = True
    for d_idx, k_clk in ((400, 150), (1600, 300), (2600, 470)):
        es_c, zn_c = es.close.copy(), zn.close.copy()
        es_c[d_idx, k_clk:], es_c[d_idx + 1 :, :] = 9e7, 9e7
        zn_c[d_idx, k_clk:], zn_c[d_idx + 1 :, :] = 9e7, 9e7
        b_c, sd_c, z_c = _h1_z_from_close(es_c, zn_c, ctx.excl)
        h1_corrupt_ok &= bool(np.isclose(b_c[d_idx], beta[d_idx], atol=1e-12, equal_nan=True))
        h1_corrupt_ok &= bool(np.isclose(sd_c[d_idx], sd[d_idx], atol=1e-12, equal_nan=True))
        h1_corrupt_ok &= bool(
            np.isclose(z_c[d_idx, k_clk], z[d_idx, k_clk], atol=1e-12, equal_nan=True)
        )

        es_t, zn_t = es.close[: d_idx + 1].copy(), zn.close[: d_idx + 1].copy()
        es_t[d_idx, k_clk:], zn_t[d_idx, k_clk:] = np.nan, np.nan
        _, _, z_t = _h1_z_from_close(es_t, zn_t, ctx.excl[: d_idx + 1])
        h1_trunc_ok &= bool(
            np.isclose(z_t[d_idx, k_clk], z[d_idx, k_clk], atol=1e-12, equal_nan=True)
        )

    sig_s = _sess_sig_from_close(j6.close, zf.close)
    exp_corrupt_ok = True
    exp_trunc_ok = True
    for d_idx in (400, 1600, 2600):
        j6_c, zf_c = j6.close.copy(), zf.close.copy()
        j6_c[d_idx, K0:], j6_c[d_idx + 1 :, :] = 9e7, 9e7
        zf_c[d_idx, K0:], zf_c[d_idx + 1 :, :] = 9e7, 9e7
        exp_corrupt_ok &= bool(
            np.isclose(
                _sess_sig_from_close(j6_c, zf_c)[d_idx], sig_s[d_idx], atol=1e-12, equal_nan=True
            )
        )
        j6_t, zf_t = j6.close[: d_idx + 1].copy(), zf.close[: d_idx + 1].copy()
        j6_t[d_idx, K0:], zf_t[d_idx, K0:] = np.nan, np.nan
        exp_trunc_ok &= bool(
            np.isclose(
                _sess_sig_from_close(j6_t, zf_t)[d_idx], sig_s[d_idx], atol=1e-12, equal_nan=True
            )
        )

    res = {
        "h1_corruption_passed": h1_corrupt_ok,
        "h1_truncation_passed": h1_trunc_ok,
        "exploratory_corruption_passed": exp_corrupt_ok,
        "exploratory_truncation_passed": exp_trunc_ok,
        "all_passed": h1_corrupt_ok and h1_trunc_ok and exp_corrupt_ok and exp_trunc_ok,
    }
    if not res["all_passed"]:
        msg = f"Causality self-check failed: {res}"
        raise RuntimeError(msg)
    return res


def _build_h1_pos(
    sig_arr: F64,
    z_arr: F64,
    zn_open: F64,
    excl_mask: BOOL_ARR,
    *,
    extra_block: BOOL_ARR | None = None,
    require_open: bool = True,
) -> F64:
    """Threshold |z| >= 2.0 on decision clocks 08:35..14:55 excluding FOMC skip window."""
    cond = np.abs(z_arr) >= 2.0
    if require_open:
        cond = cond & np.isfinite(zn_open)
    pos = np.where(cond & np.isfinite(sig_arr), np.sign(sig_arr), 0.0)
    pos[:, :K0] = 0.0
    pos[:, K1 + 1 :] = 0.0
    pos[excl_mask] = 0.0
    if extra_block is not None:
        pos[extra_block] = 0.0
    return pos


def _run_h1_sensitivities(
    rx: F64,
    ry: F64,
    beta: F64,
    g: F64,
    z: F64,
    *,
    fwd: F64,
    c_zn: float,
    ctx: StudyContext,
) -> dict[str, Any]:
    """Evaluate H1 micro-specification sensitivities (FOMC bounds, fresh bar, degraded, restart)."""
    zn, es = ctx.rates["ZN"], ctx.leaders["ES"]
    excl_450 = make_fomc_exclusion(ctx.days, ctx.cal["fomc_scheduled"], end_k=450)
    b450 = rolling_beta_and_corr(rx, ry, 5, None)[0]
    g450 = b450[:, None] * rx - ry
    sd450 = rolling_gap_sd(g450, None)
    s_450 = evaluate_positions(
        _build_h1_pos(g450, g450 / sd450[:, None], zn.open, excl_450, require_open=False),
        fwd,
        c_zn,
        5,
        ctx=ctx,
    )

    sd_cur = rolling_current_beta_sd(beta, rx, ry, ctx.excl)
    s_cur = evaluate_positions(
        _build_h1_pos(g, g / sd_cur[:, None], zn.open, ctx.excl), fwd, c_zn, 5, ctx=ctx
    )

    stale_es = np.zeros((len(ctx.days), N_MIN), dtype=bool)
    stale_es[:, 1:] = ~np.isfinite(es.close[:, :-1])
    s_fresh = evaluate_positions(
        _build_h1_pos(g, z, zn.open, ctx.excl, extra_block=stale_es), fwd, c_zn, 5, ctx=ctx
    )

    deg_mask = np.array([d in ctx.cal["degraded"] for d in ctx.days])[:, None] * np.ones(
        (1, N_MIN), dtype=bool
    )
    s_deg = evaluate_positions(
        _build_h1_pos(g, z, zn.open, ctx.excl, extra_block=deg_mask), fwd, c_zn, 5, ctx=ctx
    )

    val_start = int(np.argmax(ctx.val_mask))
    b_rst = rolling_beta_and_corr(rx, ry, 5, ctx.excl, restart_idx=val_start)[0]
    g_rst = b_rst[:, None] * rx - ry
    sd_rst = rolling_gap_sd(g_rst, ctx.excl, restart_idx=val_start)
    s_rst = evaluate_positions(
        _build_h1_pos(g_rst, g_rst / sd_rst[:, None], zn.open, ctx.excl), fwd, c_zn, 5, ctx=ctx
    )

    return {
        "fomc_450_unmasked_trailing": s_450["stats"],
        "current_beta_residual_sd": s_cur["stats"],
        "fresh_leader_bar_only": s_fresh["stats"],
        "exclude_degraded_days": s_deg["stats"],
        "restart_validation_window": s_rst["stats"],
    }


def _run_h1_placebo(
    rx: F64,
    ry: F64,
    beta: F64,
    g: F64,
    sd: F64,
    *,
    h1_desk: dict[str, Any],
    fwd: F64,
    c_zn: float,
    ctx: StudyContext,
) -> dict[str, Any]:
    """Literal leader-shifted placebo (seed 7 + 20-seed stability) and full-gap shifted placebo."""
    zn = ctx.rates["ZN"]
    dev_m, val_m = ctx.dev_mask, ctx.val_mask
    rng = np.random.default_rng(7)
    back = np.clip(np.arange(len(ctx.days)) - rng.integers(1, 21, size=len(ctx.days)), 0, None)
    g_plc = beta[:, None] * rx[back] - ry
    sd_plc = rolling_gap_sd(g_plc, ctx.excl)
    plc_leader = evaluate_positions(
        _build_h1_pos(g_plc, g_plc / sd_plc[:, None], zn.open, ctx.excl), fwd, c_zn, 5, ctx=ctx
    )
    plc_full = evaluate_positions(
        _build_h1_pos(g[back], g[back] / sd[:, None], zn.open, ctx.excl), fwd, c_zn, 5, ctx=ctx
    )

    seed_days: list[float] = []
    seed_t: list[float] = []
    for seed_i in range(20):
        rng_i = np.random.default_rng(100 + seed_i)
        bk = np.clip(np.arange(len(ctx.days)) - rng_i.integers(1, 21, size=len(ctx.days)), 0, None)
        gp = beta[:, None] * rx[bk] - ry
        sp = rolling_gap_sd(gp, ctx.excl)
        ri = evaluate_positions(
            _build_h1_pos(gp, gp / sp[:, None], zn.open, ctx.excl), fwd, c_zn, 5, ctx=ctx
        )
        seed_days.append(float(ri["stats"]["development"]["daily_net_bp"]))
        seed_t.append(desk_cost.nw_t(h1_desk["day_net"][dev_m] - ri["day_net"][dev_m]))

    return {
        "leader_shifted_seed7_desk": plc_leader["stats"],
        "leader_shifted_seed7_gross": plc_leader["gross_stats"],
        "paired_h1_minus_placebo_net": {
            "development": paired_diff_stats(
                h1_desk["day_net"][dev_m], plc_leader["day_net"][dev_m]
            ),
            "validation": paired_diff_stats(
                h1_desk["day_net"][val_m], plc_leader["day_net"][val_m]
            ),
        },
        "leader_shifted_20seeds_dev": {
            "mean_daily_net_bp": float(np.mean(seed_days)),
            "mean_paired_diff_nw_t": float(np.mean(seed_t)),
            "min_paired_diff_nw_t": float(np.min(seed_t)),
            "max_paired_diff_nw_t": float(np.max(seed_t)),
        },
        "full_gap_shifted_seed7_desk": plc_full["stats"],
        "full_gap_shifted_seed7_gross": plc_full["gross_stats"],
    }


def run_h1_block(
    ctx: StudyContext,
) -> tuple[dict[str, Any], dict[str, Any], F64, dict[str, F64]]:
    """Run pre-registered H1, beta=0 contrast, leader-only diagnostic, placebo, sensitivities."""
    zn, es = ctx.rates["ZN"], ctx.leaders["ES"]
    c_zn = ctx.cost_tbl["ZN"].round_trip_bp(SIZE_K)
    stress_zn = zn.stress_bp()
    rx, ry = es.past_pbps(5), zn.past_bp(5)
    fwd, fwd_exact = zn.forward_bp(5), zn.exact_minute_forward_bp(5)
    beta, _ = rolling_beta_and_corr(rx, ry, 5, ctx.excl)
    g = beta[:, None] * rx - ry
    sd = rolling_gap_sd(g, ctx.excl)
    z = g / sd[:, None]

    pos_h1 = _build_h1_pos(g, z, zn.open, ctx.excl)
    h1_desk = evaluate_positions(pos_h1, fwd, c_zn, 5, ctx=ctx)
    h1_stress = evaluate_positions(pos_h1, fwd, stress_zn, 5, ctx=ctx)
    h1_exact = evaluate_positions(pos_h1, fwd_exact, c_zn, 5, ctx=ctx)

    g0 = -ry
    pos_b0 = _build_h1_pos(g0, g0 / rolling_gap_sd(g0, ctx.excl)[:, None], zn.open, ctx.excl)
    b0_desk = evaluate_positions(pos_b0, fwd, c_zn, 5, ctx=ctx)
    b0_stress = evaluate_positions(pos_b0, fwd, stress_zn, 5, ctx=ctx)

    imp = beta[:, None] * rx
    pos_imp = _build_h1_pos(imp, imp / rolling_gap_sd(imp, ctx.excl)[:, None], zn.open, ctx.excl)
    imp_desk = evaluate_positions(pos_imp, fwd, c_zn, 5, ctx=ctx)

    dev_m, val_m = ctx.dev_mask, ctx.val_mask
    day_arr = np.array(ctx.days, dtype=object)
    block: dict[str, Any] = {
        "h1": {
            "desk": h1_desk["stats"],
            "stress_1_tick": h1_stress["stats"],
            "gross": h1_desk["gross_stats"],
            "exact_minute_marks_desk": h1_exact["stats"],
            "exact_minute_marks_gross": h1_exact["gross_stats"],
            "concentration_desk": h1_desk["concentration"],
            "concentration_gross": {
                w: concentration_lines(
                    h1_desk["day_gross"][ctx.window_arr == w],
                    list(day_arr[ctx.window_arr == w]),
                )
                for w in WINDOWS
            },
            "by_year": by_year_table(
                ctx.days, h1_desk["day_net"], h1_desk["day_gross"], h1_desk["ok"], beta
            ),
            "beta_summary": {
                w: {
                    "mean": float(np.nanmean(beta[ctx.window_arr == w])),
                    "median": float(np.nanmedian(beta[ctx.window_arr == w])),
                    "pct_positive": float(100.0 * np.nanmean(beta[ctx.window_arr == w] > 0)),
                }
                for w in WINDOWS
            },
            "sensitivities": _run_h1_sensitivities(rx, ry, beta, g, z, fwd=fwd, c_zn=c_zn, ctx=ctx),
        },
        "beta_zero_contrast": {
            "desk": b0_desk["stats"],
            "stress_1_tick": b0_stress["stats"],
            "gross": b0_desk["gross_stats"],
            "concentration_desk": b0_desk["concentration"],
            "paired_h1_minus_beta0_net": {
                "development": paired_diff_stats(
                    h1_desk["day_net"][dev_m], b0_desk["day_net"][dev_m]
                ),
                "validation": paired_diff_stats(
                    h1_desk["day_net"][val_m], b0_desk["day_net"][val_m]
                ),
            },
            "paired_h1_minus_beta0_gross": {
                "development": paired_diff_stats(
                    h1_desk["day_gross"][dev_m], b0_desk["day_gross"][dev_m]
                ),
                "validation": paired_diff_stats(
                    h1_desk["day_gross"][val_m], b0_desk["day_gross"][val_m]
                ),
            },
        },
        "leader_only_diagnostic": {
            "desk": imp_desk["stats"],
            "gross": imp_desk["gross_stats"],
            "concentration_desk": imp_desk["concentration"],
        },
        "placebo": _run_h1_placebo(
            rx, ry, beta, g, sd, h1_desk=h1_desk, fwd=fwd, c_zn=c_zn, ctx=ctx
        ),
    }
    series = {
        "h1_net": h1_desk["day_net"],
        "h1_gross": h1_desk["day_gross"],
        "h1_exact_net": h1_exact["day_net"],
        "beta0_net": b0_desk["day_net"],
        "beta0_gross": b0_desk["day_gross"],
        "leader_only_gross": imp_desk["day_gross"],
    }
    return block, h1_desk, beta, series


def _evaluate_family_cells(
    ctx: StudyContext,
) -> tuple[
    list[dict[str, Any]],
    list[float],
    list[float],
    list[F64],
    list[tuple[str, dict[str, Any]]],
    dict[tuple[str, int], F64],
    dict[tuple[str, int], F64],
]:
    """Compute all 324 pre-registered strategy cells."""
    cells: list[dict[str, Any]] = []
    p_dev: list[float] = []
    dev_srs: list[float] = []
    dev_series: list[F64] = []
    extra: list[tuple[str, dict[str, Any]]] = []

    rx_c = {(lx, lb): ctx.leaders[lx].past_pbps(lb) for lx in CROSS_ROOTS for lb in (1, 5, 15)}
    ry_c = {(rt, lb): ctx.rates[rt].past_bp(lb) for rt in FAMILY_TARGETS for lb in (1, 5, 15)}
    fw_c = {(rt, h): ctx.rates[rt].forward_bp(h) for rt in FAMILY_TARGETS for h in (1, 5, 15)}
    dev_m = ctx.dev_mask

    for lx in CROSS_ROOTS:
        for rt in FAMILY_TARGETS:
            rg = ctx.rates[rt]
            c_rt = ctx.cost_tbl[rt].round_trip_bp(SIZE_K)
            for lb in (1, 5, 15):
                b, _ = rolling_beta_and_corr(rx_c[(lx, lb)], ry_c[(rt, lb)], lb, ctx.excl)
                g = b[:, None] * rx_c[(lx, lb)] - ry_c[(rt, lb)]
                z = g / rolling_gap_sd(g, ctx.excl)[:, None]
                for h in (1, 5, 15):
                    fw = fw_c[(rt, h)]
                    for zmin in (1.5, 2.5):
                        pos = np.where((np.abs(z) >= zmin) & np.isfinite(rg.open), np.sign(g), 0.0)
                        pos[:, :K0] = 0.0
                        pos[:, K1 + 1 :] = 0.0
                        pos[ctx.excl] = 0.0
                        r = evaluate_positions(pos, fw, c_rt, h, ctx=ctx)
                        t_dev = r["stats"]["development"]["nw_t"]
                        p_one = float(1.0 - stats.norm.cdf(t_dev)) if np.isfinite(t_dev) else 1.0
                        p_dev.append(p_one)
                        dn_dev = r["day_net"][dev_m]
                        dev_srs.append(daily_sharpe_obs(dn_dev))
                        dev_series.append(dn_dev)
                        cells.append(
                            {
                                "leader": lx,
                                "target": rt,
                                "L": lb,
                                "h": h,
                                "z": zmin,
                                "development": r["stats"]["development"],
                                "validation": r["stats"]["validation"],
                                "development_gross_per_trade_bp": r["gross_stats"]["development"][
                                    "mean_net_per_trade_bp"
                                ],
                                "validation_gross_per_trade_bp": r["gross_stats"]["validation"][
                                    "mean_net_per_trade_bp"
                                ],
                                "p_one_sided_dev": p_one,
                            }
                        )
                        extra.append((rt, r))
    return cells, p_dev, dev_srs, dev_series, extra, ry_c, fw_c


def run_family_324(
    ctx: StudyContext, cond_pvals_7: list[float], cond_pvals_6: list[float]
) -> tuple[dict[str, Any], dict[str, Any], list[float]]:
    """Run all 324 pre-registered family cells with Holm (one-sided), DSR, and desk view."""
    cells, p_dev, dev_srs, dev_series, extra, ry_c, fw_c = _evaluate_family_cells(ctx)
    holm_324 = holm(p_dev)
    holm_330 = holm(p_dev + cond_pvals_6)[: len(p_dev)]
    holm_331 = holm(p_dev + cond_pvals_7)[: len(p_dev)]
    for cell_d, h324, h330, h331 in zip(cells, holm_324, holm_330, holm_331, strict=True):
        cell_d["holm_p"] = h324
        cell_d["holm_p_330"] = h330
        cell_d["holm_p_331"] = h331

    best_idx = int(
        np.argmax(
            [
                c["development"]["nw_t"] if np.isfinite(c["development"]["nw_t"]) else -1e9
                for c in cells
            ]
        )
    )
    var_sr = float(np.var(dev_srs, ddof=1))
    best_cell = dict(cells[best_idx])
    best_rt, best_r = extra[best_idx]
    best_cell["concentration_desk"] = best_r["concentration"]

    rg_b = ctx.rates[best_rt]
    g0_b = -ry_c[(best_rt, best_cell["L"])]
    z0_b = g0_b / rolling_gap_sd(g0_b, ctx.excl)[:, None]
    pos0_b = np.where((np.abs(z0_b) >= best_cell["z"]) & np.isfinite(rg_b.open), np.sign(g0_b), 0.0)
    pos0_b[:, :K0] = 0.0
    pos0_b[:, K1 + 1 :] = 0.0
    pos0_b[ctx.excl] = 0.0
    best_cell["beta_zero_twin_desk"] = evaluate_positions(
        pos0_b,
        fw_c[(best_rt, best_cell["h"])],
        ctx.cost_tbl[best_rt].round_trip_bp(SIZE_K),
        best_cell["h"],
        ctx=ctx,
    )["stats"]
    best_cell["stress_1_tick"] = evaluate_positions(
        best_r["taken"], fw_c[(best_rt, best_cell["h"])], rg_b.stress_bp(), best_cell["h"], ctx=ctx
    )["stats"]

    pos_dev = [i for i, c in enumerate(cells) if c["development"]["daily_net_bp"] > 0]
    pos_val = [i for i, c in enumerate(cells) if c["validation"]["daily_net_bp"] > 0]
    pos_both = [i for i in pos_dev if i in set(pos_val)]
    pos_gross_dev = sum(1 for c in cells if c["development_gross_per_trade_bp"] > 0)
    pos_gross_both = sum(
        1
        for c in cells
        if c["development_gross_per_trade_bp"] > 0 and c["validation_gross_per_trade_bp"] > 0
    )

    def _dv(idx: int) -> tuple[str, dict[str, Any]]:
        c = cells[idx]
        rt_i, r_i = extra[idx]
        ok_i = r_i["ok"]
        key = f"{c['leader']}_{rt_i}|L{c['L']}|h{c['h']}|z{c['z']}"
        dv_val = desk_view_single(
            rt_i,
            r_i["gross_tr"][ctx.dev_mask][ok_i[ctx.dev_mask]],
            r_i["gross_tr"][ctx.val_mask][ok_i[ctx.val_mask]],
            day_gross_dev=r_i["day_gross"][ctx.dev_mask],
            day_trades_dev=ok_i[ctx.dev_mask].sum(axis=1).astype(np.float64),
            ctx=ctx,
        )
        return key, dv_val

    dv_both = dict(_dv(i) for i in pos_both)
    dv_top_dev = dict(
        _dv(i) for i in sorted(pos_dev, key=lambda j: -cells[j]["development"]["nw_t"])[:5]
    )

    fam_out: dict[str, Any] = {
        "n_cells": len(cells),
        "n_tests_with_conditioners_prereg": 330,
        "n_tests_with_all_7_conditioner_contrasts": 331,
        "n_positive_dev": len(pos_dev),
        "n_positive_val": len(pos_val),
        "n_positive_dev_and_val": len(pos_both),
        "n_positive_gross_dev": pos_gross_dev,
        "n_positive_gross_dev_and_val": pos_gross_both,
        "cross_sectional_daily_sr_var": var_sr,
        "best_cell": best_cell,
        "best_deflated_sharpe_324": deflated_sharpe(dev_series[best_idx], len(cells), var_sr),
        "top10_dev": sorted(cells, key=lambda c: -c["development"]["nw_t"])[:10],
        "cells": cells,
    }
    return (
        fam_out,
        {"positive_dev_and_val_cells": dv_both, "top_dev_positive_cells": dv_top_dev},
        dev_srs,
    )


class ExploratoryRecorder:
    """Collect development-only evaluations and lazy validation evaluators."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.dev_daily: dict[int, F64] = {}
        self.evaluators: dict[int, Callable[[], dict[str, Any]]] = {}

    def add(
        self,
        group: str,
        spec: dict[str, Any],
        day_net_dev: F64,
        trades_dev: F64,
        evaluator: Callable[[], dict[str, Any]],
    ) -> None:
        """Record one exploratory variant evaluated strictly on development."""
        idx = len(self.records)
        self.records.append(
            {
                "id": idx,
                "group": group,
                "spec": spec,
                "development": summarize_window(day_net_dev, trades_dev),
            }
        )
        self.dev_daily[idx] = day_net_dev
        self.evaluators[idx] = evaluator


def _make_cont_evaluator(
    pos_full: F64,
    fw_full: F64,
    c_bp: float | F64,
    stress_full: F64,
    h_val: int | None,
    *,
    ctx: StudyContext,
    own_g0: F64 | None = None,
    zmin_b0: float = 3.0,
    open_ok_arr: BOOL_ARR | None = None,
    extra_excl: BOOL_ARR | None = None,
    rt_name: str | None = None,
) -> Callable[[], dict[str, Any]]:
    """Build lazy full-sample evaluator for a continuous intraday exploratory candidate."""

    def _eval() -> dict[str, Any]:
        r_d = evaluate_positions(pos_full, fw_full, c_bp, h_val, ctx=ctx)
        r_s = evaluate_positions(pos_full, fw_full, stress_full, h_val, ctx=ctx)
        out: dict[str, Any] = {
            "desk": r_d["stats"],
            "gross": r_d["gross_stats"],
            "stress_1_tick": r_s["stats"],
            "concentration_desk": r_d["concentration"],
            "by_year": by_year_table(ctx.days, r_d["day_net"], r_d["day_gross"], r_d["ok"]),
            "_day_net": r_d["day_net"],
        }
        if rt_name in RATES_ROOTS and not isinstance(c_bp, np.ndarray):
            ok_d = r_d["ok"]
            out["desk_view"] = desk_view_single(
                rt_name,
                r_d["gross_tr"][ctx.dev_mask][ok_d[ctx.dev_mask]],
                r_d["gross_tr"][ctx.val_mask][ok_d[ctx.val_mask]],
                day_gross_dev=r_d["day_gross"][ctx.dev_mask],
                day_trades_dev=ok_d[ctx.dev_mask].sum(axis=1).astype(np.float64),
                ctx=ctx,
            )
        if own_g0 is not None and open_ok_arr is not None:
            z0 = own_g0 / rolling_gap_sd(own_g0, ctx.excl)[:, None]
            p0 = np.where((np.abs(z0) >= zmin_b0) & open_ok_arr, np.sign(own_g0), 0.0)
            p0[:, :K0] = 0.0
            p0[:, K1 + 1 :] = 0.0
            p0[ctx.excl] = 0.0
            if extra_excl is not None:
                p0[extra_excl] = 0.0
            out["beta_zero_twin_desk"] = evaluate_positions(p0, fw_full, c_bp, h_val, ctx=ctx)[
                "stats"
            ]
        return out

    return _eval


def _exp_e1_continuous(
    ctx: StudyContext,
    rec: ExploratoryRecorder,
    rx_c: dict[tuple[str, int], F64],
    e1_targets: dict[str, tuple[dict[int, F64], dict[int, F64], BOOL_ARR, float, F64]],
) -> dict[int, float]:
    """Group E1: longer horizons, all targets + BASKET4, 6 single leaders + MULTI_OLS6."""
    lb_list = (15, 30, 60)
    xs_stack = {lb: np.stack([rx_c[(lx, lb)] for lx in CROSS_ROOTS], axis=0) for lb in lb_list}
    e1_pairs = ((15, 15), (30, 30), (30, 60), (60, 30))
    multi_r2_zn: dict[int, float] = {}
    dev_m = ctx.dev_mask

    for rt, (ry_map, fw_map, op_ok, c_bp, st_bp) in e1_targets.items():
        for lb in lb_list:
            ry = ry_map[lb]
            imp_m, r2_m = multi_leader_ols(xs_stack[lb], ry, lb, ctx.excl)
            if rt == "ZN":
                multi_r2_zn[lb] = float(np.nanmean(r2_m[dev_m]))
            leader_sigs: list[tuple[str, F64]] = [("MULTI_OLS6", imp_m)]
            for lx in CROSS_ROOTS:
                b, _ = rolling_beta_and_corr(rx_c[(lx, lb)], ry, lb, ctx.excl)
                leader_sigs.append((lx, b[:, None] * rx_c[(lx, lb)]))

            hs = [h for l_p, h in e1_pairs if l_p == lb]
            for lx_name, imp in leader_sigs:
                gap = imp - ry
                zg = gap / rolling_gap_sd(gap, ctx.excl)[:, None]
                zi = imp / rolling_gap_sd(imp, ctx.excl)[:, None]
                for h in hs:
                    fw = fw_map[h]
                    for mode, z_a, s_a in (
                        ("gap_catch", zg, gap),
                        ("lead_follow", zi, imp),
                        ("lead_fade", zi, -imp),
                    ):
                        pos = np.where((np.abs(z_a) >= 3.0) & op_ok, np.sign(s_a), 0.0)
                        pos[:, :K0] = 0.0
                        pos[:, K1 + 1 :] = 0.0
                        pos[ctx.excl] = 0.0
                        tk_d = simulate_one_at_a_time(pos[dev_m], h)
                        nt_d = tk_d * fw[dev_m] - np.abs(tk_d) * c_bp
                        ok_d = (tk_d != 0) & np.isfinite(nt_d)
                        dn_d = np.where(ok_d, nt_d, 0.0).sum(axis=1)
                        rec.add(
                            "E1_continuous_multi_horizon",
                            {
                                "leader": lx_name,
                                "target": rt,
                                "L": lb,
                                "h": h,
                                "z": 3.0,
                                "mode": mode,
                                "filter": "all",
                                "sizing": "unit",
                            },
                            dn_d,
                            nt_d[ok_d],
                            _make_cont_evaluator(
                                pos,
                                fw,
                                c_bp,
                                st_bp,
                                h,
                                ctx=ctx,
                                own_g0=-ry,
                                zmin_b0=3.0,
                                open_ok_arr=op_ok,
                                rt_name=rt,
                            ),
                        )
    return multi_r2_zn


def _exp_e1b_e1c(
    ctx: StudyContext, rec: ExploratoryRecorder, rx_c: dict[tuple[str, int], F64]
) -> None:
    """Groups E1b (2s10s, 5s30s curves) and E1c (TN post-2016-01-12)."""
    dev_m = ctx.dev_mask
    for cname, long_r, short_r in (("2s10s", "ZN", "ZT"), ("5s30s", "UB", "ZF")):
        op_ok_c = np.isfinite(ctx.rates[long_r].open) & np.isfinite(ctx.rates[short_r].open)
        c_crv = ctx.cost_tbl[long_r].round_trip_bp(SIZE_K) + ctx.cost_tbl[short_r].round_trip_bp(
            SIZE_K
        )
        st_crv = ctx.rates[long_r].stress_bp() + ctx.rates[short_r].stress_bp()
        for lb in (15, 30):
            ry = ctx.rates[long_r].past_bp(lb) - ctx.rates[short_r].past_bp(lb)
            fw = ctx.rates[long_r].forward_bp(lb) - ctx.rates[short_r].forward_bp(lb)
            for lx in ("ES", "CL", "GC", "6J"):
                b, _ = rolling_beta_and_corr(rx_c[(lx, lb)], ry, lb, ctx.excl)
                imp = b[:, None] * rx_c[(lx, lb)]
                gap = imp - ry
                zg = gap / rolling_gap_sd(gap, ctx.excl)[:, None]
                zi = imp / rolling_gap_sd(imp, ctx.excl)[:, None]
                for mode, z_a, s_a in (
                    ("gap_catch", zg, gap),
                    ("lead_follow", zi, imp),
                    ("lead_fade", zi, -imp),
                ):
                    pos = np.where((np.abs(z_a) >= 2.5) & op_ok_c, np.sign(s_a), 0.0)
                    pos[:, :K0] = 0.0
                    pos[:, K1 + 1 :] = 0.0
                    pos[ctx.excl] = 0.0
                    tk_d = simulate_one_at_a_time(pos[dev_m], lb)
                    nt_d = tk_d * fw[dev_m] - np.abs(tk_d) * c_crv
                    ok_d = (tk_d != 0) & np.isfinite(nt_d)
                    rec.add(
                        "E1b_curves",
                        {
                            "leader": lx,
                            "target": cname,
                            "L": lb,
                            "h": lb,
                            "z": 2.5,
                            "mode": mode,
                            "filter": "all",
                            "sizing": "unit",
                        },
                        np.where(ok_d, nt_d, 0.0).sum(axis=1),
                        nt_d[ok_d],
                        _make_cont_evaluator(pos, fw, c_crv, st_crv, lb, ctx=ctx),
                    )

    tn_active = np.array([d >= TN_FROM for d in ctx.days], dtype=bool)
    tn_dev = dev_m & tn_active
    rg_tn = ctx.rates["TN"]
    c_tn, st_tn = ctx.cost_tbl["TN"].round_trip_bp(SIZE_K), rg_tn.stress_bp()
    for lb in (15, 30):
        ry_tn, fw_tn = rg_tn.past_bp(lb), rg_tn.forward_bp(lb)
        for lx in CROSS_ROOTS:
            b, _ = rolling_beta_and_corr(rx_c[(lx, lb)], ry_tn, lb, ctx.excl)
            imp = b[:, None] * rx_c[(lx, lb)]
            gap = imp - ry_tn
            zg = gap / rolling_gap_sd(gap, ctx.excl)[:, None]
            zi = imp / rolling_gap_sd(imp, ctx.excl)[:, None]
            for mode, z_a, s_a in (("gap_catch", zg, gap), ("lead_fade", zi, -imp)):
                pos = np.where(
                    (np.abs(z_a) >= 3.0) & np.isfinite(rg_tn.open) & tn_active[:, None],
                    np.sign(s_a),
                    0.0,
                )
                pos[:, :K0] = 0.0
                pos[:, K1 + 1 :] = 0.0
                pos[ctx.excl] = 0.0
                tk_d = simulate_one_at_a_time(pos[tn_dev], lb)
                nt_d = tk_d * fw_tn[tn_dev] - np.abs(tk_d) * c_tn
                ok_d = (tk_d != 0) & np.isfinite(nt_d)
                rec.add(
                    "E1c_TN_post2016",
                    {
                        "leader": lx,
                        "target": "TN",
                        "L": lb,
                        "h": lb,
                        "z": 3.0,
                        "mode": mode,
                        "filter": "TN_from_2016",
                        "sizing": "unit",
                    },
                    np.where(ok_d, nt_d, 0.0).sum(axis=1),
                    nt_d[ok_d],
                    _make_cont_evaluator(pos, fw_tn, c_tn, st_tn, lb, ctx=ctx),
                )


def _exp_e2_filters_sizing(
    ctx: StudyContext,
    rec: ExploratoryRecorder,
    rx_c: dict[tuple[str, int], F64],
    e1_targets: dict[str, tuple[dict[int, F64], dict[int, F64], BOOL_ARR, float, F64]],
) -> None:
    """Group E2: regime, event, TOD filters and signal-strength sizing on continuous signals."""
    nd = len(ctx.days)
    dev_m = ctx.dev_mask
    is_fomc = np.array([d in ctx.cal["fomc_scheduled"] for d in ctx.days], dtype=bool)
    is_bls = np.array([d in ctx.cal["release"] for d in ctx.days], dtype=bool)
    tod_am = np.ones((nd, N_MIN), dtype=bool)
    tod_am[:, K0:210] = False
    tod_mid = np.ones((nd, N_MIN), dtype=bool)
    tod_mid[:, 210:390] = False

    for rt in ("ZT", "ZN", "ZB"):
        ry_map, fw_map, op_ok, c_bp, st_bp = e1_targets[rt]
        dc_rt = ctx.cost_tbl[rt]
        for lb, h in ((15, 15), (30, 60)):
            ry, fw = ry_map[lb], fw_map[h]
            for lx in ("ES", "GC", "6J"):
                b, corr = rolling_beta_and_corr(rx_c[(lx, lb)], ry, lb, ctx.excl)
                imp = b[:, None] * rx_c[(lx, lb)]
                gap = imp - ry
                zg = gap / rolling_gap_sd(gap, ctx.excl)[:, None]
                zi = imp / rolling_gap_sd(imp, ctx.excl)[:, None]
                abs_c = pd.Series(np.abs(corr))
                hi_corr = (abs_c > abs_c.shift(1).rolling(60, min_periods=20).median()).to_numpy()
                norm_sign = (b * NORMAL_BETA_SIGN[lx]) > 0
                filters: dict[str, BOOL_ARR] = {
                    "beta_normal_sign": (~norm_sign)[:, None] * np.ones((1, N_MIN), dtype=bool),
                    "high_corr": (~hi_corr)[:, None] * np.ones((1, N_MIN), dtype=bool),
                    "noFOMC": is_fomc[:, None] * np.ones((1, N_MIN), dtype=bool),
                    "noBLS": is_bls[:, None] * np.ones((1, N_MIN), dtype=bool),
                    "tod_am": tod_am,
                    "tod_mid": tod_mid,
                }
                for mode, z_a, s_a in (("gap_catch", zg, gap), ("lead_fade", zi, -imp)):
                    for flt_name, block_m in filters.items():
                        pos = np.where((np.abs(z_a) >= 2.5) & op_ok, np.sign(s_a), 0.0)
                        pos[:, :K0] = 0.0
                        pos[:, K1 + 1 :] = 0.0
                        pos[ctx.excl | block_m] = 0.0
                        tk_d = simulate_one_at_a_time(pos[dev_m], h)
                        nt_d = tk_d * fw[dev_m] - np.abs(tk_d) * c_bp
                        ok_d = (tk_d != 0) & np.isfinite(nt_d)
                        rec.add(
                            "E2_regime_event_tod",
                            {
                                "leader": lx,
                                "target": rt,
                                "L": lb,
                                "h": h,
                                "z": 2.5,
                                "mode": mode,
                                "filter": flt_name,
                                "sizing": "unit",
                            },
                            np.where(ok_d, nt_d, 0.0).sum(axis=1),
                            nt_d[ok_d],
                            _make_cont_evaluator(
                                pos,
                                fw,
                                c_bp,
                                st_bp,
                                h,
                                ctx=ctx,
                                own_g0=-ry,
                                zmin_b0=2.5,
                                open_ok_arr=op_ok,
                                extra_excl=block_m,
                                rt_name=rt,
                            ),
                        )

                    w_sz = np.clip(np.abs(z_a) / 4.0, 0.5, 1.0)
                    pos_sz = np.where((np.abs(z_a) >= 2.0) & op_ok, np.sign(s_a) * w_sz, 0.0)
                    pos_sz[:, :K0] = 0.0
                    pos_sz[:, K1 + 1 :] = 0.0
                    pos_sz[ctx.excl] = 0.0
                    k_grid = np.abs(pos_sz) * SIZE_K
                    c_sz = np.where(
                        k_grid > 0,
                        2.0 * np.maximum(dc_rt.c1_bp + dc_rt.c2_bp_per_k * k_grid, 0.0),
                        0.0,
                    )
                    tk_d = simulate_one_at_a_time(pos_sz[dev_m], h)
                    nt_d = tk_d * fw[dev_m] - np.abs(tk_d) * c_sz[dev_m]
                    ok_d = (tk_d != 0) & np.isfinite(nt_d)
                    rec.add(
                        "E2_sizing_strength",
                        {
                            "leader": lx,
                            "target": rt,
                            "L": lb,
                            "h": h,
                            "z": 2.0,
                            "mode": mode,
                            "filter": "all",
                            "sizing": "linear_1.5k_to_3k",
                        },
                        np.where(ok_d, nt_d, 0.0).sum(axis=1),
                        nt_d[ok_d],
                        _make_cont_evaluator(pos_sz, fw, c_sz, st_bp, h, ctx=ctx),
                    )


def _sess_target_arrays(ctx: StudyContext, rt: str, k_ent: int) -> tuple[F64, F64, F64, float, F64]:
    """Return (ry, fwd, fwd_exact, unit_cost_bp, stress_bp) for a session-to-close target."""
    if rt in ("BASKET4", "ZF_ZN"):
        members = BASKET4 if rt == "BASKET4" else BELLY2
        parts = [_sess_target_arrays(ctx, m, k_ent) for m in members]
        per_leg = SIZE_K / len(members)
        c_b = float(np.mean([ctx.cost_tbl[m].round_trip_bp(per_leg) for m in members]))
        return (
            safe_nanmean([p[0] for p in parts]),
            safe_nanmean([p[1] for p in parts]),
            safe_nanmean([p[2] for p in parts]),
            c_b,
            safe_nanmean([p[4] for p in parts]),
        )
    rg = ctx.rates[rt]
    ry = 1e4 * (rg.ffclose[:, k_ent - 1] / rg.ffclose[:, 0] - 1.0) / rg.duration
    ex = np.where(np.isfinite(rg.open[:, K_CLOSE]), rg.open[:, K_CLOSE], rg.ffclose[:, K_CLOSE - 1])
    fw = 1e4 * (ex / rg.open[:, k_ent] - 1.0) / rg.duration
    fw_ex = 1e4 * (rg.ffclose[:, K_CLOSE - 1] / rg.ffclose[:, k_ent - 1] - 1.0) / rg.duration
    return ry, fw, fw_ex, ctx.cost_tbl[rt].round_trip_bp(SIZE_K), rg.stress_bp()[:, k_ent]


def _make_sess_evaluator(
    pos_1d: F64,
    target_arrays: tuple[F64, F64, F64, float, F64],
    c_1d: float | F64,
    *,
    rt_name: str,
    beta_1d: F64,
    ctx: StudyContext,
) -> Callable[[], dict[str, Any]]:
    """Build lazy full-sample evaluator for a session-to-close exploratory candidate."""
    ry_1d, fw_1d, fw_exact_1d, c_unit, st_1d = target_arrays
    day_arr = np.array(ctx.days, dtype=object)

    def _eval() -> dict[str, Any]:
        ok = (pos_1d != 0) & np.isfinite(pos_1d) & np.isfinite(fw_1d)
        gr = np.where(ok, pos_1d * fw_1d, 0.0)
        nt = np.where(ok, pos_1d * fw_1d - np.abs(pos_1d) * c_1d, 0.0)
        st = np.where(ok, pos_1d * fw_1d - np.abs(pos_1d) * st_1d, 0.0)
        ex = np.where(
            ok & np.isfinite(fw_exact_1d), pos_1d * fw_exact_1d - np.abs(pos_1d) * c_1d, 0.0
        )
        ok0 = np.isfinite(ry_1d) & (ry_1d != 0) & np.isfinite(fw_1d)
        own_fade = np.where(ok0, -np.sign(ry_1d) * fw_1d - c_unit, 0.0)

        out: dict[str, Any] = {
            "desk": {},
            "gross": {},
            "stress_1_tick": {},
            "exact_minute_marks_desk": {},
            "concentration_desk": {},
            "own_return_fade_twin_desk": {},
            "long_short_split": {},
            "_day_net": nt,
        }
        for w in WINDOWS:
            m = ctx.window_arr == w
            out["desk"][w] = summarize_window(nt[m], nt[m][ok[m]])
            out["gross"][w] = summarize_window(gr[m], gr[m][ok[m]])
            out["stress_1_tick"][w] = summarize_window(st[m], st[m][ok[m]])
            out["exact_minute_marks_desk"][w] = summarize_window(ex[m], ex[m][ok[m]])
            out["concentration_desk"][w] = concentration_lines(nt[m], list(day_arr[m]))
            out["own_return_fade_twin_desk"][w] = summarize_window(own_fade[m], own_fade[m][ok0[m]])
            lo_m, sh_m = m & ok & (pos_1d > 0), m & ok & (pos_1d < 0)
            out["long_short_split"][w] = {
                "n_long": float(lo_m.sum()),
                "n_short": float(sh_m.sum()),
                "long_mean_net_bp": float(np.mean(nt[lo_m])) if lo_m.any() else math.nan,
                "short_mean_net_bp": float(np.mean(nt[sh_m])) if sh_m.any() else math.nan,
                "long_nw_t": desk_cost.nw_t(nt[lo_m]),
                "short_nw_t": desk_cost.nw_t(nt[sh_m]),
            }
        out["by_year"] = by_year_table(ctx.days, nt, gr, ok[:, None], beta_1d)
        if rt_name in RATES_ROOTS and np.all((pos_1d == 0) | (np.abs(pos_1d) == 1.0)):
            out["desk_view"] = desk_view_single(
                rt_name,
                gr[ctx.dev_mask & ok],
                gr[ctx.val_mask & ok],
                day_gross_dev=gr[ctx.dev_mask],
                day_trades_dev=ok[ctx.dev_mask].astype(np.float64),
                ctx=ctx,
            )
        return out

    return _eval


def _sess_linear_cost(ctx: StudyContext, rt: str, pos_lin: F64) -> F64:
    """Size-dependent round-trip cost array for a single contract or equal-DV01 basket."""
    if rt in RATES_ROOTS:
        dc = ctx.cost_tbl[rt]
        k_g = np.abs(pos_lin) * SIZE_K
        return np.where(k_g > 0, 2.0 * np.maximum(dc.c1_bp + dc.c2_bp_per_k * k_g, 0.0), 0.0)
    members = BASKET4 if rt == "BASKET4" else BELLY2
    k_leg = np.abs(pos_lin) * (SIZE_K / len(members))
    legs = [
        np.where(
            k_leg > 0,
            2.0 * np.maximum(ctx.cost_tbl[m].c1_bp + ctx.cost_tbl[m].c2_bp_per_k * k_leg, 0.0),
            0.0,
        )
        for m in members
    ]
    return np.mean(legs, axis=0)


def _exp_e3_session(ctx: StudyContext, rec: ExploratoryRecorder) -> None:
    """Group E3 & E3b: session-to-close (07:00 -> entry -> 15:00) single/composite leaders."""
    nd = len(ctx.days)
    dev_m = ctx.dev_mask
    is_fomc = np.array([d in ctx.cal["fomc_scheduled"] for d in ctx.days], dtype=bool)
    is_bls = np.array([d in ctx.cal["release"] for d in ctx.days], dtype=bool)
    e3_targets = ("ZT", "ZF", "ZN", "ZB", "UB", "ZF_ZN", "BASKET4")

    for k_ent, klbl in ((95, "08:35"), (150, "09:30"), (240, "11:00"), (450, "14:30")):
        rxs = {
            lx: 1e4 * (ctx.leaders[lx].ffclose[:, k_ent - 1] / ctx.leaders[lx].ffclose[:, 0] - 1.0)
            for lx in CROSS_ROOTS
        }
        zxs = {lx: rx / session_sd_causal(rx, 60, 20) for lx, rx in rxs.items()}
        sess_leaders: dict[str, F64] = {
            **rxs,
            "RISKOFF": safe_nanmean([zxs["6J"], zxs["GC"], -zxs["ES"], -zxs["NQ"], -zxs["CL"]]),
            "EQ_AVG": safe_nanmean([zxs["ES"], zxs["NQ"]]),
        }
        fomc_blk = is_fomc if FOMC_SKIP_START <= k_ent < FOMC_SKIP_END else np.zeros(nd, dtype=bool)

        for rt in e3_targets:
            t_arrs = _sess_target_arrays(ctx, rt, k_ent)
            ry, fw, _, c_rt, _ = t_arrs
            for lx, rx in sess_leaders.items():
                b60 = session_beta_causal(rx, ry, window=60, min_days=20)
                imp = b60 * rx
                gap = imp - ry
                for mode, sig in (("lead_fade", -imp), ("lead_follow", imp), ("gap_catch", gap)):
                    ok_s = (~fomc_blk) & np.isfinite(sig) & (sig != 0) & np.isfinite(fw)
                    pos = np.where(ok_s, np.sign(sig), 0.0)
                    dn_d = np.where(ok_s[dev_m], pos[dev_m] * fw[dev_m] - c_rt, 0.0)
                    rec.add(
                        "E3_session_to_close",
                        {
                            "leader": lx,
                            "target": rt,
                            "entry_ny": klbl,
                            "exit_ny": "15:00",
                            "beta_window_days": 60,
                            "mode": mode,
                            "filter": "all",
                            "sizing": "unit",
                        },
                        dn_d,
                        dn_d[ok_s[dev_m]],
                        _make_sess_evaluator(pos, t_arrs, c_rt, rt_name=rt, beta_1d=b60, ctx=ctx),
                    )
                if (
                    k_ent == 95
                    and lx in ("6J", "ES", "RISKOFF")
                    and rt
                    in (
                        "ZF",
                        "ZN",
                        "ZF_ZN",
                        "BASKET4",
                    )
                ):
                    _add_e3b_variants(
                        ctx,
                        rec,
                        lx,
                        rt,
                        klbl,
                        t_arrs=t_arrs,
                        sig=-imp,
                        b60=b60,
                        is_fomc=is_fomc,
                        is_bls=is_bls,
                    )


def _add_e3b_variants(
    ctx: StudyContext,
    rec: ExploratoryRecorder,
    lx: str,
    rt: str,
    klbl: str,
    *,
    t_arrs: tuple[F64, F64, F64, float, F64],
    sig: F64,
    b60: F64,
    is_fomc: BOOL_ARR,
    is_bls: BOOL_ARR,
) -> None:
    """Record Group E3b filters and signal-strength sizing at 08:35 lead_fade."""
    dev_m = ctx.dev_mask
    _, fw, _, c_rt, _ = t_arrs
    z_sig = sig / session_sd_causal(sig, 60, 20)
    norm_b = (b60 * NORMAL_BETA_SIGN[lx]) > 0
    base_ok = np.isfinite(sig) & (sig != 0) & np.isfinite(fw)
    w_lin = np.clip(np.abs(z_sig) / 1.5, 0.5, 1.0)
    pos_lin = np.where(
        np.isfinite(z_sig) & (z_sig != 0) & np.isfinite(fw), np.sign(sig) * w_lin, 0.0
    )
    c_lin = _sess_linear_cost(ctx, rt, pos_lin)

    variants: list[tuple[str, str, F64, float | F64]] = [
        ("noFOMC", "unit", np.where((~is_fomc) & base_ok, np.sign(sig), 0.0), c_rt),
        ("BLS", "unit", np.where(is_bls & base_ok, np.sign(sig), 0.0), c_rt),
        ("noBLS", "unit", np.where((~is_bls) & base_ok, np.sign(sig), 0.0), c_rt),
        ("beta_normal_sign", "unit", np.where(norm_b & base_ok, np.sign(sig), 0.0), c_rt),
        (
            "z_ge_0.5",
            "unit",
            np.where((np.abs(z_sig) >= 0.5) & np.isfinite(fw), np.sign(sig), 0.0),
            c_rt,
        ),
        (
            "z_ge_1.0",
            "unit",
            np.where((np.abs(z_sig) >= 1.0) & np.isfinite(fw), np.sign(sig), 0.0),
            c_rt,
        ),
        ("all", "linear_1.5k_to_3k", pos_lin, c_lin),
    ]
    for flt_n, sz_n, pos_v, c_v in variants:
        ok_v = (pos_v != 0) & np.isfinite(pos_v) & np.isfinite(fw)
        c_d = c_v[dev_m] if isinstance(c_v, np.ndarray) else c_v
        nt_d = np.where(ok_v[dev_m], pos_v[dev_m] * fw[dev_m] - np.abs(pos_v[dev_m]) * c_d, 0.0)
        rec.add(
            "E3b_session_filters_sizing",
            {
                "leader": lx,
                "target": rt,
                "entry_ny": klbl,
                "exit_ny": "15:00",
                "beta_window_days": 60,
                "mode": "lead_fade",
                "filter": flt_n,
                "sizing": sz_n,
            },
            nt_d,
            nt_d[ok_v[dev_m]],
            _make_sess_evaluator(pos_v, t_arrs, c_v, rt_name=rt, beta_1d=b60, ctx=ctx),
        )


def run_exploratory(ctx: StudyContext, prereg_dev_srs: list[float]) -> dict[str, Any]:
    """EXPLORATORY search selected strictly on development; validation reported once at the end."""
    lb_list = (15, 30, 60)
    rx_c = {(lx, lb): ctx.leaders[lx].past_pbps(lb) for lx in CROSS_ROOTS for lb in lb_list}
    e1_targets: dict[str, tuple[dict[int, F64], dict[int, F64], BOOL_ARR, float, F64]] = {}
    for rt in ("ZT", "ZF", "ZN", "ZB", "UB"):
        rg = ctx.rates[rt]
        e1_targets[rt] = (
            {lb: rg.past_bp(lb) for lb in lb_list},
            {h: rg.forward_bp(h) for h in (15, 30, 60)},
            np.isfinite(rg.open),
            ctx.cost_tbl[rt].round_trip_bp(SIZE_K),
            rg.stress_bp(),
        )
    e1_targets["BASKET4"] = (
        {lb: safe_nanmean([ctx.rates[r].past_bp(lb) for r in BASKET4]) for lb in lb_list},
        {h: safe_nanmean([ctx.rates[r].forward_bp(h) for r in BASKET4]) for h in (15, 30, 60)},
        np.all(np.stack([np.isfinite(ctx.rates[r].open) for r in BASKET4], axis=0), axis=0),
        float(np.mean([ctx.cost_tbl[r].round_trip_bp(SIZE_K / 4.0) for r in BASKET4])),
        safe_nanmean([ctx.rates[r].stress_bp() for r in BASKET4]),
    )

    rec = ExploratoryRecorder()
    multi_r2_zn = _exp_e1_continuous(ctx, rec, rx_c, e1_targets)
    _exp_e1b_e1c(ctx, rec, rx_c)
    _exp_e2_filters_sizing(ctx, rec, rx_c, e1_targets)
    _exp_e3_session(ctx, rec)

    all_exp_srs = [daily_sharpe_obs(rec.dev_daily[r["id"]]) for r in rec.records]
    var_exp = float(np.var(all_exp_srs, ddof=1))
    var_all = float(np.var(prereg_dev_srs + all_exp_srs, ddof=1))
    n_exp = len(rec.records)
    n_total_with_probes = len(prereg_dev_srs) + n_exp + PRIOR_DEV_PROBE_VARIANTS

    eligible = [
        r
        for r in rec.records
        if r["group"] != "E1c_TN_post2016"
        and r["development"]["n_trades"] >= 200
        and np.isfinite(r["development"]["nw_t"])
    ]
    best_overall_rec = max(eligible, key=lambda r: r["development"]["nw_t"])
    best_cont_rec = max(
        [r for r in eligible if r["group"].startswith(("E1", "E2"))],
        key=lambda r: r["development"]["nw_t"],
    )
    best_lead_rec = max(
        [
            r
            for r in eligible
            if r["group"].startswith(("E1", "E2"))
            and r["spec"]["mode"] in ("lead_follow", "lead_fade")
        ],
        key=lambda r: r["development"]["nw_t"],
    )

    def _pkg(chosen: dict[str, Any]) -> tuple[dict[str, Any], F64]:
        rid = int(chosen["id"])
        full = rec.evaluators[rid]()
        dn_full: F64 = full.pop("_day_net")
        dn_dev = rec.dev_daily[rid]
        return {
            "group": chosen["group"],
            "specification": chosen["spec"],
            "results": full,
            "deflated_sharpe_script_grid": deflated_sharpe(dn_dev, n_exp, var_exp),
            "deflated_sharpe_all_incl_probes": deflated_sharpe(
                dn_dev, n_total_with_probes, var_all
            ),
        }, dn_full

    pkg_overall, dn_overall = _pkg(best_overall_rec)
    pkg_cont, dn_cont = _pkg(best_cont_rec)
    pkg_lead, dn_lead = _pkg(best_lead_rec)

    group_counts: dict[str, int] = {}
    for r in rec.records:
        group_counts[r["group"]] = group_counts.get(r["group"], 0) + 1
    top10_dev = [
        {"group": r["group"], "spec": r["spec"], "development": r["development"]}
        for r in sorted(eligible, key=lambda x: -x["development"]["nw_t"])[:10]
    ]

    return {
        "n_exploratory_variants_in_script": n_exp,
        "prior_dev_probe_variants": PRIOR_DEV_PROBE_VARIANTS,
        "group_counts": group_counts,
        "multi_leader_ols6_zn_mean_r2_dev": {str(k): v for k, v in multi_r2_zn.items()},
        "cross_sectional_daily_sr_var_script": var_exp,
        "best_overall": pkg_overall,
        "best_continuous_intraday": pkg_cont,
        "best_continuous_leader_only": pkg_lead,
        "top10_development_only": top10_dev,
        "_series": {
            "best_overall_net": dn_overall,
            "best_cont_net": dn_cont,
            "best_lead_net": dn_lead,
        },
    }


def make_diagnostics_figure(
    days: list[dt.date],
    beta: F64,
    h1_series: dict[str, F64],
    exp_series: dict[str, F64],
    out_path: Path,
) -> None:
    """Create a 3-panel diagnostic figure (no raw prices, no desk-cost parameters)."""
    dates = pd.to_datetime(days)
    split_dt = pd.Timestamp("2019-01-01")
    fig, axes = plt.subplots(3, 1, figsize=(10.5, 9.6), sharex=True)

    ax = axes[0]
    ax.plot(dates, beta, color="#1f4e79", lw=1.0, label="20-day OLS beta (ZN yield bp / ES pbps)")
    ax.axhline(0.0, color="#666666", lw=0.8, ls="--")
    ax.axvline(split_dt, color="#b22222", lw=1.0, ls=":")
    ax.fill_between(dates, 0.0, beta, where=beta > 0, color="#d95f02", alpha=0.35, label="beta > 0")
    ax.text(
        pd.Timestamp("2010-09-01"), 0.032, "Development (2010-2018)", fontsize=8.5, color="#333333"
    )
    ax.text(
        pd.Timestamp("2019-03-01"), 0.032, "Validation (2019-2022)", fontsize=8.5, color="#b22222"
    )
    ax.set_ylabel("beta (bp / pbps)")
    ax.set_title("XA-1: (A) Stock-Bond Beta, (B) H1 Decomposition, (C) Exploratory OOS Decay")
    ax.legend(loc="lower left", fontsize=8.5, frameon=False)
    ax.grid(alpha=0.25)

    ax = axes[1]
    ax.plot(
        dates,
        np.cumsum(h1_series["h1_gross"]),
        color="#1b9e77",
        lw=1.4,
        label="H1 gross (open-to-open)",
    )
    ax.plot(
        dates,
        np.cumsum(h1_series["beta0_gross"]),
        color="#66a61e",
        lw=1.1,
        ls="--",
        label="beta=0 contrast gross (ZN reversal)",
    )
    ax.plot(
        dates,
        np.cumsum(h1_series["h1_exact_net"]),
        color="#7570b3",
        lw=1.1,
        ls="-.",
        label="H1 exact-minute marks (net, untradable)",
    )
    ax.plot(
        dates,
        np.cumsum(h1_series["leader_only_gross"]),
        color="#e6ab02",
        lw=1.2,
        label="Leader-only (beta*r_ES) gross",
    )
    ax.plot(
        dates,
        np.cumsum(h1_series["h1_net"]),
        color="#d95f02",
        lw=1.5,
        label="H1 desk net (open-to-open)",
    )
    ax.axhline(0.0, color="#666666", lw=0.8, ls="--")
    ax.axvline(split_dt, color="#b22222", lw=1.0, ls=":")
    ax.set_ylabel("Cumulative yield bp")
    ax.legend(loc="lower left", fontsize=8.0, ncol=2, frameon=False)
    ax.grid(alpha=0.25)

    ax = axes[2]
    ax.plot(
        dates,
        np.cumsum(exp_series["best_overall_net"]),
        color="#1f4e79",
        lw=1.5,
        label="Best overall: 6J->ZF 08:35->15:00 lead_fade (desk net)",
    )
    ax.plot(
        dates,
        np.cumsum(exp_series["best_cont_net"]),
        color="#1b9e77",
        lw=1.3,
        label="Best continuous: ES->ZB L30 h60 high_corr gap_catch (desk net)",
    )
    ax.plot(
        dates,
        np.cumsum(exp_series["best_lead_net"]),
        color="#e7298a",
        lw=1.1,
        ls="--",
        label="Best continuous leader-only: ES->ZB L30 h60 lead_fade (desk net)",
    )
    ax.axhline(0.0, color="#666666", lw=0.8, ls="--")
    ax.axvline(split_dt, color="#b22222", lw=1.0, ls=":")
    ax.set_ylabel("Cumulative yield bp")
    ax.set_xlabel("Session date (UTC)")
    ax.legend(loc="upper left", fontsize=8.0, frameon=False)
    ax.grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


ROUND2_EXPECTED_OUTCOME = (
    "Expected outcome stated in advance (before scoring): rejected. Even with larger gaps "
    "(|z| 3-4), 15-30 minute holds, non-equity leaders (6J, GC, 6E, or causal multi-leader OLS), "
    "and the lowest-cost-per-bp targets (ZF, UB), minute-bar cross-asset lead-lag catch-up is "
    "unlikely to reach development desk-net NW t >= 2.5 or remain positive in 2019-2022 "
    "validation (and cannot reach the desk's Sharpe 2-3 target), because sub-minute arbitrage "
    "absorbs cross-asset news before the next minute open, higher |z| sharply reduces trade "
    "count, and the remaining gross edge is mostly own-return mean reversion that weakened in "
    "2019-2022."
)

ROUND2_GATE_DEV_T = 2.5

# Pre-declared Round 2 variants (Amendment 1: at most 20 variants, USD 3k DV01 per order only).
# Declared in code and written to results.json BEFORE any Round 2 scoring.
ROUND2_VARIANTS: list[dict[str, Any]] = [
    # Block A: Single non-equity leaders (6J, GC, 6E) on lowest-cost targets (ZF, UB) + GC->ZN
    {
        "id": "R2-01",
        "leader": "6J",
        "target": "ZF",
        "L": 15,
        "h": 15,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-02",
        "leader": "6J",
        "target": "ZF",
        "L": 15,
        "h": 15,
        "z": 3.5,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-03",
        "leader": "6J",
        "target": "ZF",
        "L": 15,
        "h": 15,
        "z": 4.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-04",
        "leader": "6J",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-05",
        "leader": "6J",
        "target": "ZF",
        "L": 30,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-06",
        "leader": "6J",
        "target": "UB",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-07",
        "leader": "6J",
        "target": "UB",
        "L": 30,
        "h": 30,
        "z": 3.5,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-08",
        "leader": "GC",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-09",
        "leader": "GC",
        "target": "UB",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-10",
        "leader": "GC",
        "target": "ZN",
        "L": 15,
        "h": 30,
        "z": 3.5,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-11",
        "leader": "6E",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-12",
        "leader": "6E",
        "target": "UB",
        "L": 30,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    # Block B: Causal multi-leader Ridge-OLS implied move on ZF and UB
    {
        "id": "R2-13",
        "leader": "FX_GC_OLS3",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-14",
        "leader": "FX_GC_OLS3",
        "target": "UB",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-15",
        "leader": "ALL6_OLS6",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.5,
        "beta_window": 20,
        "filter": "all",
    },
    {
        "id": "R2-16",
        "leader": "ALL6_OLS6",
        "target": "UB",
        "L": 30,
        "h": 30,
        "z": 3.5,
        "beta_window": 20,
        "filter": "all",
    },
    # Block C: Causal beta-smoothing (60d), high-correlation regime, and leader confirmation
    {
        "id": "R2-17",
        "leader": "6J",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 60,
        "filter": "all",
    },
    {
        "id": "R2-18",
        "leader": "6J",
        "target": "UB",
        "L": 15,
        "h": 30,
        "z": 3.5,
        "beta_window": 60,
        "filter": "all",
    },
    {
        "id": "R2-19",
        "leader": "6J",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "high_corr",
    },
    {
        "id": "R2-20",
        "leader": "FX_GC_OLS3",
        "target": "ZF",
        "L": 15,
        "h": 30,
        "z": 3.0,
        "beta_window": 20,
        "filter": "leader_confirmed",
    },
]

FX_GC_LEADERS = ("6J", "GC", "6E")


def _past_ret_from_close(close: F64, lb: int, duration: float | None) -> F64:
    """Compute causal L-minute return from raw close array (pbps if duration is None else bp)."""
    ff = pd.DataFrame(close).ffill(axis=1).to_numpy(dtype=np.float64)
    out = np.full(ff.shape, np.nan)
    scale = 1e4 if duration is None else 1e4 / duration
    out[:, lb + 1 :] = scale * (ff[:, lb:-1] / ff[:, : -lb - 1] - 1.0)
    return out


def _round2_signal_arrays(
    spec: dict[str, Any],
    leader_closes: dict[str, F64],
    target_close: F64,
    target_open: F64,
    excl: BOOL_ARR,
) -> tuple[F64, F64, F64, F64, F64 | None]:
    """Build (pos, z, gap, imp, beta_or_none) strictly causally for a Round 2 variant."""
    lx = str(spec["leader"])
    rt = str(spec["target"])
    lb = int(spec["L"])
    zmin = float(spec["z"])
    bwin = int(spec["beta_window"])
    flt = str(spec["filter"])

    ry = _past_ret_from_close(target_close, lb, DURATION[rt])
    beta_1d: F64 | None = None
    corr_1d: F64 | None = None
    if lx == "FX_GC_OLS3":
        xs = np.stack([_past_ret_from_close(leader_closes[m], lb, None) for m in FX_GC_LEADERS])
        imp, _ = multi_leader_ols(xs, ry, lb, excl, window=bwin)
    elif lx == "ALL6_OLS6":
        xs = np.stack([_past_ret_from_close(leader_closes[m], lb, None) for m in CROSS_ROOTS])
        imp, _ = multi_leader_ols(xs, ry, lb, excl, window=bwin)
    else:
        rx = _past_ret_from_close(leader_closes[lx], lb, None)
        beta_1d, corr_1d = rolling_beta_and_corr(rx, ry, lb, excl, window=bwin)
        imp = beta_1d[:, None] * rx

    gap = imp - ry
    sd = rolling_gap_sd(gap, excl, window=20)
    z = gap / sd[:, None]

    cond = (np.abs(z) >= zmin) & np.isfinite(target_open) & np.isfinite(gap)
    if flt == "high_corr" and corr_1d is not None:
        abs_c = pd.Series(np.abs(corr_1d))
        hi_corr = (abs_c > abs_c.shift(1).rolling(60, min_periods=20).median()).to_numpy()
        cond = cond & hi_corr[:, None]
    elif flt == "leader_confirmed":
        cond = cond & np.isfinite(imp) & (np.sign(imp) == np.sign(gap)) & (imp != 0.0)

    pos = np.where(cond, np.sign(gap), 0.0)
    pos[:, :K0] = 0.0
    pos[:, K1 + 1 :] = 0.0
    pos[excl] = 0.0
    return pos, z, gap, imp, beta_1d


def _round2_causal_selfcheck(ctx: StudyContext, spec: dict[str, Any]) -> dict[str, bool]:
    """Prove causality of the Round 2 pick via future-corruption and truncation tests."""
    rt = str(spec["target"])
    rg = ctx.rates[rt]
    l_closes = {m: ctx.leaders[m].close for m in CROSS_ROOTS}
    pos_ref, z_ref, _, _, _ = _round2_signal_arrays(spec, l_closes, rg.close, rg.open, ctx.excl)

    corrupt_ok = True
    trunc_ok = True
    for d_idx, k_clk in ((400, 150), (1600, 300), (2600, 470)):
        lc_c = {m: arr.copy() for m, arr in l_closes.items()}
        for arr in lc_c.values():
            arr[d_idx, k_clk:] = 9e7
            arr[d_idx + 1 :, :] = 9e7
        tc_c = rg.close.copy()
        tc_c[d_idx, k_clk:] = 9e7
        tc_c[d_idx + 1 :, :] = 9e7
        to_c = rg.open.copy()
        to_c[d_idx, k_clk + 1 :] = 9e7
        to_c[d_idx + 1 :, :] = 9e7
        p_c, z_c, _, _, _ = _round2_signal_arrays(spec, lc_c, tc_c, to_c, ctx.excl)
        corrupt_ok &= bool(
            np.isclose(z_c[d_idx, k_clk], z_ref[d_idx, k_clk], atol=1e-12, equal_nan=True)
        )
        corrupt_ok &= bool(
            np.isclose(p_c[d_idx, k_clk], pos_ref[d_idx, k_clk], atol=1e-12, equal_nan=True)
        )

        lc_t = {m: arr[: d_idx + 1].copy() for m, arr in l_closes.items()}
        for arr in lc_t.values():
            arr[d_idx, k_clk:] = np.nan
        tc_t = rg.close[: d_idx + 1].copy()
        tc_t[d_idx, k_clk:] = np.nan
        to_t = rg.open[: d_idx + 1].copy()
        to_t[d_idx, k_clk + 1 :] = np.nan
        p_t, z_t, _, _, _ = _round2_signal_arrays(spec, lc_t, tc_t, to_t, ctx.excl[: d_idx + 1])
        trunc_ok &= bool(
            np.isclose(z_t[d_idx, k_clk], z_ref[d_idx, k_clk], atol=1e-12, equal_nan=True)
        )
        trunc_ok &= bool(
            np.isclose(p_t[d_idx, k_clk], pos_ref[d_idx, k_clk], atol=1e-12, equal_nan=True)
        )

    res = {
        "corruption_passed": corrupt_ok,
        "truncation_passed": trunc_ok,
        "all_passed": corrupt_ok and trunc_ok,
    }
    if not res["all_passed"]:
        msg = f"Round 2 causality self-check failed: {res}"
        raise RuntimeError(msg)
    return res


def _format_round2_window(
    desk_st: dict[str, float],
    gross_st: dict[str, float],
    stress_st: dict[str, float],
) -> dict[str, Any]:
    """Pack required Round 2 window metrics with exact schema keys."""
    return {
        "n_days": int(desk_st["n_days"]),
        "n_trades": int(desk_st["n_trades"]),
        "trades_per_day": float(desk_st["trades_per_day"]),
        "mean_net_per_trade_bp": float(desk_st["mean_net_per_trade_bp"]),
        "hit_rate": float(desk_st["hit_rate"]),
        "daily_net_bp": float(desk_st["daily_net_bp"]),
        "nw_t": float(desk_st["nw_t"]),
        "sharpe_annual": float(desk_st["sharpe_annual"]),
        "usd_per_day": float(desk_st["usd_per_day_3k"]),
        "daily_gross_bp": float(gross_st["daily_net_bp"]),
        "mean_gross_per_trade_bp": float(gross_st["mean_net_per_trade_bp"]),
        "gross_nw_t": float(gross_st["nw_t"]),
        "stress_daily_net_bp": float(stress_st["daily_net_bp"]),
        "stress_nw_t": float(stress_st["nw_t"]),
        "stress_usd_per_day": float(stress_st["usd_per_day_3k"]),
    }


ROUND2_GATE_RULE = "development desk-net daily NW t >= 2.5 and validation desk-net daily_net_bp > 0"


def _score_round2_dev(
    ctx: StudyContext,
) -> tuple[
    list[dict[str, Any]],
    list[F64],
    list[float],
    list[tuple[F64, F64, F64 | None]],
]:
    """Score all pre-declared Round 2 variants strictly on the development window."""
    l_closes = {m: ctx.leaders[m].close for m in CROSS_ROOTS}
    dev_m = ctx.dev_mask
    summaries: list[dict[str, Any]] = []
    dev_daily_list: list[F64] = []
    dev_pvals: list[float] = []
    dev_srs: list[float] = []
    cache: list[tuple[F64, F64, F64 | None]] = []

    for spec in ROUND2_VARIANTS:
        rt = str(spec["target"])
        h = int(spec["h"])
        rg = ctx.rates[rt]
        c_rt = ctx.cost_tbl[rt].round_trip_bp(SIZE_K)
        fw = rg.forward_bp(h)
        st = rg.stress_bp()
        pos, _z, _gap, imp, beta_1d = _round2_signal_arrays(
            spec, l_closes, rg.close, rg.open, ctx.excl
        )
        tk_d = simulate_one_at_a_time(pos[dev_m], h)
        gr_d = tk_d * fw[dev_m]
        nt_d = gr_d - np.abs(tk_d) * c_rt
        st_d = gr_d - np.abs(tk_d) * st[dev_m]
        ok_d = (tk_d != 0) & np.isfinite(nt_d)
        dn_d = np.where(ok_d, nt_d, 0.0).sum(axis=1)
        dg_d = np.where(ok_d, gr_d, 0.0).sum(axis=1)
        ds_d = np.where(ok_d, st_d, 0.0).sum(axis=1)
        st_desk = summarize_window(dn_d, nt_d[ok_d])
        st_gross = summarize_window(dg_d, gr_d[ok_d])
        st_stress = summarize_window(ds_d, st_d[ok_d])
        t_dev = float(st_desk["nw_t"])
        p_one = float(1.0 - stats.norm.cdf(t_dev)) if np.isfinite(t_dev) else 1.0

        dev_daily_list.append(dn_d)
        dev_pvals.append(p_one)
        dev_srs.append(daily_sharpe_obs(dn_d))
        cache.append((pos, imp, beta_1d))
        summaries.append(
            {
                "spec": spec,
                "development": _format_round2_window(st_desk, st_gross, st_stress),
                "p_one_sided_dev": p_one,
            }
        )

    for rec, hp in zip(summaries, holm(dev_pvals), strict=True):
        rec["holm_p_20"] = hp
    return summaries, dev_daily_list, dev_srs, cache


def _round2_pick_sensitivities(
    ctx: StudyContext,
    pick_spec: dict[str, Any],
    pick_pos: F64,
    pick_imp: F64,
) -> dict[str, Any]:
    """Compute 1m-later entry, exact-minute marks, beta=0 contrast, and leader-only checks."""
    rt_p = str(pick_spec["target"])
    lb_p = int(pick_spec["L"])
    h_p = int(pick_spec["h"])
    z_p = float(pick_spec["z"])
    rg_p = ctx.rates[rt_p]
    c_p = ctx.cost_tbl[rt_p].round_trip_bp(SIZE_K)
    fw_p = rg_p.forward_bp(h_p)

    r_exact = evaluate_positions(pick_pos, rg_p.exact_minute_forward_bp(h_p), c_p, h_p, ctx=ctx)

    open_p1 = np.zeros_like(rg_p.open, dtype=bool)
    open_p1[:, :-1] = np.isfinite(rg_p.open[:, 1:])
    pos_late = np.where(open_p1, pick_pos, 0.0)
    r_late_shift = evaluate_positions(
        pos_late,
        rg_p.forward_bp_delayed(h_p, delay=1, keep_exit_clock=False),
        c_p,
        h_p + 1,
        ctx=ctx,
    )
    r_late_same_exit = evaluate_positions(
        pos_late, rg_p.forward_bp_delayed(h_p, delay=1, keep_exit_clock=True), c_p, h_p, ctx=ctx
    )

    g0 = -rg_p.past_bp(lb_p)
    z0 = g0 / rolling_gap_sd(g0, ctx.excl, window=20)[:, None]
    pos_b0 = np.where((np.abs(z0) >= z_p) & np.isfinite(rg_p.open), np.sign(g0), 0.0)
    pos_b0[:, :K0] = 0.0
    pos_b0[:, K1 + 1 :] = 0.0
    pos_b0[ctx.excl] = 0.0
    r_b0 = evaluate_positions(pos_b0, fw_p, c_p, h_p, ctx=ctx)

    z_imp = pick_imp / rolling_gap_sd(pick_imp, ctx.excl, window=20)[:, None]
    pos_imp = np.where((np.abs(z_imp) >= z_p) & np.isfinite(rg_p.open), np.sign(pick_imp), 0.0)
    pos_imp[:, :K0] = 0.0
    pos_imp[:, K1 + 1 :] = 0.0
    pos_imp[ctx.excl] = 0.0
    r_imp = evaluate_positions(pos_imp, fw_p, c_p, h_p, ctx=ctx)

    return {
        "exact": r_exact,
        "late_shift": r_late_shift,
        "late_same_exit": r_late_same_exit,
        "beta_zero": r_b0,
        "leader_only": r_imp,
    }


def _round2_conclusion(
    pick_spec: dict[str, Any],
    dev_pkg: dict[str, Any],
    val_pkg: dict[str, Any],
    *,
    passes_gate: bool,
) -> str:
    """Format the one-paragraph Round 2 conclusion string."""
    rt_p = str(pick_spec["target"])
    lb_p = int(pick_spec["L"])
    h_p = int(pick_spec["h"])
    z_p = float(pick_spec["z"])
    verdict_word = "PASSES" if passes_gate else "FAILS"
    rec_text = (
        "Final recommendation: advance this pick to the one-time holdout check (note whether it "
        "clears the desk's Sharpe 2-3 target)."
        if passes_gate
        else "Final recommendation: reject XA-1 and do not run the holdout."
    )
    return (
        f"Across 20 pre-declared Amendment-1 variants targeting larger gaps (|z| 3.0-4.0), "
        f"15-30 minute holds, non-equity and multi-leader OLS signals, and the lowest-cost-per-bp "
        f"targets (ZF, UB, plus GC->ZN), the development-selected pick is {pick_spec['id']} "
        f"({pick_spec['leader']} -> {rt_p}, L={lb_p}, h={h_p}, |z|>={z_p}, "
        f"beta_window={pick_spec['beta_window']}d, filter={pick_spec['filter']}). "
        f"At the decision size of USD 3k DV01 per order, it earns {dev_pkg['daily_net_bp']:+.4f} "
        f"bp/day (USD {dev_pkg['usd_per_day']:+.0f}/day, NW t = {dev_pkg['nw_t']:+.2f}, annual "
        f"Sharpe {dev_pkg['sharpe_annual']:+.2f}, {dev_pkg['trades_per_day']:.2f} trades/day) in "
        f"development and {val_pkg['daily_net_bp']:+.4f} bp/day "
        f"(USD {val_pkg['usd_per_day']:+.0f}/day, NW t = {val_pkg['nw_t']:+.2f}, annual Sharpe "
        f"{val_pkg['sharpe_annual']:+.2f}, {val_pkg['trades_per_day']:.2f} trades/day) in "
        f"validation; under the one-tick stress it earns {dev_pkg['stress_daily_net_bp']:+.4f} "
        f"bp/day in development and {val_pkg['stress_daily_net_bp']:+.4f} bp/day in validation. "
        f"It {verdict_word} the Round 2 holdout gate (dev NW t >= 2.5 and val net > 0) and falls "
        f"well short of the desk's Sharpe 2-3 target. {rec_text}"
    )


def run_round2(ctx: StudyContext) -> tuple[dict[str, Any], dict[str, Any]]:
    """Score the pre-declared Round 2 variants on dev only, then evaluate the pick fully."""
    if len(ROUND2_VARIANTS) > 20:
        msg = f"Amendment 1 allows at most 20 variants; got {len(ROUND2_VARIANTS)}"
        raise ValueError(msg)

    dev_m, val_m = ctx.dev_mask, ctx.val_mask
    summaries, dev_daily_list, dev_srs, cache = _score_round2_dev(ctx)

    best_idx = int(
        np.argmax(
            [
                s["development"]["nw_t"] if np.isfinite(s["development"]["nw_t"]) else -1e9
                for s in summaries
            ]
        )
    )
    pick_spec = ROUND2_VARIANTS[best_idx]
    pick_pos, pick_imp, pick_beta = cache[best_idx]
    rt_p = str(pick_spec["target"])
    h_p = int(pick_spec["h"])
    rg_p = ctx.rates[rt_p]
    c_p = ctx.cost_tbl[rt_p].round_trip_bp(SIZE_K)
    fw_p = rg_p.forward_bp(h_p)

    r_desk = evaluate_positions(pick_pos, fw_p, c_p, h_p, ctx=ctx)
    r_stress = evaluate_positions(pick_pos, fw_p, rg_p.stress_bp(), h_p, ctx=ctx)
    sens = _round2_pick_sensitivities(ctx, pick_spec, pick_pos, pick_imp)

    dev_pkg = _format_round2_window(
        r_desk["stats"]["development"],
        r_desk["gross_stats"]["development"],
        r_stress["stats"]["development"],
    )
    val_pkg = _format_round2_window(
        r_desk["stats"]["validation"],
        r_desk["gross_stats"]["validation"],
        r_stress["stats"]["validation"],
    )
    passes_gate = bool(
        np.isfinite(dev_pkg["nw_t"])
        and dev_pkg["nw_t"] >= ROUND2_GATE_DEV_T
        and np.isfinite(val_pkg["daily_net_bp"])
        and val_pkg["daily_net_bp"] > 0.0
    )

    var_sr_20 = float(np.var(dev_srs, ddof=1)) if len(dev_srs) > 1 else math.nan
    dsr_20 = deflated_sharpe(dev_daily_list[best_idx], len(ROUND2_VARIANTS), var_sr_20)
    r2_check = _round2_causal_selfcheck(ctx, pick_spec)

    # Multi-size desk view goes ONLY to desk_view_private.json
    ok_p = r_desk["ok"]
    private_dv = desk_view_single(
        rt_p,
        r_desk["gross_tr"][dev_m][ok_p[dev_m]],
        r_desk["gross_tr"][val_m][ok_p[val_m]],
        day_gross_dev=r_desk["day_gross"][dev_m],
        day_trades_dev=ok_p[dev_m].sum(axis=1).astype(np.float64),
        ctx=ctx,
    )
    r_b0 = sens["beta_zero"]
    r_imp = sens["leader_only"]

    round2_out: dict[str, Any] = {
        "spec": pick_spec,
        "variants_declared": ROUND2_VARIANTS,
        "n_variants": len(ROUND2_VARIANTS),
        "expected_outcome_before_scoring": ROUND2_EXPECTED_OUTCOME,
        "selection_rule": "highest development desk-net daily NW t at USD 3k DV01 per order",
        "gate_rule": ROUND2_GATE_RULE,
        "causal_selfcheck": r2_check,
        "development": dev_pkg,
        "validation": val_pkg,
        "concentration": r_desk["concentration"],
        "one_minute_later_entry": {
            "shifted_hold_h": {
                "development": sens["late_shift"]["stats"]["development"],
                "validation": sens["late_shift"]["stats"]["validation"],
            },
            "same_exit_clock": {
                "development": sens["late_same_exit"]["stats"]["development"],
                "validation": sens["late_same_exit"]["stats"]["validation"],
            },
        },
        "exact_minute_marks_desk": sens["exact"]["stats"],
        "beta_zero_contrast": {
            "desk": r_b0["stats"],
            "gross": r_b0["gross_stats"],
            "paired_pick_minus_beta0_net": {
                "development": paired_diff_stats(r_desk["day_net"][dev_m], r_b0["day_net"][dev_m]),
                "validation": paired_diff_stats(r_desk["day_net"][val_m], r_b0["day_net"][val_m]),
            },
        },
        "leader_only_diagnostic": {
            "desk": r_imp["stats"],
            "gross": r_imp["gross_stats"],
        },
        "by_year": by_year_table(
            ctx.days, r_desk["day_net"], r_desk["day_gross"], r_desk["ok"], pick_beta
        ),
        "multiple_testing": {
            "n_variants_declared": len(ROUND2_VARIANTS),
            "pick_p_one_sided_dev": summaries[best_idx]["p_one_sided_dev"],
            "pick_holm_p_20": summaries[best_idx]["holm_p_20"],
            "cross_sectional_daily_sr_var_20": var_sr_20,
            "pick_deflated_sharpe_20": dsr_20,
        },
        "all_variants_development": summaries,
        "passes_gate": passes_gate,
        "conclusion": _round2_conclusion(pick_spec, dev_pkg, val_pkg, passes_gate=passes_gate),
    }
    return round2_out, {"round2_pick": {"spec": pick_spec, "desk_view": private_dv}}


def _build_context() -> StudyContext:
    """Load XA-1 extract, calendars, and desk cost table into a shared StudyContext."""
    cost_tbl = desk_cost.load(xa1.study_dir() / "desk_cost.toml")
    rolls = pd.read_parquet(xa1.study_dir() / "rolls.parquet")
    instruments = pd.read_parquet(xa1.study_dir() / "instruments.parquet")
    days = trading_days()
    cal = load_calendars()
    excl = make_fomc_exclusion(days, cal["fomc_scheduled"])
    rates = {r: RateGrid(r, days, rolls, instruments) for r in RATES_ROOTS}
    leaders = {x: LeaderGrid(x, days) for x in CROSS_ROOTS}
    return StudyContext(days, excl, cal, cost_tbl, rates, leaders)


def _strip_public_desk_views(results: dict[str, Any]) -> dict[str, Any]:
    """Extract multi-size desk_view blocks from public results into a private dict."""
    private: dict[str, Any] = {}
    if isinstance(results.get("desk_view"), dict) and "note" not in results["desk_view"]:
        private["round1_family"] = results["desk_view"]
        results["desk_view"] = {
            "note": (
                "Multi-size desk views stored only in desk_view_private.json; "
                "public results report USD 3k DV01 per order only."
            )
        }
    exp = results.get("exploratory")
    if isinstance(exp, dict):
        exp_priv: dict[str, Any] = {}
        for key in ("best_overall", "best_continuous_intraday", "best_continuous_leader_only"):
            block = exp.get(key)
            if isinstance(block, dict) and isinstance(block.get("results"), dict):
                dv_b = block["results"].pop("desk_view", None)
                if dv_b is not None:
                    exp_priv[key] = dv_b
        if exp_priv:
            private["round1_exploratory"] = exp_priv
    return private


def declare_round2_in_results() -> int:
    """Write pre-declared Round 2 variants into results.json BEFORE any scoring."""
    res_path = HERE / "results.json"
    results = json.loads(res_path.read_text()) if res_path.is_file() else {}
    results["round2_followup"] = {
        "status": "declared_before_scoring",
        "variants_declared": ROUND2_VARIANTS,
        "n_variants": len(ROUND2_VARIANTS),
        "expected_outcome_before_scoring": ROUND2_EXPECTED_OUTCOME,
        "selection_rule": "highest development desk-net daily NW t at USD 3k DV01 per order",
        "gate_rule": ROUND2_GATE_RULE,
    }
    res_path.write_text(json.dumps(results, indent=1, default=float) + "\n")
    print(json.dumps({"declared_round2_variants": len(ROUND2_VARIANTS)}))
    return 0


def run_round2_only() -> int:
    """Score the pre-declared Round 2 variants and update results.json + desk_view_private.json."""
    res_path = HERE / "results.json"
    priv_path = HERE / "desk_view_private.json"
    results = json.loads(res_path.read_text())
    existing_priv = json.loads(priv_path.read_text()) if priv_path.is_file() else {}
    stripped = _strip_public_desk_views(results)
    existing_priv.update(stripped)

    ctx = _build_context()
    r2_out, r2_priv = run_round2(ctx)
    results["round2_followup"] = r2_out
    brk = results.get("n_variants_breakdown")
    if isinstance(brk, dict):
        base_script = (
            int(brk.get("h1_contrasts_placebo_sensitivities", 0))
            + int(brk.get("prereg_family_cells", 0))
            + int(brk.get("prereg_conditioners", 0))
            + int(brk.get("exploratory_in_script", 0))
        )
        prior_probes = int(brk.get("prior_dev_only_probes", 0))
        brk["round2_declared"] = len(ROUND2_VARIANTS)
        brk["total_in_script"] = base_script + len(ROUND2_VARIANTS)
        brk["total_cumulative"] = base_script + len(ROUND2_VARIANTS) + prior_probes
        results["n_variants_evaluated"] = brk["total_cumulative"]
    existing_priv.update(r2_priv)

    res_path.write_text(json.dumps(results, indent=1, default=float) + "\n")
    priv_path.write_text(json.dumps(existing_priv, indent=1, default=float) + "\n")
    print(
        json.dumps(
            {
                "spec": r2_out["spec"],
                "n_variants": r2_out["n_variants"],
                "causal_selfcheck": r2_out["causal_selfcheck"],
                "development": r2_out["development"],
                "validation": r2_out["validation"],
                "passes_gate": r2_out["passes_gate"],
            },
            indent=1,
            default=float,
        )
    )
    return 0


def main() -> int:
    """Execute the XA-1 study (full, --declare-round2, or --run-round2)."""
    parser = argparse.ArgumentParser(description="XA-1 study (Gemini)")
    parser.add_argument(
        "--declare-round2",
        action="store_true",
        help="Write pre-declared Round 2 variants into results.json before scoring.",
    )
    parser.add_argument(
        "--run-round2",
        action="store_true",
        help="Score the pre-declared Round 2 variants and update results.json.",
    )
    args = parser.parse_args()
    if args.declare_round2:
        return declare_round2_in_results()
    if args.run_round2:
        return run_round2_only()

    ctx = _build_context()
    audit = run_data_audit(ctx)
    check = causal_selfcheck(ctx)
    h1_block, h1_desk, h1_beta, h1_series = run_h1_block(ctx)
    conds = compute_conditioners(h1_desk, h1_beta, ctx)

    c_dict = conds["development_contrasts"]
    cond_pvals_7 = [float(c_dict[k]["p_two_sided"]) for k in c_dict]
    cond_pvals_6 = [
        float(c_dict["beta_positive"]["p_two_sided"]),
        float(c_dict["release_day"]["p_two_sided"]),
        float(c_dict["fomc_day"]["p_two_sided"]),
        float(conds["tod_anova_omnibus"]["p_two_sided"]),
        float(c_dict["high_leader_vol"]["p_two_sided"]),
        float(
            h1_block["beta_zero_contrast"]["paired_h1_minus_beta0_net"]["development"][
                "p_two_sided"
            ]
        ),
    ]
    fam, dv, prereg_srs = run_family_324(ctx, cond_pvals_7, cond_pvals_6)

    p_fam_dev = [float(c["p_one_sided_dev"]) for c in fam["cells"]]
    for k, hp in zip(c_dict.keys(), holm(p_fam_dev + cond_pvals_7)[len(p_fam_dev) :], strict=True):
        c_dict[k]["holm_p_all331"] = hp

    exploratory = run_exploratory(ctx, prereg_srs)
    exp_series: dict[str, F64] = exploratory.pop("_series")
    make_diagnostics_figure(ctx.days, h1_beta, h1_series, exp_series, HERE / "xa1_diagnostics.png")

    r2_out, r2_priv = run_round2(ctx)

    kd = h1_block["h1"]["desk"]["development"]
    kv = h1_block["h1"]["desk"]["validation"]
    kill = {
        "1_development": "fires" if kd["daily_net_bp"] <= 0 or kd["nw_t"] < 2.0 else "passes",
        "2_validation": "fires" if kv["daily_net_bp"] <= 0 else "passes",
        "3_holdout": "not_run (holdout absent; kill criteria 1 and 2 fired)",
        "verdict": "reject",
    }

    n_h1_block = 10
    n_prereg_family = int(fam["n_cells"]) + len(c_dict)
    n_exp_script = int(exploratory["n_exploratory_variants_in_script"])
    n_total_script = n_h1_block + n_prereg_family + n_exp_script
    n_total_cumulative = n_total_script + PRIOR_DEV_PROBE_VARIANTS

    results: dict[str, Any] = {
        "study": "XA-1",
        "researcher": "gemini",
        "size_k_dv01": SIZE_K,
        "windows": {k: [str(a), str(b)] for k, (a, b) in WINDOWS.items()},
        "causal_selfcheck": check,
        "data_audit": audit,
        "h1": h1_block["h1"],
        "beta_zero_contrast": h1_block["beta_zero_contrast"],
        "leader_only_diagnostic": h1_block["leader_only_diagnostic"],
        "placebo": h1_block["placebo"],
        "family": fam,
        "conditioners": conds,
        "desk_view": dv,
        "kill_criteria": kill,
        "exploratory": exploratory,
        "round2_followup": r2_out,
        "n_variants_evaluated": n_total_cumulative + len(ROUND2_VARIANTS),
        "n_variants_breakdown": {
            "h1_contrasts_placebo_sensitivities": n_h1_block,
            "prereg_family_cells": int(fam["n_cells"]),
            "prereg_conditioners": len(c_dict),
            "exploratory_in_script": n_exp_script,
            "round2_declared": len(ROUND2_VARIANTS),
            "total_in_script": n_total_script + len(ROUND2_VARIANTS),
            "prior_dev_only_probes": PRIOR_DEV_PROBE_VARIANTS,
            "total_cumulative": n_total_cumulative + len(ROUND2_VARIANTS),
        },
    }
    priv_all = _strip_public_desk_views(results)
    priv_all.update(r2_priv)
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    (HERE / "desk_view_private.json").write_text(
        json.dumps(priv_all, indent=1, default=float) + "\n"
    )

    print(
        json.dumps(
            {
                "causal_selfcheck": check["all_passed"],
                "round2_causal_selfcheck": r2_out["causal_selfcheck"]["all_passed"],
                "h1_dev": kd,
                "h1_val": kv,
                "kill": kill,
                "round2_pick": r2_out["spec"],
                "round2_dev": r2_out["development"],
                "round2_val": r2_out["validation"],
                "round2_passes_gate": r2_out["passes_gate"],
            },
            indent=1,
            default=float,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
