#!/usr/bin/env python3
"""CRV-1 study (Gemini, Round 2): intraday curve and butterfly mean reversion.

Usage: ``.venv/bin/python research/signals/CRV-1/gemini/study.py``

Reads only the SEAS-1/CRV-1 study extract (``ustalpha.studies.crv1``; nothing from
2023-01-01 on) and the public event calendars under ``configs/``. Implements:

1. Pre-registered trading days, contract selection (front, or second from the front's
   first notice day), dense 07:00-15:59 New York minute grids, and data-quality audit.
2. Part A (Conventions C1-C4 on H1): 2s10s, L=60, h=60, |z|>=2, fade at desk cost
   (USD 3k DV01/leg) and 1-tick + USD 2.50 stress, with C1 scheduled-FOMC exclusion
   sensitivity, C2 +1m delayed-entry bounce check beside every headline, C3 leg-level
   size-dependent desk cost and stress, C4 joint 257-test Holm and full-trial deflated
   Sharpe, concentration, by-year, placebo, and causal self-check.
3. Pre-registered 257-test secondary family (252 strategy cells + 5 H1 conditioners),
   desk view, and Round 1 counted exploratory search (3,106 variants, dev-selected).
4. Part B (CRV-1b follow-up): 20 pre-declared variants spanning PCA curvature, OLS-hedged
   flies, beta-hedged long-end curve, L=180 leads, overnight to_next15 holds, event
   filters (FOMC, 08:30 BLS, leg-tenor nominal auctions), vol-floor normalization,
   explicit +1m entry, and diversified curvature portfolios; development-only selection
   rule, full dev/val/stress/bounce/concentration diagnostics, and Amendment-2 gate check.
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
AUCTION_TERMS_BY_ROOT: dict[str, tuple[str, ...]] = {
    "ZT": ("2-Year",),
    "ZF": ("5-Year",),
    "ZN": ("10-Year",),
    "TN": ("10-Year",),
    "ZB": ("20-Year", "30-Year"),
    "UB": ("30-Year",),
}
CRV1B_SELECTION_RULE = (
    "Among declared variants with dev trades_per_day >= 0.15 and "
    "+1m delayed-entry dev NW t >= 0.75 * base dev NW t (and base dev NW t > 0), "
    "select the variant with the highest development desk-net daily NW t."
)
CRV1B_VARIANTS: tuple[str, ...] = (
    "V01|PC3_curv|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=1.5|fade|unit|1.5k|delay0",
    "V02|PC3_curv|mday|sd_max20_126|08:35-14:00|ex_fomc_bls|to_1500|thr=2.0|fade|unit|1.5k|delay0",
    "V03|OLS_2s5s10s|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|1.25k|delay0",
    "V04|OLS_5s10s30s_UB|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|1.25k|delay0",
    "V05|BH_ZB_UB|mday|sd20|08:35-13:00|ex_fomc_bls|to_1500|thr=2.0|fade|unit|1.5k|delay0",
    "V06|2s5s10s|L180|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|1.0k|delay0",
    "V07|5s30s|L180|sd20|08:35-14:00|ex_fomc_bls|h=60|thr=2.5|fade|unit|1.0k|delay0",
    "V08|2s5s|L180|sd20|08:35-14:00|ex_fomc_bls|h=60|thr=2.5|fade|unit|1.0k|delay0",
    "V09|PC3_curv|mday|sd20|12:00-14:55|ex_fomc_bls|to_next15|thr=2.0|fade|unit|1.5k|delay0",
    "V10|Port3_OLS_Curv|mday|sd20|12:00-14:55|ex_fomc_bls|to_next15|thr=2.0|fade|unit|1.0k|delay0",
    "V11|Port3_OLS_Curv|mday|sd_max20_126|08:35-14:55|ex_fomc_bls_auc|to_next15|thr=2.5|fade|unit|1.0k|delay0",
    "V12|Port3_OLS_Curv|mday|sd20|08:35-14:00|ex_fomc|to_1500|thr=2.0|fade|unit|1.0k|delay0",
    "V13|Port3_OLS_Curv|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.0|fade|unit|1.0k|delay0",
    "V14|Port3_OLS_Curv|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|1.0k|delay0",
    "V15|Port3_OLS_Curv|mday|sd20|08:35-14:00|ex_fomc_bls_auc|to_1500|thr=2.5|fade|unit|1.0k|delay0",
    "V16|Port3_OLS_Curv|mday|sd_max20_126|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|scaled_1.5|1.0k|delay0",
    "V17|Port4_FullCurv|mday|sd_max20_126|08:35-14:00|ex_fomc_bls|to_1500|thr=2.0|fade|unit|1.0k|delay0",
    "V18|Port3_CurvRV|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|1.0k|delay0",
    "V19|Port3_CurvRV|mday|sd_max20_126|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|scaled_1.5|1.0k|delay0",
    "V20|Port3_OLS_Curv|mday|sd20|08:35-14:00|ex_fomc_bls|to_1500|thr=2.5|fade|unit|1.0k|delay1",
)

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


def z_score_pooled_volfloor(signal: FloatArr, decision_mask: BoolArr) -> tuple[FloatArr, FloatArr]:
    """Divide masked signal by causal max(20d, 126d) pooled decision-clock std."""
    m_dec = np.where(decision_mask, signal, np.nan)
    sd20 = rolling_pooled_sd(m_dec, lookback_days=20, min_days=10)
    sd126 = rolling_pooled_sd(m_dec, lookback_days=126, min_days=20)
    sd_eff = np.where(np.isfinite(sd126), np.maximum(sd20, sd126), sd20)
    return m_dec / sd_eff[:, None], sd_eff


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


def simulate_positions_strict(pos: FloatArr, horizon: int | str) -> FloatArr:
    """Enforce strict non-overlap including across days for ``to_next15``."""
    if horizon != "to_next15":
        return simulate_positions(pos, horizon)
    taken = np.zeros_like(pos)
    n_days = pos.shape[0]
    skip_next = False
    for i in range(n_days):
        if skip_next:
            skip_next = False
            continue
        ks = np.flatnonzero(pos[i])
        if ks.size > 0:
            k0 = int(ks[0])
            taken[i, k0] = pos[i, k0]
            skip_next = True
    return taken


def causal_ols_fly_weights(
    grids: dict[str, RootGrid],
    rs: str,
    rb: str,
    rl: str,
    *,
    lookback: int = 60,
    min_obs: int = 30,
) -> FloatArr:
    """Causal rolling OLS-hedged fly weights ``[-2*b_s, +2.0, -2*b_l]`` using days ``< i``."""
    ys = grids[rs].daily_ret_bp
    yb = grids[rb].daily_ret_bp
    yl = grids[rl].daily_ret_bp
    n_days = len(yb)
    w = np.full((n_days, 3), np.nan, dtype=np.float64)
    for i in range(min_obs, n_days):
        lo = max(0, i - lookback)
        xs = ys[lo:i]
        xl = yl[lo:i]
        yv = yb[lo:i]
        ok = np.isfinite(xs) & np.isfinite(xl) & np.isfinite(yv)
        if int(ok.sum()) < min_obs:
            continue
        x_mat = np.column_stack([np.ones(int(ok.sum()), dtype=np.float64), xs[ok], xl[ok]])
        coef = np.linalg.lstsq(x_mat, yv[ok], rcond=None)[0]
        b_s = float(np.clip(coef[1], 0.15, 1.20))
        b_l = float(np.clip(coef[2], 0.15, 1.20))
        w[i] = (-2.0 * b_s, 2.0, -2.0 * b_l)
    return w


def causal_beta_curve_weights(
    grids: dict[str, RootGrid],
    r_short: str,
    r_long: str,
    lookback: int = 60,
    min_obs: int = 30,
) -> FloatArr:
    """Causal rolling beta-hedged curve weights ``[-2b/(1+b), +2/(1+b)]`` using days ``< i``."""
    s1 = pd.Series(grids[r_short].daily_ret_bp)
    s2 = pd.Series(grids[r_long].daily_ret_bp)
    beta = (
        (
            s2.rolling(lookback, min_periods=min_obs).cov(s1)
            / s1.rolling(lookback, min_periods=min_obs).var()
        )
        .shift(1)
        .clip(0.35, 2.0)
        .to_numpy(dtype=np.float64)
    )
    w = np.full((len(beta), 2), np.nan, dtype=np.float64)
    ok = np.isfinite(beta)
    w[ok, 0] = -2.0 * beta[ok] / (1.0 + beta[ok])
    w[ok, 1] = 2.0 / (1.0 + beta[ok])
    return w


def causal_pc3_weights(
    grids: dict[str, RootGrid],
    lookback: int = 60,
    min_obs: int = 30,
) -> FloatArr:
    """Causal rolling 3rd PC (curvature) across CORE_ROOTS, L1 norm 2.0, using days ``< i``."""
    r_mat = np.column_stack([grids[r].daily_ret_bp for r in CORE_ROOTS])
    n_days = len(r_mat)
    anchor = np.array([-1.0, 0.5, 1.0, 0.5, -1.0], dtype=np.float64)
    w = np.full((n_days, len(CORE_ROOTS)), np.nan, dtype=np.float64)
    for i in range(min_obs, n_days):
        lo = max(0, i - lookback)
        sub = r_mat[lo:i]
        ok = np.all(np.isfinite(sub), axis=1)
        if int(ok.sum()) < min_obs:
            continue
        _, vecs = np.linalg.eigh(np.cov(sub[ok].T))
        vec = vecs[:, 2].copy()
        if float(np.dot(vec, anchor)) < 0.0:
            vec = -vec
        l1 = float(np.sum(np.abs(vec)))
        if l1 > 0.0:
            w[i] = vec / l1 * 2.0
    return w


def exact_dynamic_cost_and_stress(  # noqa: PLR0917
    roots_m: tuple[str, ...],
    weights_m: FloatArr,
    taken: FloatArr,
    size_k: float,
    costs: dict[str, desk_cost.DeskCost],
    grids: dict[str, RootGrid],
    delay: int = 0,
) -> tuple[FloatArr, FloatArr]:
    """Exact per-trade desk cost and 1-tick stress (bp per ``size_k`` unit) for dynamic weights."""
    desk_c = np.zeros_like(taken)
    stress_c = np.zeros_like(taken)
    rows, cols = np.nonzero(taken)
    if rows.size == 0:
        return desk_c, stress_c
    ap = np.abs(taken[rows, cols])
    d_tot = np.zeros(rows.size, dtype=np.float64)
    s_tot = np.zeros(rows.size, dtype=np.float64)
    col_e = cols + delay
    in_b = col_e < N_MIN
    col_safe = np.where(in_b, col_e, 0)
    for j, root in enumerate(roots_m):
        wj = np.abs(weights_m[rows, j])
        model = costs[root]
        ord_k = wj * ap * size_k
        # Validate every non-NaN order strictly against the cost model's fitted range.
        fin = np.isfinite(ord_k)
        if fin.any():
            max_ord = float(np.max(ord_k[fin]))
            _ = model.order_cost_bp(max_ord, extrapolate=False)
        c_ord = np.where(fin, np.maximum(model.c1_bp + model.c2_bp_per_k * ord_k, 0.0), np.nan)
        d_tot += wj * ap * 2.0 * c_ord
        s_leg = np.where(in_b, grids[root].stress_bp[rows, col_safe], np.nan)
        s_tot += wj * ap * s_leg
    desk_c[rows, cols] = d_tot
    stress_c[rows, cols] = s_tot
    return desk_c, stress_c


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


def run_causal_selfcheck(  # noqa: PLR0915
    grids: dict[str, RootGrid],
    decision_mask: BoolArr,
) -> dict[str, bool]:
    """Verify corrupting bars from decision clock k onward leaves decisions unchanged."""
    zt, zn = grids["ZT"], grids["ZN"]
    m60 = leg_past_bp(zn, 60) - leg_past_bp(zt, 60)
    z60, sd60 = z_score_pooled(m60, decision_mask)
    pos_h1 = np.where(np.isfinite(z60) & (np.abs(z60) >= 2.0), -np.sign(z60), 0.0)
    taken_h1 = simulate_positions(pos_h1, 60)

    # Exploratory mday + z_tod on 5s10s30s_UB
    zf, ub = grids["ZF"], grids["UB"]
    mday_fly = 2.0 * leg_day_move_bp(zn) - leg_day_move_bp(zf) - leg_day_move_bp(ub)
    ztod_fly = z_score_tod(mday_fly, decision_mask)

    # CRV-1b dynamic weights (OLS fly, beta curve, PC3), vol-floor z, strict to_next15
    w_ols_base = causal_ols_fly_weights(grids, "ZT", "ZF", "ZN")
    w_bh_base = causal_beta_curve_weights(grids, "ZB", "UB")
    w_pc3_base = causal_pc3_weights(grids)
    m_ols_base = (
        w_ols_base[:, 0:1] * leg_day_move_bp(zt)
        + w_ols_base[:, 1:2] * leg_day_move_bp(zf)
        + w_ols_base[:, 2:3] * leg_day_move_bp(zn)
    )
    z_vf_base, sd_vf_base = z_score_pooled_volfloor(m_ols_base, decision_mask)
    pos_vf_base = np.where(
        np.isfinite(z_vf_base) & (np.abs(z_vf_base) >= 2.0), -np.sign(z_vf_base), 0.0
    )
    taken_nxt_base = simulate_positions_strict(pos_vf_base, "to_next15")

    ok_h1 = True
    ok_exp = True
    ok_crv1b = True
    for d_idx, k_cut in ((250, 95), (750, 210), (1500, 360), (2500, 470)):
        # Corrupt every bar at >= k_cut on day d_idx AND every bar on all future days > d_idx
        corrupted: dict[str, RootGrid] = {}
        for r in CORE_ROOTS:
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
            dret2 = g.daily_ret_bp.copy()
            dret2[d_idx:] = 999.0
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
                daily_ret_bp=dret2,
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

        w_ols_b = causal_ols_fly_weights(corrupted, "ZT", "ZF", "ZN")
        w_bh_b = causal_beta_curve_weights(corrupted, "ZB", "UB")
        w_pc3_b = causal_pc3_weights(corrupted)
        m_ols_b = (
            w_ols_b[:, 0:1] * leg_day_move_bp(corrupted["ZT"])
            + w_ols_b[:, 1:2] * leg_day_move_bp(corrupted["ZF"])
            + w_ols_b[:, 2:3] * leg_day_move_bp(corrupted["ZN"])
        )
        z_vf_b, sd_vf_b = z_score_pooled_volfloor(m_ols_b, decision_mask)
        pos_vf_b = np.where(np.isfinite(z_vf_b) & (np.abs(z_vf_b) >= 2.0), -np.sign(z_vf_b), 0.0)
        taken_nxt_b = simulate_positions_strict(pos_vf_b, "to_next15")
        ok_crv1b &= bool(np.allclose(w_ols_b[d_idx], w_ols_base[d_idx], equal_nan=True))
        ok_crv1b &= bool(np.allclose(w_bh_b[d_idx], w_bh_base[d_idx], equal_nan=True))
        ok_crv1b &= bool(np.allclose(w_pc3_b[d_idx], w_pc3_base[d_idx], equal_nan=True))
        ok_crv1b &= bool(np.isclose(sd_vf_b[d_idx], sd_vf_base[d_idx], equal_nan=True))
        ok_crv1b &= bool(np.isclose(z_vf_b[d_idx, k_cut], z_vf_base[d_idx, k_cut], equal_nan=True))
        ok_crv1b &= bool(taken_nxt_b[d_idx, k_cut] == taken_nxt_base[d_idx, k_cut])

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
        "crv1b_ols_pca_volfloor_strict_unchanged": ok_crv1b,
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
    auc_root_masks: dict[str, BoolArr] = {}
    for root, terms in AUCTION_TERMS_BY_ROOT.items():
        r_dates = set(auc_nom.loc[auc_nom["original_security_term"].isin(terms), "auction_date"])
        auc_root_masks[f"auc_{root}"] = np.array([d in r_dates for d in days], dtype=bool)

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
        **auc_root_masks,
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
    """Max-P&L size and annual Sharpe across USD 1k-5k DV01/leg for positive dev+val cells."""
    out: dict[str, dict[str, Any]] = {}
    for cell_rec in positive_cells:
        cid = str(cell_rec["cell"])
        legs, taken, fwd = cell_taken_fwd[cid]
        g_per_tr = float(cell_rec["development"]["mean_gross_per_trade_bp"])
        tr_per_day = float(cell_rec["development"]["trades_per_day"])
        k_star, usd_tr = structure_max_pnl_size(legs, costs, g_per_tr)

        sr_dev: dict[str, float] = {}
        sr_val: dict[str, float] = {}
        usd_day_dev: dict[str, float] = {}
        for k_int in range(1, 6):
            c_bp = structure_desk_cost_bp(legs, costs, float(k_int))
            assert c_bp is not None
            key = f"{k_int}k"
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
) -> tuple[dict[str, Any], dict[str, FloatArr], list[float]]:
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
        trial_srs,
    )


def _crv1b_window_block(  # noqa: PLR0917
    day_net_bp: FloatArr,
    day_gross_bp: FloatArr,
    day_stress_bp: FloatArr,
    trades_net_bp: FloatArr,
    trades_gross_bp: FloatArr,
    size_k: float,
    delay1_stats: dict[str, float | int] | None = None,
) -> dict[str, Any]:
    """Build exact schema required for round2_followup development/validation blocks."""
    n_days = len(day_net_bp)
    n_trades = len(trades_net_bp)
    mean_day = float(np.mean(day_net_bp)) if n_days > 0 else math.nan
    sd_day = float(np.std(day_net_bp, ddof=1)) if n_days > 1 else math.nan
    sr_ann = (
        mean_day / sd_day * math.sqrt(252.0)
        if (math.isfinite(sd_day) and sd_day > 0.0)
        else math.nan
    )
    mean_tr = float(np.mean(trades_net_bp)) if n_trades > 0 else math.nan
    hit = float(np.mean(trades_net_bp > 0.0)) if n_trades > 0 else math.nan
    mean_g = float(np.mean(day_gross_bp)) if n_days > 0 else math.nan
    sd_g = float(np.std(day_gross_bp, ddof=1)) if n_days > 1 else math.nan
    sr_g = mean_g / sd_g * math.sqrt(252.0) if (math.isfinite(sd_g) and sd_g > 0.0) else math.nan
    mean_g_tr = float(np.mean(trades_gross_bp)) if len(trades_gross_bp) > 0 else math.nan
    mean_s = float(np.mean(day_stress_bp)) if n_days > 0 else math.nan
    out: dict[str, Any] = {
        "n_days": n_days,
        "n_trades": n_trades,
        "trades_per_day": n_trades / n_days if n_days else math.nan,
        "mean_net_per_trade_bp": mean_tr,
        "daily_net_bp": mean_day,
        "nw_t": nw_t(day_net_bp),
        "sharpe_annual": sr_ann,
        "usd_per_day": mean_day * 1000.0 * size_k,
        "stress_daily_net_bp": mean_s,
        "stress_nw_t": nw_t(day_stress_bp),
        "stress_usd_per_day": mean_s * 1000.0 * size_k,
        "hit_rate": hit,
        "daily_gross_bp": mean_g,
        "mean_gross_per_trade_bp": mean_g_tr,
        "gross_nw_t": nw_t(day_gross_bp),
        "gross_sharpe_annual": sr_g,
    }
    if delay1_stats is not None:
        out["delay_1m"] = delay1_stats
    return out


def run_crv1b(  # noqa: PLR0915, PLR0917
    grids: dict[str, RootGrid],
    costs: dict[str, desk_cost.DeskCost],
    decision_mask: BoolArr,
    cal: dict[str, BoolArr],
    window_arr: npt.NDArray[np.object_],
    days: list[dt.date],
    all_prior_dev_srs: list[float],
) -> tuple[dict[str, Any], dict[str, FloatArr], list[dict[str, Any]]]:
    """Evaluate the 20 pre-declared CRV-1b variants, select on development only, then validate."""
    n_days = len(days)
    dev_m = window_arr == "development"
    val_m = window_arr == "validation"
    dev_days = [d for d, f in zip(days, dev_m, strict=True) if f]
    val_days = [d for d, f in zip(days, val_m, strict=True) if f]

    # Precompute causal leg signals and forward returns for all core roots
    leg_sig_cache: dict[tuple[str, str], FloatArr] = {}
    leg_fwd_cache: dict[tuple[str, int | str, int], FloatArr] = {}
    for r in CORE_ROOTS:
        leg_sig_cache[(r, "mday")] = leg_day_move_bp(grids[r])
        leg_sig_cache[(r, "L180")] = leg_past_bp(grids[r], 180)
        for h in (60, "to_1500", "to_next15"):
            for dly in (0, 1, 2):
                leg_fwd_cache[(r, h, dly)] = leg_forward_bp(grids[r], h, delay=dly)

    # Precompute causal rolling weight matrices and fixed weight matrices
    def fixed_w(legs: tuple[tuple[str, float], ...]) -> tuple[tuple[str, ...], FloatArr]:
        roots_m = tuple(r for r, _ in legs)
        w_row = np.array([w for _, w in legs], dtype=np.float64)
        return roots_m, np.broadcast_to(w_row, (n_days, len(legs))).copy()

    struct_weights: dict[str, tuple[tuple[str, ...], FloatArr]] = {
        "PC3_curv": (CORE_ROOTS, causal_pc3_weights(grids)),
        "OLS_2s5s10s": (("ZT", "ZF", "ZN"), causal_ols_fly_weights(grids, "ZT", "ZF", "ZN")),
        "OLS_5s10s30s_UB": (
            ("ZF", "ZN", "UB"),
            causal_ols_fly_weights(grids, "ZF", "ZN", "UB"),
        ),
        "OLS_10s20s30s": (("ZN", "ZB", "UB"), causal_ols_fly_weights(grids, "ZN", "ZB", "UB")),
        "BH_ZB_UB": (("ZB", "UB"), causal_beta_curve_weights(grids, "ZB", "UB")),
        "2s5s10s": fixed_w(PRE_STRUCTURES["2s5s10s"]),
        "5s30s": fixed_w(PRE_STRUCTURES["5s30s"]),
        "2s5s": fixed_w(PRE_STRUCTURES["2s5s"]),
        "5s10s30s_UB": fixed_w(EXT_STRUCTURES["5s10s30s_UB"]),
        "ZB_UB": fixed_w(EXT_STRUCTURES["ZB_UB"]),
    }
    portfolios: dict[str, tuple[str, ...]] = {
        "Port3_OLS_Curv": ("OLS_2s5s10s", "OLS_5s10s30s_UB", "BH_ZB_UB"),
        "Port4_FullCurv": ("OLS_2s5s10s", "OLS_5s10s30s_UB", "OLS_10s20s30s", "PC3_curv"),
        "Port3_CurvRV": ("2s5s10s", "5s10s30s_UB", "ZB_UB"),
    }
    clock_bounds: dict[str, tuple[int, int]] = {
        "08:35-14:00": (95, 420),
        "08:35-13:00": (95, 360),
        "08:35-14:55": (95, 475),
        "12:00-14:55": (300, 475),
    }

    z_cache: dict[tuple[str, str, str], FloatArr] = {}

    def get_z(member: str, sig_name: str, z_mode: str) -> FloatArr:
        key = (member, sig_name, z_mode)
        if key not in z_cache:
            roots_m, w_m = struct_weights[member]
            sig = np.zeros((n_days, N_MIN), dtype=np.float64)
            for j, r in enumerate(roots_m):
                sig += w_m[:, j : j + 1] * leg_sig_cache[(r, sig_name)]
            z_arr, _ = (
                z_score_pooled(sig, decision_mask)
                if z_mode == "sd20"
                else z_score_pooled_volfloor(sig, decision_mask)
            )
            z_cache[key] = z_arr
        return z_cache[key]

    def eval_variant(spec_str: str) -> dict[str, Any]:  # noqa: PLR0915
        parts = spec_str.split("|")
        (
            vid,
            target,
            sig_name,
            z_mode,
            clk_win,
            ev_filter,
            h_tok,
            thr_tok,
            direction,
            sizing,
            sz_tok,
            dly_tok,
        ) = parts
        horizon: int | str = int(h_tok.split("=")[1]) if h_tok.startswith("h=") else h_tok
        thr = float(thr_tok.split("=")[1])
        sgn = -1.0 if direction == "fade" else 1.0
        size_k = float(sz_tok[:-1])
        base_delay = int(dly_tok.replace("delay", ""))
        k_lo, k_hi = clock_bounds[clk_win]
        members = portfolios.get(target, (target,))

        def run_at_delay(dly: int) -> dict[str, Any]:
            day_net = np.zeros(n_days, dtype=np.float64)
            day_gross = np.zeros(n_days, dtype=np.float64)
            day_stress = np.zeros(n_days, dtype=np.float64)
            tr_net_dev: list[FloatArr] = []
            tr_net_val: list[FloatArr] = []
            tr_gross_dev: list[FloatArr] = []
            tr_gross_val: list[FloatArr] = []
            tr_net_by_yr: dict[int, list[FloatArr]] = {y: [] for y in range(2010, 2023)}
            member_series: dict[str, FloatArr] = {}
            member_trades_dev: dict[str, int] = {}
            member_trades_val: dict[str, int] = {}
            years_arr = np.array([d.year for d in days])

            for m_name in members:
                roots_m, w_m = struct_weights[m_name]
                z_base = get_z(m_name, sig_name, z_mode)
                ev_mask = ~cal["fomc_scheduled"]
                if ev_filter in ("ex_fomc_bls", "ex_fomc_bls_auc"):
                    ev_mask = ev_mask & (~cal["release_0830"])
                if ev_filter == "ex_fomc_bls_auc":
                    auc_any_leg = np.zeros(n_days, dtype=bool)
                    for r in roots_m:
                        auc_any_leg |= cal[f"auc_{r}"]
                    ev_mask = ev_mask & (~auc_any_leg)

                z_use = np.where(ev_mask[:, None], z_base, np.nan)
                z_use[:, :k_lo] = np.nan
                z_use[:, k_hi + 1 :] = np.nan

                if sizing == "unit":
                    pos = np.where(
                        np.isfinite(z_use) & (np.abs(z_use) >= thr), sgn * np.sign(z_use), 0.0
                    )
                else:
                    cap = float(sizing.split("_")[1])
                    pos = np.where(
                        np.isfinite(z_use) & (np.abs(z_use) >= thr),
                        sgn * np.sign(z_use) * np.minimum(np.abs(z_use) / thr, cap),
                        0.0,
                    )

                taken = simulate_positions_strict(pos, horizon)
                fwd = np.zeros((n_days, N_MIN), dtype=np.float64)
                for j, r in enumerate(roots_m):
                    fwd += w_m[:, j : j + 1] * leg_fwd_cache[(r, horizon, dly)]
                desk_c, stress_c = exact_dynamic_cost_and_stress(
                    roots_m, w_m, taken, size_k, costs, grids, delay=dly
                )
                net_tr = taken * fwd - desk_c
                gr_tr = taken * fwd
                st_tr = taken * fwd - stress_c
                ok = (taken != 0.0) & np.isfinite(net_tr) & np.isfinite(st_tr)

                m_dn = np.where(ok, net_tr, 0.0).sum(axis=1)
                member_series[m_name] = m_dn
                member_trades_dev[m_name] = int(ok[dev_m].sum())
                member_trades_val[m_name] = int(ok[val_m].sum())

                day_net += m_dn
                day_gross += np.where(ok, gr_tr, 0.0).sum(axis=1)
                day_stress += np.where(ok, st_tr, 0.0).sum(axis=1)
                tr_net_dev.append(net_tr[dev_m][ok[dev_m]])
                tr_net_val.append(net_tr[val_m][ok[val_m]])
                tr_gross_dev.append(gr_tr[dev_m][ok[dev_m]])
                tr_gross_val.append(gr_tr[val_m][ok[val_m]])
                for yr, yr_list in tr_net_by_yr.items():
                    ym = years_arr == yr
                    yr_list.append(net_tr[ym][ok[ym]])

            return {
                "day_net": day_net,
                "day_gross": day_gross,
                "day_stress": day_stress,
                "tr_net_dev": np.concatenate(tr_net_dev) if tr_net_dev else np.array([]),
                "tr_net_val": np.concatenate(tr_net_val) if tr_net_val else np.array([]),
                "tr_gross_dev": np.concatenate(tr_gross_dev) if tr_gross_dev else np.array([]),
                "tr_gross_val": np.concatenate(tr_gross_val) if tr_gross_val else np.array([]),
                "tr_net_by_yr": {
                    yr: np.concatenate(arrs) if arrs else np.array([])
                    for yr, arrs in tr_net_by_yr.items()
                },
                "member_series": member_series,
                "member_trades_dev": member_trades_dev,
                "member_trades_val": member_trades_val,
            }

        base = run_at_delay(base_delay)
        dly1 = run_at_delay(base_delay + 1)
        dev_base_blk = _crv1b_window_block(
            base["day_net"][dev_m],
            base["day_gross"][dev_m],
            base["day_stress"][dev_m],
            base["tr_net_dev"],
            base["tr_gross_dev"],
            size_k,
        )
        dev_dly1_blk = _crv1b_window_block(
            dly1["day_net"][dev_m],
            dly1["day_gross"][dev_m],
            dly1["day_stress"][dev_m],
            dly1["tr_net_dev"],
            dly1["tr_gross_dev"],
            size_k,
        )
        return {
            "id": vid,
            "spec": spec_str,
            "target": target,
            "members": list(members),
            "size_k": size_k,
            "base_delay": base_delay,
            "base": base,
            "dly1": dly1,
            "dev_base": dev_base_blk,
            "dev_dly1": dev_dly1_blk,
        }

    evals = [eval_variant(s) for s in CRV1B_VARIANTS]

    # Collect daily Sharpes across the 20 declared variants (dev only) for C4 DSR
    crv1b_dev_srs: list[float] = []
    dev_summary_rows: list[dict[str, Any]] = []
    for ev in evals:
        v_dev = ev["base"]["day_net"][dev_m]
        sd_v = float(np.std(v_dev, ddof=1))
        sr_d = float(np.mean(v_dev)) / sd_v if sd_v > 0.0 else 0.0
        crv1b_dev_srs.append(sr_d)
        db = ev["dev_base"]
        dd1 = ev["dev_dly1"]
        qualifies = bool(
            float(db["trades_per_day"]) >= 0.15
            and float(db["nw_t"]) > 0.0
            and float(dd1["nw_t"]) >= 0.75 * float(db["nw_t"])
        )
        dev_summary_rows.append(
            {
                "id": ev["id"],
                "spec": ev["spec"],
                "size_k": ev["size_k"],
                "dev_n_trades": db["n_trades"],
                "dev_trades_per_day": db["trades_per_day"],
                "dev_daily_net_bp": db["daily_net_bp"],
                "dev_usd_per_day": db["usd_per_day"],
                "dev_nw_t": db["nw_t"],
                "dev_sharpe_annual": db["sharpe_annual"],
                "dev_stress_daily_net_bp": db["stress_daily_net_bp"],
                "dev_delay_1m_nw_t": dd1["nw_t"],
                "dev_delay_1m_sharpe_annual": dd1["sharpe_annual"],
                "qualifies_selection_rule": qualifies,
            }
        )

    # Select strictly on development using pre-declared rule
    qualifying = [
        ev
        for ev, row in zip(evals, dev_summary_rows, strict=True)
        if row["qualifies_selection_rule"]
    ]
    pool = qualifying if qualifying else evals
    winner = max(pool, key=lambda ev: float(ev["dev_base"]["nw_t"]))

    # Compute full development + validation diagnostics for the chosen CRV-1b winner
    w_base = winner["base"]
    w_dly1 = winner["dly1"]
    w_sz = float(winner["size_k"])

    dev_dly1_full = _crv1b_window_block(
        w_dly1["day_net"][dev_m],
        w_dly1["day_gross"][dev_m],
        w_dly1["day_stress"][dev_m],
        w_dly1["tr_net_dev"],
        w_dly1["tr_gross_dev"],
        w_sz,
    )
    val_dly1_full = _crv1b_window_block(
        w_dly1["day_net"][val_m],
        w_dly1["day_gross"][val_m],
        w_dly1["day_stress"][val_m],
        w_dly1["tr_net_val"],
        w_dly1["tr_gross_val"],
        w_sz,
    )
    dev_full = _crv1b_window_block(
        w_base["day_net"][dev_m],
        w_base["day_gross"][dev_m],
        w_base["day_stress"][dev_m],
        w_base["tr_net_dev"],
        w_base["tr_gross_dev"],
        w_sz,
        delay1_stats=dev_dly1_full,
    )
    val_full = _crv1b_window_block(
        w_base["day_net"][val_m],
        w_base["day_gross"][val_m],
        w_base["day_stress"][val_m],
        w_base["tr_net_val"],
        w_base["tr_gross_val"],
        w_sz,
        delay1_stats=val_dly1_full,
    )

    # Concentration in both bp and USD
    dn_w = w_base["day_net"]
    conc = {
        "development_bp": concentration_stats(dn_w[dev_m], dev_days, unit="bp"),
        "validation_bp": concentration_stats(dn_w[val_m], val_days, unit="bp"),
        "development_usd": concentration_stats(dn_w[dev_m] * 1000.0 * w_sz, dev_days, unit="usd"),
        "validation_usd": concentration_stats(dn_w[val_m] * 1000.0 * w_sz, val_days, unit="usd"),
    }

    # By-year breakdown
    years_arr = np.array([d.year for d in days])
    by_year: dict[str, dict[str, float | int]] = {}
    for yr in sorted(set(years_arr.tolist())):
        ym = years_arr == yr
        st_y = summarize_window(dn_w[ym], w_base["tr_net_by_yr"][yr], size_k=w_sz)
        st_y["daily_gross_bp"] = float(np.mean(w_base["day_gross"][ym]))
        st_y["stress_daily_net_bp"] = float(np.mean(w_base["day_stress"][ym]))
        by_year[str(yr)] = st_y

    # Member breakdown if portfolio
    member_breakdown: dict[str, Any] = {}
    mean_member_corr_dev: float | None = None
    if len(winner["members"]) > 1:
        for m_name in winner["members"]:
            ms = w_base["member_series"][m_name]
            sd_d = float(np.std(ms[dev_m], ddof=1))
            sd_v = float(np.std(ms[val_m], ddof=1))
            member_breakdown[m_name] = {
                "dev_trades": w_base["member_trades_dev"][m_name],
                "dev_daily_net_bp": float(np.mean(ms[dev_m])),
                "dev_usd_per_day": float(np.mean(ms[dev_m])) * 1000.0 * w_sz,
                "dev_nw_t": nw_t(ms[dev_m]),
                "dev_sharpe": float(np.mean(ms[dev_m])) / sd_d * math.sqrt(252.0)
                if sd_d > 0
                else math.nan,
                "val_trades": w_base["member_trades_val"][m_name],
                "val_daily_net_bp": float(np.mean(ms[val_m])),
                "val_usd_per_day": float(np.mean(ms[val_m])) * 1000.0 * w_sz,
                "val_nw_t": nw_t(ms[val_m]),
                "val_sharpe": float(np.mean(ms[val_m])) / sd_v * math.sqrt(252.0)
                if sd_v > 0
                else math.nan,
            }
        m_df = pd.DataFrame({m: w_base["member_series"][m][dev_m] for m in winner["members"]})
        cmat = m_df.corr().to_numpy()
        mean_member_corr_dev = float(cmat[np.triu_indices(len(winner["members"]), 1)].mean())

    # Deflated Sharpe (C4): within 20 declared variants AND across ALL R1+R2 trials searched
    win_dev_v = dn_w[dev_m]
    win_sr_obs = float(np.mean(win_dev_v) / np.std(win_dev_v, ddof=1))
    win_skew = float(stats.skew(win_dev_v))
    win_kurt = float(stats.kurtosis(win_dev_v, fisher=False))
    var_20 = float(np.nanvar(np.array(crv1b_dev_srs, dtype=np.float64), ddof=1))
    dsr_20 = deflated_sharpe(
        win_sr_obs, len(win_dev_v), len(CRV1B_VARIANTS), win_skew, win_kurt, var_20
    )

    cum_srs = list(all_prior_dev_srs) + crv1b_dev_srs
    var_cum = float(np.nanvar(np.array(cum_srs, dtype=np.float64), ddof=1))
    dsr_cum = deflated_sharpe(win_sr_obs, len(win_dev_v), len(cum_srs), win_skew, win_kurt, var_cum)

    passes_gate = bool(float(dev_full["nw_t"]) >= 2.5 and float(val_full["daily_net_bp"]) > 0.0)
    zn_ret = np.nan_to_num(grids["ZN"].daily_ret_bp)
    corr_zn_dev = float(np.corrcoef(dn_w[dev_m], zn_ret[dev_m])[0, 1])
    corr_zn_val = float(np.corrcoef(dn_w[val_m], zn_ret[val_m])[0, 1])

    why_desk = (
        f"Selected strictly on development ({winner['id']}: {winner['spec']}). "
        f"Dev desk-net: {dev_full['daily_net_bp']:+.4f} bp/d (${dev_full['usd_per_day']:+.0f}/d), "
        f"NW t={dev_full['nw_t']:+.2f}, Sharpe={dev_full['sharpe_annual']:+.2f} "
        f"(+1m delay Sharpe={dev_dly1_full['sharpe_annual']:+.2f}); "
        f"Val desk-net: {val_full['daily_net_bp']:+.4f} bp/d (${val_full['usd_per_day']:+.0f}/d), "
        f"NW t={val_full['nw_t']:+.2f}, Sharpe={val_full['sharpe_annual']:+.2f} "
        f"(+1m delay Sharpe={val_dly1_full['sharpe_annual']:+.2f}); "
        f"1-tick stress daily net: {dev_full['stress_daily_net_bp']:+.4f} bp dev / "
        f"{val_full['stress_daily_net_bp']:+.4f} bp val; ZN daily corr={corr_zn_dev:+.3f} dev / "
        f"{corr_zn_val:+.3f} val. "
        "Amendment-2 gate "
        f"{'PASSED' if passes_gate else 'FAILED'}; "
        "far below the desk's standalone Sharpe 2-3 and USD 3k/day hurdle under aggressive "
        "spread-crossing execution—viable only as a low-correlation RV diversifier or via "
        "passive/CME-ICS execution."
    )

    followup_out: dict[str, Any] = {
        "spec": winner["spec"],
        "selected_variant_id": winner["id"],
        "target": winner["target"],
        "members": winner["members"],
        "base_unit_dv01_k": w_sz,
        "selection_rule_dev_only": CRV1B_SELECTION_RULE,
        "variants_declared": list(CRV1B_VARIANTS),
        "n_variants": len(CRV1B_VARIANTS),
        "development": dev_full,
        "validation": val_full,
        "concentration": conc,
        "by_year": by_year,
        "member_breakdown": member_breakdown,
        "mean_member_corr_dev": mean_member_corr_dev,
        "corr_with_zn_daily_dev": corr_zn_dev,
        "corr_with_zn_daily_val": corr_zn_val,
        "var_daily_sharpe_crv1b_20": var_20,
        "deflated_sharpe_crv1b_20": dsr_20,
        "total_cumulative_strategy_trials_r1_r2": len(cum_srs),
        "var_daily_sharpe_all_r1_r2": var_cum,
        "deflated_sharpe_all_r1_r2": dsr_cum,
        "passes_gate": passes_gate,
        "gate_details": {
            "dev_nw_t_ge_2_5": bool(float(dev_full["nw_t"]) >= 2.5),
            "val_daily_net_gt_0": bool(float(val_full["daily_net_bp"]) > 0.0),
            "delay_1m_dev_nw_t": float(dev_dly1_full["nw_t"]),
            "delay_1m_val_daily_net_bp": float(val_dly1_full["daily_net_bp"]),
        },
        "declared_variants_dev_summary": dev_summary_rows,
        "why_a_desk_would_trade_it": why_desk,
    }
    series_out = {
        "winner_net_usd": dn_w * 1000.0 * w_sz,
        "winner_gross_usd": w_base["day_gross"] * 1000.0 * w_sz,
        "winner_dly1_usd": w_dly1["day_net"] * 1000.0 * w_sz,
    }
    return followup_out, series_out, dev_summary_rows


def make_figure(  # noqa: PLR0917
    days: list[dt.date],
    dn_h1: FloatArr,
    dg_h1: FloatArr,
    crv1b_rows: list[dict[str, Any]],
    crv1b_winner_id: str,
    crv1b_series: dict[str, FloatArr],
) -> None:
    """Save 3-panel summary figure (H1 cost wall, 20 declared CRV-1b variants, CRV-1b P&L)."""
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

    # Panel B: 20 declared CRV-1b variants on development — base NW t vs +1m delay NW t
    ax = axes[1]
    bx = [float(r["dev_nw_t"]) for r in crv1b_rows]
    by = [float(r["dev_delay_1m_nw_t"]) for r in crv1b_rows]
    is_win = [r["id"] == crv1b_winner_id for r in crv1b_rows]
    ax.scatter(
        [x for x, w in zip(bx, is_win, strict=True) if not w],
        [y for y, w in zip(by, is_win, strict=True) if not w],
        s=36,
        alpha=0.8,
        color="#1f77b4",
        label="Declared variants (dev)",
    )
    for r in crv1b_rows:
        if r["id"] == crv1b_winner_id:
            ax.scatter(
                [float(r["dev_nw_t"])],
                [float(r["dev_delay_1m_nw_t"])],
                s=85,
                color="#2ca02c",
                edgecolors="black",
                zorder=5,
                label=f"Selected ({crv1b_winner_id})",
            )
        ax.annotate(
            str(r["id"]),
            (float(r["dev_nw_t"]), float(r["dev_delay_1m_nw_t"])),
            fontsize=6.5,
            xytext=(3, 2),
            textcoords="offset points",
        )
    ax.axvline(2.5, color="#d62728", ls=":", lw=1.0, label="Amendment-2 gate t=2.5")
    ax.axhline(0.0, color="#888888", lw=0.7)
    ax.axvline(0.0, color="#888888", lw=0.7)
    ax.set_title("B. CRV-1b Declared 20 Variants (Dev): Base vs +1m")
    ax.set_xlabel("Base desk-net daily NW t")
    ax.set_ylabel("+1m entry delay desk-net daily NW t")
    ax.legend(frameon=False, fontsize=7.8, loc="upper left")
    ax.grid(alpha=0.25)

    # Panel C: Selected CRV-1b cumulative net USD P&L across dev and val
    ax = axes[2]
    ax.plot(
        dates,
        np.cumsum(crv1b_series["winner_gross_usd"]) / 1e3,
        color="#1f77b4",
        lw=1.3,
        alpha=0.85,
        label="Gross",
    )
    ax.plot(
        dates,
        np.cumsum(crv1b_series["winner_net_usd"]) / 1e3,
        color="#2ca02c",
        lw=1.7,
        label=f"{crv1b_winner_id} desk-net (base)",
    )
    ax.plot(
        dates,
        np.cumsum(crv1b_series["winner_dly1_usd"]) / 1e3,
        color="#ff7f0e",
        lw=1.3,
        ls="--",
        label=f"{crv1b_winner_id} desk-net (+1m)",
    )
    ax.axvline(split_dt, color="#555555", ls="--", lw=1.0, label="Dev | Val split")
    ax.axhline(0.0, color="#888888", lw=0.7)
    ax.set_title(f"C. Selected CRV-1b ({crv1b_winner_id}): Dev vs Val")
    ax.set_ylabel("Cumulative P&L (USD thousands)")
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

    # C2 headline bounce check: +1m entry delay (open of minute k+1, exit at k+61)
    fwd60_h1_d1 = leg_forward_bp(grids["ZN"], 60, delay=1) - leg_forward_bp(
        grids["ZT"], 60, delay=1
    )
    c_stress_h1_d1 = np.full_like(c_stress_h1, np.nan)
    c_stress_h1_d1[:, :-1] = grids["ZN"].stress_bp[:, 1:] + grids["ZT"].stress_bp[:, 1:]
    _, _, st_h1_d1_desk = evaluate_rule(taken_h1, fwd60_h1_d1, c_desk_h1, window_arr)
    _, _, st_h1_d1_gross = evaluate_rule(taken_h1, fwd60_h1_d1, 0.0, window_arr, is_gross=True)
    _, _, st_h1_d1_stress = evaluate_rule(taken_h1, fwd60_h1_d1, c_stress_h1_d1, window_arr)

    # C1 sensitivity: exclude 13:59-14:30 on scheduled FOMC days from entries only (keep in sd_20)
    mask_all_clocks = np.zeros((n_days, N_MIN), dtype=bool)
    mask_all_clocks[:, K0 : K1 + 1] = True
    z60_c1_keep, _ = z_score_pooled(m60_h1, mask_all_clocks)
    z60_c1_keep = np.where(decision_mask, z60_c1_keep, np.nan)
    pos_c1_keep = np.where(
        np.isfinite(z60_c1_keep) & (np.abs(z60_c1_keep) >= 2.0), -np.sign(z60_c1_keep), 0.0
    )
    _, _, st_h1_c1_keep = evaluate_rule(
        simulate_positions(pos_c1_keep, 60), fwd60_h1, c_desk_h1, window_arr
    )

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
        "conventions": {
            "c1_fomc_scheduled_only": True,
            "c1_fomc_window_excluded_from_trailing_scaling": True,
            "c2_entry_open_minute_after_decision": True,
            "c3_desk_cost_size_dependent_per_leg_and_1tick_stress": True,
            "c4_holm_one_sided_cells_two_sided_contrasts_and_full_dsr": True,
        },
        "desk": st_h1_desk,
        "gross": st_h1_gross,
        "stress_1_tick": st_h1_stress,
        "delay_1m_bounce_check": {
            "desk": st_h1_d1_desk,
            "gross": st_h1_d1_gross,
            "stress_1_tick": st_h1_d1_stress,
        },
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
            "c1_keep_fomc_in_scaling": st_h1_c1_keep,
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

    # Exploratory search (Round 1, strictly selected on development, then validated once)
    h1_dev_v = dn_h1[dev_m]
    h1_sr_d = float(np.mean(h1_dev_v) / np.std(h1_dev_v, ddof=1))
    exploratory_out, _exp_series, r1_trial_srs = run_exploratory(
        grids, costs, decision_mask, cal, window_arr, days, [h1_sr_d, *pre_dev_srs]
    )

    # Round 2 Part B: CRV-1b follow-up (20 pre-declared variants, dev-only selection)
    followup_out, crv1b_series, crv1b_rows = run_crv1b(
        grids, costs, decision_mask, cal, window_arr, days, r1_trial_srs
    )

    make_figure(
        days,
        dn_h1,
        dg_h1,
        crv1b_rows,
        str(followup_out["selected_variant_id"]),
        crv1b_series,
    )

    n_total_variants = (
        1
        + 1
        + len(fam_cells)
        + len(conds)
        + int(exploratory_out["n_exploratory_variants"])
        + len(CRV1B_VARIANTS)
    )
    results = {
        "study": "CRV-1",
        "round": 2,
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
        "round2_followup": followup_out,
        "n_variants_evaluated": n_total_variants,
    }

    (HERE / "results.json").write_text(
        json.dumps(sanitize_json(results), indent=1, allow_nan=False) + "\n"
    )

    # Compact console summary (no cost parameters, fitted range bounds, or raw prices)
    summary_print = {
        "causal_selfcheck": selfcheck,
        "h1_desk": st_h1_desk,
        "h1_delay_1m_desk": st_h1_d1_desk,
        "h1_delay_1m_gross": st_h1_d1_gross,
        "h1_c1_keep_fomc_in_scaling": st_h1_c1_keep,
        "h1_gross": st_h1_gross,
        "h1_stress": st_h1_stress,
        "kills": kills,
        "round2_followup": {
            "selected_variant_id": followup_out["selected_variant_id"],
            "spec": followup_out["spec"],
            "n_variants": followup_out["n_variants"],
            "development": followup_out["development"],
            "validation": followup_out["validation"],
            "concentration": followup_out["concentration"],
            "member_breakdown": followup_out["member_breakdown"],
            "mean_member_corr_dev": followup_out["mean_member_corr_dev"],
            "deflated_sharpe_crv1b_20": followup_out["deflated_sharpe_crv1b_20"],
            "deflated_sharpe_all_r1_r2": followup_out["deflated_sharpe_all_r1_r2"],
            "passes_gate": followup_out["passes_gate"],
            "gate_details": followup_out["gate_details"],
            "declared_variants_dev_summary": followup_out["declared_variants_dev_summary"],
        },
        "n_variants_evaluated": n_total_variants,
    }
    print(json.dumps(sanitize_json(summary_print), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
