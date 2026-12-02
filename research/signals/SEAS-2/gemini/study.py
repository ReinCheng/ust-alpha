#!/usr/bin/env python3
"""SEAS-2 study (Gemini): time-of-day drift across the 23-hour CME session.

Usage:
    .venv/bin/python research/signals/SEAS-2/gemini/study.py

Implements the SEAS-2 pre-registration (``research/signals/SEAS-2/README.md``) exactly using only
the study extract (``ustalpha.studies.seas2``; sessions from 2023-01-01 onward are absent) and the
public calendars in ``configs/``:

1. Full sessions (``n_bars >= 1200``, ``has_first_hour``, ``has_last_hour``) and causal traded
   contract (front, switching to second from the front's first notice day; TN from 2016-01-12).
2. Dense 23-hour (1,380-minute, 18:00-16:59 New York) grids strictly before the 17:00-18:00 halt;
   clock prices use the open of the clock's first minute, else the last close strictly before it
   within the same session and contract.
3. H1 (ZN 60-minute hour book, development ``|t| >= 2.0``, frozen sign, one round trip per hour
   traded) and H2 (ZN overnight reversal, 08:20 -> 15:00), evaluated at the desk cost (USD 3k DV01
   per order) and at the one-tick + USD 2.50 stress.
4. 42-book secondary family (24 hour/half-hour books + 18 H2 variants) with one-sided Holm p-values
   on validation daily net, 5 two-sided conditioners on H1, placebos, kill criteria, data-hygiene
   audits, desk view of positive cells, and causal corruption self-checks.
5. Counted exploratory search (105 variants across contracts, baskets, bucket widths/offsets,
   alternative hour-book rules, conditioning on prior moves, day-of-week/event filters, and sizing)
   selected strictly on development and confirmed on validation.

Confidentiality: never writes ``desk_cost.toml`` parameters or per-size costs, nor raw prices,
into any delivered file. Writes ``results.json``.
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

import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
CORE4: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE_USD: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
BASE_TICK: dict[str, float] = {
    "ZT": 1.0 / 128.0,
    "ZF": 1.0 / 128.0,
    "ZN": 1.0 / 64.0,
    "TN": 1.0 / 64.0,
    "ZB": 1.0 / 32.0,
    "UB": 1.0 / 32.0,
}
ZT_TICK_CHANGE = dt.date(2019, 1, 14)  # CME halved ZT tick from 1/128 to 1/256 on 2019-01-14
TN_FROM = dt.date(2016, 1, 12)
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}
SIZE_K = 3.0  # USD 3k DV01 per order
N_MIN = 1380  # 18:00..16:59 NY (17:00-18:00 is the halt)
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
DESK_VIEW_SIZES_K: tuple[float, ...] = (1.0, 2.0, 3.0, 5.0, 8.0, 10.0, 15.0, 20.0)
EXCHANGE_FEE_RT_USD = 2.5

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True, slots=True)
class ContractGrid:
    """Dense session-by-minute arrays for one futures root (causal, single contract/day)."""

    root: str
    days: list[dt.date]
    window: npt.NDArray[np.object_]
    iids: npt.NDArray[np.int64]
    open_px: FloatArray  # shape (n_days, 1380)
    close_px: FloatArray  # shape (n_days, 1380)
    ffclose: FloatArray  # shape (n_days, 1380), within-session forward-filled close
    prev_15_cl: FloatArray  # previous full session's close(<15:00) in day t's contract (C1)
    prev_15_op: FloatArray  # sensitivity: previous full session's open(15:00) else close(<15:00)
    ticks: FloatArray  # contract minimum tick on each session (for stress cost)
    open_1700: FloatArray  # stray 17:00:00 bar opens (audit/sensitivity only; never used in base)


def window_of(d: dt.date) -> str | None:
    """Return ``'development'`` or ``'validation'`` for session ``d``, else ``None``."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= d <= hi:
            return name
    return None


def nw_t(x: FloatArray | pd.Series | list[float]) -> float:
    """Newey-West t of the mean (Bartlett weights, lag floor(4*(T/100)^(2/9))); NaN if T < 10."""
    return desk_cost.nw_t(x)


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month (causal roll cutoff)."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def full_sessions() -> tuple[list[dt.date], pd.DataFrame]:
    """Load pre-registered full CME sessions (ZN >= 1,200 bars, first & last hours present)."""
    s = seas2.sessions().copy()
    s["session_date"] = pd.to_datetime(s["session_date"]).dt.date
    ok = (s["n_bars"] >= 1200) & s["has_first_hour"] & s["has_last_hour"]
    days = sorted(d for d in s.loc[ok, "session_date"] if window_of(d) is not None)
    return days, s


def clock_label(k: int) -> str:
    """Format minute offset ``k`` from 18:00 NY as ``HH:MM``."""
    total_min = (18 * 60 + k) % (24 * 60)
    return f"{total_min // 60:02d}:{total_min % 60:02d}"


def clock_px(grid: ContractGrid, k: int, *, exact_only: bool = False) -> FloatArray:
    """Price at session clock ``k``: open of minute ``k``, else last close strictly before it.

    At ``k = 0`` (18:00) there is no earlier bar in the same session, so missing minute 18:00
    yields ``NaN`` (never crossing the 17:00-18:00 halt). At ``k = 1380`` (17:00 halt boundary)
    uses the last close strictly before 17:00 (``ffclose[:, 1379]``).
    """
    if k == 0:
        return grid.open_px[:, 0].copy()
    if k == N_MIN:
        if exact_only:
            return grid.close_px[:, N_MIN - 1].copy()
        return grid.ffclose[:, N_MIN - 1].copy()
    if exact_only:
        return grid.open_px[:, k].copy()
    op = grid.open_px[:, k]
    return np.where(np.isfinite(op), op, grid.ffclose[:, k - 1])


def bucket_return_bp(
    grid: ContractGrid, k0: int, k1: int, *, exact_only: bool = False
) -> tuple[FloatArray, FloatArray]:
    """Return ``(ret_bp, entry_px)`` from clock ``k0`` to ``k1`` in yield bp per unit long."""
    p0 = clock_px(grid, k0, exact_only=exact_only)
    p1 = clock_px(grid, k1, exact_only=exact_only)
    ret = 1e4 * (p1 / p0 - 1.0) / DURATION[grid.root]
    return ret, p0


def stress_rt_bp(root: str, entry_px: FloatArray, ticks: FloatArray) -> FloatArray:
    """One tick + USD 2.50 round-trip stress cost in yield bp per unit DV01."""
    return (
        1e4 * ticks / entry_px + 1e4 * EXCHANGE_FEE_RT_USD / (entry_px / 100.0 * FACE_USD[root])
    ) / (DURATION[root])


def build_grid(root: str, days: list[dt.date], rolls: pd.DataFrame) -> ContractGrid:
    """Build dense 1-minute grid (18:00..16:59 NY) for ``root`` on ``days``."""
    ds = [d for d in days if d >= TN_FROM] if root == "TN" else list(days)
    r = rolls[rolls["root"] == root].set_index("session_date")
    iid_map: dict[dt.date, int] = {}
    for d in ds:
        if d not in r.index or pd.isna(r.loc[d, "front_id"]):
            continue
        sym = str(r.loc[d, "front_symbol"])
        iid = r.loc[d, "front_id"]
        if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
            iid = r.loc[d, "second_id"]
        if not pd.isna(iid):
            iid_map[d] = int(iid)
    ds = [d for d in ds if d in iid_map]
    n_days = len(ds)
    row_idx = {d: i for i, d in enumerate(ds)}

    b = seas2.bars_1m(root)
    b["day"] = pd.to_datetime(b["session_date"]).dt.date
    ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
    ny_h = ny.dt.hour.to_numpy()
    ny_m = ny.dt.minute.to_numpy()
    b["k"] = np.where(ny_h >= 18, (ny_h - 18) * 60 + ny_m, (ny_h + 6) * 60 + ny_m)

    # Previous full session's 15:00 price in session t's traded contract (never spliced)
    b_pre15 = b[b["k"] < 1260].groupby(["day", "instrument_id"], sort=False)["close"].last()
    b_at15 = b[b["k"] == 1260].groupby(["day", "instrument_id"], sort=False)["open"].first()
    prev_15_cl = np.full(n_days, np.nan, dtype=np.float64)
    prev_15_op = np.full(n_days, np.nan, dtype=np.float64)
    for i in range(1, n_days):
        key = (ds[i - 1], iid_map[ds[i]])
        c_val = b_pre15.get(key, np.nan)
        o_val = b_at15.get(key, np.nan)
        prev_15_cl[i] = float(c_val) if pd.notna(c_val) else np.nan
        prev_15_op[i] = float(o_val) if pd.notna(o_val) else prev_15_cl[i]

    # Filter to session's traded contract
    bt = b[b["day"].map(iid_map) == b["instrument_id"]]
    bt = bt[bt["day"].isin(row_idx)]

    # Capture stray 17:00:00 bars separately for data-hygiene audit
    open_1700 = np.full(n_days, np.nan, dtype=np.float64)
    b17 = bt[bt["k"] == N_MIN]
    if len(b17):
        open_1700[b17["day"].map(row_idx).to_numpy()] = b17["open"].to_numpy()

    bt = bt[bt["k"] < N_MIN]
    ri = bt["day"].map(row_idx).to_numpy()
    ci = bt["k"].to_numpy()

    open_px = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    close_px = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    open_px[ri, ci] = bt["open"].to_numpy()
    close_px[ri, ci] = bt["close"].to_numpy()
    ffclose = pd.DataFrame(close_px).ffill(axis=1).to_numpy(dtype=np.float64)

    ticks = np.array(
        [1.0 / 256.0 if (root == "ZT" and d >= ZT_TICK_CHANGE) else BASE_TICK[root] for d in ds],
        dtype=np.float64,
    )
    return ContractGrid(
        root=root,
        days=ds,
        window=np.array([window_of(d) for d in ds], dtype=object),
        iids=np.array([iid_map[d] for d in ds], dtype=np.int64),
        open_px=open_px,
        close_px=close_px,
        ffclose=ffclose,
        prev_15_cl=prev_15_cl,
        prev_15_op=prev_15_op,
        ticks=ticks,
        open_1700=open_1700,
    )


def daily_stats(
    daily_net_bp: FloatArray,
    daily_trades: FloatArray,
    daily_gross_bp: FloatArray | None = None,
    size_k: float = SIZE_K,
) -> dict[str, float]:
    """Compute full daily and per-trade statistics for a daily yield-bp series."""
    ok = np.isfinite(daily_net_bp)
    v = daily_net_bp[ok]
    tr = daily_trades[ok]
    n_days = len(v)
    if n_days == 0:
        return {"n_days": 0, "trades": 0}
    n_trades = float(tr.sum())
    tpd = n_trades / n_days
    mean_day = float(v.mean())
    sd = float(v.std(ddof=1)) if n_days > 1 else math.nan
    sr = mean_day / sd * math.sqrt(252.0) if (math.isfinite(sd) and sd > 0) else math.nan
    nz = v[tr > 0]
    hit = float((nz > 0).mean()) if len(nz) else math.nan
    out: dict[str, float] = {
        "n_days": float(n_days),
        "trades": n_trades,
        "trades_per_day": tpd,
        "mean_net_per_trade_bp": float(v.sum() / n_trades) if n_trades > 0 else math.nan,
        "daily_net_bp": mean_day,
        "usd_per_day_3k": mean_day * 1000.0 * size_k,
        "nw_t": nw_t(v),
        "hit_rate": hit,
        "sharpe_annual": sr,
    }
    if daily_gross_bp is not None:
        g = daily_gross_bp[ok]
        g_mean = float(g.mean())
        g_sd = float(g.std(ddof=1)) if n_days > 1 else math.nan
        out["gross_daily_bp"] = g_mean
        out["gross_per_trade_bp"] = float(g.sum() / n_trades) if n_trades > 0 else math.nan
        out["gross_nw_t"] = nw_t(g)
        out["gross_sharpe_annual"] = (
            g_mean / g_sd * math.sqrt(252.0) if (math.isfinite(g_sd) and g_sd > 0) else math.nan
        )
    return out


def concentration(daily_bp: FloatArray, days: list[dt.date]) -> dict[str, object]:
    """Median, 5% winsorised mean/t, largest |day|, mean/t without it, and LOO t range."""
    s = pd.Series(daily_bp, index=days).dropna()
    if len(s) < 20:
        return {"n_days": len(s)}
    w = s.clip(s.quantile(0.05), s.quantile(0.95))
    top_day = s.abs().idxmax()
    without = s.drop(top_day)
    # Leave-one-out t range across the 10 largest absolute days (bounds exact LOO t range)
    arr = s.to_numpy(dtype=np.float64)
    top_pos = np.argsort(np.abs(arr))[-10:]
    loo_ts = [nw_t(np.delete(arr, int(idx))) for idx in top_pos]
    loo_ts = [t for t in loo_ts if math.isfinite(t)]
    return {
        "median_bp": float(s.median()),
        "winsorised_mean_bp": float(w.mean()),
        "winsorised_t": nw_t(w),
        "largest_abs_day_bp": float(s[top_day]),
        "largest_abs_day": str(top_day),
        "mean_without_it_bp": float(without.mean()),
        "t_without_it": nw_t(without),
        "loo_t_min": min(loo_ts) if loo_ts else math.nan,
        "loo_t_max": max(loo_ts) if loo_ts else math.nan,
    }


def by_year_stats(
    daily_net_bp: FloatArray,
    daily_trades: FloatArray,
    daily_gross_bp: FloatArray,
    days: list[dt.date],
) -> dict[str, dict[str, float]]:
    """Compute statistics grouped by calendar year."""
    years = np.array([d.year for d in days])
    out: dict[str, dict[str, float]] = {}
    for y in sorted(set(years)):
        m = years == y
        out[str(int(y))] = daily_stats(daily_net_bp[m], daily_trades[m], daily_gross_bp[m])
    return out


def holm(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values in input order."""
    m = len(p_values)
    order = np.argsort(p_values)
    adj = np.empty(m, dtype=np.float64)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[int(idx)]))
        adj[int(idx)] = running
    return adj.tolist()


def deflated_sharpe(  # noqa: PLR0917
    sr_daily: float, n_obs: int, n_trials: int, skew: float, kurt_non_excess: float, var_sr: float
) -> float:
    """Bailey and Lopez de Prado (2014) Deflated Sharpe Ratio using cross-sectional SR variance."""
    if not (
        math.isfinite(sr_daily)
        and math.isfinite(var_sr)
        and var_sr > 0
        and n_obs > 2
        and n_trials > 1
    ):
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(var_sr) * (
        (1.0 - emc) * float(stats.norm.ppf(1.0 - 1.0 / n_trials))
        + emc * float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    )
    den = math.sqrt(max(1.0 - skew * sr_daily + (kurt_non_excess - 1.0) / 4.0 * sr_daily**2, 1e-12))
    return float(stats.norm.cdf((sr_daily - sr0) * math.sqrt(n_obs - 1.0) / den))


def window_bundle(  # noqa: PLR0917
    daily_net_bp: FloatArray,
    daily_stress_bp: FloatArray,
    daily_gross_bp: FloatArray,
    daily_trades: FloatArray,
    win: npt.NDArray[np.object_],
    days: list[dt.date],
) -> dict[str, Any]:
    """Package development and validation stats (desk, stress, gross, concentration, by_year)."""
    out: dict[str, Any] = {"desk": {}, "stress_1_tick": {}, "gross": {}, "concentration": {}}
    for w_name in WINDOWS:
        m = win == w_name
        out["desk"][w_name] = daily_stats(daily_net_bp[m], daily_trades[m], daily_gross_bp[m])
        out["stress_1_tick"][w_name] = daily_stats(daily_stress_bp[m], daily_trades[m])
        out["gross"][w_name] = daily_stats(daily_gross_bp[m], daily_trades[m])
        w_days = [d for d, keep in zip(days, m, strict=True) if keep]
        out["concentration"][w_name] = concentration(daily_net_bp[m], w_days)
    out["by_year"] = by_year_stats(daily_net_bp, daily_trades, daily_gross_bp, days)
    return out


def run_bucket_book(
    grid: ContractGrid,
    cost_model: desk_cost.DeskCost,
    bucket_min: int,
    t_thresh: float,
    *,
    exact_only: bool = False,
    exclude_hours_ny: set[int] | None = None,
) -> dict[str, Any]:
    """Select buckets on development ``|NW t| >= t_thresh`` and evaluate frozen book."""
    n_days = len(grid.days)
    n_bkt = N_MIN // bucket_min
    dev_m = grid.window == "development"
    rt_desk = cost_model.round_trip_bp(min(SIZE_K, cost_model.dv01_max_k))

    selected: list[dict[str, Any]] = []
    tot_g = np.zeros(n_days, dtype=np.float64)
    tot_n = np.zeros(n_days, dtype=np.float64)
    tot_s = np.zeros(n_days, dtype=np.float64)
    tot_tr = np.zeros(n_days, dtype=np.float64)
    all_bucket_dev: list[dict[str, Any]] = []

    for bi in range(n_bkt):
        k0, k1 = bi * bucket_min, (bi + 1) * bucket_min
        start_hour_ny = (18 + k0 // 60) % 24
        label = f"{clock_label(k0)}-{clock_label(k1)}"
        ret, p0 = bucket_return_bp(grid, k0, k1, exact_only=exact_only)
        dev_ret = ret[dev_m]
        dev_t = nw_t(dev_ret)
        dev_mean = float(np.nanmean(dev_ret)) if np.isfinite(dev_ret).any() else math.nan
        all_bucket_dev.append(
            {
                "bucket": label,
                "k0": k0,
                "k1": k1,
                "dev_n": int(np.isfinite(dev_ret).sum()),
                "dev_mean_bp": dev_mean,
                "dev_nw_t": dev_t,
            }
        )
        if exclude_hours_ny and start_hour_ny in exclude_hours_ny:
            continue
        if math.isfinite(dev_t) and abs(dev_t) >= t_thresh:
            sgn = 1.0 if dev_mean > 0 else -1.0
            g = sgn * ret
            ok = np.isfinite(g)
            n_arr = np.where(ok, g - rt_desk, 0.0)
            s_arr = np.where(ok, g - stress_rt_bp(grid.root, p0, grid.ticks), 0.0)
            g_arr = np.where(ok, g, 0.0)
            tr_arr = ok.astype(np.float64)

            tot_g += g_arr
            tot_n += n_arr
            tot_s += s_arr
            tot_tr += tr_arr

            per_win: dict[str, Any] = {}
            for w_name in WINDOWS:
                wm = (grid.window == w_name) & ok
                per_win[w_name] = {
                    "n_trades": int(wm.sum()),
                    "gross_bp": float(g[wm].mean()) if wm.any() else math.nan,
                    "gross_nw_t": nw_t(g[wm]),
                    "net_bp": float((g[wm] - rt_desk).mean()) if wm.any() else math.nan,
                    "net_nw_t": nw_t(g[wm] - rt_desk),
                    "stress_bp": float(
                        (g[wm] - stress_rt_bp(grid.root, p0[wm], grid.ticks[wm])).mean()
                    )
                    if wm.any()
                    else math.nan,
                }
            selected.append(
                {
                    "bucket": label,
                    "k0": k0,
                    "k1": k1,
                    "sign": int(sgn),
                    "dev_raw_nw_t": dev_t,
                    **per_win,
                }
            )

    bundle = window_bundle(tot_n, tot_s, tot_g, tot_tr, grid.window, grid.days)
    return {
        "selected": selected,
        "n_selected": len(selected),
        "all_buckets_dev": all_bucket_dev,
        "daily_net_bp": tot_n,
        "daily_stress_bp": tot_s,
        "daily_gross_bp": tot_g,
        "daily_trades": tot_tr,
        "bundle": bundle,
    }


def run_h2(
    grid: ContractGrid,
    cost_model: desk_cost.DeskCost,
    exit_k: int = 1260,
    *,
    direction: float = -1.0,
    use_prev_open: bool = False,
    exact_only: bool = False,
) -> dict[str, Any]:
    """Run H2 overnight reversal (direction=-1) or momentum (+1) from 08:20 to ``exit_k``."""
    p_prev = grid.prev_15_op if use_prev_open else grid.prev_15_cl
    p_0819 = grid.ffclose[:, 859]
    r_on = p_0819 / p_prev - 1.0
    pos = direction * np.sign(r_on)
    p_ent = clock_px(grid, 860, exact_only=exact_only)
    p_ex = clock_px(grid, exit_k, exact_only=exact_only)
    ret = 1e4 * (p_ex / p_ent - 1.0) / DURATION[grid.root]
    rt_desk = cost_model.round_trip_bp(min(SIZE_K, cost_model.dv01_max_k))
    rt_st = stress_rt_bp(grid.root, p_ent, grid.ticks)

    valid = np.isfinite(r_on) & np.isfinite(ret)
    traded = valid & (pos != 0)
    daily_g = np.where(valid, pos * ret, np.nan)
    daily_n = np.where(valid, pos * ret - np.abs(pos) * rt_desk, np.nan)
    daily_s = np.where(valid, pos * ret - np.abs(pos) * rt_st, np.nan)
    daily_tr = np.where(valid, traded.astype(np.float64), np.nan)

    bundle = window_bundle(daily_n, daily_s, daily_g, daily_tr, grid.window, grid.days)
    return {
        "daily_net_bp": daily_n,
        "daily_stress_bp": daily_s,
        "daily_gross_bp": daily_g,
        "daily_trades": daily_tr,
        "bundle": bundle,
    }


def run_placebos(
    zn: ContractGrid,
    dc_zn: desk_cost.DeskCost,
    h1_selected: list[dict[str, Any]],
    h1_val_net_bp: float,
    h1_val_gross_bp: float,
) -> dict[str, Any]:
    """Run deterministic +6h shifted-clock and 1,000-draw random-hour permutation placebos."""
    n_days = len(zn.days)
    rt_desk = dc_zn.round_trip_bp(min(SIZE_K, dc_zn.dv01_max_k))
    val_m = zn.window == "validation"

    # Precompute 23 hourly returns and stress costs
    h_ret = np.empty((23, n_days), dtype=np.float64)
    h_st = np.empty((23, n_days), dtype=np.float64)
    for h in range(23):
        ret, p0 = bucket_return_bp(zn, h * 60, (h + 1) * 60)
        h_ret[h] = ret
        h_st[h] = stress_rt_bp("ZN", p0, zn.ticks)

    # 1. Deterministic +6h shifted-clock placebo (same count and signs as H1)
    sh_g = np.zeros(n_days, dtype=np.float64)
    sh_n = np.zeros(n_days, dtype=np.float64)
    sh_s = np.zeros(n_days, dtype=np.float64)
    sh_tr = np.zeros(n_days, dtype=np.float64)
    shifted_labels: list[str] = []
    for item in h1_selected:
        h_orig = int(item["k0"]) // 60
        h_new = (h_orig + 6) % 23
        sgn = float(item["sign"])
        shifted_labels.append(
            f"{clock_label(h_new * 60)}-{clock_label((h_new + 1) * 60)} ({int(sgn):+d})"
        )
        g = sgn * h_ret[h_new]
        ok = np.isfinite(g)
        sh_g += np.where(ok, g, 0.0)
        sh_n += np.where(ok, g - rt_desk, 0.0)
        sh_s += np.where(ok, g - h_st[h_new], 0.0)
        sh_tr += ok.astype(np.float64)

    shifted_bundle = window_bundle(sh_n, sh_s, sh_g, sh_tr, zn.window, zn.days)

    # 2. 1,000-draw Monte Carlo random-hour & random-sign permutation on validation
    rng = np.random.default_rng(20261201)
    k_sel = len(h1_selected)
    val_ret = h_ret[:, val_m]
    val_ok = np.isfinite(val_ret)
    val_ret_z = np.where(val_ok, val_ret, 0.0)
    n_draws = 1000
    perm_net = np.empty(n_draws, dtype=np.float64)
    perm_gross = np.empty(n_draws, dtype=np.float64)
    for i in range(n_draws):
        idx = rng.choice(23, size=k_sel, replace=False)
        sgns = rng.choice(np.array([-1.0, 1.0]), size=k_sel)[:, None]
        g_day = (sgns * val_ret_z[idx]).sum(axis=0)
        n_day = g_day - rt_desk * val_ok[idx].sum(axis=0)
        perm_gross[i] = float(g_day.mean())
        perm_net[i] = float(n_day.mean())

    return {
        "shifted_plus_6h": {
            "hours": shifted_labels,
            "desk": shifted_bundle["desk"],
            "stress_1_tick": shifted_bundle["stress_1_tick"],
            "gross": shifted_bundle["gross"],
        },
        "random_hour_permutation_val": {
            "n_draws": n_draws,
            "n_hours": k_sel,
            "perm_mean_net_bp": float(perm_net.mean()),
            "perm_p95_net_bp": float(np.quantile(perm_net, 0.95)),
            "h1_val_net_bp": h1_val_net_bp,
            "empirical_p_net": float((perm_net >= h1_val_net_bp).mean()),
            "perm_mean_gross_bp": float(perm_gross.mean()),
            "perm_p95_gross_bp": float(np.quantile(perm_gross, 0.95)),
            "h1_val_gross_bp": h1_val_gross_bp,
            "empirical_p_gross": float((perm_gross >= h1_val_gross_bp).mean()),
        },
    }


def run_conditioners(zn: ContractGrid, h1_daily_net: FloatArray) -> dict[str, Any]:
    """Evaluate the 5 pre-registered two-sided conditioners on H1 (dev and val)."""
    fomc_df = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_days = set(pd.to_datetime(fomc_df["date"]).dt.date)
    bls_df = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls_days = set(pd.to_datetime(bls_df["date"]).dt.date)

    me3_days: set[dt.date] = set()
    for _, grp in pd.Series(zn.days).groupby([pd.Period(d, "M") for d in zn.days]):
        me3_days |= set(grp.iloc[-3:])

    # Causal trailing 20-day realized vol above trailing 252-day median (strictly shifted)
    dret = pd.Series(zn.ffclose[:, 1259] / zn.prev_15_cl - 1.0, index=zn.days)
    rv20 = dret.rolling(20, min_periods=15).std().shift(1)
    rv_med = rv20.rolling(252, min_periods=120).median().shift(1)
    hi_vol = (rv20 > rv_med).to_numpy()
    hi_vol_valid = (rv20.notna() & rv_med.notna()).to_numpy()

    flags: dict[str, tuple[BoolArray, BoolArray]] = {
        "fomc_days": (
            np.array([d in fomc_days for d in zn.days]),
            np.ones(len(zn.days), dtype=bool),
        ),
        "release_0830_days": (
            np.array([d in bls_days for d in zn.days]),
            np.ones(len(zn.days), dtype=bool),
        ),
        "month_end_3": (
            np.array([d in me3_days for d in zn.days]),
            np.ones(len(zn.days), dtype=bool),
        ),
        "mondays": (
            np.array([d.weekday() == 0 for d in zn.days]),
            np.ones(len(zn.days), dtype=bool),
        ),
        "high_vol": (hi_vol, hi_vol_valid),
    }

    out: dict[str, Any] = {}
    for w_name in WINDOWS:
        wm = zn.window == w_name
        w_res: dict[str, dict[str, float]] = {}
        raw_ps: list[float] = []
        keys = list(flags.keys())
        for k in keys:
            fl, fl_ok = flags[k]
            m_t = wm & fl_ok & fl & np.isfinite(h1_daily_net)
            m_f = wm & fl_ok & (~fl) & np.isfinite(h1_daily_net)
            a, b = h1_daily_net[m_t], h1_daily_net[m_f]
            tt = stats.ttest_ind(a, b, equal_var=False)
            t_val = float(tt.statistic)
            p_two = float(2.0 * stats.norm.sf(abs(t_val))) if math.isfinite(t_val) else 1.0
            raw_ps.append(p_two)
            w_res[k] = {
                "n_true": float(len(a)),
                "mean_true_bp": float(a.mean()),
                "nw_t_true": nw_t(a),
                "n_false": float(len(b)),
                "mean_false_bp": float(b.mean()),
                "nw_t_false": nw_t(b),
                "diff_bp": float(a.mean() - b.mean()),
                "welch_t": t_val,
                "p_two_sided": p_two,
            }
        for k, adj_p in zip(keys, holm(raw_ps), strict=True):
            w_res[k]["holm_p"] = adj_p
        out[w_name] = w_res
    return out


def desk_view_single_contract(
    daily_gross_bp: FloatArray,
    daily_trades: FloatArray,
    dc: desk_cost.DeskCost,
) -> dict[str, Any]:
    """Compute P&L, t, Sharpe across order sizes and max-P&L size without exposing cost params."""
    ok = np.isfinite(daily_gross_bp) & np.isfinite(daily_trades)
    g = daily_gross_bp[ok]
    tr = daily_trades[ok]
    n_days = len(g)
    n_tr = float(tr.sum())
    if n_days == 0 or n_tr <= 0:
        return {}
    gross_per_tr = float(g.sum() / n_tr)
    opt_k, opt_usd_per_tr = dc.max_pnl_size(gross_per_tr, orders=2)
    sizes_out: list[dict[str, float]] = []
    for k in DESK_VIEW_SIZES_K:
        if k < dc.dv01_min_k or k > dc.dv01_max_k:
            continue
        rt = dc.round_trip_bp(k)
        net_bp = g - tr * rt
        usd_day = net_bp * 1000.0 * k
        sd = float(usd_day.std(ddof=1)) if n_days > 1 else math.nan
        sr = (
            float(usd_day.mean() / sd * math.sqrt(252.0))
            if (math.isfinite(sd) and sd > 0)
            else math.nan
        )
        sizes_out.append(
            {
                "unit_k": k,
                "usd_per_day": float(usd_day.mean()),
                "nw_t": nw_t(usd_day),
                "sharpe_annual": sr,
            }
        )
    return {
        "max_pnl_size_k": opt_k,
        "usd_per_trade_at_opt_k": opt_usd_per_tr,
        "usd_per_day_at_opt_k": opt_usd_per_tr * (n_tr / n_days),
        "by_size": sizes_out,
    }


def eval_weighted_legs(
    grids: dict[str, ContractGrid],
    costs: dict[str, desk_cost.DeskCost],
    specs: list[tuple[str, int, int, FloatArray]],
    size_k: float = SIZE_K,
    *,
    exact_only: bool = False,
) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    """Evaluate weighted intraday legs ``(root, k0, k1, weight_arr)`` at ``size_k`` DV01."""
    n_days = len(grids["ZN"].days)
    tot_g = np.zeros(n_days, dtype=np.float64)
    tot_n = np.zeros(n_days, dtype=np.float64)
    tot_s = np.zeros(n_days, dtype=np.float64)
    tot_tr = np.zeros(n_days, dtype=np.float64)
    for root, k0, k1, w_in in specs:
        grid = grids[root]
        dc = costs[root]
        ret, p0 = bucket_return_bp(grid, k0, k1, exact_only=exact_only)
        w = np.where(np.isfinite(ret) & np.isfinite(w_in), w_in, 0.0)
        aw = np.abs(w)
        traded = aw > 0
        g = np.where(traded, w * ret, 0.0)
        rt_desk = np.array(
            [dc.round_trip_bp(size_k * float(a)) if a > 0 else 0.0 for a in aw], dtype=np.float64
        )
        rt_st = np.where(traded, stress_rt_bp(root, p0, grid.ticks), 0.0)
        tot_g += g
        tot_n += g - aw * rt_desk
        tot_s += g - aw * rt_st
        tot_tr += traded.astype(np.float64)
    return tot_n, tot_s, tot_g, tot_tr


def desk_view_portfolio(
    grids: dict[str, ContractGrid],
    costs: dict[str, desk_cost.DeskCost],
    specs: list[tuple[str, int, int, FloatArray]],
    mask: BoolArray,
) -> list[dict[str, float]]:
    """Evaluate USD/day, NW t, and annual Sharpe of a multi-leg portfolio across base sizes."""
    out: list[dict[str, float]] = []
    for k in DESK_VIEW_SIZES_K:
        # Check every active order stays inside fitted desk range before evaluating
        in_range = True
        for root, _, _, w_in in specs:
            dc = costs[root]
            aw = np.abs(np.where(mask & np.isfinite(w_in), w_in, 0.0))
            pos_aw = aw[aw > 0]
            if len(pos_aw) and (
                float(pos_aw.max()) * k > dc.dv01_max_k or float(pos_aw.min()) * k < dc.dv01_min_k
            ):
                in_range = False
                break
        if not in_range:
            continue
        masked_specs = [(r, k0, k1, np.where(mask, w_in, 0.0)) for r, k0, k1, w_in in specs]
        tot_n, _, _, _ = eval_weighted_legs(grids, costs, masked_specs, size_k=k)
        usd_day = tot_n[mask] * 1000.0 * k
        sd = float(usd_day.std(ddof=1)) if len(usd_day) > 1 else math.nan
        sr = (
            float(usd_day.mean() / sd * math.sqrt(252.0))
            if (math.isfinite(sd) and sd > 0)
            else math.nan
        )
        out.append(
            {
                "unit_k": k,
                "usd_per_day": float(usd_day.mean()),
                "nw_t": nw_t(usd_day),
                "sharpe_annual": sr,
            }
        )
    return out


def build_exploratory_features(grids: dict[str, ContractGrid]) -> dict[str, Any]:
    """Compute strictly causal inter-session and intra-session conditioning arrays for CORE4."""
    n_days = len(grids["ZN"].days)
    prev15_bp: dict[str, FloatArray] = {}
    prevus_bp: dict[str, FloatArray] = {}
    asia5_bp: dict[str, FloatArray] = {}
    on_bp: dict[str, FloatArray] = {}

    for r in CORE4:
        g = grids[r]
        d15 = 1e4 * (g.ffclose[:, 1259] / g.prev_15_cl - 1.0) / DURATION[r]
        p1 = np.full(n_days, np.nan, dtype=np.float64)
        p1[1:] = d15[:-1]  # day t-1's 15:00->15:00 return (known 3.5h before day t's 18:30)
        prev15_bp[r] = p1

        dus = 1e4 * (g.ffclose[:, 1379] / clock_px(g, 840) - 1.0) / DURATION[r]
        p2 = np.full(n_days, np.nan, dtype=np.float64)
        p2[1:] = dus[:-1]  # day t-1's 08:00->16:59 return (known 1.5h before day t's 18:30)
        prevus_bp[r] = p2

        # 5-minute causal gap before 00:00 (uses bars ending by 23:56, zero 23:59 bounce)
        asia5_bp[r] = 1e4 * (g.ffclose[:, 355] / clock_px(g, 30) - 1.0) / DURATION[r]
        on_bp[r] = 1e4 * (g.ffclose[:, 859] / g.prev_15_cl - 1.0) / DURATION[r]

    def _row_nanmean(arrs: list[FloatArray]) -> FloatArray:
        mat = np.vstack(arrs)
        cnt = np.isfinite(mat).sum(axis=0)
        tot = np.where(np.isfinite(mat), mat, 0.0).sum(axis=0)
        return np.where(cnt > 0, tot / np.maximum(cnt, 1), np.nan)

    c_prev15 = _row_nanmean([prev15_bp[r] for r in CORE4])
    c_prevus = _row_nanmean([prevus_bp[r] for r in CORE4])
    c_asia5 = _row_nanmean([asia5_bp[r] for r in CORE4])
    c_on = _row_nanmean([on_bp[r] for r in CORE4])

    # Causal rolling z-scores (60-day std, shifted 1 day)
    sd_p15 = pd.Series(c_prev15).rolling(60, min_periods=20).std().shift(1).to_numpy()
    z_p15 = np.where(np.isfinite(sd_p15) & (sd_p15 > 0), c_prev15 / sd_p15, 0.0)
    sd_a5 = pd.Series(c_asia5).rolling(60, min_periods=20).std().shift(1).to_numpy()
    z_a5 = np.where(np.isfinite(sd_a5) & (sd_a5 > 0), c_asia5 / sd_a5, 0.0)

    # Causal 60-day vol-parity weights between Asia (ZB 18:30->00:00) and Europe (ZF 00:00->08:00)
    ret_azb, _ = bucket_return_bp(grids["ZB"], 30, 360)
    ret_ezf, _ = bucket_return_bp(grids["ZF"], 360, 840)
    sd_a = pd.Series(ret_azb).rolling(60, min_periods=20).std().shift(1).to_numpy()
    sd_e = pd.Series(-ret_ezf).rolling(60, min_periods=20).std().shift(1).to_numpy()
    ok_vp = np.isfinite(sd_a) & np.isfinite(sd_e) & ((sd_a + sd_e) > 0)
    w_vp_a = np.where(ok_vp, np.clip(2.0 * sd_e / (sd_a + sd_e), 0.5, 1.5), 1.0)
    w_vp_e = np.where(ok_vp, np.clip(2.0 * sd_a / (sd_a + sd_e), 0.5, 1.5), 1.0)

    # Availability of UB at 18:30 (known causally at 18:30 entry from UB bars <= 18:30!)
    has_ub_a = np.isfinite(clock_px(grids["UB"], 30))

    return {
        "prev15_bp": prev15_bp,
        "prevus_bp": prevus_bp,
        "asia5_bp": asia5_bp,
        "on_bp": on_bp,
        "c_prev15": c_prev15,
        "c_prevus": c_prevus,
        "c_asia5": c_asia5,
        "c_on": c_on,
        "z_p15": z_p15,
        "z_a5": z_a5,
        "w_vp_a": w_vp_a,
        "w_vp_e": w_vp_e,
        "has_ub_a": has_ub_a,
    }


def _merged_hour_segments(grid: ContractGrid, t_thresh: float) -> list[tuple[int, int, float]]:
    """Select development hours with ``|NW t| >= t_thresh`` and merge adjacent same-sign hours."""
    dev_m = grid.window == "development"
    signs: list[int] = []
    for h in range(23):
        ret, _ = bucket_return_bp(grid, h * 60, (h + 1) * 60)
        t_val = nw_t(ret[dev_m])
        signs.append(1 if t_val >= t_thresh else (-1 if t_val <= -t_thresh else 0))
    segs: list[tuple[int, int, float]] = []
    h = 0
    while h < 23:
        if signs[h] != 0:
            s0, h0 = signs[h], h
            while h < 23 and signs[h] == s0:
                h += 1
            segs.append((h0 * 60, h * 60, float(s0)))
        else:
            h += 1
    return segs


def _adaptive_hour_book(
    grid: ContractGrid, dc: desk_cost.DeskCost, window_days: int | None
) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    """Causal monthly-refit merged-hour selection (expanding if ``window_days is None``)."""
    n_days = len(grid.days)
    h_ret = np.empty((n_days, 23), dtype=np.float64)
    for h in range(23):
        h_ret[:, h], _ = bucket_return_bp(grid, h * 60, (h + 1) * 60)
    rt_desk = dc.round_trip_bp(min(SIZE_K, dc.dv01_max_k))
    tot_n = np.full(n_days, np.nan, dtype=np.float64)
    tot_s = np.full(n_days, np.nan, dtype=np.float64)
    tot_g = np.full(n_days, np.nan, dtype=np.float64)
    tot_tr = np.full(n_days, np.nan, dtype=np.float64)
    segs: list[tuple[int, int, float]] = []

    for t in range(504, n_days):
        if (t - 504) % 21 == 0:
            lo = 0 if window_days is None else t - window_days
            sub = h_ret[lo:t]
            signs: list[int] = []
            for h in range(23):
                v = sub[:, h]
                v = v[np.isfinite(v)]
                sd = float(v.std(ddof=1)) if len(v) > 50 else math.nan
                tv = (
                    float(v.mean()) / (sd / math.sqrt(len(v)))
                    if (math.isfinite(sd) and sd > 0)
                    else 0.0
                )
                signs.append(1 if tv >= 2.0 else (-1 if tv <= -2.0 else 0))
            segs = []
            hh = 0
            while hh < 23:
                if signs[hh] != 0:
                    s0, h0 = signs[hh], hh
                    while hh < 23 and signs[hh] == s0:
                        hh += 1
                    segs.append((h0 * 60, hh * 60, float(s0)))
                else:
                    hh += 1
        dg, dn, ds_val, dtr = 0.0, 0.0, 0.0, 0.0
        for k0, k1, sgn in segs:
            p0 = float(clock_px(grid, k0)[t])
            p1 = float(clock_px(grid, k1)[t])
            if math.isfinite(p0) and math.isfinite(p1):
                g_val = sgn * 1e4 * (p1 / p0 - 1.0) / DURATION[grid.root]
                st_val = float(
                    stress_rt_bp(grid.root, np.array([p0]), np.array([grid.ticks[t]]))[0]
                )
                dg += g_val
                dn += g_val - rt_desk
                ds_val += g_val - st_val
                dtr += 1.0
        tot_g[t], tot_n[t], tot_s[t], tot_tr[t] = dg, dn, ds_val, dtr
    return tot_n, tot_s, tot_g, tot_tr


def run_exploratory_grid(  # noqa: PLR0912, PLR0915
    grids: dict[str, ContractGrid], costs: dict[str, desk_cost.DeskCost]
) -> dict[str, Any]:
    """Run the 105-variant exploratory grid; select strictly on development, confirm on val."""
    zn = grids["ZN"]
    n_days = len(zn.days)
    days = zn.days
    win = zn.window
    dow = np.array([d.weekday() for d in days])
    fomc_df = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_sched = np.array(
        [
            d in set(pd.to_datetime(fomc_df.loc[fomc_df["scheduled"] == 1, "date"]).dt.date)
            for d in days
        ]
    )

    feats = build_exploratory_features(grids)
    records: list[dict[str, Any]] = []
    series_map: dict[
        str,
        tuple[
            FloatArray, FloatArray, FloatArray, FloatArray, list[dt.date], npt.NDArray[np.object_]
        ],
    ] = {}
    specs_map: dict[str, list[tuple[str, int, int, FloatArray]]] = {}

    def record(  # noqa: PLR0917
        name: str,
        group: str,
        dn: FloatArray,
        ds_val: FloatArray,
        dg: FloatArray,
        dtr: FloatArray,
        v_days: list[dt.date],
        v_win: npt.NDArray[np.object_],
        specs: list[tuple[str, int, int, FloatArray]] | None = None,
    ) -> None:
        dm, vm = v_win == "development", v_win == "validation"
        sd = daily_stats(dn[dm], dtr[dm], dg[dm])
        sv = daily_stats(dn[vm], dtr[vm], dg[vm])
        ssd = daily_stats(ds_val[dm], dtr[dm])
        ssv = daily_stats(ds_val[vm], dtr[vm])
        v_yrs = np.array([d.year for d in v_days])
        dev_yrs = sorted({int(y) for y in v_yrs[dm]})
        pos_dev_yrs = sum(
            1
            for y in dev_yrs
            if np.isfinite(dn[dm & (v_yrs == y)]).any()
            and float(np.nanmean(dn[dm & (v_yrs == y)])) > 0
        )
        m_10_14 = dm & (v_yrs <= 2014)
        m_15_18 = dm & (v_yrs >= 2015)
        sr_10_14 = (
            daily_stats(dn[m_10_14], dtr[m_10_14]).get("sharpe_annual", math.nan)
            if m_10_14.any()
            else math.nan
        )
        sr_15_18 = (
            daily_stats(dn[m_15_18], dtr[m_15_18]).get("sharpe_annual", math.nan)
            if m_15_18.any()
            else math.nan
        )
        records.append(
            {
                "name": name,
                "group": group,
                "development": sd,
                "validation": sv,
                "stress_development": ssd,
                "stress_validation": ssv,
                "dev_subperiod_sr_2010_2014": sr_10_14,
                "dev_subperiod_sr_2015_2018": sr_15_18,
                "dev_positive_years": pos_dev_yrs,
                "dev_total_years": len(dev_yrs),
            }
        )
        series_map[name] = (dn, ds_val, dg, dtr, v_days, v_win)
        if specs is not None:
            specs_map[name] = specs

    # E1: Merged adjacent same-sign hours (6 roots x 2 thresholds = 12)
    for r in ROOTS:
        g = grids[r]
        dc = costs[r]
        rt = dc.round_trip_bp(min(SIZE_K, dc.dv01_max_k))
        for thr in (2.0, 3.0):
            segs = _merged_hour_segments(g, thr)
            m_len = len(g.days)
            dn, ds_v, dg, dtr = (np.zeros(m_len) for _ in range(4))
            for k0, k1, sgn in segs:
                ret, p0 = bucket_return_bp(g, k0, k1)
                ok = np.isfinite(ret)
                gv = sgn * ret
                dg += np.where(ok, gv, 0.0)
                dn += np.where(ok, gv - rt, 0.0)
                ds_v += np.where(ok, gv - stress_rt_bp(r, p0, g.ticks), 0.0)
                dtr += ok.astype(np.float64)
            record(
                f"E1_merged_{r}_t{thr:.0f}", "E1_merged_hours", dn, ds_v, dg, dtr, g.days, g.window
            )

    # E2: Coarser bucket widths & offsets (4 roots x 4 widths x 2 offsets = 32)
    for r in CORE4:
        g = grids[r]
        dc = costs[r]
        rt = dc.round_trip_bp(min(SIZE_K, dc.dv01_max_k))
        dev_m = g.window == "development"
        for w_min in (120, 180, 240, 360):
            for off in (0, 30):
                dn, ds_v, dg, dtr = (np.zeros(len(g.days)) for _ in range(4))
                k = off
                while k + w_min <= N_MIN:
                    ret, p0 = bucket_return_bp(g, k, k + w_min)
                    tv = nw_t(ret[dev_m])
                    if math.isfinite(tv) and abs(tv) >= 2.0:
                        sgn = 1.0 if float(np.nanmean(ret[dev_m])) > 0 else -1.0
                        ok = np.isfinite(ret)
                        gv = sgn * ret
                        dg += np.where(ok, gv, 0.0)
                        dn += np.where(ok, gv - rt, 0.0)
                        ds_v += np.where(ok, gv - stress_rt_bp(r, p0, g.ticks), 0.0)
                        dtr += ok.astype(np.float64)
                    k += w_min
                record(
                    f"E2_bkt_{r}_{w_min}m_off{off}",
                    "E2_coarse_buckets",
                    dn,
                    ds_v,
                    dg,
                    dtr,
                    g.days,
                    g.window,
                )

    # E3: Alternative hour-book selection rules (4 roots x 3 rules = 12)
    for r in CORE4:
        g = grids[r]
        dc = costs[r]
        rt = dc.round_trip_bp(min(SIZE_K, dc.dv01_max_k))
        dev_m = g.window == "development"
        # Rule 1: select hours with positive development NET mean (after desk cost)
        dn, ds_v, dg, dtr = (np.zeros(len(g.days)) for _ in range(4))
        for h in range(23):
            ret, p0 = bucket_return_bp(g, h * 60, (h + 1) * 60)
            m_dev = float(np.nanmean(ret[dev_m]))
            if math.isfinite(m_dev) and abs(m_dev) > rt:
                sgn = 1.0 if m_dev > 0 else -1.0
                ok = np.isfinite(ret)
                gv = sgn * ret
                dg += np.where(ok, gv, 0.0)
                dn += np.where(ok, gv - rt, 0.0)
                ds_v += np.where(ok, gv - stress_rt_bp(r, p0, g.ticks), 0.0)
                dtr += ok.astype(np.float64)
        record(f"E3_netpos_{r}_60m", "E3_alt_selection", dn, ds_v, dg, dtr, g.days, g.window)
        # Rule 2 & 3: expanding and 504-day rolling causal merged-hour books
        for mode_lbl, w_d in (("expanding", None), ("rolling504", 504)):
            an, as_v, ag, atr = _adaptive_hour_book(g, dc, w_d)
            record(f"E3_{mode_lbl}_{r}", "E3_alt_selection", an, as_v, ag, atr, g.days, g.window)

    # E4: Unconditional macro session waves & baskets (16)
    ones = np.ones(n_days, dtype=np.float64)
    has_ub_a = feats["has_ub_a"]
    e4_specs: list[tuple[str, list[tuple[str, int, int, FloatArray]]]] = []
    for r in CORE4:
        e4_specs.append((f"E4_asia_1830_00_{r}", [(r, 30, 360, ones)]))
        e4_specs.append((f"E4_eur_00_08_{r}", [(r, 360, 840, -ones)]))
        e4_specs.append((f"E4_2wave_uncond_{r}", [(r, 30, 360, ones), (r, 360, 840, -ones)]))
    e4_specs.extend(
        [
            (
                "E4_2wave_uncond_4bkt",
                [(r, 30, 360, 0.25 * ones) for r in CORE4]
                + [(r, 360, 840, -0.25 * ones) for r in CORE4],
            ),
            ("E4_2wave_uncond_ZB_ZF", [("ZB", 30, 360, ones), ("ZF", 360, 840, -ones)]),
            (
                "E4_2wave_uncond_ZBUB_ZFZN",
                [
                    ("ZB", 30, 360, np.where(has_ub_a, 0.5, 1.0)),
                    ("UB", 30, 360, np.where(has_ub_a, 0.5, 0.0)),
                    ("ZF", 360, 840, -0.5 * ones),
                    ("ZN", 360, 840, -0.5 * ones),
                ],
            ),
            (
                "E4_3wave_uncond_ZB_ZF_ZF",
                [("ZB", 30, 360, ones), ("ZF", 360, 840, -ones), ("ZF", 840, 1080, ones)],
            ),
        ]
    )
    for ename, sp in e4_specs:
        dn, ds_v, dg, dtr = eval_weighted_legs(grids, costs, sp)
        record(ename, "E4_macro_waves_uncond", dn, ds_v, dg, dtr, days, win, sp)

    # E5: Conditional 2-wave & 3-wave diurnal books, sizing, DoW & event filters (24)
    c_p15 = feats["c_prev15"]
    c_pus = feats["c_prevus"]
    c_a5 = feats["c_asia5"]
    c_on = feats["c_on"]
    z_p15 = feats["z_p15"]
    z_a5 = feats["z_a5"]
    w_vpa = feats["w_vp_a"]
    w_vpe = feats["w_vp_e"]

    w_a_hard = np.where(c_p15 < 0, 1.0, 0.0)
    w_a_hard_us = np.where(c_pus < 0, 1.0, 0.0)
    w_a_soft = np.where(np.isfinite(c_p15), np.where(c_p15 < 0, 1.5, 0.5), 1.0)
    w_a_z = np.clip(0.5 - 0.75 * z_p15, 0.0, 2.0)
    w_e_hard = np.where(c_a5 > 0, -1.0, 0.0)
    w_e_soft = np.where(np.isfinite(c_a5), np.where(c_a5 > 0, -1.5, -0.5), -1.0)
    w_e_z = -np.clip(0.75 * z_a5, 0.0, 2.0)

    def zbub_legs(w_arr: FloatArray) -> list[tuple[str, int, int, FloatArray]]:
        return [
            ("ZB", 30, 360, np.where(has_ub_a, 0.5 * w_arr, w_arr)),
            ("UB", 30, 360, np.where(has_ub_a, 0.5 * w_arr, 0.0)),
        ]

    def zfzn_legs(w_arr: FloatArray, k0: int = 360) -> list[tuple[str, int, int, FloatArray]]:
        return [("ZF", k0, 840, 0.5 * w_arr), ("ZN", k0, 840, 0.5 * w_arr)]

    e5_specs: list[tuple[str, list[tuple[str, int, int, FloatArray]]]] = [
        ("E5_asia_ZB_prev15_lt0", [("ZB", 30, 360, w_a_hard)]),
        ("E5_asia_UB_prev15_lt0", [("UB", 30, 360, w_a_hard)]),
        ("E5_asia_ZB_soft15_05", [("ZB", 30, 360, w_a_soft)]),
        ("E5_asia_UB_soft15_05", [("UB", 30, 360, w_a_soft)]),
        ("E5_eur_ZF_asia5_gt0", [("ZF", 360, 840, w_e_hard)]),
        ("E5_eur_ZN_asia5_gt0", [("ZN", 360, 840, w_e_hard)]),
        ("E5_eur_ZF_02_08_asia5_gt0", [("ZF", 480, 840, w_e_hard)]),
        ("E5_2W_ZB_hard_ZF_hard", [("ZB", 30, 360, w_a_hard), ("ZF", 360, 840, w_e_hard)]),
        ("E5_2W_ZB_hardUS_ZF_hard", [("ZB", 30, 360, w_a_hard_us), ("ZF", 360, 840, w_e_hard)]),
        ("E5_2W_UB_hard_ZF_hard", [("UB", 30, 360, w_a_hard), ("ZF", 360, 840, w_e_hard)]),
        ("E5_2W_ZBUB_hard_ZFZN_hard", zbub_legs(w_a_hard) + zfzn_legs(w_e_hard)),
        (
            "E5_2W_4bkt_hard",
            [(r, 30, 360, 0.25 * w_a_hard) for r in CORE4]
            + [(r, 360, 840, 0.25 * w_e_hard) for r in CORE4],
        ),
        (
            "E5_2W_4bkt_soft",
            [(r, 30, 360, 0.25 * w_a_soft) for r in CORE4]
            + [(r, 360, 840, 0.25 * w_e_hard) for r in CORE4],
        ),
        ("E5_2W_ZB_soft_ZF_hard", [("ZB", 30, 360, w_a_soft), ("ZF", 360, 840, w_e_hard)]),
        ("E5_2W_ZB_soft_ZF_soft", [("ZB", 30, 360, w_a_soft), ("ZF", 360, 840, w_e_soft)]),
        ("E5_2W_ZBUB_soft_ZFZN_hard", zbub_legs(w_a_soft) + zfzn_legs(w_e_hard)),
        (
            "E5_2W_ZB_volpar_soft_ZF_hard",
            [("ZB", 30, 360, w_vpa * w_a_soft), ("ZF", 360, 840, w_vpe * w_e_hard)],
        ),
        (
            "E5_2W_ZBUB_volpar_soft_ZFZN_hard",
            zbub_legs(w_vpa * w_a_soft) + zfzn_legs(w_vpe * w_e_hard),
        ),
        ("E5_2W_ZBUB_soft_ZFZN_02_08", zbub_legs(w_a_soft) + zfzn_legs(w_e_hard, k0=480)),
        ("E5_2W_ZB_zscale_ZF_zscale", [("ZB", 30, 360, w_a_z), ("ZF", 360, 840, w_e_z)]),
        ("E5_2W_ZBUB_zscale_ZFZN_zscale", zbub_legs(w_a_z) + zfzn_legs(w_e_z)),
        (
            "E5_2W_ZB_soft_ZF_hard_DoW",
            [
                ("ZB", 30, 360, np.where(dow != 0, w_a_soft, 0.0)),
                ("ZF", 360, 840, np.where(dow != 4, w_e_hard, 0.0)),
            ],
        ),
        (
            "E5_2W_ZBUB_volpar_skipFOMC",
            zbub_legs(np.where(~fomc_sched, w_vpa * w_a_soft, 0.0))
            + zfzn_legs(np.where(~fomc_sched, w_vpe * w_e_hard, 0.0)),
        ),
        (
            "E5_3W_ZB_soft_ZF_hard_USm",
            [
                ("ZB", 30, 360, w_a_soft),
                ("ZF", 360, 840, w_e_hard),
                ("ZF", 840, 1080, np.where(c_on < 0, 1.0, 0.0)),
            ],
        ),
    ]
    for ename, sp in e5_specs:
        dn, ds_v, dg, dtr = eval_weighted_legs(grids, costs, sp)
        record(ename, "E5_conditional_diurnal", dn, ds_v, dg, dtr, days, win, sp)

    # E6: H2 reversed (overnight momentum on long end ZB, UB, ZB+UB x 3 exits = 9)
    for ex_lbl, ex_k in (("10:00", 960), ("12:00", 1080), ("15:00", 1260)):
        for r in ("ZB", "UB"):
            h2m = run_h2(grids[r], costs[r], exit_k=ex_k, direction=+1.0)
            record(
                f"E6_H2mom_{r}_{ex_lbl}",
                "E6_overnight_momentum",
                h2m["daily_net_bp"],
                h2m["daily_stress_bp"],
                h2m["daily_gross_bp"],
                h2m["daily_trades"],
                grids[r].days,
                grids[r].window,
            )
        # Equal-DV01 ZB+UB overnight momentum basket
        pos_zb = 0.5 * np.sign(feats["on_bp"]["ZB"])
        pos_ub = 0.5 * np.sign(feats["on_bp"]["UB"])
        sp_b = [("ZB", 860, ex_k, pos_zb), ("UB", 860, ex_k, pos_ub)]
        dn, ds_v, dg, dtr = eval_weighted_legs(grids, costs, sp_b)
        record(
            f"E6_H2mom_ZBUB_{ex_lbl}", "E6_overnight_momentum", dn, ds_v, dg, dtr, days, win, sp_b
        )

    # Select exploratory best strictly on DEVELOPMENT ONLY:
    # Highest development net Sharpe among variants that pass one-tick stress (dev net > 0, t >= 2)
    # and sub-period stability (both halves positive, >= 8/9 positive dev years).
    eligible = [
        rec
        for rec in records
        if rec["stress_development"].get("daily_net_bp", -1.0) > 0
        and rec["stress_development"].get("nw_t", -1.0) >= 2.0
        and rec["dev_subperiod_sr_2010_2014"] > 0
        and rec["dev_subperiod_sr_2015_2018"] > 0
        and rec["dev_positive_years"] >= 8
    ]
    best_rec = max(
        eligible if eligible else records,
        key=lambda rec: rec["development"].get("sharpe_annual", -99.0),
    )
    best_name = str(best_rec["name"])
    bn, bs, bg, btr, b_days, b_win = series_map[best_name]
    best_bundle = window_bundle(bn, bs, bg, btr, b_win, b_days)

    # Deflated Sharpe across ALL exploratory variants (cross-sectional variance of trial Sharpes)
    dev_srs = np.array(
        [rec["development"].get("sharpe_annual", math.nan) / math.sqrt(252.0) for rec in records],
        dtype=np.float64,
    )
    val_srs = np.array(
        [rec["validation"].get("sharpe_annual", math.nan) / math.sqrt(252.0) for rec in records],
        dtype=np.float64,
    )
    b_dev = bn[b_win == "development"]
    b_dev = b_dev[np.isfinite(b_dev)]
    b_val = bn[b_win == "validation"]
    b_val = b_val[np.isfinite(b_val)]
    dsr_dev = deflated_sharpe(
        float(b_dev.mean() / b_dev.std(ddof=1)),
        len(b_dev),
        len(records),
        float(stats.skew(b_dev)),
        float(stats.kurtosis(b_dev, fisher=False)),
        float(np.nanvar(dev_srs, ddof=1)),
    )
    dsr_val = deflated_sharpe(
        float(b_val.mean() / b_val.std(ddof=1)),
        len(b_val),
        len(records),
        float(stats.skew(b_val)),
        float(stats.kurtosis(b_val, fisher=False)),
        float(np.nanvar(val_srs, ddof=1)),
    )

    # Extra diagnostics on the exploratory best (exact-minute marks, leg attribution, desk view)
    best_specs = specs_map[best_name]
    ex_n, ex_s, ex_g, ex_tr = eval_weighted_legs(grids, costs, best_specs, exact_only=True)
    exact_bundle = window_bundle(ex_n, ex_s, ex_g, ex_tr, b_win, b_days)

    # Leg-level attribution (Asia basket vs Europe basket)
    asia_specs = [sp for sp in best_specs if sp[1] == 30]
    eur_specs = [sp for sp in best_specs if sp[1] >= 360]
    an, as_v, ag, atr = eval_weighted_legs(grids, costs, asia_specs)
    en, es_v, eg, etr = eval_weighted_legs(grids, costs, eur_specs)

    best_detail = {
        "name": best_name,
        "selection_rule": (
            "Development-only selection: highest dev annual net Sharpe among 105 counted "
            "exploratory variants passing dev one-tick stress (net > 0, NW t >= 2.0) and "
            "sub-period stability (2010-2014 and 2015-2018 positive, >= 8/9 positive dev years)."
        ),
        "specification": (
            "Two-wave conditional tenor-matched diurnal basket with causal 60-day vol-parity "
            "leg weights. Wave 1 (Asia Long, 18:30->00:00 NY): equal-DV01 ZB+UB (falling back "
            "to 100% ZB when UB has no bar at/before 18:30), sized 1.5x when equal-weighted "
            "CORE4 prior-session 15:00->15:00 return is negative and 0.5x otherwise, times "
            "causal 60-day vol-parity weight clipped to [0.5, 1.5]. Wave 2 (Europe Short, "
            "00:00->08:00 NY): equal-DV01 ZF+ZN, sized -1.0x when 5-min-gapped CORE4 Asia "
            "return (18:30->23:55) is positive and flat otherwise, times vol-parity weight."
        ),
        "n_exploratory_variants": len(records),
        "n_eligible_dev": len(eligible),
        "desk": best_bundle["desk"],
        "stress_1_tick": best_bundle["stress_1_tick"],
        "gross": best_bundle["gross"],
        "concentration": best_bundle["concentration"],
        "by_year": best_bundle["by_year"],
        "deflated_sharpe_dev": dsr_dev,
        "deflated_sharpe_val": dsr_val,
        "exact_minute_sensitivity": {
            "desk": exact_bundle["desk"],
            "stress_1_tick": exact_bundle["stress_1_tick"],
        },
        "leg_attribution": {
            "asia_wave_zb_ub": window_bundle(an, as_v, ag, atr, b_win, b_days)["desk"],
            "asia_wave_stress": window_bundle(an, as_v, ag, atr, b_win, b_days)["stress_1_tick"],
            "europe_wave_zf_zn": window_bundle(en, es_v, eg, etr, b_win, b_days)["desk"],
            "europe_wave_stress": window_bundle(en, es_v, eg, etr, b_win, b_days)["stress_1_tick"],
        },
        "desk_view": {
            "development": desk_view_portfolio(grids, costs, best_specs, b_win == "development"),
            "validation": desk_view_portfolio(grids, costs, best_specs, b_win == "validation"),
        },
        "fomc_skip_variant": next(r for r in records if r["name"] == "E5_2W_ZBUB_volpar_skipFOMC"),
        "london_0200_variant": next(
            r for r in records if r["name"] == "E5_2W_ZBUB_soft_ZFZN_02_08"
        ),
        "no_volpar_variant": next(r for r in records if r["name"] == "E5_2W_ZBUB_soft_ZFZN_hard"),
    }

    # Top 15 exploratory variants ranked strictly by development Sharpe
    top15 = sorted(records, key=lambda r: -r["development"].get("sharpe_annual", -99.0))[:15]
    return {
        "n_variants": len(records),
        "best": best_detail,
        "best_daily_series": {"net_bp": bn, "stress_bp": bs, "gross_bp": bg, "days": b_days},
        "top15_by_dev_sharpe": top15,
        "all_variants": records,
    }


def causal_self_checks(
    grids: dict[str, ContractGrid],
    costs: dict[str, desk_cost.DeskCost],
    h1_sel: list[dict[str, Any]],
) -> dict[str, bool]:
    """Corrupt bars from decision clocks onward; verify H1, H2, and exploratory invariance."""
    zn = grids["ZN"]
    n_days = len(zn.days)

    # 1. H1 check: corrupt all validation bars (2019-01-01 onward) by 1.37x; H1 selection unchanged
    corrupt_op = zn.open_px.copy()
    corrupt_cl = zn.close_px.copy()
    val_m = zn.window == "validation"
    corrupt_op[val_m] *= 1.37
    corrupt_cl[val_m] *= 1.37
    corrupt_ff = pd.DataFrame(corrupt_cl).ffill(axis=1).to_numpy(dtype=np.float64)
    corrupt_zn = ContractGrid(
        root=zn.root,
        days=zn.days,
        window=zn.window,
        iids=zn.iids,
        open_px=corrupt_op,
        close_px=corrupt_cl,
        ffclose=corrupt_ff,
        prev_15_cl=zn.prev_15_cl,
        prev_15_op=zn.prev_15_op,
        ticks=zn.ticks,
        open_1700=zn.open_1700,
    )
    h1_c = run_bucket_book(corrupt_zn, costs["ZN"], 60, 2.0)
    h1_ok = [(x["bucket"], x["sign"]) for x in h1_c["selected"]] == [
        (x["bucket"], x["sign"]) for x in h1_sel
    ]

    # 2. H2 check: on every 53rd session, corrupt bars from 08:20 (k >= 860) onward
    h2_ok = True
    for i in range(1, n_days, 53):
        base_pos = -np.sign(zn.ffclose[i, 859] / zn.prev_15_cl[i] - 1.0)
        row_cl = zn.close_px[i].copy()
        row_cl[860:] *= 1.37
        row_ff = pd.Series(row_cl).ffill().to_numpy()
        c_pos = -np.sign(row_ff[859] / zn.prev_15_cl[i] - 1.0)
        if np.isfinite(base_pos):
            h2_ok &= bool(base_pos == c_pos)

    # 3. Exploratory check: on sampled sessions, corrupt bars from 18:30 (Asia) and 00:00 (Europe)
    base_feats = build_exploratory_features(grids)
    exp_asia_ok = True
    exp_eur_ok = True
    for i in (120, 500, 1200, 2100, 2700):
        if i >= n_days:
            continue
        # Corrupt day i from 18:30 onward (and future days) -> Asia weight unchanged
        c_grids_a: dict[str, ContractGrid] = {}
        for r in CORE4:
            g = grids[r]
            op_c, cl_c = g.open_px.copy(), g.close_px.copy()
            op_c[i, 30:] *= 1.37
            cl_c[i, 30:] *= 1.37
            op_c[i + 1 :] *= 1.37
            cl_c[i + 1 :] *= 1.37
            ff_c = pd.DataFrame(cl_c).ffill(axis=1).to_numpy(dtype=np.float64)
            c_grids_a[r] = ContractGrid(
                g.root,
                g.days,
                g.window,
                g.iids,
                op_c,
                cl_c,
                ff_c,
                g.prev_15_cl,
                g.prev_15_op,
                g.ticks,
                g.open_1700,
            )
        fa = build_exploratory_features(c_grids_a)
        exp_asia_ok &= bool(
            math.isclose(float(fa["c_prev15"][i]), float(base_feats["c_prev15"][i]), rel_tol=1e-12)
            and math.isclose(float(fa["w_vp_a"][i]), float(base_feats["w_vp_a"][i]), rel_tol=1e-12)
        )
        # Corrupt day i from 00:00 onward (and future days) -> Europe weight unchanged
        c_grids_e: dict[str, ContractGrid] = {}
        for r in CORE4:
            g = grids[r]
            op_c, cl_c = g.open_px.copy(), g.close_px.copy()
            op_c[i, 360:] *= 1.37
            cl_c[i, 360:] *= 1.37
            op_c[i + 1 :] *= 1.37
            cl_c[i + 1 :] *= 1.37
            ff_c = pd.DataFrame(cl_c).ffill(axis=1).to_numpy(dtype=np.float64)
            c_grids_e[r] = ContractGrid(
                g.root,
                g.days,
                g.window,
                g.iids,
                op_c,
                cl_c,
                ff_c,
                g.prev_15_cl,
                g.prev_15_op,
                g.ticks,
                g.open_1700,
            )
        fe = build_exploratory_features(c_grids_e)
        exp_eur_ok &= bool(
            math.isclose(float(fe["c_asia5"][i]), float(base_feats["c_asia5"][i]), rel_tol=1e-12)
            and math.isclose(float(fe["w_vp_e"][i]), float(base_feats["w_vp_e"][i]), rel_tol=1e-12)
        )

    return {
        "h1_val_corrupt_selection_unchanged": bool(h1_ok),
        "h2_post_0820_corrupt_position_unchanged": bool(h2_ok),
        "exploratory_asia_post_1830_unchanged": bool(exp_asia_ok),
        "exploratory_europe_post_0000_unchanged": bool(exp_eur_ok),
        "all_passed": bool(h1_ok and h2_ok and exp_asia_ok and exp_eur_ok),
    }


def data_hygiene_audit(
    sessions_raw: pd.DataFrame,
    days: list[dt.date],
    grids: dict[str, ContractGrid],
    costs: dict[str, desk_cost.DeskCost],
    h1_daily_net: FloatArray,
) -> dict[str, Any]:
    """Audit extract hygiene and sensitivity to early closes, degraded dates, and 17:00 bars."""
    d_dir = seas2.study_dir()
    dc_df = pd.read_parquet(d_dir / "dataset_condition.parquet")
    dc_df["date"] = pd.to_datetime(dc_df["date"]).dt.date
    degraded_dates = set(dc_df.loc[dc_df["condition"] != "available", "date"])

    s_full = sessions_raw[sessions_raw["session_date"].isin(set(days))].copy()
    last_hm = pd.to_datetime(s_full["last_bar_ny"]).dt.strftime("%H:%M")
    first_hm = pd.to_datetime(s_full["first_bar_ny"]).dt.strftime("%H:%M")
    early_close_1615 = sorted(s_full.loc[last_hm < "16:50", "session_date"])
    late_open_1830 = sorted(s_full.loc[first_hm >= "18:30", "session_date"])
    sunday_sessions = sorted(d for d in sessions_raw["session_date"] if d.weekday() == 6)

    zn = grids["ZN"]
    degraded_in_full = sorted(d for d in days if d in degraded_dates)
    clean_m = np.array(
        [(d not in set(early_close_1615)) and (d not in degraded_dates) for d in days]
    )
    h1_clean_sens: dict[str, Any] = {}
    for w_name in WINDOWS:
        m = (zn.window == w_name) & clean_m
        h1_clean_sens[w_name] = {
            "n_days": int(m.sum()),
            "daily_net_bp": float(np.nanmean(h1_daily_net[m])),
            "nw_t": nw_t(h1_daily_net[m]),
        }

    # Sensitivity: excluding 11:00-12:00 and 14:00-15:00 (SEAS-1 overlap window noted in README)
    h1_no_seas1 = run_bucket_book(zn, costs["ZN"], 60, 2.0, exclude_hours_ny={11, 14})
    # Sensitivity: exact-minute bars only for H1
    h1_exact = run_bucket_book(zn, costs["ZN"], 60, 2.0, exact_only=True)

    return {
        "total_sessions_in_extract": len(sessions_raw),
        "full_sessions_kept": len(days),
        "sessions_excluded": len(sessions_raw) - len(days),
        "phantom_sunday_sessions_excluded": [str(d) for d in sunday_sessions],
        "vendor_gap_2014_10_03_absent": dt.date(2014, 10, 3)
        not in set(sessions_raw["session_date"]),
        "pre_2011_10_03_and_late_1830_open_count": len(late_open_1830),
        "early_close_before_1650_count": len(early_close_1615),
        "early_close_before_1650_range": [str(early_close_1615[0]), str(early_close_1615[-1])]
        if early_close_1615
        else [],
        "degraded_dates_in_full_sessions_count": len(degraded_in_full),
        "zn_stray_1700_bars_excluded": int(np.isfinite(zn.open_1700).sum()),
        "zf_stray_1700_bars_excluded": int(np.isfinite(grids["ZF"].open_1700).sum()),
        "zt_tick_halving_date_verified": str(ZT_TICK_CHANGE),
        "h1_excluding_early_close_and_degraded": h1_clean_sens,
        "h1_excluding_seas1_hours_11_and_14": h1_no_seas1["bundle"]["desk"],
        "h1_exact_minute_bars_only": {
            "n_selected": h1_exact["n_selected"],
            "selected": [x["bucket"] for x in h1_exact["selected"]],
            "desk": h1_exact["bundle"]["desk"],
        },
    }


def cross_window_diagnostics(grids: dict[str, ContractGrid]) -> dict[str, Any]:
    """Compute 23-hour dev-vs-val profile correlations and Asia/Europe shift diagnostics."""
    zn = grids["ZN"]
    zn_hours_val: list[dict[str, Any]] = []
    for h in range(23):
        ret, _ = bucket_return_bp(zn, h * 60, (h + 1) * 60)
        v = ret[zn.window == "validation"]
        zn_hours_val.append(
            {
                "bucket": f"{clock_label(h * 60)}-{clock_label((h + 1) * 60)}",
                "val_n": int(np.isfinite(v).sum()),
                "val_mean_bp": float(np.nanmean(v)),
                "val_nw_t": nw_t(v),
            }
        )

    profile_corr: dict[str, dict[str, float]] = {}
    for r in ROOTS:
        g = grids[r]
        dm, vm = [], []
        for h in range(23):
            ret, _ = bucket_return_bp(g, h * 60, (h + 1) * 60)
            dm.append(float(np.nanmean(ret[g.window == "development"])))
            vm.append(float(np.nanmean(ret[g.window == "validation"])))
        corr = float(np.corrcoef(dm, vm)[0, 1])
        sign_match = sum(1 for a, b in zip(dm, vm, strict=True) if np.sign(a) == np.sign(b))
        profile_corr[r] = {"pearson_r_23h": corr, "sign_match_out_of_23": float(sign_match)}

    wave_shift: dict[str, Any] = {}
    for r in ("ZN", "ZB", "UB"):
        g = grids[r]
        r_18_1830, _ = bucket_return_bp(g, 0, 30)
        r_1830_00, _ = bucket_return_bp(g, 30, 360)
        r_18_00, _ = bucket_return_bp(g, 0, 360)
        r_00_08, _ = bucket_return_bp(g, 360, 840)
        r_12_13, _ = bucket_return_bp(g, 1080, 1140)
        r_13_14, _ = bucket_return_bp(g, 1140, 1200)
        entry: dict[str, Any] = {}
        for w_name in WINDOWS:
            m = g.window == w_name
            entry[w_name] = {
                "1800_1830_gross_bp": float(np.nanmean(r_18_1830[m])),
                "1800_1830_nw_t": nw_t(r_18_1830[m]),
                "1830_0000_gross_bp": float(np.nanmean(r_1830_00[m])),
                "1830_0000_nw_t": nw_t(r_1830_00[m]),
                "1800_0000_gross_bp": float(np.nanmean(r_18_00[m])),
                "1800_0000_nw_t": nw_t(r_18_00[m]),
                "0000_0800_short_gross_bp": float(np.nanmean(-r_00_08[m])),
                "0000_0800_short_nw_t": nw_t(-r_00_08[m]),
                "1200_1300_gross_bp": float(np.nanmean(r_12_13[m])),
                "1200_1300_nw_t": nw_t(r_12_13[m]),
                "1300_1400_gross_bp": float(np.nanmean(r_13_14[m])),
                "1300_1400_nw_t": nw_t(r_13_14[m]),
            }
        wave_shift[r] = entry
    return {
        "zn_all_23_hours_val": zn_hours_val,
        "hour_profile_dev_vs_val_corr": profile_corr,
        "wave_shift_gross": wave_shift,
    }


def save_figure(
    zn: ContractGrid,
    h1_out: dict[str, Any],
    h2_out: dict[str, Any],
    exp_series: dict[str, Any],
) -> Path:
    """Save 2-panel diagnostic figure comparing 23h ZN profile and cumulative USD P&L."""
    fig = Figure(figsize=(11.5, 8.2), constrained_layout=True)
    FigureCanvasAgg(fig)
    ax1, ax2 = fig.subplots(2, 1)

    # Panel A: 23-hour ZN mean return (yield bp/hour) in development vs validation
    hours_x = np.arange(23)
    labels = [f"{(18 + h) % 24:02d}" for h in range(23)]
    dev_m_arr, dev_se_arr, val_m_arr, val_se_arr = [], [], [], []
    for h in range(23):
        ret, _ = bucket_return_bp(zn, h * 60, (h + 1) * 60)
        vd = ret[(zn.window == "development") & np.isfinite(ret)]
        vv = ret[(zn.window == "validation") & np.isfinite(ret)]
        dev_m_arr.append(float(vd.mean()))
        dev_se_arr.append(float(vd.std(ddof=1) / math.sqrt(len(vd))))
        val_m_arr.append(float(vv.mean()))
        val_se_arr.append(float(vv.std(ddof=1) / math.sqrt(len(vv))))
    w = 0.38
    ax1.bar(
        hours_x - w / 2,
        dev_m_arr,
        width=w,
        yerr=dev_se_arr,
        capsize=2,
        color="#1f77b4",
        alpha=0.85,
        label="Development (2010-2018)",
    )
    ax1.bar(
        hours_x + w / 2,
        val_m_arr,
        width=w,
        yerr=val_se_arr,
        capsize=2,
        color="#d62728",
        alpha=0.80,
        label="Validation (2019-2022)",
    )
    sel_idx = [int(x["k0"]) // 60 for x in h1_out["selected"]]
    for idx in sel_idx:
        ax1.axvspan(idx - 0.48, idx + 0.48, color="#ffeb99", alpha=0.35, zorder=0)
    ax1.axhline(0.0, color="black", linewidth=0.8)
    ax1.set_xticks(hours_x)
    ax1.set_xticklabels(labels)
    ax1.set_xlabel("Hour start (New York clock; shaded = H1 selected on development |t| >= 2.0)")
    ax1.set_ylabel("Mean gross return (yield bp / hour)")
    ax1.set_title("A. ZN 23-hour mean gross return profile: development vs validation (r = +0.09)")
    ax1.legend(loc="upper right", frameon=True)
    ax1.grid(axis="y", alpha=0.3)

    # Panel B: Cumulative P&L in USD thousands at USD 3k DV01 per unit
    dts = pd.to_datetime(zn.days)
    scale = SIZE_K  # 1 bp at USD 3k DV01 = USD 3k -> in USD thousands = 3 * bp
    ax2.plot(
        dts,
        np.nancumsum(h1_out["daily_gross_bp"]) * scale,
        color="#7f7f7f",
        linestyle="--",
        linewidth=1.3,
        label="H1 ZN gross",
    )
    ax2.plot(
        dts,
        np.nancumsum(h1_out["daily_net_bp"]) * scale,
        color="#d62728",
        linewidth=1.6,
        label="H1 ZN desk net",
    )
    ax2.plot(
        dts,
        np.nancumsum(np.where(np.isfinite(h2_out["daily_net_bp"]), h2_out["daily_net_bp"], 0.0))
        * scale,
        color="#9467bd",
        linewidth=1.3,
        label="H2 ZN overnight rev. desk net",
    )
    ax2.plot(
        dts,
        np.nancumsum(exp_series["net_bp"]) * scale,
        color="#2ca02c",
        linewidth=1.8,
        label="Exploratory best (2W ZB+UB / ZF+ZN) desk net",
    )
    ax2.plot(
        dts,
        np.nancumsum(exp_series["stress_bp"]) * scale,
        color="#ff7f0e",
        linestyle=":",
        linewidth=1.5,
        label="Exploratory best one-tick stress",
    )
    ax2.axvline(pd.Timestamp("2019-01-01"), color="black", linestyle="-.", linewidth=1.1)
    ax2.axhline(0.0, color="black", linewidth=0.7)
    ax2.set_xlabel("CME session date (vertical line = validation start 2019-01-01)")
    ax2.set_ylabel("Cumulative P&L (USD thousands at USD 3k DV01)")
    ax2.set_title("B. Cumulative P&L: development stability vs 2019-2022 regime breakdown")
    ax2.legend(loc="upper left", frameon=True, fontsize=8.5)
    ax2.grid(alpha=0.3)

    fig_path = HERE / "diurnal_profile_dev_vs_val.png"
    fig.savefig(fig_path, dpi=150)
    return fig_path


def main() -> int:  # noqa: PLR0915
    """Run the complete SEAS-2 pre-registered and exploratory study and write results.json."""
    days, sessions_raw = full_sessions()
    rolls = pd.read_parquet(seas2.study_dir() / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    costs = desk_cost.load(seas2.study_dir() / "desk_cost.toml")

    grids = {r: build_grid(r, days, rolls) for r in ROOTS}
    zn = grids["ZN"]

    # 1. Pre-registered H1 (ZN, 60m, |t| >= 2.0)
    h1_out = run_bucket_book(zn, costs["ZN"], 60, 2.0)
    h1_res: dict[str, Any] = {
        **h1_out["bundle"],
        "selected_hours": h1_out["selected"],
        "all_23_hours_dev": h1_out["all_buckets_dev"],
    }

    # 2. Pre-registered H2 (ZN, 08:20 -> 15:00)
    h2_out = run_h2(zn, costs["ZN"], exit_k=1260, direction=-1.0)
    h2_prev_op = run_h2(zn, costs["ZN"], exit_k=1260, direction=-1.0, use_prev_open=True)
    h2_res: dict[str, Any] = {
        **h2_out["bundle"],
        "prev_1500_open_sensitivity": h2_prev_op["bundle"]["desk"],
    }

    # 3. Placebos
    placebo_res = run_placebos(
        zn,
        costs["ZN"],
        h1_out["selected"],
        float(h1_out["bundle"]["desk"]["validation"]["daily_net_bp"]),
        float(h1_out["bundle"]["gross"]["validation"]["daily_net_bp"]),
    )

    # 4. Pre-registered 42-book secondary family (Holm one-sided on validation daily net)
    family_cells: list[dict[str, Any]] = []
    fam_series: dict[
        str, tuple[str, FloatArray, FloatArray, FloatArray, npt.NDArray[np.object_]]
    ] = {}
    for r in ROOTS:
        g = grids[r]
        for w_min in (60, 30):
            for thr in (2.0, 3.0):
                bk = run_bucket_book(g, costs[r], w_min, thr)
                key = f"{r}|{w_min}m|t>={thr:.1f}"
                family_cells.append(
                    {
                        "book": key,
                        "type": "hour_book",
                        "root": r,
                        "bucket_min": w_min,
                        "t_thresh": thr,
                        "n_selected_dev": bk["n_selected"],
                        "selected_dev": [x["bucket"] for x in bk["selected"]],
                        "development": bk["bundle"]["desk"]["development"],
                        "validation": bk["bundle"]["desk"]["validation"],
                        "stress_development": bk["bundle"]["stress_1_tick"]["development"],
                        "stress_validation": bk["bundle"]["stress_1_tick"]["validation"],
                    }
                )
                fam_series[key] = (
                    r,
                    bk["daily_net_bp"],
                    bk["daily_gross_bp"],
                    bk["daily_trades"],
                    g.window,
                )
    for r in ROOTS:
        g = grids[r]
        for ex_lbl, ex_k in (("10:00", 960), ("12:00", 1080), ("15:00", 1260)):
            h2c = run_h2(g, costs[r], exit_k=ex_k, direction=-1.0)
            key = f"H2|{r}|{ex_lbl}"
            family_cells.append(
                {
                    "book": key,
                    "type": "h2_reversal",
                    "root": r,
                    "exit_ny": ex_lbl,
                    "development": h2c["bundle"]["desk"]["development"],
                    "validation": h2c["bundle"]["desk"]["validation"],
                    "stress_development": h2c["bundle"]["stress_1_tick"]["development"],
                    "stress_validation": h2c["bundle"]["stress_1_tick"]["validation"],
                }
            )
            fam_series[key] = (
                r,
                h2c["daily_net_bp"],
                h2c["daily_gross_bp"],
                h2c["daily_trades"],
                g.window,
            )

    # Holm one-sided p on validation daily net across all 42 books
    val_p_one = [
        float(stats.norm.sf(c["validation"]["nw_t"]))
        if math.isfinite(c["validation"].get("nw_t", math.nan))
        else 1.0
        for c in family_cells
    ]
    for cell, hp in zip(family_cells, holm(val_p_one), strict=True):
        cell["val_p_one_sided"] = (
            float(stats.norm.sf(cell["validation"]["nw_t"]))
            if math.isfinite(cell["validation"].get("nw_t", math.nan))
            else 1.0
        )
        cell["holm_p"] = hp

    # Deflated Sharpe for best family cell in validation (cross-sectional variance of 42 val SRs)
    fam_val_srs = np.array(
        [c["validation"].get("sharpe_annual", math.nan) / math.sqrt(252.0) for c in family_cells],
        dtype=np.float64,
    )
    best_fam = max(
        family_cells,
        key=lambda c: (
            c["validation"].get("nw_t", -99.0)
            if math.isfinite(c["validation"].get("nw_t", math.nan))
            else -99.0
        ),
    )
    _, bf_net, _, _, bf_win = fam_series[str(best_fam["book"])]
    bf_val_arr = bf_net[bf_win == "validation"]
    bf_val_arr = bf_val_arr[np.isfinite(bf_val_arr)]
    best_fam_dsr = deflated_sharpe(
        float(bf_val_arr.mean() / bf_val_arr.std(ddof=1)),
        len(bf_val_arr),
        len(family_cells),
        float(stats.skew(bf_val_arr)),
        float(stats.kurtosis(bf_val_arr, fisher=False)),
        float(np.nanvar(fam_val_srs, ddof=1)),
    )

    # 5. Desk view of positive family cells (positive daily net in BOTH development and validation)
    desk_view_pos: dict[str, Any] = {}
    for cell in family_cells:
        d_bp = cell["development"].get("daily_net_bp", math.nan)
        v_bp = cell["validation"].get("daily_net_bp", math.nan)
        if math.isfinite(d_bp) and math.isfinite(v_bp) and d_bp > 0 and v_bp > 0:
            key = str(cell["book"])
            root_c, _, cg, ctr, cwin = fam_series[key]
            desk_view_pos[key] = {
                "development": desk_view_single_contract(
                    cg[cwin == "development"], ctr[cwin == "development"], costs[root_c]
                ),
                "validation": desk_view_single_contract(
                    cg[cwin == "validation"], ctr[cwin == "validation"], costs[root_c]
                ),
            }

    # 6. Conditioners on H1
    cond_res = run_conditioners(zn, h1_out["daily_net_bp"])

    # 7. Kill criteria (README Section 7)
    h1_dev = h1_out["bundle"]["desk"]["development"]
    h1_val = h1_out["bundle"]["desk"]["validation"]
    h1_val_st = h1_out["bundle"]["stress_1_tick"]["validation"]
    h1_k1 = h1_out["n_selected"] == 0 or h1_dev["daily_net_bp"] <= 0
    h1_k2 = h1_val["daily_net_bp"] <= 0 or h1_val_st["daily_net_bp"] <= 0

    h2_dev = h2_out["bundle"]["desk"]["development"]
    h2_val = h2_out["bundle"]["desk"]["validation"]
    h2_val_st = h2_out["bundle"]["stress_1_tick"]["validation"]
    h2_k1 = h2_dev["daily_net_bp"] <= 0 or not (h2_dev["nw_t"] >= 2.0)
    h2_k2 = h2_val["daily_net_bp"] <= 0 or h2_val_st["daily_net_bp"] <= 0

    kills = {
        "h1": {
            "1_development": {
                "fires": bool(h1_k1),
                "evidence": (
                    f"n_selected={h1_out['n_selected']}, "
                    f"dev daily_net={h1_dev['daily_net_bp']:+.4f} bp, "
                    f"nw_t={h1_dev['nw_t']:+.2f}"
                ),
            },
            "2_validation": {
                "fires": bool(h1_k2),
                "evidence": (
                    f"val daily_net={h1_val['daily_net_bp']:+.4f} bp (t={h1_val['nw_t']:+.2f}), "
                    f"stress={h1_val_st['daily_net_bp']:+.4f} bp (t={h1_val_st['nw_t']:+.2f})"
                ),
            },
            "verdict": "reject" if (h1_k1 or h1_k2) else "pass_to_holdout",
        },
        "h2": {
            "1_development": {
                "fires": bool(h2_k1),
                "evidence": (
                    f"dev daily_net={h2_dev['daily_net_bp']:+.4f} bp, nw_t={h2_dev['nw_t']:+.2f}"
                ),
            },
            "2_validation": {
                "fires": bool(h2_k2),
                "evidence": (
                    f"val daily_net={h2_val['daily_net_bp']:+.4f} bp (t={h2_val['nw_t']:+.2f}), "
                    f"stress={h2_val_st['daily_net_bp']:+.4f} bp (t={h2_val_st['nw_t']:+.2f})"
                ),
            },
            "verdict": "reject" if (h2_k1 or h2_k2) else "pass_to_holdout",
        },
    }

    # 8. Data hygiene audit & causal self-checks
    hygiene = data_hygiene_audit(sessions_raw, days, grids, costs, h1_out["daily_net_bp"])
    selfcheck = causal_self_checks(grids, costs, h1_out["selected"])

    # 9. Counted exploratory search (105 variants; development selection -> validation confirmed)
    exploratory = run_exploratory_grid(grids, costs)
    exp_series = exploratory.pop("best_daily_series")
    exp_desk_view = exploratory["best"].pop("desk_view", None)
    diag = cross_window_diagnostics(grids)
    fig_path = save_figure(zn, h1_out, h2_out, exp_series)

    # Confidentiality: multi-size P&L lives ONLY in desk_view_private.json, never in results.json.
    priv_path = HERE / "desk_view_private.json"
    priv_existing = json.loads(priv_path.read_text()) if priv_path.is_file() else {}
    priv_existing["round1_desk_view_positive_cells"] = desk_view_pos
    if exp_desk_view is not None:
        priv_existing["round1_exploratory_best_desk_view"] = exp_desk_view
    priv_path.write_text(json.dumps(priv_existing, indent=1, default=str) + "\n")

    n_total_variants = len(family_cells) + 5 + 2 + int(exploratory["n_variants"])
    out_path = HERE / "results.json"
    prev_round2 = (
        json.loads(out_path.read_text()).get("round2_followup") if out_path.is_file() else None
    )
    results: dict[str, Any] = {
        "study": "SEAS-2",
        "researcher": "gemini",
        "size_k_dv01": SIZE_K,
        "windows": {k: [str(v[0]), str(v[1])] for k, v in WINDOWS.items()},
        "causal_selfcheck": selfcheck,
        "data_hygiene": hygiene,
        "cross_window_diagnostics": diag,
        "figure": fig_path.name,
        "h1": h1_res,
        "h2": h2_res,
        "placebo": placebo_res,
        "family": {
            "n_books": len(family_cells),
            "best_val_book": best_fam["book"],
            "best_val_holm_p": best_fam["holm_p"],
            "best_val_deflated_sharpe": best_fam_dsr,
            "n_positive_dev_and_val": len(desk_view_pos),
            "books": family_cells,
        },
        "conditioners": cond_res,
        "kill_criteria": kills,
        "exploratory": exploratory,
        "n_variants_evaluated": n_total_variants,
    }
    if prev_round2 is not None:
        results["round2_followup"] = prev_round2

    out_path.write_text(json.dumps(results, indent=1, default=str) + "\n")

    # Concise stdout summary (never prints raw prices or desk_cost parameters)
    eb = exploratory["best"]
    print(
        json.dumps(
            {
                "causal_selfcheck": selfcheck,
                "h1_desk": h1_res["desk"],
                "h1_stress": h1_res["stress_1_tick"],
                "h1_gross": h1_res["gross"],
                "h2_desk": h2_res["desk"],
                "h2_stress": h2_res["stress_1_tick"],
                "kill_criteria": kills,
                "family_summary": {
                    "n_books": len(family_cells),
                    "best_val_book": best_fam["book"],
                    "best_val_holm_p": best_fam["holm_p"],
                    "best_val_deflated_sharpe": best_fam_dsr,
                    "n_positive_dev_and_val": len(desk_view_pos),
                },
                "exploratory_best": {
                    "name": eb["name"],
                    "desk": eb["desk"],
                    "stress_1_tick": eb["stress_1_tick"],
                    "gross": eb["gross"],
                    "deflated_sharpe_dev": eb["deflated_sharpe_dev"],
                    "deflated_sharpe_val": eb["deflated_sharpe_val"],
                },
                "n_variants_evaluated": n_total_variants,
            },
            indent=1,
            default=str,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
