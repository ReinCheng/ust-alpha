#!/usr/bin/env python3
"""CRV-1 study (Gemini): intraday curve and butterfly mean reversion.

Usage: ``.venv/bin/python research/signals/CRV-1/gemini/study.py``

Reads only the SEAS-1/CRV-1 study extract (``ustalpha.studies.crv1``; nothing from
2023-01-01 on) and the public event calendars under ``configs/``. Implements:

1. Pre-registered trading days, contract selection (front, or second from the front's
   first notice day), dense 07:00-15:59 New York minute grids, and data-quality audit.
2. Pre-registered H1 (2s10s, L=60, h=60, |z|>=2, fade) at desk cost (USD 3k DV01/leg),
   1-tick + USD 2.50 stress, and gross; concentration, by-year, sensitivities, placebo,
   and causal self-check.
3. Pre-registered 257-test secondary family (252 strategy cells + 5 H1 conditioners)
   with joint Holm adjustment (one-sided for cells, two-sided for contrasts), Bailey &
   Lopez de Prado (2014) deflated Sharpe, delay decay, and desk view (max-P&L size and
   Sharpe across USD 1k-10k DV01/leg within fitted bounds for positive dev+val cells).
4. Exploratory search strictly on development (2010-06-08..2018-12-31), counted in full:
   extended UB/TN curves and flies, longer windows and level signals, horizons to next
   settlement, beta-hedged and PCA weights, time-of-day normalization and filters,
   signal-strength sizing, smaller leg sizes, and multi-structure curvature portfolios;
   reports validation (2019-01-01..2022-12-30) for the development-selected best rules.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import crv1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
CORE_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
DEFAULT_TICK: dict[str, float] = {
    "ZT": 1.0 / 128.0,
    "ZF": 1.0 / 128.0,
    "ZN": 1.0 / 64.0,
    "TN": 1.0 / 64.0,
    "ZB": 1.0 / 32.0,
    "UB": 1.0 / 32.0,
}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0  # USD 3k DV01 per 1.0 weight unit (fly belly = 2 * SIZE_K = 6k)
N_MIN = 540  # 07:00 .. 15:59 New York
K0, K1 = 95, 475  # 08:35 .. 14:55 New York (minutes after 07:00)
K_1500 = 480  # 15:00 New York settlement bar
FOMC_LO, FOMC_HI = 419, 450  # 13:59 .. 14:30 inclusive skipped on FOMC statement days
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
PRE_STRUCTURES: dict[str, tuple[tuple[str, float], ...]] = {
    "2s10s": (("ZN", 1.0), ("ZT", -1.0)),
    "2s5s": (("ZF", 1.0), ("ZT", -1.0)),
    "5s10s": (("ZN", 1.0), ("ZF", -1.0)),
    "10s30s": (("ZB", 1.0), ("ZN", -1.0)),
    "5s30s": (("UB", 1.0), ("ZF", -1.0)),
    "2s5s10s": (("ZF", 2.0), ("ZT", -1.0), ("ZN", -1.0)),
    "5s10s30s": (("ZN", 2.0), ("ZF", -1.0), ("ZB", -1.0)),
}
EXT_STRUCTURES: dict[str, tuple[tuple[str, float], ...]] = {
    **PRE_STRUCTURES,
    "10s30s_UB": (("UB", 1.0), ("ZN", -1.0)),
    "2s30s_UB": (("UB", 1.0), ("ZT", -1.0)),
    "ZB_UB": (("UB", 1.0), ("ZB", -1.0)),
    "5s10s30s_UB": (("ZN", 2.0), ("ZF", -1.0), ("UB", -1.0)),
    "ZN_ZB_UB": (("ZB", 2.0), ("ZN", -1.0), ("UB", -1.0)),
    "2s10s_TN": (("TN", 1.0), ("ZT", -1.0)),
    "5s10s_TN": (("TN", 1.0), ("ZF", -1.0)),
    "10s30s_TN_UB": (("UB", 1.0), ("TN", -1.0)),
    "2s5sTN": (("ZF", 2.0), ("ZT", -1.0), ("TN", -1.0)),
    "5sTN30s_UB": (("TN", 2.0), ("ZF", -1.0), ("UB", -1.0)),
}

FloatArr = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]


def window_of(day: dt.date) -> str | None:
    """Return ``'development'`` or ``'validation'`` for ``day``, else ``None``."""
    for name, (start, end) in WINDOWS.items():
        if start <= day <= end:
            return name
    return None


def trading_days() -> list[dt.date]:
    """Regular CME sessions with a bar at or after 14:59 New York on their own date."""
    sessions = crv1.sessions()
    ok = sessions["regular"] & (sessions["last_hm_own_date"] >= "14:59")
    return sorted(pd.to_datetime(sessions.loc[ok, "session_date"]).dt.date)


def first_notice_day(symbol: str, root: str, ref_date: dt.date) -> dt.date:
    """Last business day of the calendar month before the contract's delivery month."""
    code = MONTH_CODE[symbol[len(root)]]
    year_digit = int(symbol[len(root) + 1 :][-1])
    year = ref_date.year + ((year_digit - ref_date.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def nw_t(series: FloatArr | pd.Series) -> float:
    """Newey-West t-statistic of the mean, Bartlett lag floor(4 (T/100)^(2/9))."""
    return desk_cost.nw_t(series)


def holm(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values in input order."""
    order = np.argsort(p_values)
    m = len(p_values)
    adj = np.empty(m, dtype=np.float64)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[int(idx)]))
        adj[int(idx)] = running
    return [float(x) for x in adj]


def deflated_sharpe(  # noqa: PLR0917
    sr: float,
    n_obs: int,
    n_trials: int,
    skew: float,
    kurt_nonfisher: float,
    var_sr: float,
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability (per-obs SR)."""
    if not (math.isfinite(sr) and math.isfinite(var_sr) and var_sr > 0 and n_obs > 2):
        return math.nan
    if n_trials <= 1:
        sr0 = 0.0
    else:
        emc = 0.5772156649
        sr0 = math.sqrt(var_sr) * (
            (1.0 - emc) * float(stats.norm.ppf(1.0 - 1.0 / n_trials))
            + emc * float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
        )
    denom = math.sqrt(max(1.0 - skew * sr + (kurt_nonfisher - 1.0) / 4.0 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n_obs - 1) / denom))


@dataclass(frozen=True)
class RootGrid:
    """Dense trading-day x minute arrays for one futures root (07:00-15:59 NY)."""

    root: str
    days: list[dt.date]
    window: npt.NDArray[np.object_]
    iids: npt.NDArray[np.int64]
    open: FloatArr
    close: FloatArr
    ffclose: FloatArr
    prev15: FloatArr
    next15: FloatArr
    p15: FloatArr
    daily_ret_bp: FloatArr
    tick: FloatArr
    stress_bp: FloatArr
    fnd_switches: int
    coverage_07_16: float
    coverage_decision: float


def build_root_grid(  # noqa: PLR0915
    root: str,
    days: list[dt.date],
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
) -> RootGrid:
    """Build dense day x minute grid for ``root`` aligned to ``days`` (no roll splicing)."""
    n_days = len(days)
    rr = rolls[rolls["root"] == root].set_index("session_date")
    iids_map: dict[dt.date, int] = {}
    iids_arr = np.full(n_days, -1, dtype=np.int64)
    fnd_switches = 0
    for i, day in enumerate(days):
        if root == "TN" and day < TN_FROM:
            continue
        if day not in rr.index or pd.isna(rr.loc[day, "front_id"]):
            continue
        sym = str(rr.loc[day, "front_symbol"])
        iid_val = rr.loc[day, "front_id"]
        if sym[len(root)] in MONTH_CODE and first_notice_day(sym, root, day) <= day:
            nxt = rr.loc[day, "second_id"]
            if pd.isna(nxt):
                continue
            iid_val = nxt
            fnd_switches += 1
        iids_map[day] = int(iid_val)
        iids_arr[i] = int(iid_val)

    bars = crv1.bars_1m(root)
    bars = bars.copy()
    bars["day"] = pd.to_datetime(bars["session_date"]).dt.date
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    bars["k"] = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
    in_session = (bars["k"] >= 0) & (bars["k"] < N_MIN) & (ny.dt.date == bars["day"])
    bars = bars.loc[in_session]

    # Map (day, instrument_id) -> 15:00 settlement mark (open of 15:00 else last close < 15:00)
    # Used strictly within the same contract for prev/next 15:00 marks without splicing rolls.
    bars_480 = bars.loc[bars["k"] == K_1500, ["day", "instrument_id", "open"]]
    p15_open = {(row.day, int(row.instrument_id)): float(row.open) for row in bars_480.itertuples()}
    bars_pre = (
        bars.loc[bars["k"] < K_1500, ["day", "instrument_id", "k", "close"]]
        .sort_values("k")
        .drop_duplicates(subset=["day", "instrument_id"], keep="last")
    )
    p15_close = {
        (row.day, int(row.instrument_id)): float(row.close) for row in bars_pre.itertuples()
    }

    row_idx = {d: i for i, d in enumerate(days)}
    traded = bars[bars["day"].map(iids_map) == bars["instrument_id"]]
    ri = traded["day"].map(row_idx).to_numpy(dtype=np.int64)
    ci = traded["k"].to_numpy(dtype=np.int64)

    open_arr = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    close_arr = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    open_arr[ri, ci] = traded["open"].to_numpy(dtype=np.float64)
    close_arr[ri, ci] = traded["close"].to_numpy(dtype=np.float64)
    ffclose = pd.DataFrame(close_arr).ffill(axis=1).to_numpy(dtype=np.float64)

    prev15 = np.full(n_days, np.nan, dtype=np.float64)
    next15 = np.full(n_days, np.nan, dtype=np.float64)
    for i in range(n_days):
        iid = int(iids_arr[i])
        if iid < 0:
            continue
        if i > 0:
            key_prev = (days[i - 1], iid)
            prev15[i] = p15_open.get(key_prev, p15_close.get(key_prev, np.nan))
        if i + 1 < n_days:
            key_next = (days[i + 1], iid)
            next15[i] = p15_open.get(key_next, p15_close.get(key_next, np.nan))

    p15 = np.where(np.isfinite(open_arr[:, K_1500]), open_arr[:, K_1500], ffclose[:, K_1500 - 1])
    daily_ret_bp = 1e4 * (p15 / prev15 - 1.0) / DURATION[root]

    ins_r = instruments[instruments["instrument_id"].isin(set(iids_map.values()))]
    tick_arr = np.full(n_days, DEFAULT_TICK[root], dtype=np.float64)
    for i, day in enumerate(days):
        iid = int(iids_arr[i])
        if iid < 0:
            continue
        match = ins_r[
            (ins_r["instrument_id"] == iid)
            & (ins_r["first_seen"] <= day)
            & (ins_r["last_seen"] >= day)
        ]
        if len(match):
            tick_arr[i] = float(match["min_price_increment"].iloc[0])

    stress_bp = (
        1e4 * tick_arr[:, None] / open_arr + 1e4 * 2.50 / (open_arr / 100.0 * FACE[root])
    ) / DURATION[root]

    active = iids_arr >= 0
    cov_all = float(np.isfinite(open_arr[active]).mean()) if active.any() else 0.0
    cov_dec = float(np.isfinite(open_arr[active, K0 : K1 + 1]).mean()) if active.any() else 0.0

    return RootGrid(
        root=root,
        days=days,
        window=np.array([window_of(d) for d in days], dtype=object),
        iids=iids_arr,
        open=open_arr,
        close=close_arr,
        ffclose=ffclose,
        prev15=prev15,
        next15=next15,
        p15=p15,
        daily_ret_bp=daily_ret_bp,
        tick=tick_arr,
        stress_bp=stress_bp,
        fnd_switches=fnd_switches,
        coverage_07_16=cov_all,
        coverage_decision=cov_dec,
    )


def leg_past_bp(grid: RootGrid, lookback: int) -> FloatArr:
    """L-minute leg yield-bp return ending at clock k (bars ending <= k-1)."""
    out = np.full_like(grid.ffclose, np.nan)
    out[:, lookback + 1 :] = (
        1e4
        * (grid.ffclose[:, lookback:-1] / grid.ffclose[:, : -lookback - 1] - 1.0)
        / DURATION[grid.root]
    )
    return out


def leg_day_move_bp(grid: RootGrid) -> FloatArr:
    """Cumulative leg yield-bp move from previous 15:00 to close of minute k-1."""
    out = np.full_like(grid.ffclose, np.nan)
    out[:, 1:] = 1e4 * (grid.ffclose[:, :-1] / grid.prev15[:, None] - 1.0) / DURATION[grid.root]
    return out


def leg_forward_bp(grid: RootGrid, horizon: int | str, delay: int = 0) -> FloatArr:
    """Forward leg yield-bp return from open of minute k+delay to exit clock."""
    if delay == 0:
        entry = grid.open
    else:
        entry = np.full_like(grid.open, np.nan)
        entry[:, : N_MIN - delay] = grid.open[:, delay:]

    if horizon == "to_1500":
        out = 1e4 * (grid.p15[:, None] / entry - 1.0) / DURATION[grid.root]
        if delay > 0:
            out[:, K_1500 - delay :] = np.nan
        return out
    if horizon == "to_next15":
        return 1e4 * (grid.next15[:, None] / entry - 1.0) / DURATION[grid.root]

    h_int = int(horizon)
    shift = h_int + delay
    op_next = np.full_like(grid.open, np.nan)
    ff_prev = np.full_like(grid.open, np.nan)
    op_next[:, : N_MIN - shift] = grid.open[:, shift:]
    ff_prev[:, : N_MIN - shift] = grid.ffclose[:, shift - 1 : N_MIN - 1]
    ex = np.where(np.isfinite(op_next), op_next, ff_prev)
    return 1e4 * (ex / entry - 1.0) / DURATION[grid.root]


def rolling_pooled_sd(
    masked_signal: FloatArr, lookback_days: int = 20, min_days: int = 10
) -> FloatArr:
    """Causal per-day std of all finite decision clocks over the previous ``lookback_days``."""
    finite = np.isfinite(masked_signal)
    x = np.where(finite, masked_signal, 0.0)
    day_cnt = finite.sum(axis=1).astype(np.float64)
    day_has = (day_cnt > 0).astype(np.int64)
    day_s1 = x.sum(axis=1)
    day_s2 = (x * x).sum(axis=1)

    c_cnt = np.concatenate(([0.0], np.cumsum(day_cnt)))
    c_has = np.concatenate(([0], np.cumsum(day_has)))
    c_s1 = np.concatenate(([0.0], np.cumsum(day_s1)))
    c_s2 = np.concatenate(([0.0], np.cumsum(day_s2)))

    n_days = len(masked_signal)
    idx = np.arange(n_days)
    lo = np.maximum(0, idx - lookback_days)
    valid_days = c_has[idx] - c_has[lo]
    cnt = c_cnt[idx] - c_cnt[lo]
    s1 = c_s1[idx] - c_s1[lo]
    s2 = c_s2[idx] - c_s2[lo]

    out = np.full(n_days, np.nan, dtype=np.float64)
    ok = (valid_days >= min_days) & (cnt > 1.0)
    var = np.maximum((s2[ok] - s1[ok] * s1[ok] / cnt[ok]) / (cnt[ok] - 1.0), 0.0)
    out[ok] = np.sqrt(var)
    out[out == 0.0] = np.nan
    return out


def z_score_pooled(signal: FloatArr, decision_mask: BoolArr) -> tuple[FloatArr, FloatArr]:
    """Divide masked signal by trailing 20-day pooled decision-clock std (min 10 days)."""
    m_dec = np.where(decision_mask, signal, np.nan)
    sd = rolling_pooled_sd(m_dec, lookback_days=20, min_days=10)
    return m_dec / sd[:, None], sd


def z_score_tod(signal: FloatArr, decision_mask: BoolArr) -> FloatArr:
    """Divide masked signal by causal per-clock trailing 20-day std (min 10 days)."""
    m_dec = np.where(decision_mask, signal, np.nan)
    sd = pd.DataFrame(m_dec).rolling(20, min_periods=10).std().shift(1).to_numpy(dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(sd > 0.0, m_dec / sd, np.nan)
    return out


def simulate_positions(pos: FloatArr, horizon: int | str) -> FloatArr:
    """Enforce one position at a time per structure: entry at k blocks k+1..exit-1."""
    if horizon in ("to_1500", "to_next15"):
        nz = pos != 0.0
        has = nz.any(axis=1)
        first_k = np.argmax(nz, axis=1)
        taken = np.zeros_like(pos)
        rows = np.flatnonzero(has)
        taken[rows, first_k[rows]] = pos[rows, first_k[rows]]
        return taken

    h_int = int(horizon)
    taken = np.zeros_like(pos)
    n_days = pos.shape[0]
    for i in range(n_days):
        ks = np.flatnonzero(pos[i])
        if ks.size == 0:
            continue
        nxt = K0
        for kk in ks:
            if kk >= nxt:
                taken[i, kk] = pos[i, kk]
                nxt = int(kk) + h_int
    return taken


def structure_desk_cost_bp(
    legs: tuple[tuple[str, float], ...],
    costs: dict[str, desk_cost.DeskCost],
    size_k: float,
) -> float | None:
    """Round-trip desk cost in yield bp per ``size_k`` unit; None if outside fitted range."""
    total = 0.0
    for root, weight in legs:
        leg_k = abs(weight) * size_k
        model = costs[root]
        if leg_k < model.dv01_min_k or leg_k > model.dv01_max_k:
            return None
        total += abs(weight) * model.round_trip_bp(leg_k)
    return float(total)


def max_fitted_scale(
    legs: tuple[tuple[str, float], ...],
    costs: dict[str, desk_cost.DeskCost],
    size_k: float,
    cap: float = 2.0,
) -> float:
    """Maximum position multiplier keeping every leg inside its fitted DV01 range."""
    lim = min(costs[r].dv01_max_k / (abs(w) * size_k) for r, w in legs)
    return float(min(cap, lim))


def exact_scaled_cost_bp(
    legs: tuple[tuple[str, float], ...],
    costs: dict[str, desk_cost.DeskCost],
    abs_pos: FloatArr,
    size_k: float,
) -> FloatArr:
    """Exact per-trade desk cost (bp per ``size_k`` unit) for variable signal-scaled size."""
    out = np.zeros_like(abs_pos)
    nz = abs_pos > 0.0
    if not nz.any():
        return out
    ap = abs_pos[nz]
    tot = np.zeros_like(ap)
    for root, weight in legs:
        model = costs[root]
        ord_k = abs(weight) * size_k * ap
        if float(np.max(ord_k)) > model.dv01_max_k + 1e-9:
            msg = f"{root}: order DV01 exceeds fitted range"
            raise ValueError(msg)
        c_ord = np.maximum(model.c1_bp + model.c2_bp_per_k * ord_k, 0.0)
        tot += abs(weight) * ap * 2.0 * c_ord
    out[nz] = tot
    return out


def sanitize_json(obj: Any) -> Any:
    """Recursively replace non-finite floats with None for strict RFC-8259 JSON."""
    if isinstance(obj, float):
        return None if not math.isfinite(obj) else obj
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return None if not math.isfinite(val) else val
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    return obj


def structure_max_pnl_size(
    legs: tuple[tuple[str, float], ...],
    costs: dict[str, desk_cost.DeskCost],
    gross_per_trade_bp: float,
) -> tuple[float, float]:
    """Base size k (USD k DV01 per 1.0 weight) maximizing expected USD P&L within fitted range."""
    k_min = max(costs[r].dv01_min_k / abs(w) for r, w in legs)
    k_max = min(costs[r].dv01_max_k / abs(w) for r, w in legs)
    if k_min > k_max or not math.isfinite(gross_per_trade_bp):
        return 0.0, 0.0
    # Evaluate exact piecewise-quadratic objective on dense grid + analytical interior optimum.
    candidates = [k_min, k_max]
    a_coef = sum(2.0 * abs(w) * costs[r].c1_bp for r, w in legs)
    b_coef = sum(2.0 * (w * w) * costs[r].c2_bp_per_k for r, w in legs)
    if b_coef > 0.0:
        k_star = (gross_per_trade_bp - a_coef) / (2.0 * b_coef)
        if k_min < k_star < k_max:
            candidates.append(k_star)
    # Include breakpoints where any leg hits zero-cost floor.
    for r, w in legs:
        m = costs[r]
        if m.c2_bp_per_k != 0.0:
            k_zero = -m.c1_bp / (m.c2_bp_per_k * abs(w))
            if k_min < k_zero < k_max:
                candidates.append(k_zero)
    best_k, best_usd = 0.0, 0.0
    for cand in candidates:
        c_bp = structure_desk_cost_bp(legs, costs, cand)
        if c_bp is None:
            continue
        usd = 1000.0 * cand * (gross_per_trade_bp - c_bp)
        if usd > best_usd:
            best_k, best_usd = float(cand), float(usd)
    return best_k, best_usd


def summarize_window(
    day_net: FloatArr,
    trade_net: FloatArr,
    size_k: float = SIZE_K,
    *,
    is_gross: bool = False,
) -> dict[str, float | int]:
    """Daily and per-trade statistics of one window."""
    n_days = len(day_net)
    n_trades = len(trade_net)
    sd = float(np.std(day_net, ddof=1)) if n_days > 1 else math.nan
    mean_day = float(np.mean(day_net)) if n_days > 0 else math.nan
    mean_tr = float(np.mean(trade_net)) if n_trades > 0 else math.nan
    hit = float(np.mean(trade_net > 0.0)) if n_trades > 0 else math.nan
    sr = mean_day / sd * math.sqrt(252.0) if (math.isfinite(sd) and sd > 0.0) else math.nan
    usd_day = mean_day * 1000.0 * size_k
    if is_gross:
        return {
            "n_days": n_days,
            "n_trades": n_trades,
            "trades_per_day": n_trades / n_days if n_days else math.nan,
            "mean_gross_per_trade_bp": mean_tr,
            "hit_rate": hit,
            "daily_gross_bp": mean_day,
            "daily_gross_usd": usd_day,
            "nw_t": nw_t(day_net),
            "sharpe_annual": sr,
        }
    out: dict[str, float | int] = {
        "n_days": n_days,
        "n_trades": n_trades,
        "trades_per_day": n_trades / n_days if n_days else math.nan,
        "mean_net_per_trade_bp": mean_tr,
        "hit_rate": hit,
        "daily_net_bp": mean_day,
        "daily_net_usd": usd_day,
        "nw_t": nw_t(day_net),
        "sharpe_annual": sr,
    }
    if math.isclose(size_k, 3.0):
        out["usd_per_day_3k"] = usd_day
    return out


def concentration_stats(
    day_series: FloatArr,
    days: list[dt.date],
    *,
    unit: str = "bp",
) -> dict[str, Any]:
    """Median, 5% winsorised mean/t, largest |day| and mean/t without it, top-20 LOO t range."""
    s = pd.Series(day_series, index=days)
    lo, hi = float(s.quantile(0.05)), float(s.quantile(0.95))
    wins = s.clip(lo, hi)
    top_day = s.abs().idxmax()
    without_top = s.drop(top_day)
    top20 = s.abs().nlargest(20).index
    loo_ts = [nw_t(s.drop(d).to_numpy(dtype=np.float64)) for d in top20]
    loo_finite = [t for t in loo_ts if math.isfinite(t)]
    return {
        f"median_{unit}": float(s.median()),
        f"winsorised_mean_{unit}": float(wins.mean()),
        "winsorised_t": nw_t(wins.to_numpy(dtype=np.float64)),
        "largest_abs_day": str(top_day),
        f"largest_abs_day_{unit}": float(s.loc[top_day]),
        f"mean_without_it_{unit}": float(without_top.mean()),
        "t_without_it": nw_t(without_top.to_numpy(dtype=np.float64)),
        "loo_t_range_top20": (
            [float(min(loo_finite)), float(max(loo_finite))] if loo_finite else [math.nan, math.nan]
        ),
    }


def by_year_stats(  # noqa: PLR0917
    day_net: FloatArr,
    day_gross: FloatArr,
    taken: FloatArr,
    net_tr: FloatArr,
    days: list[dt.date],
    size_k: float = SIZE_K,
) -> dict[str, dict[str, float | int]]:
    """Annual summary statistics for every calendar year present in ``days``."""
    years = np.array([d.year for d in days])
    out: dict[str, dict[str, float | int]] = {}
    for year in sorted(set(years.tolist())):
        m = years == year
        ok_tr = (taken[m] != 0.0) & np.isfinite(net_tr[m])
        st = summarize_window(day_net[m], net_tr[m][ok_tr], size_k=size_k)
        st["daily_gross_bp"] = float(np.mean(day_gross[m]))
        out[str(year)] = st
    return out


def evaluate_rule(
    taken: FloatArr,
    fwd: FloatArr,
    cost_bp: FloatArr | float,
    window_arr: npt.NDArray[np.object_],
    *,
    active_mask: BoolArr | None = None,
    size_k: float = SIZE_K,
    is_gross: bool = False,
) -> tuple[FloatArr, FloatArr, dict[str, dict[str, float | int]]]:
    """Compute daily series, per-trade matrix, and window summaries for a taken matrix."""
    net_tr = taken * fwd - np.abs(taken) * cost_bp
    ok = (taken != 0.0) & np.isfinite(net_tr)
    day_net = np.where(ok, net_tr, 0.0).sum(axis=1)
    stats_by_win: dict[str, dict[str, float | int]] = {}
    for w_name in WINDOWS:
        m = window_arr == w_name
        if active_mask is not None:
            m = m & active_mask
        trades = net_tr[m][ok[m]]
        stats_by_win[w_name] = summarize_window(
            day_net[m], trades, size_k=size_k, is_gross=is_gross
        )
    return day_net, net_tr, stats_by_win


def run_causal_selfcheck(
    grids: dict[str, RootGrid],
    decision_mask: BoolArr,
) -> dict[str, bool]:
    """Verify corrupting bars from decision clock k onward leaves decisions unchanged."""
    zt, zn = grids["ZT"], grids["ZN"]
    m60 = leg_past_bp(zn, 60) - leg_past_bp(zt, 60)
    z60, sd60 = z_score_pooled(m60, decision_mask)
    pos_h1 = np.where(np.isfinite(z60) & (np.abs(z60) >= 2.0), -np.sign(z60), 0.0)
    taken_h1 = simulate_positions(pos_h1, 60)

    # Also test exploratory mday + z_tod on 5s10s30s_UB
    zf, ub = grids["ZF"], grids["UB"]
    mday_fly = 2.0 * leg_day_move_bp(zn) - leg_day_move_bp(zf) - leg_day_move_bp(ub)
    ztod_fly = z_score_tod(mday_fly, decision_mask)

    ok_h1 = True
    ok_exp = True
    for d_idx, k_cut in ((250, 95), (750, 210), (1500, 360), (2500, 470)):
        # Corrupt every bar at >= k_cut on day d_idx AND every bar on all future days > d_idx
        corrupted: dict[str, RootGrid] = {}
        for r in ("ZT", "ZF", "ZN", "UB"):
            g = grids[r]
            op2 = g.open.copy()
            cl2 = g.close.copy()
            op2[d_idx, k_cut:] = 999.0
            cl2[d_idx, k_cut:] = 999.0
            op2[d_idx + 1 :, :] = 999.0
            cl2[d_idx + 1 :, :] = 999.0
            ff2 = pd.DataFrame(cl2).ffill(axis=1).to_numpy(dtype=np.float64)
            p15_2 = g.p15.copy()
            p15_2[d_idx:] = 999.0
            prev15_2 = g.prev15.copy()
            prev15_2[d_idx + 1 :] = 999.0
            corrupted[r] = RootGrid(
                root=g.root,
                days=g.days,
                window=g.window,
                iids=g.iids,
                open=op2,
                close=cl2,
                ffclose=ff2,
                prev15=prev15_2,
                next15=g.next15,
                p15=p15_2,
                daily_ret_bp=g.daily_ret_bp,
                tick=g.tick,
                stress_bp=g.stress_bp,
                fnd_switches=g.fnd_switches,
                coverage_07_16=g.coverage_07_16,
                coverage_decision=g.coverage_decision,
            )
        m60_b = leg_past_bp(corrupted["ZN"], 60) - leg_past_bp(corrupted["ZT"], 60)
        z60_b, sd60_b = z_score_pooled(m60_b, decision_mask)
        pos_b = np.where(np.isfinite(z60_b) & (np.abs(z60_b) >= 2.0), -np.sign(z60_b), 0.0)
        taken_b = simulate_positions(pos_b, 60)
        ok_h1 &= bool(np.isclose(sd60_b[d_idx], sd60[d_idx], equal_nan=True))
        ok_h1 &= bool(np.isclose(z60_b[d_idx, k_cut], z60[d_idx, k_cut], equal_nan=True))
        ok_h1 &= bool(pos_b[d_idx, k_cut] == pos_h1[d_idx, k_cut])
        ok_h1 &= bool(taken_b[d_idx, k_cut] == taken_h1[d_idx, k_cut])

        mday_b = (
            2.0 * leg_day_move_bp(corrupted["ZN"])
            - leg_day_move_bp(corrupted["ZF"])
            - leg_day_move_bp(corrupted["UB"])
        )
        ztod_b = z_score_tod(mday_b, decision_mask)
        ok_exp &= bool(np.isclose(ztod_b[d_idx, k_cut], ztod_fly[d_idx, k_cut], equal_nan=True))

    # Verify vectorized rolling_pooled_sd matches naive np.std(..., ddof=1) on sample days
    m_dec_ref = np.where(decision_mask, m60, np.nan)
    ok_sd_exact = True
    for d_idx in (15, 250, 750, 1500, 2500):
        win = m_dec_ref[max(0, d_idx - 20) : d_idx]
        win = win[np.isfinite(win)]
        sd_naive = float(np.std(win, ddof=1)) if win.size > 1 else math.nan
        ok_sd_exact &= bool(
            np.isclose(sd60[d_idx], sd_naive, rtol=1e-10, atol=1e-10, equal_nan=True)
        )

    return {
        "h1_decision_and_position_unchanged": ok_h1,
        "exploratory_mday_ztod_unchanged": ok_exp,
        "vectorized_sd_matches_exact_loop": ok_sd_exact,
    }


def load_calendars(days: list[dt.date]) -> dict[str, BoolArr]:
    """Load FOMC, BLS 08:30, nominal Treasury auction, month-end, and degraded masks."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc["date"] = pd.to_datetime(fomc["date"]).dt.date
    fomc_sched = set(fomc.loc[fomc["scheduled"] == 1, "date"])
    fomc_realized = set(fomc["date"])

    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls_days = set(pd.to_datetime(bls["date"]).dt.date)

    auc = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv")
    auc["auction_date"] = pd.to_datetime(auc["auction_date"]).dt.date
    auc_nom = auc[(auc["inflation_index_security"] == "No") & (auc["floating_rate"] == "No")]
    auc_2y_10y = set(
        auc_nom.loc[auc_nom["original_security_term"].isin(["2-Year", "10-Year"]), "auction_date"]
    )
    auc_any = set(auc_nom["auction_date"])

    month_end_3: set[dt.date] = set()
    s_days = pd.Series(days)
    for _, grp in s_days.groupby(pd.Series([pd.Period(d, "M") for d in days])):
        month_end_3 |= set(grp.iloc[-3:])

    dc = pd.read_parquet(crv1.study_dir() / "dataset_condition.parquet")
    dc["date"] = pd.to_datetime(dc["date"]).dt.date
    degraded = set(dc.loc[dc["condition"] != "available", "date"])

    return {
        "fomc_scheduled": np.array([d in fomc_sched for d in days], dtype=bool),
        "fomc_realized": np.array([d in fomc_realized for d in days], dtype=bool),
        "release_0830": np.array([d in bls_days for d in days], dtype=bool),
        "auction_2y_10y": np.array([d in auc_2y_10y for d in days], dtype=bool),
        "auction_any": np.array([d in auc_any for d in days], dtype=bool),
        "month_end_3": np.array([d in month_end_3 for d in days], dtype=bool),
        "degraded": np.array([d in degraded for d in days], dtype=bool),
    }


def run_placebo(  # noqa: PLR0917
    z60: FloatArr,
    decision_mask: BoolArr,
    fwd60: FloatArr,
    c_desk: float,
    c_stress: FloatArr,
    window_arr: npt.NDArray[np.object_],
    seed: int = 7,
) -> dict[str, Any]:
    """H1 rule driven by the signal of a random earlier day (1-20 back) at the same clock."""
    n_days = len(z60)

    def one_draw(s_val: int) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        rng = np.random.default_rng(s_val)
        back = rng.integers(1, 21, size=n_days)
        idx = np.clip(np.arange(n_days) - back, 0, None)
        z_shuf = np.where(decision_mask, z60[idx], np.nan)
        pos = np.where(np.isfinite(z_shuf) & (np.abs(z_shuf) >= 2.0), -np.sign(z_shuf), 0.0)
        taken = simulate_positions(pos, 60)
        _, _, st_desk = evaluate_rule(taken, fwd60, c_desk, window_arr)
        _, _, st_gross = evaluate_rule(taken, fwd60, 0.0, window_arr, is_gross=True)
        _, _, st_stress = evaluate_rule(taken, fwd60, c_stress, window_arr)
        return st_desk, st_gross, st_stress

    st_desk, st_gross, st_stress = one_draw(seed)
    mc_dev_net, mc_dev_gross, mc_val_net, mc_val_gross = [], [], [], []
    for s_val in range(1, 51):
        sd_i, sg_i, _ = one_draw(s_val)
        mc_dev_net.append(float(sd_i["development"]["daily_net_bp"]))
        mc_dev_gross.append(float(sg_i["development"]["daily_gross_bp"]))
        mc_val_net.append(float(sd_i["validation"]["daily_net_bp"]))
        mc_val_gross.append(float(sg_i["validation"]["daily_gross_bp"]))

    return {
        "seed": seed,
        "desk": st_desk,
        "gross": st_gross,
        "stress_1_tick": st_stress,
        "monte_carlo_50_seeds": {
            "development_mean_daily_net_bp": float(np.mean(mc_dev_net)),
            "development_mean_daily_gross_bp": float(np.mean(mc_dev_gross)),
            "validation_mean_daily_net_bp": float(np.mean(mc_val_net)),
            "validation_mean_daily_gross_bp": float(np.mean(mc_val_gross)),
        },
    }


def run_conditioners(  # noqa: PLR0917
    day_net_h1: FloatArr,
    taken_h1: FloatArr,
    net_tr_h1: FloatArr,
    sd60: FloatArr,
    window_arr: npt.NDArray[np.object_],
    cal: dict[str, BoolArr],
) -> dict[str, dict[str, Any]]:
    """Five pre-registered two-sided Welch contrasts on H1 development daily net P&L."""
    dev = window_arr == "development"
    s_sd = pd.Series(sd60)
    med_sd = s_sd.rolling(252, min_periods=60).median().shift(1).to_numpy(dtype=np.float64)
    high_vol = np.isfinite(sd60) & np.isfinite(med_sd) & (sd60 > med_sd)

    flags: dict[str, BoolArr] = {
        "auction_2y_10y": cal["auction_2y_10y"],
        "release_0830": cal["release_0830"],
        "fomc_day": cal["fomc_realized"],
        "month_end_3": cal["month_end_3"],
        "high_vol_20d": high_vol,
    }
    out: dict[str, dict[str, Any]] = {}
    ok_tr = (taken_h1 != 0.0) & np.isfinite(net_tr_h1)
    for name, mask in flags.items():
        eligible = dev & np.isfinite(sd60) & np.isfinite(med_sd) if name == "high_vol_20d" else dev
        in_m = eligible & mask
        out_m = eligible & (~mask)
        a, b = day_net_h1[in_m], day_net_h1[out_m]
        t_val, p_val = stats.ttest_ind(a, b, equal_var=False)
        tr_in = net_tr_h1[in_m][ok_tr[in_m]]
        tr_out = net_tr_h1[out_m][ok_tr[out_m]]
        out[name] = {
            "n_days_true": int(in_m.sum()),
            "n_days_false": int(out_m.sum()),
            "mean_daily_true_bp": float(np.mean(a)),
            "mean_daily_false_bp": float(np.mean(b)),
            "diff_bp": float(np.mean(a) - np.mean(b)),
            "n_trades_true": len(tr_in),
            "mean_per_trade_true_bp": float(np.mean(tr_in)) if len(tr_in) else math.nan,
            "n_trades_false": len(tr_out),
            "mean_per_trade_false_bp": float(np.mean(tr_out)) if len(tr_out) else math.nan,
            "welch_t": float(t_val),
            "p_two_sided": float(p_val),
        }
    return out


def compute_desk_view(
    positive_cells: list[dict[str, Any]],
    cell_taken_fwd: dict[str, tuple[tuple[tuple[str, float], ...], FloatArr, FloatArr]],
    costs: dict[str, desk_cost.DeskCost],
    window_arr: npt.NDArray[np.object_],
) -> dict[str, dict[str, Any]]:
    """Max-P&L size and annual Sharpe at USD 1k-10k DV01/leg for positive dev+val cells."""
    out: dict[str, dict[str, Any]] = {}
    for cell_rec in positive_cells:
        cid = str(cell_rec["cell"])
        legs, taken, fwd = cell_taken_fwd[cid]
        g_per_tr = float(cell_rec["development"]["mean_gross_per_trade_bp"])
        tr_per_day = float(cell_rec["development"]["trades_per_day"])
        k_star, usd_tr = structure_max_pnl_size(legs, costs, g_per_tr)

        sr_dev: dict[str, float | None] = {}
        sr_val: dict[str, float | None] = {}
        usd_day_dev: dict[str, float | None] = {}
        for k_int in range(1, 11):
            c_bp = structure_desk_cost_bp(legs, costs, float(k_int))
            key = f"{k_int}k"
            if c_bp is None:
                sr_dev[key] = None
                sr_val[key] = None
                usd_day_dev[key] = None
                continue
            _, _, st = evaluate_rule(taken, fwd, c_bp, window_arr, size_k=float(k_int))
            sr_dev[key] = float(st["development"]["sharpe_annual"])
            sr_val[key] = float(st["validation"]["sharpe_annual"])
            usd_day_dev[key] = float(st["development"]["daily_net_usd"])

        out[cid] = {
            "max_pnl_size_k_dev": k_star,
            "usd_per_trade_at_max_k_dev": usd_tr,
            "usd_per_day_at_max_k_dev": usd_tr * tr_per_day,
            "sharpe_annual_dev_by_size": sr_dev,
            "sharpe_annual_val_by_size": sr_val,
            "usd_per_day_dev_by_size": usd_day_dev,
        }
    return out


def compute_delay_decay(  # noqa: PLR0917
    grids: dict[str, RootGrid],
    legs: tuple[tuple[str, float], ...],
    taken: FloatArr,
    horizon: int | str,
    c_bp: FloatArr | float,
    window_arr: npt.NDArray[np.object_],
    size_k: float = SIZE_K,
) -> dict[str, dict[str, Any]]:
    """Gross and net daily stats at 0, +1, +2, and +5 minute entry delays."""
    out: dict[str, dict[str, Any]] = {}
    for dly in (0, 1, 2, 5):
        fwd = sum(w * leg_forward_bp(grids[r], horizon, delay=dly) for r, w in legs)
        _, _, st_n = evaluate_rule(taken, fwd, c_bp, window_arr, size_k=size_k)
        _, _, st_g = evaluate_rule(taken, fwd, 0.0, window_arr, size_k=size_k, is_gross=True)
        out[f"delay_{dly}m"] = {
            "development_gross_bp": float(st_g["development"]["daily_gross_bp"]),
            "development_gross_t": float(st_g["development"]["nw_t"]),
            "development_net_bp": float(st_n["development"]["daily_net_bp"]),
            "development_net_t": float(st_n["development"]["nw_t"]),
            "development_net_sharpe": float(st_n["development"]["sharpe_annual"]),
            "validation_net_bp": float(st_n["validation"]["daily_net_bp"]),
            "validation_net_t": float(st_n["validation"]["nw_t"]),
            "validation_net_sharpe": float(st_n["validation"]["sharpe_annual"]),
        }
    return out


def run_exploratory(  # noqa: PLR0912, PLR0915, PLR0917
    grids: dict[str, RootGrid],
    costs: dict[str, desk_cost.DeskCost],
    decision_mask: BoolArr,
    cal: dict[str, BoolArr],
    window_arr: npt.NDArray[np.object_],
    days: list[dt.date],
    pre_dev_srs: list[float],
) -> tuple[dict[str, Any], dict[str, FloatArr]]:
    """Counted exploratory search selected strictly on development, then validated once."""
    n_days = len(days)
    dev_m = window_arr == "development"
    val_m = window_arr == "validation"
    tn_active = np.array([d >= TN_FROM for d in days], dtype=bool)
    ex_fomc = ~cal["fomc_scheduled"]
    bls_only = cal["release_0830"]

    past_cache: dict[tuple[str, int], FloatArr] = {}
    mday_cache: dict[str, FloatArr] = {}
    fwd_cache: dict[tuple[str, int | str], FloatArr] = {}
    for r in ROOTS:
        mday_cache[r] = leg_day_move_bp(grids[r])
        for lb in (15, 60):
            past_cache[(r, lb)] = leg_past_bp(grids[r], lb)
        for h in ("to_1500", "to_next15"):
            fwd_cache[(r, h)] = leg_forward_bp(grids[r], h)

    trial_srs: list[float] = list(pre_dev_srs)
    single_records: list[dict[str, Any]] = []
    block_counts = {
        "E1_extended_signals_horizons": 0,
        "E2_beta_ols_pca_weights": 0,
        "E3_tod_filters_sizing_portfolios": 0,
    }

    def record_dev_sr(day_net: FloatArr, active: BoolArr) -> tuple[float, float, float]:
        v = day_net[dev_m & active]
        sd = float(np.std(v, ddof=1)) if len(v) > 1 else math.nan
        sr_d = float(np.mean(v)) / sd if (math.isfinite(sd) and sd > 0.0) else math.nan
        trial_srs.append(sr_d if math.isfinite(sr_d) else 0.0)
        return (
            float(np.mean(v)),
            nw_t(v),
            sr_d * math.sqrt(252.0) if math.isfinite(sr_d) else math.nan,
        )

    # --- Block E1: Extended curves/flies (UB and TN) x signals x horizons x thresholds x sizes ---
    for sname, legs in EXT_STRUCTURES.items():
        uses_tn = any(r == "TN" for r, _ in legs)
        active = tn_active if uses_tn else np.ones(n_days, dtype=bool)
        c1 = structure_desk_cost_bp(legs, costs, 1.0)
        c3 = structure_desk_cost_bp(legs, costs, 3.0)
        if c1 is None or c3 is None:
            continue
        m15 = sum(w * past_cache[(r, 15)] for r, w in legs)
        m60 = sum(w * past_cache[(r, 60)] for r, w in legs)
        mday = sum(w * mday_cache[r] for r, w in legs)
        rc2c = sum(w * grids[r].daily_ret_bp for r, w in legs)
        past4 = pd.Series(rc2c).shift(1).rolling(4, min_periods=4).sum().to_numpy(dtype=np.float64)
        lvl5 = past4[:, None] + mday
        m60_vs_day = m60 - 0.5 * mday

        sigs = {"m15": m15, "m60": m60, "mday": mday, "lvl5": lvl5, "m60_vs_day": m60_vs_day}
        for sig_name, sig_arr in sigs.items():
            z_p, _ = z_score_pooled(sig_arr, decision_mask)
            for h in ("to_1500", "to_next15"):
                fwd = sum(w * fwd_cache[(r, h)] for r, w in legs)
                for thr in (2.0, 2.5, 3.0):
                    for d_name, sgn in (("fade", -1.0), ("follow", 1.0)):
                        pos = np.where(
                            np.isfinite(z_p) & (np.abs(z_p) >= thr), sgn * np.sign(z_p), 0.0
                        )
                        taken = simulate_positions(pos, h)
                        ok_dev = (taken[dev_m & active] != 0.0) & np.isfinite(fwd[dev_m & active])
                        n_tr_dev = int(ok_dev.sum())
                        for sz_k, c_bp in ((1.0, c1), (3.0, c3)):
                            dn, _, _ = evaluate_rule(
                                taken, fwd, c_bp, window_arr, active_mask=active, size_k=sz_k
                            )
                            mn_d, t_d, sr_d = record_dev_sr(dn, active)
                            block_counts["E1_extended_signals_horizons"] += 1
                            spec_e1 = (
                                f"{sname}|{sig_name}|z_pool|all|{h}"
                                f"|thr={thr}|{d_name}|unit|{sz_k:.0f}k"
                            )
                            single_records.append(
                                {
                                    "block": "E1",
                                    "spec": spec_e1,
                                    "structure": sname,
                                    "legs": legs,
                                    "signal": sig_name,
                                    "z_mode": "z_pool",
                                    "clock_filter": "08:35-14:55",
                                    "event_filter": "all",
                                    "horizon": h,
                                    "threshold": thr,
                                    "direction": d_name,
                                    "sizing": "unit",
                                    "size_k": sz_k,
                                    "uses_tn": uses_tn,
                                    "n_trades_dev": n_tr_dev,
                                    "dev_daily_net_bp": mn_d,
                                    "dev_nw_t": t_d,
                                    "dev_sharpe": sr_d,
                                }
                            )

    # --- Block E2: Causal 60-day beta-hedged curves, OLS-hedged flies, and PCA factors ---
    # 2a. Beta-hedged curves (regressing long leg daily yield bp on short leg over trailing 60d)
    bh_pairs = [
        ("BH_2s10s", "ZT", "ZN"),
        ("BH_2s5s", "ZT", "ZF"),
        ("BH_5s10s", "ZF", "ZN"),
        ("BH_10s30s_ZB", "ZN", "ZB"),
        ("BH_10s30s_UB", "ZN", "UB"),
        ("BH_5s30s_UB", "ZF", "UB"),
        ("BH_ZB_UB", "ZB", "UB"),
    ]
    e2_summary: list[dict[str, Any]] = []
    for name, r1, r2 in bh_pairs:
        s1 = pd.Series(grids[r1].daily_ret_bp)
        s2 = pd.Series(grids[r2].daily_ret_bp)
        beta = (
            (s2.rolling(60, min_periods=30).cov(s1) / s1.rolling(60, min_periods=30).var())
            .shift(1)
            .clip(0.25, 2.5)
            .to_numpy(dtype=np.float64)
        )
        w2 = 2.0 / (1.0 + beta)
        w1 = -2.0 * beta / (1.0 + beta)
        sig = w2[:, None] * mday_cache[r2] + w1[:, None] * mday_cache[r1]
        fwd = w2[:, None] * fwd_cache[(r2, "to_1500")] + w1[:, None] * fwd_cache[(r1, "to_1500")]
        zp, _ = z_score_pooled(sig, decision_mask)
        for wf_name, k_end, f_mask in (
            ("all", K1 + 1, np.ones(n_days, dtype=bool)),
            ("08:35-13:00_exFOMC", 360, ex_fomc),
        ):
            z_use = np.where(f_mask[:, None], zp, np.nan)
            z_use[:, k_end:] = np.nan
            for thr in (2.0, 2.5):
                pos = np.where(np.isfinite(z_use) & (np.abs(z_use) >= thr), -np.sign(z_use), 0.0)
                taken = simulate_positions(pos, "to_1500")
                for sz_k in (1.0, 3.0):
                    c_day = np.array(
                        [
                            abs(w2[i])
                            * costs[r2].round_trip_bp(min(abs(w2[i]) * sz_k, costs[r2].dv01_max_k))
                            + abs(w1[i])
                            * costs[r1].round_trip_bp(min(abs(w1[i]) * sz_k, costs[r1].dv01_max_k))
                            if np.isfinite(beta[i])
                            else np.nan
                            for i in range(n_days)
                        ],
                        dtype=np.float64,
                    )[:, None]
                    dn, _, _ = evaluate_rule(taken, fwd, c_day, window_arr, size_k=sz_k)
                    mn_d, t_d, sr_d = record_dev_sr(dn, np.ones(n_days, dtype=bool))
                    block_counts["E2_beta_ols_pca_weights"] += 1
                    e2_summary.append(
                        {
                            "spec": f"{name}|{wf_name}|thr={thr}|{sz_k:.0f}k",
                            "dev_daily_net_bp": mn_d,
                            "dev_nw_t": t_d,
                            "dev_sharpe": sr_d,
                        }
                    )

    # 2b. OLS-hedged 3-leg flies (regress belly on wings over trailing 60d)
    ols_flies = [
        ("OLS_2s5s10s", "ZT", "ZF", "ZN"),
        ("OLS_5s10s30s_ZB", "ZF", "ZN", "ZB"),
        ("OLS_5s10s30s_UB", "ZF", "ZN", "UB"),
        ("OLS_10s20s30s", "ZN", "ZB", "UB"),
    ]
    for name, rs, rb, rl in ols_flies:
        ys, yb, yl = grids[rs].daily_ret_bp, grids[rb].daily_ret_bp, grids[rl].daily_ret_bp
        w_ols = np.full((n_days, 3), np.nan, dtype=np.float64)
        for i in range(60, n_days):
            x_mat = np.column_stack([ys[i - 60 : i], yl[i - 60 : i]])
            y_vec = yb[i - 60 : i]
            ok = np.all(np.isfinite(x_mat), axis=1) & np.isfinite(y_vec)
            if int(ok.sum()) < 30:
                continue
            coef = np.clip(np.linalg.lstsq(x_mat[ok], y_vec[ok], rcond=None)[0], 0.05, 1.5)
            w_ols[i] = [-2.0 * coef[0], 2.0, -2.0 * coef[1]]
        m3 = np.stack([mday_cache[r] for r in (rs, rb, rl)], axis=2)
        f3 = np.stack([fwd_cache[(r, "to_1500")] for r in (rs, rb, rl)], axis=2)
        sig = np.einsum("ij,ikj->ik", w_ols, m3)
        fwd = np.einsum("ij,ikj->ik", w_ols, f3)
        for z_lbl, z_arr in (
            ("z_pool", z_score_pooled(sig, decision_mask)[0]),
            ("z_tod", z_score_tod(sig, decision_mask)),
        ):
            z_use = np.where(ex_fomc[:, None], z_arr, np.nan)
            z_use[:, 360:] = np.nan
            for thr in (2.0, 2.5):
                pos = np.where(np.isfinite(z_use) & (np.abs(z_use) >= thr), -np.sign(z_use), 0.0)
                taken = simulate_positions(pos, "to_1500")
                for sz_k in (1.0, 3.0):
                    c_day = np.array(
                        [
                            sum(
                                abs(w_ols[i, j])
                                * costs[r].round_trip_bp(
                                    min(abs(w_ols[i, j]) * sz_k, costs[r].dv01_max_k)
                                )
                                for j, r in enumerate((rs, rb, rl))
                            )
                            if np.all(np.isfinite(w_ols[i]))
                            else np.nan
                            for i in range(n_days)
                        ],
                        dtype=np.float64,
                    )[:, None]
                    dn, _, _ = evaluate_rule(taken, fwd, c_day, window_arr, size_k=sz_k)
                    mn_d, t_d, sr_d = record_dev_sr(dn, np.ones(n_days, dtype=bool))
                    block_counts["E2_beta_ols_pca_weights"] += 1
                    e2_summary.append(
                        {
                            "spec": f"{name}|{z_lbl}|08:35-13:00_exFOMC|thr={thr}|{sz_k:.0f}k",
                            "dev_daily_net_bp": mn_d,
                            "dev_nw_t": t_d,
                            "dev_sharpe": sr_d,
                        }
                    )

    # 2c. Causal 60-day rolling PCA across CORE_ROOTS (PC2 slope, PC3 curvature, PC4 double-fly)
    r_daily_5 = np.column_stack([grids[r].daily_ret_bp for r in CORE_ROOTS])
    m_day_5 = np.stack([mday_cache[r] for r in CORE_ROOTS], axis=2)
    f_15_5 = np.stack([fwd_cache[(r, "to_1500")] for r in CORE_ROOTS], axis=2)
    pca_anchors = {
        "PC2_slope": (3, np.array([-1.0, -0.5, 0.0, 0.5, 1.0])),
        "PC3_curv": (2, np.array([-1.0, 0.5, 1.0, 0.5, -1.0])),
        "PC4_fly": (1, np.array([0.5, -1.0, 1.0, -1.0, 0.5])),
    }
    pca_weights = {k: np.full((n_days, 5), np.nan, dtype=np.float64) for k in pca_anchors}
    for i in range(60, n_days):
        sub = r_daily_5[i - 60 : i]
        ok = np.all(np.isfinite(sub), axis=1)
        if int(ok.sum()) < 30:
            continue
        _, vecs = np.linalg.eigh(np.cov(sub[ok].T))
        for p_name, (eig_idx, anchor) in pca_anchors.items():
            vec = vecs[:, eig_idx]
            if float(np.dot(vec, anchor)) < 0.0:
                vec = -vec
            pca_weights[p_name][i] = vec / float(np.sum(np.abs(vec))) * 2.0

    for p_name, w_mat in pca_weights.items():
        sig = np.einsum("ij,ikj->ik", w_mat, m_day_5)
        fwd = np.einsum("ij,ikj->ik", w_mat, f_15_5)
        zp, _ = z_score_pooled(sig, decision_mask)
        for thr in (1.5, 2.0, 2.5):
            pos = np.where(np.isfinite(zp) & (np.abs(zp) >= thr), -np.sign(zp), 0.0)
            taken = simulate_positions(pos, "to_1500")
            for sz_k in (1.0, 3.0):
                c_day = np.array(
                    [
                        sum(
                            abs(w_mat[i, j])
                            * costs[CORE_ROOTS[j]].round_trip_bp(
                                min(abs(w_mat[i, j]) * sz_k, costs[CORE_ROOTS[j]].dv01_max_k)
                            )
                            for j in range(5)
                        )
                        if np.all(np.isfinite(w_mat[i]))
                        else np.nan
                        for i in range(n_days)
                    ],
                    dtype=np.float64,
                )[:, None]
                dn, _, _ = evaluate_rule(taken, fwd, c_day, window_arr, size_k=sz_k)
                mn_d, t_d, sr_d = record_dev_sr(dn, np.ones(n_days, dtype=bool))
                block_counts["E2_beta_ols_pca_weights"] += 1
                e2_summary.append(
                    {
                        "spec": f"{p_name}|z_pool|all|thr={thr}|{sz_k:.0f}k",
                        "dev_daily_net_bp": mn_d,
                        "dev_nw_t": t_d,
                        "dev_sharpe": sr_d,
                    }
                )

    # --- Block E3: ToD z-scores, clock/event filters, sizing, and multi-structure portfolios ---
    e3_structs = ("2s5s10s", "5s10s30s_UB", "5s10s30s", "ZB_UB", "10s30s_UB", "2s10s")
    e3_cache: dict[tuple[str, str], tuple[FloatArr, FloatArr, FloatArr]] = {}
    for sname in e3_structs:
        legs = EXT_STRUCTURES[sname]
        mday = sum(w * mday_cache[r] for r, w in legs)
        fwd = sum(w * fwd_cache[(r, "to_1500")] for r, w in legs)
        zp, _ = z_score_pooled(mday, decision_mask)
        zt = z_score_tod(mday, decision_mask)
        e3_cache[(sname, "z_pool")] = (zp, fwd, sum(abs(w) * grids[r].stress_bp for r, w in legs))
        e3_cache[(sname, "z_tod")] = (zt, fwd, sum(abs(w) * grids[r].stress_bp for r, w in legs))

    # Single structures in E3
    for sname in e3_structs:
        legs = EXT_STRUCTURES[sname]
        for z_mode in ("z_pool", "z_tod"):
            z_base, fwd, _ = e3_cache[(sname, z_mode)]
            for clk_lbl, k_end in (
                ("08:35-14:55", K1 + 1),
                ("08:35-13:00", 360),
                ("08:35-10:30", 210),
            ):
                for ev_lbl, ev_mask in (
                    ("all", np.ones(n_days, dtype=bool)),
                    ("ex_fomc", ex_fomc),
                    ("bls_only", bls_only),
                ):
                    z_use = np.where(ev_mask[:, None], z_base, np.nan)
                    z_use[:, k_end:] = np.nan
                    for thr in (2.0, 2.5):
                        for sizing in ("unit", "scaled"):
                            for sz_k in (1.0, 3.0):
                                if sizing == "unit":
                                    pos = np.where(
                                        np.isfinite(z_use) & (np.abs(z_use) >= thr),
                                        -np.sign(z_use),
                                        0.0,
                                    )
                                else:
                                    sc_cap = max_fitted_scale(legs, costs, sz_k)
                                    pos = np.where(
                                        np.isfinite(z_use) & (np.abs(z_use) >= thr),
                                        -np.sign(z_use) * np.minimum(np.abs(z_use) / thr, sc_cap),
                                        0.0,
                                    )
                                taken = simulate_positions(pos, "to_1500")
                                ok_dev = (taken[dev_m] != 0.0) & np.isfinite(fwd[dev_m])
                                n_tr_dev = int(ok_dev.sum())
                                c_tot = exact_scaled_cost_bp(legs, costs, np.abs(taken), sz_k)
                                net_tr = taken * fwd - c_tot
                                ok = (taken != 0.0) & np.isfinite(net_tr)
                                dn = np.where(ok, net_tr, 0.0).sum(axis=1)
                                mn_d, t_d, sr_d = record_dev_sr(dn, np.ones(n_days, dtype=bool))
                                block_counts["E3_tod_filters_sizing_portfolios"] += 1
                                spec_e3 = (
                                    f"{sname}|mday|{z_mode}|{clk_lbl}|{ev_lbl}"
                                    f"|to_1500|thr={thr}|fade|{sizing}|{sz_k:.0f}k"
                                )
                                single_records.append(
                                    {
                                        "block": "E3",
                                        "spec": spec_e3,
                                        "structure": sname,
                                        "legs": legs,
                                        "signal": "mday",
                                        "z_mode": z_mode,
                                        "clock_filter": clk_lbl,
                                        "event_filter": ev_lbl,
                                        "horizon": "to_1500",
                                        "threshold": thr,
                                        "direction": "fade",
                                        "sizing": sizing,
                                        "size_k": sz_k,
                                        "uses_tn": False,
                                        "n_trades_dev": n_tr_dev,
                                        "dev_daily_net_bp": mn_d,
                                        "dev_nw_t": t_d,
                                        "dev_sharpe": sr_d,
                                    }
                                )

    # Multi-structure curvature/RV portfolios in E3 (skipping scheduled FOMC days)
    port_defs: dict[str, tuple[str, ...]] = {
        "Port3_CurvRV": ("2s5s10s", "5s10s30s_UB", "ZB_UB"),
        "Port4_CurvSlope": ("2s5s10s", "5s10s30s_UB", "ZB_UB", "10s30s_UB"),
    }
    port_records: list[dict[str, Any]] = []
    for p_name, members in port_defs.items():
        for z_mode in ("z_pool", "z_tod"):
            for clk_lbl, k_end in (
                ("08:35-14:55", K1 + 1),
                ("08:35-13:00", 360),
                ("08:35-10:30", 210),
            ):
                for thr in (2.0, 2.5):
                    for sizing in ("unit", "scaled"):
                        for sz_k in (1.0, 3.0):
                            usd_day = np.zeros(n_days, dtype=np.float64)
                            n_tr_dev = 0
                            for m_name in members:
                                legs = EXT_STRUCTURES[m_name]
                                z_base, fwd, _ = e3_cache[(m_name, z_mode)]
                                z_use = np.where(ex_fomc[:, None], z_base, np.nan)
                                z_use[:, k_end:] = np.nan
                                if sizing == "unit":
                                    pos = np.where(
                                        np.isfinite(z_use) & (np.abs(z_use) >= thr),
                                        -np.sign(z_use),
                                        0.0,
                                    )
                                else:
                                    sc_cap = max_fitted_scale(legs, costs, sz_k)
                                    pos = np.where(
                                        np.isfinite(z_use) & (np.abs(z_use) >= thr),
                                        -np.sign(z_use) * np.minimum(np.abs(z_use) / thr, sc_cap),
                                        0.0,
                                    )
                                taken = simulate_positions(pos, "to_1500")
                                c_tot = exact_scaled_cost_bp(legs, costs, np.abs(taken), sz_k)
                                net_tr = taken * fwd - c_tot
                                ok = (taken != 0.0) & np.isfinite(net_tr)
                                usd_day += np.where(ok, net_tr, 0.0).sum(axis=1) * 1000.0 * sz_k
                                n_tr_dev += int(ok[dev_m].sum())
                            mn_usd, t_d, sr_d = record_dev_sr(usd_day, np.ones(n_days, dtype=bool))
                            block_counts["E3_tod_filters_sizing_portfolios"] += 1
                            port_records.append(
                                {
                                    "portfolio": p_name,
                                    "members": list(members),
                                    "z_mode": z_mode,
                                    "clock_filter": clk_lbl,
                                    "event_filter": "ex_fomc",
                                    "horizon": "to_1500",
                                    "threshold": thr,
                                    "sizing": sizing,
                                    "size_k": sz_k,
                                    "n_trades_dev": n_tr_dev,
                                    "dev_usd_per_day": mn_usd,
                                    "dev_nw_t": t_d,
                                    "dev_sharpe": sr_d,
                                }
                            )

    # Select exploratory winners STRICTLY on development (n_trades_dev >= 150)
    eligible_single = [
        r for r in single_records if r["n_trades_dev"] >= 150 and math.isfinite(r["dev_sharpe"])
    ]
    best_single_rec = max(eligible_single, key=lambda r: float(r["dev_sharpe"]))
    eligible_single_3k = [r for r in eligible_single if r["size_k"] == 3.0]
    best_single_3k_rec = max(eligible_single_3k, key=lambda r: float(r["dev_sharpe"]))
    best_port_rec = max(port_records, key=lambda r: float(r["dev_sharpe"]))
    best_port_3k_rec = max(
        [r for r in port_records if r["size_k"] == 3.0], key=lambda r: float(r["dev_sharpe"])
    )

    all_trial_count = len(trial_srs)
    var_all_sr = float(np.nanvar(np.array(trial_srs, dtype=np.float64), ddof=1))
    # Reference cross-sectional variance excluding high-frequency h=15/60 cost-bleeding cells
    exp_only_srs = trial_srs[len(pre_dev_srs) :]
    var_exp_sr = float(np.nanvar(np.array(exp_only_srs, dtype=np.float64), ddof=1))

    def full_eval_single(rec: dict[str, Any]) -> tuple[dict[str, Any], FloatArr]:  # noqa: PLR0915
        legs: tuple[tuple[str, float], ...] = rec["legs"]
        sname = str(rec["structure"])
        sig_name = str(rec["signal"])
        z_mode = str(rec["z_mode"])
        clk_lbl = str(rec["clock_filter"])
        ev_lbl = str(rec["event_filter"])
        h = rec["horizon"]
        thr = float(rec["threshold"])
        sgn = -1.0 if rec["direction"] == "fade" else 1.0
        sizing = str(rec["sizing"])
        sz_k = float(rec["size_k"])

        if sig_name == "mday":
            sig_arr = sum(w * mday_cache[r] for r, w in legs)
        elif sig_name == "m15":
            sig_arr = sum(w * past_cache[(r, 15)] for r, w in legs)
        elif sig_name == "m60":
            sig_arr = sum(w * past_cache[(r, 60)] for r, w in legs)
        elif sig_name == "lvl5":
            rc2c = sum(w * grids[r].daily_ret_bp for r, w in legs)
            past4 = (
                pd.Series(rc2c).shift(1).rolling(4, min_periods=4).sum().to_numpy(dtype=np.float64)
            )
            sig_arr = past4[:, None] + sum(w * mday_cache[r] for r, w in legs)
        else:
            sig_arr = sum(w * past_cache[(r, 60)] for r, w in legs) - 0.5 * sum(
                w * mday_cache[r] for r, w in legs
            )

        z_base = (
            z_score_pooled(sig_arr, decision_mask)[0]
            if z_mode == "z_pool"
            else z_score_tod(sig_arr, decision_mask)
        )
        ev_mask = np.ones(n_days, dtype=bool)
        if ev_lbl == "ex_fomc":
            ev_mask = ex_fomc
        elif ev_lbl == "bls_only":
            ev_mask = bls_only
        k_end = {"08:35-14:55": K1 + 1, "08:35-13:00": 360, "08:35-10:30": 210}[clk_lbl]
        z_use = np.where(ev_mask[:, None], z_base, np.nan)
        z_use[:, k_end:] = np.nan

        if sizing == "unit":
            pos = np.where(np.isfinite(z_use) & (np.abs(z_use) >= thr), sgn * np.sign(z_use), 0.0)
        else:
            sc_cap = max_fitted_scale(legs, costs, sz_k)
            pos = np.where(
                np.isfinite(z_use) & (np.abs(z_use) >= thr),
                sgn * np.sign(z_use) * np.minimum(np.abs(z_use) / thr, sc_cap),
                0.0,
            )
        taken = simulate_positions(pos, h)
        fwd = sum(w * fwd_cache[(r, h)] for r, w in legs)
        c_tot = exact_scaled_cost_bp(legs, costs, np.abs(taken), sz_k)
        c_stress = sum(abs(w) * grids[r].stress_bp for r, w in legs)
        net_tr = taken * fwd - c_tot
        gr_tr = taken * fwd
        st_tr = taken * fwd - np.abs(taken) * c_stress
        ok = (taken != 0.0) & np.isfinite(net_tr)
        dn = np.where(ok, net_tr, 0.0).sum(axis=1)
        dg = np.where(ok, gr_tr, 0.0).sum(axis=1)
        ds = np.where(ok, st_tr, 0.0).sum(axis=1)

        dev_v = dn[dev_m]
        sr_d = float(np.mean(dev_v) / np.std(dev_v, ddof=1)) if np.std(dev_v, ddof=1) > 0 else 0.0
        dsr_full = deflated_sharpe(
            sr_d,
            len(dev_v),
            all_trial_count,
            float(stats.skew(dev_v)),
            float(stats.kurtosis(dev_v, fisher=False)),
            var_all_sr,
        )
        # Delay decay at +1m and +5m
        dly_res: dict[str, Any] = {}
        for dly in (0, 1, 5):
            fwd_d = sum(w * leg_forward_bp(grids[r], h, delay=dly) for r, w in legs)
            nt_d = taken * fwd_d - c_tot
            ok_d = (taken != 0.0) & np.isfinite(nt_d)
            dn_d = np.where(ok_d, nt_d, 0.0).sum(axis=1)
            dly_res[f"delay_{dly}m"] = {
                "dev_nw_t": nw_t(dn_d[dev_m]),
                "dev_sharpe": float(
                    np.mean(dn_d[dev_m]) / np.std(dn_d[dev_m], ddof=1) * math.sqrt(252.0)
                ),
                "val_nw_t": nw_t(dn_d[val_m]),
                "val_sharpe": float(
                    np.mean(dn_d[val_m]) / np.std(dn_d[val_m], ddof=1) * math.sqrt(252.0)
                ),
            }

        dsr_exp_var = deflated_sharpe(
            sr_d,
            len(dev_v),
            all_trial_count,
            float(stats.skew(dev_v)),
            float(stats.kurtosis(dev_v, fisher=False)),
            var_exp_sr,
        )
        return (
            {
                "spec": rec["spec"],
                "structure": sname,
                "legs": [[r, w] for r, w in legs],
                "signal": sig_name,
                "z_mode": z_mode,
                "clock_filter": clk_lbl,
                "event_filter": ev_lbl,
                "horizon": h,
                "threshold": thr,
                "direction": rec["direction"],
                "sizing": sizing,
                "size_k_per_leg": sz_k,
                "desk": {
                    "development": summarize_window(
                        dn[dev_m], net_tr[dev_m][ok[dev_m]], size_k=sz_k
                    ),
                    "validation": summarize_window(
                        dn[val_m], net_tr[val_m][ok[val_m]], size_k=sz_k
                    ),
                },
                "gross": {
                    "development": summarize_window(
                        dg[dev_m], gr_tr[dev_m][ok[dev_m]], size_k=sz_k, is_gross=True
                    ),
                    "validation": summarize_window(
                        dg[val_m], gr_tr[val_m][ok[val_m]], size_k=sz_k, is_gross=True
                    ),
                },
                "stress_1_tick": {
                    "development": summarize_window(
                        ds[dev_m], st_tr[dev_m][ok[dev_m]], size_k=sz_k
                    ),
                    "validation": summarize_window(ds[val_m], st_tr[val_m][ok[val_m]], size_k=sz_k),
                },
                "concentration": {
                    "development": concentration_stats(
                        dn[dev_m], [d for d, f in zip(days, dev_m, strict=True) if f], unit="bp"
                    ),
                    "validation": concentration_stats(
                        dn[val_m], [d for d, f in zip(days, val_m, strict=True) if f], unit="bp"
                    ),
                },
                "by_year": by_year_stats(dn, dg, taken, net_tr, days, size_k=sz_k),
                "delay_decay": dly_res,
                "deflated_sharpe_all_trials": dsr_full,
                "deflated_sharpe_exploratory_var_ref": dsr_exp_var,
                "corr_with_zn_daily_dev": float(
                    np.corrcoef(dn[dev_m], np.nan_to_num(grids["ZN"].daily_ret_bp[dev_m]))[0, 1]
                ),
            },
            dn * 1000.0 * sz_k,
        )

    def full_eval_portfolio(rec: dict[str, Any]) -> tuple[dict[str, Any], FloatArr]:  # noqa: PLR0915
        members: list[str] = rec["members"]
        z_mode = str(rec["z_mode"])
        clk_lbl = str(rec["clock_filter"])
        k_end = {"08:35-14:55": K1 + 1, "08:35-13:00": 360, "08:35-10:30": 210}[clk_lbl]
        thr = float(rec["threshold"])
        sizing = str(rec["sizing"])
        sz_k = float(rec["size_k"])

        def run_with_delay(
            dly: int,
        ) -> tuple[FloatArr, FloatArr, FloatArr, dict[str, FloatArr], int, int]:
            usd_n = np.zeros(n_days, dtype=np.float64)
            usd_g = np.zeros(n_days, dtype=np.float64)
            usd_s = np.zeros(n_days, dtype=np.float64)
            member_usd: dict[str, FloatArr] = {}
            nt_d, nt_v = 0, 0
            for m_name in members:
                legs = EXT_STRUCTURES[m_name]
                z_base, _, c_stress = e3_cache[(m_name, z_mode)]
                z_use = np.where(ex_fomc[:, None], z_base, np.nan)
                z_use[:, k_end:] = np.nan
                if sizing == "unit":
                    pos = np.where(
                        np.isfinite(z_use) & (np.abs(z_use) >= thr), -np.sign(z_use), 0.0
                    )
                else:
                    sc_cap = max_fitted_scale(legs, costs, sz_k)
                    pos = np.where(
                        np.isfinite(z_use) & (np.abs(z_use) >= thr),
                        -np.sign(z_use) * np.minimum(np.abs(z_use) / thr, sc_cap),
                        0.0,
                    )
                taken = simulate_positions(pos, "to_1500")
                fwd = sum(w * leg_forward_bp(grids[r], "to_1500", delay=dly) for r, w in legs)
                c_tot = exact_scaled_cost_bp(legs, costs, np.abs(taken), sz_k)
                net_tr = taken * fwd - c_tot
                gr_tr = taken * fwd
                st_tr = taken * fwd - np.abs(taken) * c_stress
                ok = (taken != 0.0) & np.isfinite(net_tr)
                m_usd = np.where(ok, net_tr, 0.0).sum(axis=1) * 1000.0 * sz_k
                member_usd[m_name] = m_usd
                usd_n += m_usd
                usd_g += np.where(ok, gr_tr, 0.0).sum(axis=1) * 1000.0 * sz_k
                usd_s += np.where(ok, st_tr, 0.0).sum(axis=1) * 1000.0 * sz_k
                nt_d += int(ok[dev_m].sum())
                nt_v += int(ok[val_m].sum())
            return usd_n, usd_g, usd_s, member_usd, nt_d, nt_v

        usd_n, usd_g, usd_s, member_usd, nt_d, nt_v = run_with_delay(0)
        usd_n1, _, _, _, _, _ = run_with_delay(1)
        usd_n5, _, _, _, _, _ = run_with_delay(5)

        def usd_win_stats(v: FloatArr, nt: int) -> dict[str, float | int]:
            sd = float(np.std(v, ddof=1)) if len(v) > 1 else math.nan
            mn = float(np.mean(v))
            return {
                "n_days": len(v),
                "n_trades_total": nt,
                "trades_per_day": nt / len(v),
                "usd_per_day": mn,
                "nw_t": nw_t(v),
                "sharpe_annual": mn / sd * math.sqrt(252.0) if sd > 0 else math.nan,
            }

        dev_v = usd_n[dev_m]
        sr_d = float(np.mean(dev_v) / np.std(dev_v, ddof=1)) if np.std(dev_v, ddof=1) > 0 else 0.0
        dsr_full = deflated_sharpe(
            sr_d,
            len(dev_v),
            all_trial_count,
            float(stats.skew(dev_v)),
            float(stats.kurtosis(dev_v, fisher=False)),
            var_all_sr,
        )
        dsr_exp_var = deflated_sharpe(
            sr_d,
            len(dev_v),
            all_trial_count,
            float(stats.skew(dev_v)),
            float(stats.kurtosis(dev_v, fisher=False)),
            var_exp_sr,
        )
        m_df_dev = pd.DataFrame({k: v[dev_m] for k, v in member_usd.items()})
        corr_mat = m_df_dev.corr().to_numpy()
        mean_corr = float(corr_mat[np.triu_indices(len(members), 1)].mean())
        years = np.array([d.year for d in days])
        by_yr = {
            str(y): {
                "daily_net_usd": float(np.mean(usd_n[years == y])),
                "nw_t": nw_t(usd_n[years == y]),
                "sharpe_annual": float(
                    np.mean(usd_n[years == y])
                    / np.std(usd_n[years == y], ddof=1)
                    * math.sqrt(252.0)
                ),
            }
            for y in sorted(set(years.tolist()))
        }
        return (
            {
                "portfolio": rec["portfolio"],
                "members": members,
                "z_mode": z_mode,
                "clock_filter": clk_lbl,
                "event_filter": "ex_fomc",
                "horizon": "to_1500",
                "threshold": thr,
                "sizing": sizing,
                "size_k_per_leg": sz_k,
                "desk": {
                    "development": usd_win_stats(usd_n[dev_m], nt_d),
                    "validation": usd_win_stats(usd_n[val_m], nt_v),
                },
                "gross": {
                    "development": usd_win_stats(usd_g[dev_m], nt_d),
                    "validation": usd_win_stats(usd_g[val_m], nt_v),
                },
                "stress_1_tick": {
                    "development": usd_win_stats(usd_s[dev_m], nt_d),
                    "validation": usd_win_stats(usd_s[val_m], nt_v),
                },
                "concentration_usd": {
                    "development": concentration_stats(
                        usd_n[dev_m], [d for d, f in zip(days, dev_m, strict=True) if f], unit="usd"
                    ),
                    "validation": concentration_stats(
                        usd_n[val_m], [d for d, f in zip(days, val_m, strict=True) if f], unit="usd"
                    ),
                },
                "by_year_usd": by_yr,
                "delay_decay": {
                    "delay_1m_dev_sharpe": float(
                        np.mean(usd_n1[dev_m]) / np.std(usd_n1[dev_m], ddof=1) * math.sqrt(252.0)
                    ),
                    "delay_1m_val_sharpe": float(
                        np.mean(usd_n1[val_m]) / np.std(usd_n1[val_m], ddof=1) * math.sqrt(252.0)
                    ),
                    "delay_5m_dev_sharpe": float(
                        np.mean(usd_n5[dev_m]) / np.std(usd_n5[dev_m], ddof=1) * math.sqrt(252.0)
                    ),
                    "delay_5m_val_sharpe": float(
                        np.mean(usd_n5[val_m]) / np.std(usd_n5[val_m], ddof=1) * math.sqrt(252.0)
                    ),
                },
                "mean_member_corr_dev": mean_corr,
                "corr_with_zn_daily_dev": float(
                    np.corrcoef(usd_n[dev_m], np.nan_to_num(grids["ZN"].daily_ret_bp[dev_m]))[0, 1]
                ),
                "deflated_sharpe_all_trials": dsr_full,
                "deflated_sharpe_exploratory_var_ref": dsr_exp_var,
            },
            usd_n,
        )

    # Summarize E2 top findings (beta-hedged, OLS, PCA)
    e2_top5 = sorted(e2_summary, key=lambda r: float(r["dev_sharpe"]), reverse=True)[:5]
    # Summarize TN structures in E1
    tn_e1 = [r for r in single_records if r["uses_tn"]]
    tn_best = max(tn_e1, key=lambda r: float(r["dev_sharpe"])) if tn_e1 else None

    bs_out, bs_usd = full_eval_single(best_single_rec)
    bs3_out, _ = full_eval_single(best_single_3k_rec)
    bp_out, bp_usd = full_eval_portfolio(best_port_rec)
    bp3_out, bp3_usd = full_eval_portfolio(best_port_3k_rec)

    return (
        {
            "n_exploratory_variants": int(sum(block_counts.values())),
            "counts_by_block": block_counts,
            "total_strategy_trials_for_dsr": all_trial_count,
            "cross_sectional_sr_var_all_trials": var_all_sr,
            "cross_sectional_sr_var_exploratory_only": var_exp_sr,
            "best_single_dev": bs_out,
            "best_single_3k_dev": bs3_out,
            "best_portfolio_dev": bp_out,
            "best_portfolio_3k_dev": bp3_out,
            "e2_beta_ols_pca_top5_dev": e2_top5,
            "tn_best_dev_2016_2018": (
                {
                    k: tn_best[k]
                    for k in ("spec", "n_trades_dev", "dev_daily_net_bp", "dev_nw_t", "dev_sharpe")
                }
                if tn_best
                else None
            ),
        },
        {"best_single_usd": bs_usd, "best_port_usd": bp_usd, "best_port3k_usd": bp3_usd},
    )


def make_figure(
    days: list[dt.date],
    dn_h1: FloatArr,
    dg_h1: FloatArr,
    fam_cells: list[dict[str, Any]],
    exp_series: dict[str, FloatArr],
) -> None:
    """Save 3-panel summary figure (H1 costs, 252-cell family, and exploratory regime shift)."""
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.4), dpi=180)
    dates = pd.to_datetime(days)
    split_dt = pd.Timestamp("2019-01-01")

    # Panel A: H1 cumulative gross vs net USD at USD 3k DV01/leg
    ax = axes[0]
    ax.plot(dates, np.cumsum(dg_h1 * 3000.0) / 1e3, color="#1f77b4", lw=1.6, label="Gross (USD k)")
    ax.plot(
        dates, np.cumsum(dn_h1 * 3000.0) / 1e3, color="#d62728", lw=1.6, label="Net at desk cost"
    )
    ax.axvline(split_dt, color="#555555", ls="--", lw=1.0)
    ax.axhline(0.0, color="#888888", lw=0.7)
    ax.set_title("A. H1 (2s10s, L=60, h=60): Cost Wall")
    ax.set_ylabel("Cumulative P&L (USD thousands, 3k/leg)")
    ax.legend(frameon=False, fontsize=8.5)
    ax.grid(alpha=0.25)

    # Panel B: 252 pre-registered family cells — Gross NW t vs Net NW t on development
    ax = axes[1]
    colors = {15: "#d62728", 60: "#ff7f0e", "to_1500": "#2ca02c"}
    labels = {15: "h = 15m", 60: "h = 60m", "to_1500": "h = to 15:00"}
    for h_key in (15, 60, "to_1500"):
        sub = [c for c in fam_cells if c["h"] == h_key]
        gx = [float(c["development"]["gross_nw_t"]) for c in sub]
        ny_v = [float(c["development"]["nw_t"]) for c in sub]
        ax.scatter(gx, ny_v, s=22, alpha=0.75, color=colors[h_key], label=labels[h_key])
    ax.axhline(0.0, color="#333333", lw=0.8)
    ax.axhline(2.0, color="#333333", ls=":", lw=0.9, label="Kill gate t = 2.0")
    ax.axvline(0.0, color="#888888", lw=0.7)
    ax.set_title("B. 252 Family Cells (Dev): Gross vs Net t")
    ax.set_xlabel("Gross daily NW t-stat")
    ax.set_ylabel("Net daily NW t-stat (desk cost, 3k/leg)")
    ax.legend(frameon=False, fontsize=8.0, loc="lower right")
    ax.grid(alpha=0.25)

    # Panel C: Exploratory best cumulative net USD P&L across dev and val
    ax = axes[2]
    ax.plot(
        dates,
        np.cumsum(exp_series["best_port_usd"]) / 1e3,
        color="#2ca02c",
        lw=1.6,
        label="Port3_CurvRV (1k/leg, scaled)",
    )
    ax.plot(
        dates,
        np.cumsum(exp_series["best_port3k_usd"]) / 1e3,
        color="#9467bd",
        lw=1.4,
        alpha=0.85,
        label="Port4_CurvSlope (3k/leg, AM)",
    )
    ax.plot(
        dates,
        np.cumsum(exp_series["best_single_usd"]) / 1e3,
        color="#1f77b4",
        lw=1.4,
        label="ZB_UB BLS-only (1k/leg)",
    )
    ax.axvline(split_dt, color="#555555", ls="--", lw=1.0, label="Dev | Val split")
    ax.axhline(0.0, color="#888888", lw=0.7)
    ax.set_title("C. Exploratory Best: Dev vs Val Regime Shift")
    ax.set_ylabel("Cumulative Net P&L (USD thousands)")
    ax.legend(frameon=False, fontsize=7.8, loc="upper left")
    ax.grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(HERE / "crv1_summary.png")
    plt.close(fig)


def main() -> int:  # noqa: PLR0915
    """Run the complete pre-registered and exploratory CRV-1 study."""
    days = trading_days()
    n_days = len(days)
    costs = desk_cost.load(crv1.study_dir() / "desk_cost.toml")
    rolls = pd.read_parquet(crv1.study_dir() / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    instruments = pd.read_parquet(crv1.study_dir() / "instruments.parquet")
    instruments["first_seen"] = pd.to_datetime(instruments["first_seen"]).dt.date
    instruments["last_seen"] = pd.to_datetime(instruments["last_seen"]).dt.date

    grids = {r: build_root_grid(r, days, rolls, instruments) for r in ROOTS}
    cal = load_calendars(days)
    window_arr = grids["ZN"].window
    dev_m = window_arr == "development"
    val_m = window_arr == "validation"

    decision_mask = np.zeros((n_days, N_MIN), dtype=bool)
    decision_mask[:, K0 : K1 + 1] = True
    decision_mask[cal["fomc_scheduled"], FOMC_LO : FOMC_HI + 1] = False

    # Data audit summary (no raw prices)
    data_audit = {
        "n_trading_days_total": n_days,
        "n_trading_days_development": int(dev_m.sum()),
        "n_trading_days_validation": int(val_m.sum()),
        "first_day": str(days[0]),
        "last_day": str(days[-1]),
        "degraded_trading_days_dev": int((cal["degraded"] & dev_m).sum()),
        "degraded_trading_days_val": int((cal["degraded"] & val_m).sum()),
        "fomc_scheduled_dev": int((cal["fomc_scheduled"] & dev_m).sum()),
        "fomc_scheduled_val": int((cal["fomc_scheduled"] & val_m).sum()),
        "fomc_realized_dev": int((cal["fomc_realized"] & dev_m).sum()),
        "fomc_realized_val": int((cal["fomc_realized"] & val_m).sum()),
        "roots": {
            r: {
                "active_days": int((grids[r].iids >= 0).sum()),
                "first_notice_switches": grids[r].fnd_switches,
                "coverage_07_16": round(grids[r].coverage_07_16, 4),
                "coverage_decision_clocks": round(grids[r].coverage_decision, 4),
                "distinct_ticks": sorted(set(grids[r].tick[grids[r].iids >= 0].tolist())),
            }
            for r in ROOTS
        },
    }

    # Causal self-check
    selfcheck = run_causal_selfcheck(grids, decision_mask)

    # Pre-registered H1: 2s10s (ZN - ZT), L=60, h=60, |z|>=2, fade
    legs_h1 = PRE_STRUCTURES["2s10s"]
    m60_h1 = leg_past_bp(grids["ZN"], 60) - leg_past_bp(grids["ZT"], 60)
    z60_h1, sd60_h1 = z_score_pooled(m60_h1, decision_mask)
    fwd60_h1 = leg_forward_bp(grids["ZN"], 60) - leg_forward_bp(grids["ZT"], 60)
    c_desk_h1 = structure_desk_cost_bp(legs_h1, costs, SIZE_K)
    assert c_desk_h1 is not None
    c_stress_h1 = grids["ZN"].stress_bp + grids["ZT"].stress_bp

    pos_h1 = np.where(np.isfinite(z60_h1) & (np.abs(z60_h1) >= 2.0), -np.sign(z60_h1), 0.0)
    taken_h1 = simulate_positions(pos_h1, 60)
    dropped_h1_entries = int(((taken_h1 != 0.0) & (~np.isfinite(fwd60_h1))).sum())

    dn_h1, nt_h1, st_h1_desk = evaluate_rule(taken_h1, fwd60_h1, c_desk_h1, window_arr)
    dg_h1, _, st_h1_gross = evaluate_rule(taken_h1, fwd60_h1, 0.0, window_arr, is_gross=True)
    _, _, st_h1_stress = evaluate_rule(taken_h1, fwd60_h1, c_stress_h1, window_arr)

    # H1 sensitivities: non-blocking missing entry, ex-degraded, k0=08:36, MDP2 split, delay decay
    open_ok_h1 = np.isfinite(grids["ZN"].open) & np.isfinite(grids["ZT"].open)
    taken_nb = simulate_positions(np.where(open_ok_h1, pos_h1, 0.0), 60)
    _, _, st_h1_nb = evaluate_rule(taken_nb, fwd60_h1, c_desk_h1, window_arr)

    _, _, st_h1_exdeg = evaluate_rule(
        taken_h1, fwd60_h1, c_desk_h1, window_arr, active_mask=~cal["degraded"]
    )

    mask_96 = decision_mask.copy()
    mask_96[:, K0] = False
    z60_96, _ = z_score_pooled(m60_h1, mask_96)
    pos_96 = np.where(np.isfinite(z60_96) & (np.abs(z60_96) >= 2.0), -np.sign(z60_96), 0.0)
    _, _, st_h1_96 = evaluate_rule(simulate_positions(pos_96, 60), fwd60_h1, c_desk_h1, window_arr)

    pre_mdp2 = np.array([d <= dt.date(2015, 11, 19) for d in days], dtype=bool)
    ok_h1 = (taken_h1 != 0.0) & np.isfinite(nt_h1)
    mdp2_split = {
        "pre_mdp2_dev": summarize_window(
            dn_h1[dev_m & pre_mdp2], nt_h1[dev_m & pre_mdp2][ok_h1[dev_m & pre_mdp2]]
        ),
        "post_mdp2_dev": summarize_window(
            dn_h1[dev_m & (~pre_mdp2)], nt_h1[dev_m & (~pre_mdp2)][ok_h1[dev_m & (~pre_mdp2)]]
        ),
    }

    h1_out = {
        "desk": st_h1_desk,
        "gross": st_h1_gross,
        "stress_1_tick": st_h1_stress,
        "dropped_missing_entry_bars": dropped_h1_entries,
        "concentration": {
            "development": concentration_stats(
                dn_h1[dev_m], [d for d, f in zip(days, dev_m, strict=True) if f]
            ),
            "validation": concentration_stats(
                dn_h1[val_m], [d for d, f in zip(days, val_m, strict=True) if f]
            ),
        },
        "by_year": by_year_stats(dn_h1, dg_h1, taken_h1, nt_h1, days),
        "sensitivities": {
            "non_blocking_missing_entry": st_h1_nb,
            "excluding_degraded_days": st_h1_exdeg,
            "start_clock_0836": st_h1_96,
            "mdp2_split_dev": mdp2_split,
            "delay_decay": compute_delay_decay(grids, legs_h1, taken_h1, 60, c_desk_h1, window_arr),
        },
    }

    # Placebo
    placebo_out = run_placebo(z60_h1, decision_mask, fwd60_h1, c_desk_h1, c_stress_h1, window_arr)

    # Pre-registered 252-cell secondary family + 5 conditioners = 257 tests
    past_pre = {(r, lb): leg_past_bp(grids[r], lb) for r in CORE_ROOTS for lb in (15, 60, 180)}
    fwd_pre = {(r, h): leg_forward_bp(grids[r], h) for r in CORE_ROOTS for h in (15, 60, "to_1500")}

    fam_cells: list[dict[str, Any]] = []
    p_family: list[float] = []
    pre_dev_srs: list[float] = []
    pre_dev_series: dict[str, FloatArr] = {}
    cell_taken_fwd: dict[str, tuple[tuple[tuple[str, float], ...], FloatArr, FloatArr]] = {}

    for sname, legs in PRE_STRUCTURES.items():
        c_desk = structure_desk_cost_bp(legs, costs, SIZE_K)
        assert c_desk is not None
        c_stress = sum(abs(w) * grids[r].stress_bp for r, w in legs)
        for lb in (15, 60, 180):
            m_lb = sum(w * past_pre[(r, lb)] for r, w in legs)
            z_lb, _ = z_score_pooled(m_lb, decision_mask)
            for h in (15, 60, "to_1500"):
                fwd = sum(w * fwd_pre[(r, h)] for r, w in legs)
                for thr in (1.5, 2.5):
                    for d_name, sgn in (("fade", -1.0), ("follow", 1.0)):
                        pos = np.where(
                            np.isfinite(z_lb) & (np.abs(z_lb) >= thr), sgn * np.sign(z_lb), 0.0
                        )
                        taken = simulate_positions(pos, h)
                        dn, _, st_d = evaluate_rule(taken, fwd, c_desk, window_arr)
                        _, _, st_g = evaluate_rule(taken, fwd, 0.0, window_arr, is_gross=True)
                        _, _, st_s = evaluate_rule(taken, fwd, c_stress, window_arr)

                        cid = f"{sname}|L{lb}|h{h}|z{thr}|{d_name}"
                        t_dev = float(st_d["development"]["nw_t"])
                        p_family.append(
                            float(stats.norm.sf(t_dev)) if math.isfinite(t_dev) else 1.0
                        )
                        v_dev = dn[dev_m]
                        sd_v = float(np.std(v_dev, ddof=1))
                        sr_obs = float(np.mean(v_dev)) / sd_v if sd_v > 0.0 else 0.0
                        pre_dev_srs.append(sr_obs)
                        pre_dev_series[cid] = v_dev

                        dev_full = {
                            **st_d["development"],
                            "daily_gross_bp": float(st_g["development"]["daily_gross_bp"]),
                            "mean_gross_per_trade_bp": float(
                                st_g["development"]["mean_gross_per_trade_bp"]
                            ),
                            "gross_nw_t": float(st_g["development"]["nw_t"]),
                            "stress_daily_net_bp": float(st_s["development"]["daily_net_bp"]),
                            "stress_nw_t": float(st_s["development"]["nw_t"]),
                        }
                        val_full = {
                            **st_d["validation"],
                            "daily_gross_bp": float(st_g["validation"]["daily_gross_bp"]),
                            "mean_gross_per_trade_bp": float(
                                st_g["validation"]["mean_gross_per_trade_bp"]
                            ),
                            "gross_nw_t": float(st_g["validation"]["nw_t"]),
                            "stress_daily_net_bp": float(st_s["validation"]["daily_net_bp"]),
                            "stress_nw_t": float(st_s["validation"]["nw_t"]),
                        }
                        cell_rec = {
                            "cell": cid,
                            "structure": sname,
                            "L": lb,
                            "h": h,
                            "threshold": thr,
                            "direction": d_name,
                            "development": dev_full,
                            "validation": val_full,
                        }
                        fam_cells.append(cell_rec)
                        if (
                            dev_full["daily_net_bp"] > 0.0 and val_full["daily_net_bp"] > 0.0
                        ) or cid in (
                            "5s10s30s|L15|h15|z1.5|fade",
                            "5s10s30s|L15|h15|z2.5|fade",
                            "2s10s|L15|hto_1500|z2.5|fade",
                            "5s30s|L60|hto_1500|z2.5|follow",
                        ):
                            cell_taken_fwd[cid] = (legs, taken, fwd)

    # 5 H1 conditioners + joint 257-test Holm
    conds = run_conditioners(dn_h1, taken_h1, nt_h1, sd60_h1, window_arr, cal)
    p_conds = [
        float(c["p_two_sided"]) if math.isfinite(float(c["p_two_sided"])) else 1.0
        for c in conds.values()
    ]
    adj_257 = holm(p_family + p_conds)
    for cell_rec, hp in zip(fam_cells, adj_257[: len(fam_cells)], strict=True):
        cell_rec["holm_p"] = hp
    for c_rec, hp in zip(conds.values(), adj_257[len(fam_cells) :], strict=True):
        c_rec["holm_p"] = hp

    best_idx = int(
        np.argmax(
            [
                float(c["development"]["sharpe_annual"])
                if math.isfinite(float(c["development"]["sharpe_annual"]))
                else -999.0
                for c in fam_cells
            ]
        )
    )
    best_cell = fam_cells[best_idx]
    best_v = pre_dev_series[str(best_cell["cell"])]
    var_sr_pre = float(np.nanvar(np.array(pre_dev_srs, dtype=np.float64), ddof=1))
    dsr_252 = deflated_sharpe(
        pre_dev_srs[best_idx],
        len(best_v),
        len(fam_cells),
        float(stats.skew(best_v)),
        float(stats.kurtosis(best_v, fisher=False)),
        var_sr_pre,
    )
    dsr_257 = deflated_sharpe(
        pre_dev_srs[best_idx],
        len(best_v),
        len(adj_257),
        float(stats.skew(best_v)),
        float(stats.kurtosis(best_v, fisher=False)),
        var_sr_pre,
    )

    pos_dev = [c for c in fam_cells if float(c["development"]["daily_net_bp"]) > 0.0]
    pos_both = [c for c in pos_dev if float(c["validation"]["daily_net_bp"]) > 0.0]
    desk_view_out = compute_desk_view(pos_both, cell_taken_fwd, costs, window_arr)

    # Delay decay on key family cells to separate microstructure bounce vs multi-hour reversion
    family_delay_checks = {}
    for cid in (
        "5s10s30s|L15|h15|z1.5|fade",
        "5s10s30s|L15|h15|z2.5|fade",
        "2s10s|L15|hto_1500|z2.5|fade",
        "5s30s|L60|hto_1500|z2.5|follow",
    ):
        legs_c, taken_c, _ = cell_taken_fwd[cid]
        c_bp_c = structure_desk_cost_bp(legs_c, costs, SIZE_K)
        assert c_bp_c is not None
        h_raw = cid.split("|")[2][1:]
        h_c: int | str = h_raw if h_raw == "to_1500" else int(h_raw)
        family_delay_checks[cid] = compute_delay_decay(
            grids, legs_c, taken_c, h_c, c_bp_c, window_arr
        )

    # Kill criteria
    d_dev, d_val = st_h1_desk["development"], st_h1_desk["validation"]
    k1_fires = bool(float(d_dev["daily_net_bp"]) <= 0.0 or not float(d_dev["nw_t"]) >= 2.0)
    k2_fires = bool(float(d_val["daily_net_bp"]) <= 0.0)
    kills = {
        "1_development": {
            "fires": k1_fires,
            "verdict": "reject" if k1_fires else "passes",
            "evidence": (
                f"daily net {float(d_dev['daily_net_bp']):+.4f} bp, "
                f"NW t {float(d_dev['nw_t']):+.2f} (< 2.0)"
            ),
        },
        "2_validation": {
            "fires": k2_fires,
            "verdict": "reject" if k2_fires else "passes",
            "evidence": (
                f"daily net {float(d_val['daily_net_bp']):+.4f} bp, "
                f"NW t {float(d_val['nw_t']):+.2f}"
            ),
        },
        "overall_verdict": "reject" if (k1_fires or k2_fires) else "proceed_to_holdout",
    }

    # Exploratory search (strictly selected on development, then validated once)
    exploratory_out, exp_series = run_exploratory(
        grids, costs, decision_mask, cal, window_arr, days, pre_dev_srs
    )
    make_figure(days, dn_h1, dg_h1, fam_cells, exp_series)

    n_total_variants = (
        1 + 1 + len(fam_cells) + len(conds) + int(exploratory_out["n_exploratory_variants"])
    )
    results = {
        "study": "CRV-1",
        "researcher": "gemini",
        "size_k_dv01": SIZE_K,
        "data_audit": data_audit,
        "causal_selfcheck": selfcheck,
        "h1": h1_out,
        "placebo": placebo_out,
        "family": {
            "n_cells": len(fam_cells),
            "n_tests_holm": len(adj_257),
            "n_positive_dev": len(pos_dev),
            "n_positive_dev_and_val": len(pos_both),
            "best_cell_dev": best_cell,
            "var_daily_sharpe_dev": var_sr_pre,
            "deflated_sharpe_252": dsr_252,
            "deflated_sharpe_257": dsr_257,
            "delay_decay_checks": family_delay_checks,
            "cells": fam_cells,
        },
        "conditioners": conds,
        "kill_criteria": kills,
        "desk_view": desk_view_out,
        "exploratory": exploratory_out,
        "n_variants_evaluated": n_total_variants,
    }

    (HERE / "results.json").write_text(
        json.dumps(sanitize_json(results), indent=1, allow_nan=False) + "\n"
    )

    # Compact console summary (no cost parameters or raw prices)
    summary_print = {
        "causal_selfcheck": selfcheck,
        "h1_desk": st_h1_desk,
        "h1_gross": st_h1_gross,
        "h1_stress": st_h1_stress,
        "kills": kills,
        "family_pos_dev": len(pos_dev),
        "family_pos_dev_val": len(pos_both),
        "family_best": {
            "cell": best_cell["cell"],
            "dev": best_cell["development"],
            "val": best_cell["validation"],
            "holm_p": best_cell["holm_p"],
            "dsr_252": dsr_252,
        },
        "exploratory_best_single": {
            "spec": exploratory_out["best_single_dev"]["spec"],
            "desk": exploratory_out["best_single_dev"]["desk"],
            "dsr": exploratory_out["best_single_dev"]["deflated_sharpe_all_trials"],
        },
        "exploratory_best_single_3k": {
            "spec": exploratory_out["best_single_3k_dev"]["spec"],
            "desk": exploratory_out["best_single_3k_dev"]["desk"],
            "dsr": exploratory_out["best_single_3k_dev"]["deflated_sharpe_all_trials"],
        },
        "exploratory_best_portfolio": {
            "portfolio": exploratory_out["best_portfolio_dev"]["portfolio"],
            "z_mode": exploratory_out["best_portfolio_dev"]["z_mode"],
            "clock_filter": exploratory_out["best_portfolio_dev"]["clock_filter"],
            "threshold": exploratory_out["best_portfolio_dev"]["threshold"],
            "sizing": exploratory_out["best_portfolio_dev"]["sizing"],
            "size_k": exploratory_out["best_portfolio_dev"]["size_k_per_leg"],
            "desk": exploratory_out["best_portfolio_dev"]["desk"],
            "dsr": exploratory_out["best_portfolio_dev"]["deflated_sharpe_all_trials"],
        },
        "exploratory_best_portfolio_3k": {
            "portfolio": exploratory_out["best_portfolio_3k_dev"]["portfolio"],
            "z_mode": exploratory_out["best_portfolio_3k_dev"]["z_mode"],
            "clock_filter": exploratory_out["best_portfolio_3k_dev"]["clock_filter"],
            "threshold": exploratory_out["best_portfolio_3k_dev"]["threshold"],
            "sizing": exploratory_out["best_portfolio_3k_dev"]["sizing"],
            "size_k": exploratory_out["best_portfolio_3k_dev"]["size_k_per_leg"],
            "desk": exploratory_out["best_portfolio_3k_dev"]["desk"],
            "dsr": exploratory_out["best_portfolio_3k_dev"]["deflated_sharpe_all_trials"],
        },
        "n_variants_evaluated": n_total_variants,
    }
    print(json.dumps(summary_print, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
