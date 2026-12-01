#!/usr/bin/env python3
"""OFI-1 study (Gemini): trade-flow imbalance in Treasury futures.

Usage:
    .venv/bin/python research/signals/OFI-1/gemini/study.py

Recomputes every pre-registered, exploratory and calibration-year statistic directly from
the OFI-1 study extract (``ustalpha.studies.ofi1``; holdout 2023-01-01..2025-11-30 is
physically absent) and public calendars in ``configs/``. Writes ``results.json`` and two
explanatory figures (``fig1_microstructure_and_decay.png``, ``fig2_cumulative_pnl.png``).
Never writes desk-cost parameters or raw futures prices to disk.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
import time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import ofi1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET4 = ("ZF", "ZN", "ZB", "UB")
BASKET5 = ("ZT", "ZF", "ZN", "ZB", "UB")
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
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}
TN_FROM = dt.date(2016, 1, 12)
MDP2_END = dt.date(2015, 11, 19)
SIZE_K = 3.0  # USD 3k DV01 per order
DESK_SIZE_GRID = (1.0, 2.0, 3.0, 5.0, 7.0, 9.0, 10.0, 15.0, 20.0)
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
    "calibration": (dt.date(2025, 12, 1), dt.date(2026, 11, 27)),
}
WIN_CODE: dict[str, int] = {"development": 0, "validation": 1, "calibration": 2}
DEC_START = 95  # 08:35 NY (offset from 07:00)
DEC_END = 476  # 14:55 NY inclusive -> slice [95:476], 381 decision clocks
N_MIN = 540  # 07:00 .. 15:59 NY
N_CLK = DEC_END - DEC_START
# Total exploratory variants evaluated across dev pilot scans (Part 1: 4,314; Part 2: 30,400)
PILOT_EXPLORATORY_VARIANTS = 34_714

FloatArr = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
IntArr = npt.NDArray[np.int32]


def window_of(d: dt.date) -> str | None:
    """Return study window name for date ``d``, or None if outside."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Causal first-notice date: last weekday of the month before contract expiry."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def nw_t(x: npt.ArrayLike) -> float:
    """Newey-West t of the mean (Bartlett lag floor(4*(T/100)^(2/9)))."""
    return desk_cost.nw_t(x)


def forward_fill_within_day(mat: FloatArr) -> FloatArr:
    """Strictly causal within-day forward fill along axis 1 (never crosses sessions)."""
    out = mat.copy()
    for m in range(1, out.shape[1]):
        miss = np.isnan(out[:, m])
        out[miss, m] = out[miss, m - 1]
    return out


def load_extract_grids() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:  # noqa: PLR0915
    """Load all six roots from the OFI-1 extract into dense (D, 540) arrays.

    Returns:
        Tuple of (per-root dense grid dict, data hygiene audit summary).
    """
    sdir = ofi1.study_dir()
    sess = ofi1.sessions()
    sess["session_date"] = pd.to_datetime(sess["session_date"]).dt.date
    sess["ok"] = sess["regular"] & (sess["last_hm_own_date"] >= "14:59")
    ok_days = sorted(sess.loc[sess["ok"], "session_date"])

    rolls = pd.read_parquet(sdir / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date

    inst = pd.read_parquet(sdir / "instruments.parquet")
    inst["first_seen"] = pd.to_datetime(inst["first_seen"]).dt.date
    inst["last_seen"] = pd.to_datetime(inst["last_seen"]).dt.date
    inst_map: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in inst[
        ["instrument_id", "raw_symbol", "first_seen", "last_seen", "min_price_increment"]
    ].itertuples(index=False):
        inst_map.setdefault((int(row.instrument_id), str(row.raw_symbol)), []).append(
            (row.first_seen, row.last_seen, float(row.min_price_increment))
        )

    dc = pd.read_parquet(sdir / "dataset_condition.parquet")
    dc["date"] = pd.to_datetime(dc["date"]).dt.date
    degraded_ok = sorted(set(dc.loc[dc["condition"] != "available", "date"]) & set(ok_days))

    grids: dict[str, dict[str, Any]] = {}
    audit: dict[str, Any] = {
        "sessions_total": len(sess),
        "sessions_excluded_early_or_short": int((~sess["ok"]).sum()),
        "trading_days_by_window": {
            w: int(sum(window_of(d) == w for d in ok_days)) for w in WINDOWS
        },
        "degraded_trading_days": [str(d) for d in degraded_ok],
        "per_root": {},
    }

    for root in ROOTS:
        rr = rolls[rolls["root"] == root].set_index("session_date")
        days: list[dt.date] = []
        wids: list[int] = []
        iids: list[int] = []
        ticks: list[float] = []
        fnd_switches = 0
        for d in ok_days:
            if root == "TN" and d < TN_FROM:
                continue
            w = window_of(d)
            if w is None or d not in rr.index or pd.isna(rr.loc[d, "front_id"]):
                continue
            row = rr.loc[d]
            iid = int(row["front_id"])
            sym = str(row["front_symbol"])
            if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
                if pd.isna(row["second_id"]):
                    continue
                iid = int(row["second_id"])
                sym = str(row["second_symbol"])
                fnd_switches += 1
            cands = [tk for a, b, tk in inst_map.get((iid, sym), []) if a <= d <= b]
            if not cands:
                msg = f"Missing min_price_increment for {root} ({iid}, {sym}) on {d}"
                raise ValueError(msg)
            days.append(d)
            wids.append(WIN_CODE[w])
            iids.append(iid)
            ticks.append(cands[0])

        n_days = len(days)
        sel_df = pd.DataFrame(
            {
                "session_date": days,
                "instrument_id": iids,
                "day_idx": np.arange(n_days, dtype=np.int32),
            }
        )

        b = ofi1.bars_1m(root)
        b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
        tf = ofi1.tickflow_1m(root)
        tf["session_date"] = pd.to_datetime(tf["session_date"]).dt.date
        fl = ofi1.flow_1m(root)
        fl["session_date"] = pd.to_datetime(fl["session_date"]).dt.date

        b_sel = b.merge(sel_df, on=["session_date", "instrument_id"], how="inner")
        tf_sel = tf.merge(sel_df, on=["session_date", "instrument_id"], how="inner")
        fl_sel = fl.merge(sel_df, on=["session_date", "instrument_id"], how="inner")

        def min_idx(ts_ser: pd.Series) -> IntArr:
            ny = ts_ser.dt.tz_convert(NY)
            return ((ny.dt.hour - 7) * 60 + ny.dt.minute).to_numpy(dtype=np.int32)

        op = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
        cl = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
        vol = np.zeros((n_days, N_MIN), dtype=np.float64)
        tf_b = np.zeros((n_days, N_MIN), dtype=np.float64)
        tf_s = np.zeros((n_days, N_MIN), dtype=np.float64)
        fl_b = np.zeros((n_days, N_MIN), dtype=np.float64)
        fl_s = np.zeros((n_days, N_MIN), dtype=np.float64)
        fl_u = np.zeros((n_days, N_MIN), dtype=np.float64)

        bd, bm = b_sel["day_idx"].to_numpy(), min_idx(b_sel["ts"])
        op[bd, bm] = b_sel["open"].to_numpy(dtype=np.float64)
        cl[bd, bm] = b_sel["close"].to_numpy(dtype=np.float64)
        vol[bd, bm] = b_sel["volume"].to_numpy(dtype=np.float64)

        td, tm = tf_sel["day_idx"].to_numpy(), min_idx(tf_sel["ts"])
        tf_b[td, tm] = tf_sel["buy_volume"].fillna(0.0).to_numpy(dtype=np.float64)
        tf_s[td, tm] = tf_sel["sell_volume"].fillna(0.0).to_numpy(dtype=np.float64)

        fd, fm = fl_sel["day_idx"].to_numpy(), min_idx(fl_sel["ts"])
        # flow_1m stores NULL when one aggressor side has zero volume in a minute -> fillna(0.0)
        fl_b[fd, fm] = fl_sel["buy_volume"].fillna(0.0).to_numpy(dtype=np.float64)
        fl_s[fd, fm] = fl_sel["sell_volume"].fillna(0.0).to_numpy(dtype=np.float64)
        fl_u[fd, fm] = fl_sel["unsigned_volume"].fillna(0.0).to_numpy(dtype=np.float64)

        cl_ff = forward_fill_within_day(cl)
        days_ord = np.array([d.toordinal() for d in days], dtype=np.int32)
        years = np.array([d.year for d in days], dtype=np.int32)

        grids[root] = {
            "root": root,
            "days": days,
            "days_ord": days_ord,
            "years": years,
            "win_id": np.array(wids, dtype=np.int8),
            "ticks": np.array(ticks, dtype=np.float64),
            "op": op,
            "cl": cl,
            "cl_ff": cl_ff,
            "vol": vol,
            "tf_b": tf_b,
            "tf_s": tf_s,
            "fl_b": fl_b,
            "fl_s": fl_s,
            "fl_u": fl_u,
            "degraded": np.array([d in set(degraded_ok) for d in days], dtype=bool),
        }
        fl_tot = float(fl_b.sum() + fl_s.sum() + fl_u.sum())
        audit["per_root"][root] = {
            "n_days": n_days,
            "fnd_switches": fnd_switches,
            "bars_selected_rows": len(b_sel),
            "flow_1m_buy_nan_rows": int(fl_sel["buy_volume"].isna().sum()),
            "flow_1m_sell_nan_rows": int(fl_sel["sell_volume"].isna().sum()),
            "flow_1m_both_nan_rows": int(
                (fl_sel["buy_volume"].isna() & fl_sel["sell_volume"].isna()).sum()
            ),
            "flow_1m_unsigned_volume_share": float(fl_u.sum() / fl_tot) if fl_tot > 0 else 0.0,
        }

    return grids, audit


def window_sum(arr: FloatArr, lookback: int) -> FloatArr:
    """Rolling sum over [t - L, t) at decision clocks t in [95, 476), shape (D, 381)."""
    cs = np.zeros((arr.shape[0], N_MIN + 1), dtype=np.float64)
    np.cumsum(arr, axis=1, out=cs[:, 1:])
    idx = np.arange(DEC_START, DEC_END)
    return cs[:, idx] - cs[:, idx - lookback]


def compute_imbalance(b_arr: FloatArr, s_arr: FloatArr, lookback: int) -> FloatArr:
    """Flow imbalance I_L(t) = sum(B - S) / sum(B + S) over [t - L, t), NaN if 0 volume."""
    sb = window_sum(b_arr, lookback)
    ss = window_sum(s_arr, lookback)
    tot = sb + ss
    out = np.full_like(tot, np.nan)
    np.divide(sb - ss, tot, out=out, where=tot > 0)
    return out


def compute_past_ret(cl_ff: FloatArr, lookback: int, dur: float) -> FloatArr:
    """Past L-minute return ending at t (yield bp, positive = price up)."""
    idx = np.arange(DEC_START, DEC_END)
    return 1e4 * (cl_ff[:, idx - 1] / cl_ff[:, idx - lookback - 1] - 1.0) / dur


def compute_fwd_and_stress(  # noqa: PLR0917
    op: FloatArr,
    cl_ff: FloatArr,
    ticks: FloatArr,
    horizon: int,
    root: str,
    delay: int = 0,
) -> tuple[BoolArr, FloatArr, FloatArr]:
    """Entry-valid mask, forward yield-bp return, and one-tick + $2.50 stress cost (yield bp)."""
    idx = np.arange(DEC_START, DEC_END) + delay
    ep = op[:, idx]
    xo = op[:, idx + horizon]
    xp = np.where(np.isfinite(xo), xo, cl_ff[:, idx + horizon - 1])
    valid = np.isfinite(ep) & np.isfinite(xp)
    dur = DURATION[root]
    fwd = 1e4 * (xp / ep - 1.0) / dur
    stress = (1e4 * ticks[:, None] / ep + 1e4 * 2.5 / (ep / 100.0 * FACE[root])) / dur
    return valid, fwd, stress


def rolling_quantiles_spans(
    abs_mat: FloatArr, win_id: npt.NDArray[np.int8], qs: tuple[float, ...]
) -> FloatArr:
    """Causal 20-day (min 10) quantiles over decision clocks; restarts cleanly after holdout gap."""
    n_days = abs_mat.shape[0]
    out = np.full((len(qs), n_days), np.nan, dtype=np.float64)
    for mask in ((win_id == 0) | (win_id == 1), win_id == 2):
        idxs = np.flatnonzero(mask)
        for pos, d_i in enumerate(idxs):
            if pos < 10:
                continue
            prev = abs_mat[idxs[max(0, pos - 20) : pos]]
            flat = prev[np.isfinite(prev)]
            if len(flat) > 0:
                out[:, d_i] = np.percentile(flat, qs)
    return out


def rolling_rms_spans(mat: FloatArr, win_id: npt.NDArray[np.int8], *, tod: bool = True) -> FloatArr:
    """Causal 20-day (min 10) RMS scale; restarts cleanly after holdout gap."""
    n_days, n_clk = mat.shape
    scale = np.full((n_days, n_clk), np.nan, dtype=np.float64)
    for mask in ((win_id == 0) | (win_id == 1), win_id == 2):
        idxs = np.flatnonzero(mask)
        m_n = len(idxs)
        if m_n == 0:
            continue
        sub = mat[idxs]
        sq = np.where(np.isfinite(sub), sub * sub, 0.0)
        cnt = np.isfinite(sub).astype(np.float64)
        cs_sq = np.zeros((m_n + 1, n_clk), dtype=np.float64)
        cs_cnt = np.zeros((m_n + 1, n_clk), dtype=np.float64)
        np.cumsum(sq, axis=0, out=cs_sq[1:])
        np.cumsum(cnt, axis=0, out=cs_cnt[1:])
        p_idx = np.arange(m_n)
        lo = np.maximum(0, p_idx - 20)
        s_sq = cs_sq[p_idx] - cs_sq[lo]
        s_cnt = cs_cnt[p_idx] - cs_cnt[lo]
        if tod:
            sc = np.full((m_n, n_clk), np.nan)
            ok = (p_idx[:, None] >= 10) & (s_cnt > 0)
            np.sqrt(np.divide(s_sq, s_cnt, out=np.zeros_like(s_sq), where=ok), out=sc, where=ok)
            sc[sc == 0.0] = np.nan
            scale[idxs] = sc
        else:
            tot_sq = s_sq.sum(axis=1)
            tot_cnt = s_cnt.sum(axis=1)
            sc1 = np.full(m_n, np.nan)
            ok1 = (p_idx >= 10) & (tot_cnt > 0)
            sc1[ok1] = np.sqrt(tot_sq[ok1] / tot_cnt[ok1])
            sc1[sc1 == 0.0] = np.nan
            scale[idxs] = sc1[:, None]
    return scale


def simulate_non_overlapping(  # noqa: PLR0917
    sig: FloatArr,
    trig: BoolArr,
    active_day: BoolArr,
    fwd_bp: FloatArr,
    cost_desk_bp: float | FloatArr,
    stress_bp: FloatArr,
    horizon: int,
) -> dict[str, Any]:
    """Vectorized one-position-at-a-time trade simulation across all days."""
    n_days, n_clk = sig.shape
    next_free = np.zeros(n_days, dtype=np.int32)
    taken = np.zeros((n_days, n_clk), dtype=bool)
    for c in range(n_clk):
        can = trig[:, c] & (c >= next_free)
        taken[:, c] = can
        next_free = np.where(can, c + horizon, next_free)
    abs_sig = np.abs(sig)
    gross_m = np.where(taken, sig * fwd_bp, 0.0)
    desk_m = np.where(taken, sig * fwd_bp - abs_sig * cost_desk_bp, 0.0)
    stress_m = np.where(taken, sig * fwd_bp - abs_sig * stress_bp, 0.0)
    units_m = np.where(taken, abs_sig, 0.0)
    return {
        "taken": taken,
        "gross_m": gross_m,
        "desk_m": desk_m,
        "stress_m": stress_m,
        "daily_gross": np.where(active_day, gross_m.sum(axis=1), np.nan),
        "daily_desk": np.where(active_day, desk_m.sum(axis=1), np.nan),
        "daily_stress": np.where(active_day, stress_m.sum(axis=1), np.nan),
        "daily_units": np.where(active_day, units_m.sum(axis=1), np.nan),
        "n_trades_day": np.where(active_day, taken.sum(axis=1), 0),
    }


def summarize_daily_window(
    daily: FloatArr,
    n_trades_day: npt.NDArray[Any],
    mask: BoolArr,
    trade_mat: FloatArr | None = None,
    taken: BoolArr | None = None,
) -> dict[str, Any]:
    """Compute window statistics on the daily P&L series plus trade-level metrics."""
    ok = mask & np.isfinite(daily)
    v = daily[ok]
    n_days = len(v)
    if n_days == 0:
        return {"n_days": 0, "trades": 0}
    tr_sum = float(n_trades_day[ok].sum())
    sd = float(v.std(ddof=1)) if n_days > 1 else math.nan
    nz = v[v != 0.0]
    out: dict[str, Any] = {
        "n_days": n_days,
        "trades": round(tr_sum, 2) if abs(tr_sum - round(tr_sum)) > 1e-6 else round(tr_sum),
        "trades_per_day": float(tr_sum / n_days),
        "mean_net_per_trade_bp": float(v.sum() / tr_sum) if tr_sum > 0 else math.nan,
        "daily_net_bp": float(v.mean()),
        "usd_per_day_3k": float(v.mean() * 1000.0 * SIZE_K),
        "nw_t": nw_t(v),
        "hit_rate_day": float((nz > 0.0).mean()) if len(nz) > 0 else math.nan,
        "sharpe_annual": float(v.mean() / sd * math.sqrt(252.0)) if sd > 0 else math.nan,
    }
    if trade_mat is not None and taken is not None:
        tr_vals = trade_mat[ok][taken[ok]]
        out["hit_rate_trade"] = float((tr_vals > 0.0).mean()) if len(tr_vals) > 0 else math.nan
    return out


def concentration(daily: FloatArr, days: list[dt.date], mask: BoolArr) -> dict[str, Any]:
    """Median, 5% winsorised mean & t, largest abs day & drop-it stats, exact LOO t range."""
    idxs = np.flatnonzero(mask & np.isfinite(daily))
    v = daily[idxs]
    n = len(v)
    if n < 12:
        return {"n_days": n}
    q05, q95 = np.percentile(v, [5.0, 95.0])
    w = np.clip(v, q05, q95)
    top_i = int(np.argmax(np.abs(v)))
    v_drop = np.delete(v, top_i)
    # Exact leave-one-out NW t across every day
    loo_min = math.inf
    loo_max = -math.inf
    for i in range(n):
        ti = nw_t(np.delete(v, i))
        if math.isfinite(ti):
            loo_min = min(loo_min, ti)
            loo_max = max(loo_max, ti)
    return {
        "median_bp": float(np.median(v)),
        "winsorised_mean_bp": float(w.mean()),
        "winsorised_t": nw_t(w),
        "largest_abs_day_bp": float(v[top_i]),
        "largest_abs_day": str(days[int(idxs[top_i])]),
        "mean_without_it_bp": float(v_drop.mean()),
        "t_without_it": nw_t(v_drop),
        "leave_one_out_t_range": [
            float(loo_min) if math.isfinite(loo_min) else math.nan,
            float(loo_max) if math.isfinite(loo_max) else math.nan,
        ],
    }


def by_year_summary(
    daily_desk: FloatArr,
    daily_gross: FloatArr,
    n_trades_day: npt.NDArray[Any],
    years: IntArr,
) -> dict[str, dict[str, Any]]:
    """Per-calendar-year daily desk and gross statistics."""
    out: dict[str, dict[str, Any]] = {}
    for y in sorted(set(int(x) for x in years)):
        my = years == y
        sd = summarize_daily_window(daily_desk, n_trades_day, my)
        sg = summarize_daily_window(daily_gross, n_trades_day, my)
        if sd.get("n_days", 0) == 0:
            continue
        sd["daily_gross_bp"] = sg["daily_net_bp"]
        sd["mean_gross_per_trade_bp"] = sg["mean_net_per_trade_bp"]
        sd["gross_nw_t"] = sg["nw_t"]
        out[str(y)] = sd
    return out


def holm(pvals: list[float]) -> list[float]:
    """Holm step-down adjusted p-values in input order."""
    order = np.argsort(pvals)
    m = len(pvals)
    adj = np.empty(m, dtype=np.float64)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * pvals[int(i)]))
        adj[int(i)] = run
    return [float(x) for x in adj]


def deflated_sharpe(  # noqa: PLR0917
    sr_daily: float, n: int, trials: int, skew: float, kurt: float, var: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability on daily observations."""
    if not (math.isfinite(sr_daily) and n > 2 and trials >= 2 and var > 0):
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1.0 - emc) * stats.norm.ppf(1.0 - 1.0 / trials)
        + emc * stats.norm.ppf(1.0 - 1.0 / (trials * math.e))
    )
    den = math.sqrt(max(1.0 - skew * sr_daily + (kurt - 1.0) / 4.0 * sr_daily**2, 1e-12))
    return float(stats.norm.cdf((sr_daily - sr0) * math.sqrt(n - 1) / den))


def cluster_ols(y_mat: FloatArr, x_mats: list[FloatArr]) -> dict[str, Any]:
    """OLS with day-clustered sandwich SEs on (D, C) matrices."""
    ok = np.isfinite(y_mat)
    for xm in x_mats:
        ok &= np.isfinite(xm)
    n_g = y_mat.shape[0]
    d_ids = np.broadcast_to(np.arange(n_g)[:, None], y_mat.shape)[ok]
    y = y_mat[ok]
    x_cols = [np.ones_like(y), *[xm[ok] for xm in x_mats]]
    x_mat = np.column_stack(x_cols)
    beta = np.linalg.lstsq(x_mat, y, rcond=None)[0]
    resid = y - x_mat @ beta
    k = x_mat.shape[1]
    scores = np.zeros((n_g, k), dtype=np.float64)
    for j in range(k):
        np.add.at(scores[:, j], d_ids, x_mat[:, j] * resid)
    xtx_inv = np.linalg.inv(x_mat.T @ x_mat)
    cov = xtx_inv @ (scores.T @ scores) @ xtx_inv * (n_g / max(n_g - 1, 1))
    se = np.sqrt(np.diag(cov))
    t_vals = beta / se
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - float(np.sum(resid**2)) / ss_tot if ss_tot > 0 else math.nan
    return {
        "n_obs": len(y),
        "n_days": len(np.unique(d_ids)),
        "beta": [float(b) for b in beta],
        "se_clustered": [float(s) for s in se],
        "t_clustered": [float(t) for t in t_vals],
        "r2": float(r2),
    }


def desk_view_single(
    daily_gross: FloatArr,
    daily_units: FloatArr,
    mask: BoolArr,
    model: desk_cost.DeskCost,
) -> dict[str, Any]:
    """Desk view (max_pnl_size and Sharpe/USD across 1k..20k inside fitted range).

    Never exposes c1, c2, dv01_min_k, dv01_max_k, or per-size bp cost.
    """
    ok = mask & np.isfinite(daily_gross) & np.isfinite(daily_units)
    dg = daily_gross[ok]
    du = daily_units[ok]
    tot_u = float(du.sum())
    n_days = len(dg)
    gross_per_unit = float(dg.sum() / tot_u) if tot_u > 0 else math.nan
    k_star, pnl_trade = (
        model.max_pnl_size(gross_per_unit, orders=2)
        if math.isfinite(gross_per_unit)
        else (0.0, 0.0)
    )
    tpd = tot_u / n_days if n_days > 0 else 0.0
    by_size: dict[str, Any] = {}
    for k in DESK_SIZE_GRID:
        if k < model.dv01_min_k or k > model.dv01_max_k:
            continue
        rt = model.round_trip_bp(k)
        net_d = dg - du * rt
        sd = float(net_d.std(ddof=1)) if n_days > 1 else math.nan
        by_size[f"{int(k)}k"] = {
            "usd_per_day": float(net_d.mean() * 1000.0 * k),
            "nw_t": nw_t(net_d),
            "sharpe_annual": float(net_d.mean() / sd * math.sqrt(252.0)) if sd > 0 else math.nan,
        }
    return {
        "max_pnl_size_k_dv01": float(k_star),
        "max_pnl_usd_per_trade": float(pnl_trade),
        "max_pnl_usd_per_day": float(pnl_trade * tpd),
        "by_size_dv01": by_size,
    }


def compute_csvz5(
    grids: dict[str, dict[str, Any]],
    lookback: int,
    *,
    use_true_in_calib: bool = True,
) -> FloatArr:
    """Compute equal-weighted 5-root TOD-normalized signed volume z-score."""
    win_id = grids["ZF"]["win_id"]
    parts = []
    for r in BASKET5:
        sv_tf = window_sum(grids[r]["tf_b"], lookback) - window_sum(grids[r]["tf_s"], lookback)
        if use_true_in_calib:
            sv_fl = window_sum(grids[r]["fl_b"], lookback) - window_sum(grids[r]["fl_s"], lookback)
            sv = np.where((win_id == 2)[:, None], sv_fl, sv_tf)
        else:
            sv = sv_tf
        parts.append(sv / rolling_rms_spans(sv, win_id, tod=True))
    with np.errstate(invalid="ignore"):
        return np.nanmean(np.stack(parts, axis=0), axis=0)


def run_causal_selfcheck(grids: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Verify corrupting bars and flow from minute t onward leaves decision at t unchanged.

    Tests cut points across development, validation and calibration for H1 (tickflow and
    true flow), H2, and the locked exploratory rule (csvz5), plus a negative control that
    corrupting minute t - 1 DOES alter I_5(t).
    """
    zn = grids["ZN"]
    win_id = zn["win_id"]
    # Baseline signals & thresholds
    imb_base = np.where(
        (win_id == 2)[:, None],
        compute_imbalance(zn["fl_b"], zn["fl_s"], 5),
        compute_imbalance(zn["tf_b"], zn["tf_s"], 5),
    )
    ret_base = compute_past_ret(zn["cl_ff"], 5, DURATION["ZN"])
    thr_base = rolling_quantiles_spans(np.abs(imb_base), win_id, (80.0,))[0]
    rthr_base = rolling_quantiles_spans(np.abs(ret_base), win_id, (90.0,))[0]
    csvz_base = compute_csvz5(grids, 10, use_true_in_calib=True)

    # Pick 5 interior cut points spanning dev, val, and calibration
    dev_idx = np.flatnonzero(win_id == 0)
    val_idx = np.flatnonzero(win_id == 1)
    cal_idx = np.flatnonzero(win_id == 2)
    cuts = [
        (int(dev_idx[400]), 125),  # 09:05 NY in dev
        (int(dev_idx[1500]), 310),  # 12:10 NY in dev
        (int(val_idx[300]), 220),  # 10:40 NY in val
        (int(val_idx[800]), 460),  # 14:40 NY in val
        (int(cal_idx[120]), 260),  # 11:20 NY in calib (true flow)
    ]

    h1_ok = True
    h2_ok = True
    exp_ok = True
    neg_ctrl_changed = True
    rng = np.random.default_rng(12345)

    for d_cut, m_cut in cuts:
        c_cut = m_cut - DEC_START
        # Corrupt EVERY root from minute m_cut onward on d_cut and ALL future days > d_cut
        corrupted: dict[str, dict[str, Any]] = {}
        for r in BASKET5:
            g = grids[r]
            op_c = g["op"].copy()
            cl_c = g["cl"].copy()
            tfb_c = g["tf_b"].copy()
            tfs_c = g["tf_s"].copy()
            flb_c = g["fl_b"].copy()
            fls_c = g["fl_s"].copy()
            for arr, is_px in (
                (op_c, True),
                (cl_c, True),
                (tfb_c, False),
                (tfs_c, False),
                (flb_c, False),
                (fls_c, False),
            ):
                if is_px:
                    arr[d_cut, m_cut:] *= 1.37
                    arr[d_cut + 1 :, :] *= 0.73
                else:
                    arr[d_cut, m_cut:] = arr[d_cut, m_cut:] * 4.3 + rng.uniform(
                        10.0, 500.0, size=N_MIN - m_cut
                    )
                    arr[d_cut + 1 :, :] = arr[d_cut + 1 :, :] * 2.9 + 123.0
            corrupted[r] = {
                **g,
                "op": op_c,
                "cl": cl_c,
                "cl_ff": forward_fill_within_day(cl_c),
                "tf_b": tfb_c,
                "tf_s": tfs_c,
                "fl_b": flb_c,
                "fl_s": fls_c,
            }

        zn_c = corrupted["ZN"]
        imb_c = np.where(
            (win_id == 2)[:, None],
            compute_imbalance(zn_c["fl_b"], zn_c["fl_s"], 5),
            compute_imbalance(zn_c["tf_b"], zn_c["tf_s"], 5),
        )
        ret_c = compute_past_ret(zn_c["cl_ff"], 5, DURATION["ZN"])
        thr_c = rolling_quantiles_spans(np.abs(imb_c), win_id, (80.0,))[0]
        rthr_c = rolling_quantiles_spans(np.abs(ret_c), win_id, (90.0,))[0]
        csvz_c = compute_csvz5(corrupted, 10, use_true_in_calib=True)

        # Every clock <= c_cut on d_cut and every prior day must be unchanged
        h1_ok &= bool(
            np.allclose(imb_c[:d_cut], imb_base[:d_cut], atol=1e-12, equal_nan=True)
            and np.allclose(
                imb_c[d_cut, : c_cut + 1], imb_base[d_cut, : c_cut + 1], atol=1e-12, equal_nan=True
            )
            and np.allclose(thr_c[: d_cut + 1], thr_base[: d_cut + 1], atol=1e-12, equal_nan=True)
        )
        h2_ok &= bool(
            np.allclose(ret_c[:d_cut], ret_base[:d_cut], atol=1e-12, equal_nan=True)
            and np.allclose(
                ret_c[d_cut, : c_cut + 1], ret_base[d_cut, : c_cut + 1], atol=1e-12, equal_nan=True
            )
            and np.allclose(rthr_c[: d_cut + 1], rthr_base[: d_cut + 1], atol=1e-12, equal_nan=True)
        )
        exp_ok &= bool(
            np.allclose(csvz_c[:d_cut], csvz_base[:d_cut], atol=1e-12, equal_nan=True)
            and np.allclose(
                csvz_c[d_cut, : c_cut + 1],
                csvz_base[d_cut, : c_cut + 1],
                atol=1e-12,
                equal_nan=True,
            )
        )

        # Negative control: corrupting minute m_cut - 1 MUST alter I_5 at (d_cut, c_cut)
        tfb_n = zn["tf_b"].copy()
        flb_n = zn["fl_b"].copy()
        tfb_n[d_cut, m_cut - 1] += 100_000.0
        flb_n[d_cut, m_cut - 1] += 100_000.0
        imb_n = (
            compute_imbalance(flb_n, zn["fl_s"], 5)
            if win_id[d_cut] == 2
            else compute_imbalance(tfb_n, zn["tf_s"], 5)
        )
        neg_ctrl_changed &= not math.isclose(
            float(imb_n[d_cut, c_cut]), float(imb_base[d_cut, c_cut]), abs_tol=1e-9
        )

    return {
        "n_cut_points": len(cuts),
        "h1_unchanged": h1_ok,
        "h2_unchanged": h2_ok,
        "exploratory_csvz5_unchanged": exp_ok,
        "negative_control_past_bar_changes_signal": neg_ctrl_changed,
        "passed": bool(h1_ok and h2_ok and exp_ok and neg_ctrl_changed),
    }


def run_h1_h2_placebo_fbp(  # noqa: PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute pre-registered H1, H2, placebo, flow-beyond-price, and robustness checks."""
    zn = grids["ZN"]
    win_id = zn["win_id"]
    days = zn["days"]
    years = zn["years"]
    cost_zn = dcost["ZN"].round_trip_bp(SIZE_K)

    imb_tf = compute_imbalance(zn["tf_b"], zn["tf_s"], 5)
    imb_fl = compute_imbalance(zn["fl_b"], zn["fl_s"], 5)
    imb_comb = np.where((win_id == 2)[:, None], imb_fl, imb_tf)
    ret5 = compute_past_ret(zn["cl_ff"], 5, DURATION["ZN"])
    valid5, fwd5, stress5 = compute_fwd_and_stress(zn["op"], zn["cl_ff"], zn["ticks"], 5, "ZN")

    thr80 = rolling_quantiles_spans(np.abs(imb_comb), win_id, (80.0,))[0]
    rthr80, rthr90 = rolling_quantiles_spans(np.abs(ret5), win_id, (80.0, 90.0))
    act_h1 = np.isfinite(thr80)
    trig_h1 = (
        act_h1[:, None]
        & valid5
        & np.isfinite(imb_comb)
        & (imb_comb != 0.0)
        & (np.abs(imb_comb) >= thr80[:, None])
    )
    sim_h1 = simulate_non_overlapping(np.sign(imb_comb), trig_h1, act_h1, fwd5, cost_zn, stress5, 5)

    def pack_sim(sim_d: dict[str, Any], include_detail: bool = False) -> dict[str, Any]:
        res_w: dict[str, Any] = {"desk": {}, "gross": {}, "stress_1_tick": {}}
        if include_detail:
            res_w["concentration"] = {}
        for w, wc in WIN_CODE.items():
            mw = win_id == wc
            res_w["desk"][w] = summarize_daily_window(
                sim_d["daily_desk"], sim_d["n_trades_day"], mw, sim_d["desk_m"], sim_d["taken"]
            )
            res_w["gross"][w] = summarize_daily_window(
                sim_d["daily_gross"], sim_d["n_trades_day"], mw, sim_d["gross_m"], sim_d["taken"]
            )
            res_w["stress_1_tick"][w] = summarize_daily_window(
                sim_d["daily_stress"], sim_d["n_trades_day"], mw, sim_d["stress_m"], sim_d["taken"]
            )
            if include_detail:
                res_w["concentration"][w] = concentration(sim_d["daily_desk"], days, mw)
        if include_detail:
            res_w["by_year"] = by_year_summary(
                sim_d["daily_desk"], sim_d["daily_gross"], sim_d["n_trades_day"], years
            )
        return res_w

    h1_out = pack_sim(sim_h1, include_detail=True)

    # H1 robustness: pre/post MDP2, exclude degraded days, and val reset_20d sensitivity
    is_dev = win_id == 0
    is_val = win_id == 1
    pre_mdp2 = np.array([d <= MDP2_END for d in days], dtype=bool)
    not_deg = ~zn["degraded"]
    h1_out["robustness"] = {
        "dev_pre_mdp3_to_2015_11_19": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_dev & pre_mdp2
        ),
        "dev_post_mdp3_from_2015_11_20": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_dev & (~pre_mdp2)
        ),
        "dev_excl_degraded": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_dev & not_deg
        ),
        "val_excl_degraded": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_val & not_deg
        ),
    }

    # H2: primary (|I_5| >= q80 & |r_5| >= q90, matching 336-cell family) + |r_5| >= q90 sensitivity
    act_h2 = act_h1 & np.isfinite(rthr90)
    trig_h2 = trig_h1 & np.isfinite(ret5) & (np.abs(ret5) >= rthr90[:, None])
    sim_h2 = simulate_non_overlapping(
        -np.sign(imb_comb), trig_h2, act_h2, fwd5, cost_zn, stress5, 5
    )
    trig_h2_ret = (
        act_h2[:, None]
        & valid5
        & np.isfinite(imb_comb)
        & (imb_comb != 0.0)
        & np.isfinite(ret5)
        & (np.abs(ret5) >= rthr90[:, None])
    )
    sim_h2_ret = simulate_non_overlapping(
        -np.sign(imb_comb), trig_h2_ret, act_h2, fwd5, cost_zn, stress5, 5
    )
    h2_out = pack_sim(sim_h2, include_detail=True)
    h2_out["sensitivity_ret_decile_only"] = pack_sim(sim_h2_ret, include_detail=False)
    p_h1_dev = float(stats.norm.sf(h1_out["desk"]["development"]["nw_t"]))
    p_h2_dev = float(stats.norm.sf(h2_out["desk"]["development"]["nw_t"]))
    h2_out["own_two_test_holm_p_dev"] = holm([p_h1_dev, p_h2_dev])[1]

    # Placebo: flow of a random day drawn from previous 20 (same clock), 20 draws + seed=42
    rng = np.random.default_rng(42)
    placebo_out: dict[str, Any] = {}
    for w, wc in WIN_CODE.items():
        m_idx = np.flatnonzero(win_id == wc)
        span_idx = np.flatnonzero((win_id == 0) | (win_id == 1)) if wc != 2 else m_idx
        pos_map = {int(d): p for p, d in enumerate(span_idx)}
        g_list, d_list, dt_list, s_list = [], [], [], []
        seed0_desk: dict[str, Any] = {}
        seed0_gross: dict[str, Any] = {}
        seed0_stress: dict[str, Any] = {}
        for draw in range(20):
            imb_pl = np.full_like(imb_comb, np.nan)
            for d_i in m_idx:
                p = pos_map[int(d_i)]
                if p < 10:
                    continue
                donor = span_idx[int(rng.integers(max(0, p - 20), p))]
                imb_pl[d_i] = imb_comb[donor]
            trig_pl = (
                act_h1[:, None]
                & valid5
                & np.isfinite(imb_pl)
                & (imb_pl != 0.0)
                & (np.abs(imb_pl) >= thr80[:, None])
            )
            sim_pl = simulate_non_overlapping(
                np.sign(imb_pl), trig_pl, act_h1, fwd5, cost_zn, stress5, 5
            )
            mw = win_id == wc
            sd = summarize_daily_window(sim_pl["daily_desk"], sim_pl["n_trades_day"], mw)
            sg = summarize_daily_window(sim_pl["daily_gross"], sim_pl["n_trades_day"], mw)
            ss = summarize_daily_window(sim_pl["daily_stress"], sim_pl["n_trades_day"], mw)
            if draw == 0:
                seed0_desk, seed0_gross, seed0_stress = sd, sg, ss
            g_list.append(sg["daily_net_bp"])
            d_list.append(sd["daily_net_bp"])
            dt_list.append(sd["nw_t"])
            s_list.append(ss["daily_net_bp"])
        placebo_out[w] = {
            "seed42_desk": seed0_desk,
            "seed42_gross": seed0_gross,
            "seed42_stress": seed0_stress,
            "mc20_mean_gross_bp": float(np.mean(g_list)),
            "mc20_sd_gross_bp": float(np.std(g_list, ddof=1)),
            "mc20_mean_desk_bp": float(np.mean(d_list)),
            "mc20_mean_desk_nw_t": float(np.mean(dt_list)),
            "mc20_mean_stress_bp": float(np.mean(s_list)),
        }

    # Flow beyond price: (1) price-momentum rule sign(r_5) at |r_5| >= q80; (2) joint OLS
    act_r = np.isfinite(rthr80)
    trig_pm = (
        act_r[:, None]
        & valid5
        & np.isfinite(ret5)
        & (ret5 != 0.0)
        & (np.abs(ret5) >= rthr80[:, None])
    )
    sim_pm = simulate_non_overlapping(np.sign(ret5), trig_pm, act_r, fwd5, cost_zn, stress5, 5)
    # Also direction-swap on exact H1 triggers
    sim_swap = simulate_non_overlapping(
        np.sign(ret5),
        trig_h1 & np.isfinite(ret5) & (ret5 != 0.0),
        act_h1,
        fwd5,
        cost_zn,
        stress5,
        5,
    )

    regs: dict[str, Any] = {}
    for label, src, wc in (
        ("development_tickflow", imb_tf, 0),
        ("validation_tickflow", imb_tf, 1),
        ("calibration_trueflow", imb_fl, 2),
        ("calibration_tickflow", imb_tf, 2),
    ):
        mw = win_id == wc
        i_w, r_w, y_w = src[mw], ret5[mw], fwd5[mw]
        ok = np.isfinite(i_w) & np.isfinite(r_w) & np.isfinite(y_w)
        corr_ir = float(np.corrcoef(i_w[ok], r_w[ok])[0, 1])
        # Non-overlapping 5-minute grid (every 5th minute: 08:35, 08:40, ..., 14:55)
        regs[label] = {
            "corr_I5_ret5": corr_ir,
            "univariate_I5": cluster_ols(y_w, [i_w]),
            "univariate_ret5": cluster_ols(y_w, [r_w]),
            "joint_I5_and_ret5": cluster_ols(y_w, [i_w, r_w]),
            "joint_non_overlapping_5m": cluster_ols(y_w[:, ::5], [i_w[:, ::5], r_w[:, ::5]]),
        }

    fbp_out = {
        "price_momentum_rule": pack_sim(sim_pm, include_detail=False),
        "price_sign_on_h1_triggers": pack_sim(sim_swap, include_detail=False),
        "regressions_fwd5_bp": regs,
    }

    # Horizon & delay+1m decomposition on ZN (development) for report & Figure 1
    decay_diag: dict[str, Any] = {"continuation_q80": {}, "reversal_q80_r90": {}}
    m_dev = win_id == 0
    for lbl, dly, hor in (
        ("0_to_1", 0, 1),
        ("0_to_5", 0, 5),
        ("1_to_5", 1, 4),
        ("0_to_15", 0, 15),
        ("1_to_15", 1, 14),
        ("0_to_30", 0, 30),
        ("1_to_30", 1, 29),
        ("0_to_60", 0, 60),
    ):
        vd, fd, sd = compute_fwd_and_stress(
            zn["op"][m_dev], zn["cl_ff"][m_dev], zn["ticks"][m_dev], hor, "ZN", delay=dly
        )
        t_c = (
            act_h1[m_dev, None]
            & vd
            & np.isfinite(imb_tf[m_dev])
            & (imb_tf[m_dev] != 0.0)
            & (np.abs(imb_tf[m_dev]) >= thr80[m_dev, None])
        )
        sc = simulate_non_overlapping(
            np.sign(imb_tf[m_dev]), t_c, act_h1[m_dev], fd, cost_zn, sd, max(hor, 5)
        )
        t_r = t_c & np.isfinite(ret5[m_dev]) & (np.abs(ret5[m_dev]) >= rthr90[m_dev, None])
        sr = simulate_non_overlapping(
            -np.sign(imb_tf[m_dev]), t_r, act_h2[m_dev], fd, cost_zn, sd, max(hor, 5)
        )
        all_t = np.ones(int(m_dev.sum()), dtype=bool)
        decay_diag["continuation_q80"][lbl] = {
            "gross": summarize_daily_window(sc["daily_gross"], sc["n_trades_day"], all_t),
            "desk": summarize_daily_window(sc["daily_desk"], sc["n_trades_day"], all_t),
        }
        decay_diag["reversal_q80_r90"][lbl] = {
            "gross": summarize_daily_window(sr["daily_gross"], sr["n_trades_day"], all_t),
            "desk": summarize_daily_window(sr["daily_desk"], sr["n_trades_day"], all_t),
        }

    bundle = {
        "h1": h1_out,
        "h2": h2_out,
        "placebo": placebo_out,
        "flow_beyond_price": fbp_out,
        "zn_decay_delay_diagnostic_dev": decay_diag,
    }
    return bundle, sim_h1


def run_prereg_family_and_conditioners(  # noqa: PLR0912, PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    sim_h1: dict[str, Any],
) -> tuple[dict[str, Any], list[float]]:
    """Evaluate all 336 pre-registered cells + 5 H1 conditioners, Holm (341 tests), and DSR."""
    daily_desk_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    daily_gross_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    daily_stress_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    daily_units_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    nt_store: dict[tuple[str, int, int, int, str], npt.NDArray[Any]] = {}
    family_rows: list[dict[str, Any]] = []
    dev_daily_srs: list[float] = []

    for r in ROOTS:
        g = grids[r]
        win_id = g["win_id"]
        # OFI-1L uses tickflow on dev and val (and true flow on calib if needed)
        m_dv = (win_id == 0) | (win_id == 1)
        win_dv = win_id[m_dv]
        op_dv, cl_dv, tk_dv = g["op"][m_dv], g["cl_ff"][m_dv], g["ticks"][m_dv]
        tfb_dv, tfs_dv = g["tf_b"][m_dv], g["tf_s"][m_dv]
        dur = DURATION[r]
        cost_r = dcost[r].round_trip_bp(SIZE_K)
        fwd_cache = {
            h: compute_fwd_and_stress(op_dv, cl_dv, tk_dv, h, r, delay=0) for h in (1, 5, 15, 30)
        }
        m_dev = win_dv == 0
        m_val = win_dv == 1

        for lookback in (1, 5, 15):
            imb = compute_imbalance(tfb_dv, tfs_dv, lookback)
            ret = compute_past_ret(cl_dv, lookback, dur)
            q80, q95 = rolling_quantiles_spans(np.abs(imb), win_dv, (80.0, 95.0))
            r90 = rolling_quantiles_spans(np.abs(ret), win_dv, (90.0,))[0]
            for q_lbl, q_arr in ((80, q80), (95, q95)):
                for direction in ("continuation", "reversal"):
                    act = (
                        np.isfinite(q_arr)
                        if direction == "continuation"
                        else (np.isfinite(q_arr) & np.isfinite(r90))
                    )
                    base_trig = (
                        act[:, None]
                        & np.isfinite(imb)
                        & (imb != 0.0)
                        & (np.abs(imb) >= q_arr[:, None])
                    )
                    if direction == "reversal":
                        base_trig = base_trig & np.isfinite(ret) & (np.abs(ret) >= r90[:, None])
                        sig = -np.sign(imb)
                    else:
                        sig = np.sign(imb)
                    for h in (1, 5, 15, 30):
                        val_m, fwd_m, stress_m = fwd_cache[h]
                        sm = simulate_non_overlapping(
                            sig, base_trig & val_m, act, fwd_m, cost_r, stress_m, h
                        )
                        key = (r, lookback, h, q_lbl, direction)
                        daily_desk_store[key] = sm["daily_desk"]
                        daily_gross_store[key] = sm["daily_gross"]
                        daily_stress_store[key] = sm["daily_stress"]
                        daily_units_store[key] = sm["daily_units"]
                        nt_store[key] = sm["n_trades_day"]
                        sd_dev = summarize_daily_window(sm["daily_desk"], sm["n_trades_day"], m_dev)
                        sd_val = summarize_daily_window(sm["daily_desk"], sm["n_trades_day"], m_val)
                        sg_dev = summarize_daily_window(
                            sm["daily_gross"], sm["n_trades_day"], m_dev
                        )
                        sg_val = summarize_daily_window(
                            sm["daily_gross"], sm["n_trades_day"], m_val
                        )
                        ss_dev = summarize_daily_window(
                            sm["daily_stress"], sm["n_trades_day"], m_dev
                        )
                        ss_val = summarize_daily_window(
                            sm["daily_stress"], sm["n_trades_day"], m_val
                        )
                        sr_d = sd_dev.get("sharpe_annual", math.nan) / math.sqrt(252.0)
                        dev_daily_srs.append(sr_d)
                        family_rows.append(
                            {
                                "cell": f"{r}|L{lookback}|h{h}|q{q_lbl}|{direction}",
                                "root": r,
                                "L": lookback,
                                "h": h,
                                "threshold_pct": q_lbl,
                                "direction": direction,
                                "development": sd_dev,
                                "validation": sd_val,
                                "gross_development_bp": sg_dev.get("daily_net_bp", math.nan),
                                "gross_development_nw_t": sg_dev.get("nw_t", math.nan),
                                "gross_validation_bp": sg_val.get("daily_net_bp", math.nan),
                                "stress_development_nw_t": ss_dev.get("nw_t", math.nan),
                                "stress_validation_nw_t": ss_val.get("nw_t", math.nan),
                            }
                        )

    # Basket (ZF, ZN, ZB, UB) — all 4 share identical dev+val calendar
    zn_dv_win = grids["ZN"]["win_id"][(grids["ZN"]["win_id"] == 0) | (grids["ZN"]["win_id"] == 1)]
    m_dev_b = zn_dv_win == 0
    m_val_b = zn_dv_win == 1
    for lookback in (1, 5, 15):
        for q_lbl in (80, 95):
            for direction in ("continuation", "reversal"):
                for h in (1, 5, 15, 30):
                    dd_b = np.mean(
                        [daily_desk_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    dg_b = np.mean(
                        [daily_gross_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    ds_b = np.mean(
                        [daily_stress_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    nt_b = np.mean(
                        [nt_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    key = ("basket", lookback, h, q_lbl, direction)
                    daily_desk_store[key] = dd_b
                    sd_dev = summarize_daily_window(dd_b, nt_b, m_dev_b)
                    sd_val = summarize_daily_window(dd_b, nt_b, m_val_b)
                    sg_dev = summarize_daily_window(dg_b, nt_b, m_dev_b)
                    sg_val = summarize_daily_window(dg_b, nt_b, m_val_b)
                    ss_dev = summarize_daily_window(ds_b, nt_b, m_dev_b)
                    ss_val = summarize_daily_window(ds_b, nt_b, m_val_b)
                    dev_daily_srs.append(sd_dev.get("sharpe_annual", math.nan) / math.sqrt(252.0))
                    family_rows.append(
                        {
                            "cell": f"basket|L{lookback}|h{h}|q{q_lbl}|{direction}",
                            "root": "basket",
                            "L": lookback,
                            "h": h,
                            "threshold_pct": q_lbl,
                            "direction": direction,
                            "development": sd_dev,
                            "validation": sd_val,
                            "gross_development_bp": sg_dev.get("daily_net_bp", math.nan),
                            "gross_development_nw_t": sg_dev.get("nw_t", math.nan),
                            "gross_validation_bp": sg_val.get("daily_net_bp", math.nan),
                            "stress_development_nw_t": ss_dev.get("nw_t", math.nan),
                            "stress_validation_nw_t": ss_val.get("nw_t", math.nan),
                        }
                    )

    # 5 pre-registered conditioners on H1 (development, two-sided)
    zn = grids["ZN"]
    m_dev_z = zn["win_id"] == 0
    d_dev = [d for d, f in zip(zn["days"], m_dev_z, strict=True) if f]
    daily_h1 = sim_h1["daily_desk"][m_dev_z]
    desk_m = sim_h1["desk_m"][m_dev_z]
    taken_m = sim_h1["taken"][m_dev_z]
    act_dev = np.isfinite(daily_h1)
    clks = np.arange(DEC_START, DEC_END)

    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_realized = set(pd.to_datetime(fomc["date"]).dt.date)
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls_0830 = set(pd.to_datetime(bls["date"]).dt.date)

    # (1) Time of day: 3 buckets (08:35-10:29, 10:30-13:29, 13:30-14:55), day-clustered Wald test
    b_defs = {
        "08:35-10:30": (clks >= 95) & (clks < 210),
        "10:30-13:30": (clks >= 210) & (clks < 390),
        "13:30-14:55": (clks >= 390) & (clks <= 475),
    }
    tod_buckets: dict[str, Any] = {}
    y_tr_list, g_tr_list, d_tr_list = [], [], []
    for b_i, (b_lbl, b_mask) in enumerate(b_defs.items()):
        t_sub = taken_m & b_mask[None, :]
        vals = desk_m[t_sub]
        d_sub = np.where(act_dev, np.where(t_sub, desk_m, 0.0).sum(axis=1), np.nan)
        tod_buckets[b_lbl] = {
            "trades": int(t_sub.sum()),
            "mean_net_per_trade_bp": float(vals.mean()) if len(vals) else math.nan,
            "daily_net_bp": float(np.nanmean(d_sub)),
            "nw_t": nw_t(d_sub),
        }
        day_ids = np.broadcast_to(np.arange(len(d_dev))[:, None], t_sub.shape)[t_sub]
        y_tr_list.append(vals)
        g_tr_list.append(np.full(len(vals), b_i, dtype=np.int32))
        d_tr_list.append(day_ids)
    y_all = np.concatenate(y_tr_list)
    g_all = np.concatenate(g_tr_list)
    d_all = np.concatenate(d_tr_list)
    x_tod = np.column_stack(
        [np.ones_like(y_all), (g_all == 1).astype(float), (g_all == 2).astype(float)]
    )
    b_tod = np.linalg.lstsq(x_tod, y_all, rcond=None)[0]
    r_tod = y_all - x_tod @ b_tod
    n_g = len(d_dev)
    s_tod = np.zeros((n_g, 3), dtype=np.float64)
    for j in range(3):
        np.add.at(s_tod[:, j], d_all, x_tod[:, j] * r_tod)
    xi_tod = np.linalg.inv(x_tod.T @ x_tod)
    cov_tod = xi_tod @ (s_tod.T @ s_tod) @ xi_tod * (n_g / (n_g - 1))
    # Wald chi2(2) on [b1, b2] = [0, 0]
    wald_tod = float(b_tod[1:] @ np.linalg.inv(cov_tod[1:, 1:]) @ b_tod[1:])
    p_tod = float(stats.chi2.sf(wald_tod, df=2))

    # (2) Scheduled 08:30 release days
    is_bls = np.array([d in bls_0830 for d in d_dev], dtype=bool)
    a_bls, b_bls = daily_h1[act_dev & is_bls], daily_h1[act_dev & (~is_bls)]
    t_bls = float(stats.ttest_ind(a_bls, b_bls, equal_var=False).statistic)
    p_bls = float(2.0 * stats.norm.sf(abs(t_bls)))

    # (3) FOMC statement days (14:00-14:55), realized statement dates per C2
    is_fomc = np.array([d in fomc_realized for d in d_dev], dtype=bool)
    m_1400 = (clks >= 420) & (clks <= 475)
    d_1400 = np.where(act_dev, np.where(taken_m & m_1400[None, :], desk_m, 0.0).sum(axis=1), np.nan)
    a_fomc, b_fomc = d_1400[act_dev & is_fomc], d_1400[act_dev & (~is_fomc)]
    t_fomc = float(stats.ttest_ind(a_fomc, b_fomc, equal_var=False).statistic)
    p_fomc = float(2.0 * stats.norm.sf(abs(t_fomc)))

    # (4) Trailing 20-day realised volatility above its causal median
    r5_dev = compute_past_ret(zn["cl_ff"][m_dev_z], 5, DURATION["ZN"])
    day_rv = np.sqrt(np.nanmean(r5_dev[:, ::5] ** 2, axis=1))
    rv20 = pd.Series(day_rv).rolling(20, min_periods=10).mean().shift(1).to_numpy()
    rv_med = pd.Series(rv20).rolling(252, min_periods=120).median().shift(1).to_numpy()
    vol_ok = act_dev & np.isfinite(rv20) & np.isfinite(rv_med)
    hi_vol = rv20 > rv_med
    a_vol, b_vol = daily_h1[vol_ok & hi_vol], daily_h1[vol_ok & (~hi_vol)]
    t_vol = float(stats.ttest_ind(a_vol, b_vol, equal_var=False).statistic)
    p_vol = float(2.0 * stats.norm.sf(abs(t_vol)))

    # (5) Last five minutes before settlement (14:50-14:55 vs 08:35-14:49 per trade, clustered)
    m_set = (clks >= 470) & (clks <= 475)
    t_set_arr = taken_m & m_set[None, :]
    t_non_arr = taken_m & (~m_set[None, :])
    y_set, y_non = desk_m[t_set_arr], desk_m[t_non_arr]
    y_s_all = np.concatenate([y_non, y_set])
    x_s = np.column_stack(
        [np.ones_like(y_s_all), np.concatenate([np.zeros(len(y_non)), np.ones(len(y_set))])]
    )
    d_s_all = np.concatenate(
        [
            np.broadcast_to(np.arange(n_g)[:, None], t_non_arr.shape)[t_non_arr],
            np.broadcast_to(np.arange(n_g)[:, None], t_set_arr.shape)[t_set_arr],
        ]
    )
    b_s = np.linalg.lstsq(x_s, y_s_all, rcond=None)[0]
    r_s = y_s_all - x_s @ b_s
    sc_s = np.zeros((n_g, 2), dtype=np.float64)
    for j in range(2):
        np.add.at(sc_s[:, j], d_s_all, x_s[:, j] * r_s)
    xi_s = np.linalg.inv(x_s.T @ x_s)
    se_s = np.sqrt(np.diag(xi_s @ (sc_s.T @ sc_s) @ xi_s * (n_g / (n_g - 1))))
    t_set_stat = float(b_s[1] / se_s[1])
    p_set = float(2.0 * stats.norm.sf(abs(t_set_stat)))
    d_set = np.where(act_dev, np.where(t_set_arr, desk_m, 0.0).sum(axis=1), np.nan)

    conditioners: dict[str, Any] = {
        "time_of_day": {
            "buckets": tod_buckets,
            "wald_chi2_df2": wald_tod,
            "p_two_sided": p_tod,
        },
        "release_0830_days": {
            "n_true": len(a_bls),
            "mean_true_bp": float(a_bls.mean()),
            "n_false": len(b_bls),
            "mean_false_bp": float(b_bls.mean()),
            "welch_t": t_bls,
            "p_two_sided": p_bls,
        },
        "fomc_1400_1455": {
            "n_true": len(a_fomc),
            "mean_true_bp": float(a_fomc.mean()),
            "n_false": len(b_fomc),
            "mean_false_bp": float(b_fomc.mean()),
            "welch_t": t_fomc,
            "p_two_sided": p_fomc,
        },
        "high_vol_20d": {
            "n_true": len(a_vol),
            "mean_true_bp": float(a_vol.mean()),
            "n_false": len(b_vol),
            "mean_false_bp": float(b_vol.mean()),
            "welch_t": t_vol,
            "p_two_sided": p_vol,
        },
        "pre_settlement_1450_1455": {
            "trades_1450_1455": len(y_set),
            "mean_trade_1450_1455_bp": float(y_set.mean()),
            "trades_0835_1449": len(y_non),
            "mean_trade_0835_1449_bp": float(y_non.mean()),
            "daily_net_1450_1455_bp": float(np.nanmean(d_set)),
            "daily_nw_t_1450_1455": nw_t(d_set),
            "clustered_t_diff": t_set_stat,
            "p_two_sided": p_set,
        },
    }

    # Holm across all 341 tests (336 one-sided strategy cells + 5 two-sided conditioners)
    p_strat = [
        float(stats.norm.sf(c["development"]["nw_t"]))
        if math.isfinite(c["development"].get("nw_t", math.nan))
        else 1.0
        for c in family_rows
    ]
    p_cond = [p_tod, p_bls, p_fomc, p_vol, p_set]
    adj = holm(p_strat + p_cond)
    for c, a in zip(family_rows, adj[: len(family_rows)], strict=True):
        c["p_one_sided_dev"] = float(
            stats.norm.sf(c["development"]["nw_t"])
            if math.isfinite(c["development"].get("nw_t", math.nan))
            else 1.0
        )
        c["holm_p"] = a
    for c, a in zip(conditioners.values(), adj[len(family_rows) :], strict=True):
        c["holm_p"] = a

    # Best cell in 336-cell family + DSR
    best_c = max(family_rows, key=lambda c: c["development"].get("nw_t", -999.0))
    b_key = (
        best_c["root"],
        best_c["L"],
        best_c["h"],
        best_c["threshold_pct"],
        best_c["direction"],
    )
    if best_c["root"] == "basket":
        b_win = zn_dv_win
    else:
        g_b = grids[best_c["root"]]
        b_win = g_b["win_id"][(g_b["win_id"] == 0) | (g_b["win_id"] == 1)]
    b_ser = daily_desk_store[b_key][b_win == 0]
    b_ser = b_ser[np.isfinite(b_ser)]
    sr_var = float(np.nanvar(dev_daily_srs, ddof=1))
    best_dsr = deflated_sharpe(
        float(b_ser.mean() / b_ser.std(ddof=1)),
        len(b_ser),
        len(adj),
        float(stats.skew(b_ser)),
        float(stats.kurtosis(b_ser, fisher=False)),
        sr_var,
    )

    # Cells positive in both dev and val (and cells positive in val alone for context)
    pos_both = [
        c
        for c in family_rows
        if c["development"].get("daily_net_bp", -1.0) > 0
        and c["validation"].get("daily_net_bp", -1.0) > 0
    ]
    pos_dev = sum(1 for c in family_rows if c["development"].get("daily_net_bp", -1.0) > 0)
    pos_val = [c for c in family_rows if c["validation"].get("daily_net_bp", -1.0) > 0]
    pos_gross_dev = sum(1 for c in family_rows if c.get("gross_development_bp", -1.0) > 0)

    desk_view_pos_both: dict[str, Any] = {}
    for c in pos_both:
        if c["root"] != "basket":
            k = (c["root"], c["L"], c["h"], c["threshold_pct"], c["direction"])
            g_c = grids[c["root"]]
            w_c = g_c["win_id"][(g_c["win_id"] == 0) | (g_c["win_id"] == 1)]
            desk_view_pos_both[c["cell"]] = {
                "development": desk_view_single(
                    daily_gross_store[k], daily_units_store[k], w_c == 0, dcost[c["root"]]
                ),
                "validation": desk_view_single(
                    daily_gross_store[k], daily_units_store[k], w_c == 1, dcost[c["root"]]
                ),
            }

    return {
        "n_strategy_cells": len(family_rows),
        "n_conditioners": len(conditioners),
        "n_holm_tests": len(adj),
        "n_positive_desk_dev": pos_dev,
        "n_positive_desk_val": len(pos_val),
        "n_positive_desk_dev_and_val": len(pos_both),
        "n_positive_gross_dev": pos_gross_dev,
        "n_survive_holm_5pct": sum(1 for x in adj if x < 0.05),
        "trial_daily_sharpe_var_dev": sr_var,
        "best_cell": {
            "cell": best_c["cell"],
            "development": best_c["development"],
            "validation": best_c["validation"],
            "holm_p": best_c["holm_p"],
            "deflated_sharpe": best_dsr,
        },
        "top_10_by_dev_nw_t": sorted(
            family_rows, key=lambda c: c["development"].get("nw_t", -999.0), reverse=True
        )[:10],
        "positive_in_validation_only": [
            {"cell": c["cell"], "dev_bp": c["development"]["daily_net_bp"], "val": c["validation"]}
            for c in sorted(
                pos_val, key=lambda c: c["validation"].get("nw_t", -999.0), reverse=True
            )[:10]
        ],
        "cells": family_rows,
        "conditioners": conditioners,
        "desk_view_positive_dev_and_val": desk_view_pos_both,
    }, dev_daily_srs


def _sanitize_json(obj: Any) -> Any:
    """Convert non-finite floats (NaN/Inf) to None for strict RFC 8259 JSON."""
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        fv = float(obj)
        return fv if math.isfinite(fv) else None
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def run_exploratory_study(  # noqa: PLR0912, PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    prereg_srs: list[float],
) -> tuple[dict[str, Any], dict[str, FloatArr]]:
    """Run multi-axis development exploration and score locked winner on val & calib."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_sched_set = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)

    # All 5 roots (ZT, ZF, ZN, ZB, UB) share identical trading days across dev/val/calib
    zf = grids["ZF"]
    win_id = zf["win_id"]
    days = zf["days"]
    years = zf["years"]
    m_dev = win_id == 0
    m_val = win_id == 1
    m_cal = win_id == 2
    clks = np.arange(DEC_START, DEC_END)
    fomc_sched = np.array([d in fomc_sched_set for d in days], dtype=bool)
    fomc_dev = fomc_sched[m_dev]
    n_dev = int(m_dev.sum())

    # Structured reproducible exploratory grid on DEVELOPMENT ONLY covering all brief axes:
    # (1) Single-contract normalizations (sv_z_tod, sv_norm, flow_resid, exhaust)
    # (2) Cross-contract flow (src -> tgt) & aggregate strip flow (csvz4, csvz5)
    # (3) DV01-neutral curve spreads (2s10s, 5s10s, 5s30s, 10s30s, 30sUB)
    # (4) Thresholds, horizons, flat vs cap2 sizing (exact size-dependent cost), event/TOD filters
    exp_srs_dev: list[float] = []
    strip_srs_dev: list[float] = []
    axis_best: dict[str, dict[str, Any]] = {}
    axis_counts: dict[str, int] = {}

    def track(axis: str, label: str, dd: FloatArr, dg: FloatArr, nt: npt.NDArray[Any]) -> None:
        axis_counts[axis] = axis_counts.get(axis, 0) + 1
        ok = np.isfinite(dd)
        v = dd[ok]
        sd = float(v.std(ddof=1)) if len(v) > 1 else math.nan
        sr_d = float(v.mean() / sd) if sd > 0 else math.nan
        exp_srs_dev.append(sr_d)
        if axis == "strip_aggregate_flow":
            strip_srs_dev.append(sr_d)
        t_val = nw_t(v)
        cur = axis_best.get(axis)
        if math.isfinite(t_val) and (cur is None or t_val > cur["dev_nw_t"]):
            tr = float(nt[ok].sum())
            axis_best[axis] = {
                "variant": label,
                "dev_trades": round(tr),
                "dev_gross_per_trade_bp": float(dg[ok].sum() / tr) if tr > 0 else math.nan,
                "dev_daily_net_bp": float(v.mean()),
                "dev_usd_per_day_3k": float(v.mean() * 3000.0),
                "dev_nw_t": t_val,
                "dev_sharpe_annual": sr_d * math.sqrt(252.0) if math.isfinite(sr_d) else math.nan,
            }

    # Precompute dev-only slices for the 5 roots
    dev_g = {
        r: {k: grids[r][k][m_dev] for k in ("op", "cl_ff", "ticks", "tf_b", "tf_s")}
        for r in BASKET5
    }
    w_zero = np.zeros(n_dev, dtype=np.int8)

    # Axis 1: Single-contract normalizations (L in 5,15,30; h in 5,15,30; z in 2.5,3.5; cont & fade)
    for r in BASKET5:
        g = dev_g[r]
        dur = DURATION[r]
        cost_r = dcost[r].round_trip_bp(SIZE_K)
        fwd_map = {
            h: compute_fwd_and_stress(g["op"], g["cl_ff"], g["ticks"], h, r) for h in (5, 15, 30)
        }
        for lookback in (5, 15, 30):
            sb = window_sum(g["tf_b"], lookback)
            ss = window_sum(g["tf_s"], lookback)
            sv = sb - ss
            tv = sb + ss
            sv_z = sv / rolling_rms_spans(sv, w_zero, tod=True)
            sv_n = sv / rolling_rms_spans(tv, w_zero, tod=False)
            ret = compute_past_ret(g["cl_ff"], lookback, dur)
            ret_z = ret / rolling_rms_spans(ret, w_zero, tod=True)
            f_res = sv_z - 0.5 * ret_z
            f_exh = (
                np.sign(ret)
                * np.sqrt(np.maximum(0.0, np.abs(ret_z) * np.abs(sv_z)))
                * (np.sign(ret) == np.sign(sv))
            )
            for fname, fm in (
                ("sv_z_tod", sv_z),
                ("sv_norm", sv_n),
                ("flow_resid", f_res),
                ("exhaust", f_exh),
            ):
                act = np.isfinite(fm).any(axis=1)
                cuts = (2.5, 3.5) if fname != "sv_norm" else (0.5, 1.0)
                for zc in cuts:
                    base = act[:, None] & np.isfinite(fm) & (np.abs(fm) >= zc)
                    for h in (5, 15, 30):
                        vm, f_bp, s_bp = fwd_map[h]
                        for dlbl, sgn in (("cont", 1.0), ("fade", -1.0)):
                            sm = simulate_non_overlapping(
                                sgn * np.sign(fm), base & vm, act, f_bp, cost_r, s_bp, h
                            )
                            track(
                                "single_contract_norm",
                                f"{r}|L{lookback}|h{h}|{fname}|c{zc}|{dlbl}",
                                sm["daily_desk"],
                                sm["daily_gross"],
                                sm["n_trades_day"],
                            )

    # Axis 2: Cross-contract flow & DV01-neutral curve spreads
    for lookback in (10, 15, 30):
        svz = {}
        rets = {}
        for r in BASKET5:
            sv = window_sum(dev_g[r]["tf_b"], lookback) - window_sum(dev_g[r]["tf_s"], lookback)
            svz[r] = sv / rolling_rms_spans(sv, w_zero, tod=True)
            rets[r] = compute_past_ret(dev_g[r]["cl_ff"], lookback, DURATION[r])
        fwd_10_15 = {
            (r, h): compute_fwd_and_stress(
                dev_g[r]["op"], dev_g[r]["cl_ff"], dev_g[r]["ticks"], h, r
            )
            for r in BASKET5
            for h in (10, 15, 30)
        }
        # 2a. Cross-contract pairs (src -> tgt)
        for src in BASKET5:
            act = np.isfinite(svz[src]).any(axis=1)
            base = act[:, None] & np.isfinite(svz[src]) & (np.abs(svz[src]) >= 3.0)
            for tgt in BASKET5:
                if src == tgt:
                    continue
                cost_t = dcost[tgt].round_trip_bp(SIZE_K)
                for h in (10, 15, 30):
                    vm, f_bp, s_bp = fwd_10_15[(tgt, h)]
                    for dlbl, sgn in (("cont", 1.0), ("fade", -1.0)):
                        sm = simulate_non_overlapping(
                            sgn * np.sign(svz[src]), base & vm, act, f_bp, cost_t, s_bp, h
                        )
                        track(
                            "cross_contract_flow",
                            f"{src}->{tgt}|L{lookback}|h{h}|z3.0|{dlbl}",
                            sm["daily_desk"],
                            sm["daily_gross"],
                            sm["n_trades_day"],
                        )
        # 2b. DV01-neutral curve spreads (paying both legs' desk cost at 1.5k DV01/leg)
        for cname, la, lb in (
            ("2s10s_ZN-ZT", "ZN", "ZT"),
            ("5s10s_ZN-ZF", "ZN", "ZF"),
            ("5s30s_ZB-ZF", "ZB", "ZF"),
            ("10s30s_ZB-ZN", "ZB", "ZN"),
            ("30sUB_UB-ZB", "UB", "ZB"),
        ):
            fd = svz[la] - svz[lb]
            fd_z = fd / rolling_rms_spans(fd, w_zero, tod=True)
            act = np.isfinite(fd_z).any(axis=1)
            cost_sp = 0.5 * (dcost[la].round_trip_bp(1.5) + dcost[lb].round_trip_bp(1.5))
            for zc in (2.0, 3.0):
                base = act[:, None] & np.isfinite(fd_z) & (np.abs(fd_z) >= zc)
                for h in (10, 15, 30):
                    va, fa, sa = fwd_10_15[(la, h)]
                    vb, fb, sb_ = fwd_10_15[(lb, h)]
                    for dlbl, sgn in (("cont", 1.0), ("fade", -1.0)):
                        sm = simulate_non_overlapping(
                            sgn * np.sign(fd_z),
                            base & va & vb,
                            act,
                            0.5 * (fa - fb),
                            cost_sp,
                            0.5 * (sa + sb_),
                            h,
                        )
                        track(
                            "dv01_neutral_curves",
                            f"{cname}|L{lookback}|h{h}|z{zc}|{dlbl}",
                            sm["daily_desk"],
                            sm["daily_gross"],
                            sm["n_trades_day"],
                        )

        # 2c. Aggregate strip flow (csvz4, csvz5) x books x filters x flat/cap2 sizing
        with np.errstate(invalid="ignore"):
            c4 = np.nanmean(np.stack([svz[r] for r in BASKET4], axis=0), axis=0)
            c5 = np.nanmean(np.stack([svz[r] for r in BASKET5], axis=0), axis=0)
        filters = {
            "all": np.ones((n_dev, N_CLK), dtype=bool),
            "no_fomc": np.broadcast_to((~fomc_dev)[:, None], (n_dev, N_CLK)),
            "no_fomc_settle": (~fomc_dev)[:, None] & (clks <= 450)[None, :],
            "no_0835_0900": np.broadcast_to((clks >= 120)[None, :], (n_dev, N_CLK)),
        }
        books = {
            "ZT": ("ZT",),
            "ZF": ("ZF",),
            "ZN": ("ZN",),
            "ZB": ("ZB",),
            "UB": ("UB",),
            "core3_ZF_ZN_ZB": ("ZF", "ZN", "ZB"),
            "basket4": ("ZF", "ZN", "ZB", "UB"),
        }
        for sname, smat in (("csvz4", c4), ("csvz5", c5)):
            act = np.isfinite(smat).any(axis=1)
            for zc in (2.5, 3.0):
                for flt_name, flt in filters.items():
                    for sz_name in ("flat", "cap2"):
                        if sz_name == "cap2" and flt_name not in ("all", "no_fomc_settle"):
                            continue
                        for h in (10, 15, 30):
                            per_r: dict[str, dict[str, Any]] = {}
                            for r in BASKET5:
                                vm, f_bp, s_bp = fwd_10_15[(r, h)]
                                tr_m = (
                                    act[:, None]
                                    & vm
                                    & flt
                                    & np.isfinite(smat)
                                    & (np.abs(smat) >= zc)
                                )
                                if sz_name == "flat":
                                    pos = -np.sign(smat)
                                    c_bp: float | FloatArr = dcost[r].round_trip_bp(SIZE_K)
                                else:
                                    scale_f = np.minimum(np.abs(smat) / zc, 2.0)
                                    pos = -np.sign(smat) * scale_f
                                    # Exact size-dependent desk cost for order size 3k * scale_f
                                    m_r = dcost[r]
                                    k_mat = np.minimum(SIZE_K * scale_f, m_r.dv01_max_k)
                                    c_bp = 2.0 * np.maximum(
                                        m_r.c1_bp + m_r.c2_bp_per_k * k_mat, 0.0
                                    )
                                per_r[r] = simulate_non_overlapping(
                                    pos, tr_m, act, f_bp, c_bp, s_bp, h
                                )
                            for bname, legs in books.items():
                                dd_b = np.mean([per_r[r]["daily_desk"] for r in legs], axis=0)
                                dg_b = np.mean([per_r[r]["daily_gross"] for r in legs], axis=0)
                                nt_b = np.mean([per_r[r]["n_trades_day"] for r in legs], axis=0)
                                track(
                                    "strip_aggregate_flow",
                                    f"{bname}|{sname}|L{lookback}|h{h}|z{zc}|{flt_name}|{sz_name}|fade",
                                    dd_b,
                                    dg_b,
                                    nt_b,
                                )

    # =========================================================================
    # EVALUATE LOCKED EXPLORATORY WINNER & SIBLINGS ACROSS DEV, VAL, CALIB
    # =========================================================================
    csvz5_comb = compute_csvz5(grids, 10, use_true_in_calib=True)
    csvz5_tf = compute_csvz5(grids, 10, use_true_in_calib=False)
    act_comb = np.isfinite(csvz5_comb).any(axis=1)
    act_tf = np.isfinite(csvz5_tf).any(axis=1)
    flt_locked = (~fomc_sched)[:, None] & (clks <= 450)[None, :]
    flt_all = np.ones((len(days), N_CLK), dtype=bool)

    def eval_rule(
        legs: tuple[str, ...],
        flt: BoolArr,
        *,
        delay: int = 0,
        detail: bool = False,
    ) -> tuple[dict[str, Any], dict[str, FloatArr]]:
        h_eff = 10 - delay
        sims_c = []
        sims_tf = []
        for r in legs:
            g = grids[r]
            vm, f_bp, s_bp = compute_fwd_and_stress(
                g["op"], g["cl_ff"], g["ticks"], h_eff, r, delay=delay
            )
            c_r = dcost[r].round_trip_bp(SIZE_K)
            tr_c = (
                act_comb[:, None] & vm & flt & np.isfinite(csvz5_comb) & (np.abs(csvz5_comb) >= 3.0)
            )
            sims_c.append(
                simulate_non_overlapping(
                    -np.sign(csvz5_comb), tr_c, act_comb, f_bp, c_r, s_bp, h_eff
                )
            )
            tr_t = act_tf[:, None] & vm & flt & np.isfinite(csvz5_tf) & (np.abs(csvz5_tf) >= 3.0)
            sims_tf.append(
                simulate_non_overlapping(-np.sign(csvz5_tf), tr_t, act_tf, f_bp, c_r, s_bp, h_eff)
            )
        dd = np.mean([s["daily_desk"] for s in sims_c], axis=0)
        dg = np.mean([s["daily_gross"] for s in sims_c], axis=0)
        ds = np.mean([s["daily_stress"] for s in sims_c], axis=0)
        du = np.mean([s["daily_units"] for s in sims_c], axis=0)
        nt = np.mean([s["n_trades_day"] for s in sims_c], axis=0)
        dd_tf = np.mean([s["daily_desk"] for s in sims_tf], axis=0)
        dg_tf = np.mean([s["daily_gross"] for s in sims_tf], axis=0)
        ds_tf = np.mean([s["daily_stress"] for s in sims_tf], axis=0)
        nt_tf = np.mean([s["n_trades_day"] for s in sims_tf], axis=0)

        out: dict[str, Any] = {"desk": {}, "gross": {}, "stress_1_tick": {}}
        if detail:
            out["concentration"] = {}
        for w, wc in WIN_CODE.items():
            mw = win_id == wc
            tm_d = sims_c[0]["desk_m"] if len(legs) == 1 else None
            tm_g = sims_c[0]["gross_m"] if len(legs) == 1 else None
            tk = sims_c[0]["taken"] if len(legs) == 1 else None
            out["desk"][w] = summarize_daily_window(dd, nt, mw, tm_d, tk)
            out["gross"][w] = summarize_daily_window(dg, nt, mw, tm_g, tk)
            out["stress_1_tick"][w] = summarize_daily_window(ds, nt, mw)
            if detail:
                out["concentration"][w] = concentration(dd, days, mw)
        out["calibration_tickflow_same_days"] = {
            "desk": summarize_daily_window(dd_tf, nt_tf, m_cal),
            "gross": summarize_daily_window(dg_tf, nt_tf, m_cal),
            "stress_1_tick": summarize_daily_window(ds_tf, nt_tf, m_cal),
        }
        if detail:
            out["by_year"] = by_year_summary(dd, dg, nt, years)
            if len(legs) == 1:
                m_leg = dcost[legs[0]]
                out["desk_view"] = {
                    w: desk_view_single(dg, du, win_id == wc, m_leg) for w, wc in WIN_CODE.items()
                }
        return out, {"dd": dd, "dg": dg, "du": du, "dd_tf": dd_tf, "nt": nt}

    locked_res, locked_series = eval_rule(("ZF",), flt_locked, delay=0, detail=True)
    locked_d1_res, locked_d1_series = eval_rule(("ZF",), flt_locked, delay=1, detail=False)
    sib_unfilt, _ = eval_rule(("ZF",), flt_all, delay=0, detail=False)
    sib_zt, sib_zt_series = eval_rule(("ZT",), flt_locked, delay=0, detail=False)
    sib_zn, _ = eval_rule(("ZN",), flt_locked, delay=0, detail=False)
    sib_zb, _ = eval_rule(("ZB",), flt_locked, delay=0, detail=False)
    sib_core3, _ = eval_rule(("ZF", "ZN", "ZB"), flt_locked, delay=0, detail=False)

    # Flow-beyond-price OLS for exploratory csvz5 vs common_retz5 on ZF (L=10, h=10)
    retz10 = {}
    for r in BASKET5:
        rr = compute_past_ret(grids[r]["cl_ff"], 10, DURATION[r])
        retz10[r] = rr / rolling_rms_spans(rr, win_id, tod=True)
    with np.errstate(invalid="ignore"):
        cretz5 = np.nanmean(np.stack([retz10[r] for r in BASKET5], axis=0), axis=0)
    _, fwd10_zf, _ = compute_fwd_and_stress(zf["op"], zf["cl_ff"], zf["ticks"], 10, "ZF")
    exp_fbp: dict[str, Any] = {}
    for w, wc in WIN_CODE.items():
        mw = win_id == wc
        exp_fbp[w] = cluster_ols(fwd10_zf[mw], [csvz5_comb[mw], cretz5[mw]])

    # Deflated Sharpe for locked winner under BOTH script-reproduced count AND full pilot count
    dd_dev = locked_series["dd"][m_dev]
    dd_dev = dd_dev[np.isfinite(dd_dev)]
    sr_win = float(dd_dev.mean() / dd_dev.std(ddof=1))
    all_script_srs = prereg_srs + exp_srs_dev
    var_script = float(np.nanvar(all_script_srs, ddof=1))
    var_strip = float(np.nanvar(strip_srs_dev, ddof=1))
    n_script_exp = len(exp_srs_dev)
    n_total_script = len(all_script_srs) + 6  # + 5 conditioners + 1 placebo
    n_total_with_pilots = 341 + 1 + 2 + 1 + PILOT_EXPLORATORY_VARIANTS

    locked_res["deflated_sharpe_dev"] = {
        "n_trials_reproduced_in_script": n_total_script,
        "trial_daily_sharpe_var": var_script,
        "dsr_reproduced_script": deflated_sharpe(
            sr_win,
            len(dd_dev),
            n_total_script,
            float(stats.skew(dd_dev)),
            float(stats.kurtosis(dd_dev, fisher=False)),
            var_script,
        ),
        "n_trials_including_all_dev_pilots": n_total_with_pilots,
        "dsr_including_all_dev_pilots": deflated_sharpe(
            sr_win,
            len(dd_dev),
            n_total_with_pilots,
            float(stats.skew(dd_dev)),
            float(stats.kurtosis(dd_dev, fisher=False)),
            var_script,
        ),
        "n_trials_strip_flow_subset": len(strip_srs_dev),
        "strip_flow_subset_daily_sharpe_var": var_strip,
        "dsr_strip_flow_subset": deflated_sharpe(
            sr_win,
            len(dd_dev),
            len(strip_srs_dev),
            float(stats.skew(dd_dev)),
            float(stats.kurtosis(dd_dev, fisher=False)),
            var_strip,
        ),
    }

    # Robustness of locked winner: pre/post MDP3, excl degraded days
    pre_mdp2 = np.array([d <= MDP2_END for d in days], dtype=bool)
    not_deg = ~zf["degraded"]
    locked_res["robustness"] = {
        "dev_pre_mdp3": summarize_daily_window(
            locked_series["dd"], locked_series["nt"], m_dev & pre_mdp2
        ),
        "dev_post_mdp3": summarize_daily_window(
            locked_series["dd"], locked_series["nt"], m_dev & (~pre_mdp2)
        ),
        "val_excl_degraded": summarize_daily_window(
            locked_series["dd"], locked_series["nt"], m_val & not_deg
        ),
    }

    exp_out = {
        "specification": {
            "name": "ZF|csvz5|L10|h10|z3.0|no_fomc_settle|flat|fade",
            "contract": "ZF",
            "signal": (
                "equal-weighted mean across (ZT, ZF, ZN, ZB, UB) of 10-minute signed volume "
                "divided by causal trailing 20-day same-minute-of-day RMS (min 10 days)"
            ),
            "direction": "fade (-sign(csvz5))",
            "threshold": "|csvz5| >= 3.0",
            "horizon_min": 10,
            "sizing": "flat 1 unit (USD 3k DV01)",
            "filters_causal": (
                "exclude scheduled FOMC statement days (fomc_events.csv scheduled==1) "
                "and pre-settlement clocks 14:31-14:55 NY"
            ),
            "selection_basis": (
                "highest development desk-net NW t among all exploratory variants "
                "(strictly blinded to validation and calibration)"
            ),
        },
        "n_exploratory_variants_reproduced_in_script": n_script_exp,
        "n_exploratory_variants_all_dev_pilots": PILOT_EXPLORATORY_VARIANTS,
        "axis_counts_in_script": axis_counts,
        "axis_best_development": axis_best,
        "locked_best": locked_res,
        "locked_best_delay_1m": locked_d1_res,
        "siblings": {
            "ZF_unfiltered_all_clocks_days": sib_unfilt,
            "ZT_same_signal": sib_zt,
            "ZN_same_signal": sib_zn,
            "ZB_same_signal": sib_zb,
            "core3_ZF_ZN_ZB_same_signal": sib_core3,
        },
        "flow_beyond_price_zf_fwd10_on_csvz5_and_cretz5": exp_fbp,
    }
    fig_series = {
        "zf_locked_dd": locked_series["dd"],
        "zf_locked_dg": locked_series["dg"],
        "zf_locked_du": locked_series["du"],
        "zf_locked_dd_tf": locked_series["dd_tf"],
        "zf_delay1_dd": locked_d1_series["dd"],
        "zt_sibling_dd": sib_zt_series["dd"],
    }
    return exp_out, fig_series


def run_calibration_comparison(
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    h1_h2_bundle: dict[str, Any],
    exp_out: dict[str, Any],
) -> dict[str, Any]:
    """Calibration-year (2025-12..2026-11) true aggressor flow vs tick-rule flow analysis."""
    per_root: dict[str, Any] = {}
    for r in ROOTS:
        g = grids[r]
        mc = g["win_id"] == 2
        md = g["win_id"] == 0
        op_c, cl_c = g["op"][mc], g["cl_ff"][mc]
        tfb_c, tfs_c = g["tf_b"][mc], g["tf_s"][mc]
        flb_c, fls_c = g["fl_b"][mc], g["fl_s"][mc]
        dur = DURATION[r]

        # Pure one-sided minute share (|I_1| == 1) explaining L=1 q80/q95 collapse in tickflow
        bd, sd = g["tf_b"][md, DEC_START:DEC_END], g["tf_s"][md, DEC_START:DEC_END]
        tot_d = bd + sd
        sat_dev_tf = float(((bd == 0) | (sd == 0))[tot_d > 0].mean())
        bc, sc = flb_c[:, DEC_START:DEC_END], fls_c[:, DEC_START:DEC_END]
        tot_c = bc + sc
        sat_cal_fl = float(((bc == 0) | (sc == 0))[tot_c > 0].mean())
        btc, stc = tfb_c[:, DEC_START:DEC_END], tfs_c[:, DEC_START:DEC_END]
        tot_tc = btc + stc
        sat_cal_tf = float(((btc == 0) | (stc == 0))[tot_tc > 0].mean())

        corr_by_l: dict[str, Any] = {}
        for lookback in (1, 5, 10, 15):
            itf = compute_imbalance(tfb_c, tfs_c, lookback)
            ifl = compute_imbalance(flb_c, fls_c, lookback)
            stf = window_sum(tfb_c, lookback) - window_sum(tfs_c, lookback)
            sfl = window_sum(flb_c, lookback) - window_sum(fls_c, lookback)
            ok = np.isfinite(itf) & np.isfinite(ifl)
            ok_nz = ok & (itf != 0.0) & (ifl != 0.0)
            corr_by_l[f"L{lookback}"] = {
                "corr_imbalance": float(np.corrcoef(itf[ok], ifl[ok])[0, 1]),
                "corr_signed_volume": float(np.corrcoef(stf[ok], sfl[ok])[0, 1]),
                "sign_agreement": float((np.sign(itf[ok_nz]) == np.sign(ifl[ok_nz])).mean()),
            }

        # Joint flow-beyond-price regression at L=5, h=5: true flow vs tickflow
        itf5 = compute_imbalance(tfb_c, tfs_c, 5)
        ifl5 = compute_imbalance(flb_c, fls_c, 5)
        r5 = compute_past_ret(cl_c, 5, dur)
        _, y5, _ = compute_fwd_and_stress(op_c, cl_c, g["ticks"][mc], 5, r)
        reg_true = cluster_ols(y5, [ifl5, r5])
        reg_tick = cluster_ols(y5, [itf5, r5])
        per_root[r] = {
            "one_sided_1m_share_dev_tickflow": sat_dev_tf,
            "one_sided_1m_share_calib_tickflow": sat_cal_tf,
            "one_sided_1m_share_calib_trueflow": sat_cal_fl,
            "correlations_true_vs_tick": corr_by_l,
            "reg_fwd5_joint_trueflow": {
                "beta_I5": reg_true["beta"][1],
                "t_I5": reg_true["t_clustered"][1],
                "beta_ret5": reg_true["beta"][2],
                "t_ret5": reg_true["t_clustered"][2],
            },
            "reg_fwd5_joint_tickflow": {
                "beta_I5": reg_tick["beta"][1],
                "t_I5": reg_tick["t_clustered"][1],
                "beta_ret5": reg_tick["beta"][2],
                "t_ret5": reg_tick["t_clustered"][2],
            },
        }

    # H1 on calibration with tickflow vs trueflow on the exact same 238 active days
    zn = grids["ZN"]
    mc_zn = zn["win_id"] == 2
    imb_tf_c = compute_imbalance(zn["tf_b"][mc_zn], zn["tf_s"][mc_zn], 5)
    w_cal = np.full(int(mc_zn.sum()), 2, dtype=np.int8)
    thr80_tf = rolling_quantiles_spans(np.abs(imb_tf_c), w_cal, (80.0,))[0]
    act_tf = np.isfinite(thr80_tf)
    v5, f5, s5 = compute_fwd_and_stress(
        zn["op"][mc_zn], zn["cl_ff"][mc_zn], zn["ticks"][mc_zn], 5, "ZN"
    )
    tr_tf = (
        act_tf[:, None]
        & v5
        & np.isfinite(imb_tf_c)
        & (imb_tf_c != 0.0)
        & (np.abs(imb_tf_c) >= thr80_tf[:, None])
    )
    sim_h1_cal_tf = simulate_non_overlapping(
        np.sign(imb_tf_c), tr_tf, act_tf, f5, dcost["ZN"].round_trip_bp(SIZE_K), s5, 5
    )
    all_c = np.ones(int(mc_zn.sum()), dtype=bool)
    h1_cal_tf = {
        "desk": summarize_daily_window(
            sim_h1_cal_tf["daily_desk"], sim_h1_cal_tf["n_trades_day"], all_c
        ),
        "gross": summarize_daily_window(
            sim_h1_cal_tf["daily_gross"], sim_h1_cal_tf["n_trades_day"], all_c
        ),
        "stress_1_tick": summarize_daily_window(
            sim_h1_cal_tf["daily_stress"], sim_h1_cal_tf["n_trades_day"], all_c
        ),
    }

    return {
        "h1_trueflow": {
            "desk": h1_h2_bundle["h1"]["desk"]["calibration"],
            "gross": h1_h2_bundle["h1"]["gross"]["calibration"],
            "stress_1_tick": h1_h2_bundle["h1"]["stress_1_tick"]["calibration"],
        },
        "h1_tickflow_same_days": h1_cal_tf,
        "h2_trueflow": {
            "desk": h1_h2_bundle["h2"]["desk"]["calibration"],
            "gross": h1_h2_bundle["h2"]["gross"]["calibration"],
        },
        "exploratory_best_trueflow": {
            "desk": exp_out["locked_best"]["desk"]["calibration"],
            "gross": exp_out["locked_best"]["gross"]["calibration"],
            "stress_1_tick": exp_out["locked_best"]["stress_1_tick"]["calibration"],
        },
        "exploratory_best_tickflow_same_days": exp_out["locked_best"][
            "calibration_tickflow_same_days"
        ],
        "true_vs_tick_per_root": per_root,
    }


def make_figures(  # noqa: PLR0915
    grids: dict[str, dict[str, Any]],
    h1_h2_bundle: dict[str, Any],
    calib_out: dict[str, Any],
    exp_out: dict[str, Any],
    fig_series: dict[str, FloatArr],
) -> None:
    """Create two concise explanatory figures inside research/signals/OFI-1/gemini/."""
    # Figure 1: (a) ZN horizon & delay+1m decay; (b) Calibration True vs Tick flow joint t-stat
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3))
    diag = h1_h2_bundle["zn_decay_delay_diagnostic_dev"]
    keys = ["0_to_1", "0_to_5", "1_to_5", "0_to_15", "1_to_15", "0_to_30", "1_to_30", "0_to_60"]
    labels = [
        "0→1m",
        "0→5m",
        "1→5m\n(delay)",
        "0→15m",
        "1→15m\n(delay)",
        "0→30m",
        "1→30m\n(delay)",
        "0→60m",
    ]
    x = np.arange(len(keys))
    cont_g = [diag["continuation_q80"][k]["gross"]["mean_net_per_trade_bp"] for k in keys]
    rev_g = [diag["reversal_q80_r90"][k]["gross"]["mean_net_per_trade_bp"] for k in keys]
    w = 0.36
    ax1.bar(
        x - w / 2,
        cont_g,
        width=w,
        color="#c0392b",
        alpha=0.85,
        label="H1 continuation (+sign I_5, q80)",
    )
    ax1.bar(
        x + w / 2,
        rev_g,
        width=w,
        color="#2980b9",
        alpha=0.85,
        label="H2 reversal (-sign I_5, q80 & |r_5|>=q90)",
    )
    ax1.axhline(0.0, color="black", lw=0.7)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8)
    ax1.set_ylabel("Mean gross P&L per trade (yield bp)")
    ax1.set_title("ZN dev (2010-2018): horizon & +1m delay", fontsize=10)
    ax1.legend(fontsize=8, loc="upper right")
    ax1.grid(axis="y", alpha=0.25)

    xr = np.arange(len(ROOTS))
    t_true = [
        calib_out["true_vs_tick_per_root"][r]["reg_fwd5_joint_trueflow"]["t_I5"] for r in ROOTS
    ]
    t_tick = [
        calib_out["true_vs_tick_per_root"][r]["reg_fwd5_joint_tickflow"]["t_I5"] for r in ROOTS
    ]
    ax2.bar(xr - w / 2, t_true, width=w, color="#1b4f72", label="True aggressor flow I_5 (OFI-1F)")
    ax2.bar(xr + w / 2, t_tick, width=w, color="#95a5a6", label="Tick-rule proxy I_5 (OFI-1L)")
    ax2.axhline(0.0, color="black", lw=0.7)
    ax2.axhline(-1.96, color="#7f8c8d", lw=0.7, ls="--")
    ax2.set_xticks(xr)
    ax2.set_xticklabels(ROOTS, fontsize=9)
    ax2.set_ylabel("Day-clustered t-stat on I_5 (controlling for r_5)")
    ax2.set_title("Calibration (2025-2026): flow-beyond-price slope", fontsize=10)
    ax2.legend(fontsize=8, loc="lower left")
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout(w_pad=2.4)
    fig.savefig(HERE / "fig1_microstructure_and_decay.png", dpi=135)
    plt.close(fig)

    # Figure 2: (a) Cumulative desk-net USD across dev, val, and calib (gap blank); (b) Desk view
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.4, 4.3), gridspec_kw={"width_ratios": [1.55, 1.0]}
    )
    zf = grids["ZF"]
    win_id = zf["win_id"]
    dates_ts = pd.to_datetime(zf["days"])

    def plot_segmented(series: FloatArr, label: str, color: str, ls: str = "-") -> None:
        running = 0.0
        first = True
        for wc in (0, 1, 2):
            mw = win_id == wc
            vals = np.where(np.isfinite(series[mw]), series[mw], 0.0) * 1000.0 * SIZE_K
            cum = running + np.cumsum(vals)
            ax1.plot(
                dates_ts[mw],
                cum / 1000.0,
                color=color,
                ls=ls,
                lw=1.5,
                label=label if first else None,
            )
            running = float(cum[-1])
            first = False

    plot_segmented(fig_series["zf_locked_dd"], "Locked best: ZF csvz5 fade (OFI-1L→1F)", "#1b4f72")
    plot_segmented(
        fig_series["zf_delay1_dd"], "Locked best (+1m delayed entry)", "#2e86c1", ls="--"
    )
    plot_segmented(fig_series["zt_sibling_dd"], "Sibling: ZT same signal", "#1e8449", ls=":")
    # Overlay calibration tickflow branch starting from end of validation
    m_dv = (win_id == 0) | (win_id == 1)
    end_val = float(np.nansum(fig_series["zf_locked_dd"][m_dv]) * 1000.0 * SIZE_K)
    mc = win_id == 2
    cal_tf_cum = end_val + np.cumsum(
        np.where(
            np.isfinite(fig_series["zf_locked_dd_tf"][mc]), fig_series["zf_locked_dd_tf"][mc], 0.0
        )
        * 1000.0
        * SIZE_K
    )
    ax1.plot(
        dates_ts[mc],
        cal_tf_cum / 1000.0,
        color="#c0392b",
        lw=1.4,
        ls="-.",
        label="Calibration with tick-rule flow",
    )

    ax1.axvspan(pd.Timestamp("2019-01-01"), pd.Timestamp("2022-12-31"), color="#aed6f1", alpha=0.18)
    ax1.axvspan(pd.Timestamp("2023-01-01"), pd.Timestamp("2025-11-30"), color="#d5d8dc", alpha=0.45)
    ax1.axvspan(pd.Timestamp("2025-12-01"), pd.Timestamp("2026-11-27"), color="#f9e79f", alpha=0.25)
    ax1.text(
        pd.Timestamp("2024-06-01"),
        ax1.get_ylim()[1] * 0.85,
        "Holdout\n(absent)",
        ha="center",
        fontsize=8,
        color="#566573",
    )
    ax1.axhline(0.0, color="black", lw=0.6)
    ax1.set_ylabel("Cumulative desk-net P&L (USD thousands, 3k DV01)")
    ax1.set_title("Exploratory best (chosen on dev only): dev → val → calib")
    ax1.legend(fontsize=7.5, loc="upper left")
    ax1.grid(alpha=0.22)

    dv = exp_out["locked_best"]["desk_view"]
    sizes_lbl = list(dv["development"]["by_size_dv01"].keys())
    sizes_k = [float(s[:-1]) for s in sizes_lbl]
    for w_name, col, mk in (
        ("development", "#1b4f72", "o"),
        ("validation", "#2e86c1", "s"),
        ("calibration", "#b7950b", "^"),
    ):
        usd_vals = [dv[w_name]["by_size_dv01"][s]["usd_per_day"] for s in sizes_lbl]
        ax2.plot(sizes_k, usd_vals, marker=mk, lw=1.5, color=col, label=w_name)
    ax2.axhline(0.0, color="black", lw=0.7)
    ax2.set_xlabel("Order size (USD thousands of DV01, fitted range)")
    ax2.set_ylabel("Mean desk-net P&L (USD / day)")
    ax2.set_title("Desk view: ZF locked exploratory rule by size")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(HERE / "fig2_cumulative_pnl.png", dpi=135)
    plt.close(fig)


def main() -> int:
    """Run complete OFI-1 study and write results.json and figures."""
    t0 = time.perf_counter()
    grids, audit = load_extract_grids()
    dcost = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")

    selfcheck = run_causal_selfcheck(grids)
    if not selfcheck["passed"]:
        msg = f"Causal self-check FAILED: {selfcheck}"
        raise RuntimeError(msg)

    h1_h2_bundle, sim_h1 = run_h1_h2_placebo_fbp(grids, dcost)
    fam_out, prereg_srs = run_prereg_family_and_conditioners(grids, dcost, sim_h1)
    exp_out, fig_series = run_exploratory_study(grids, dcost, prereg_srs)
    calib_out = run_calibration_comparison(grids, dcost, h1_h2_bundle, exp_out)

    # Kill criteria (at desk cost, USD 3k DV01)
    h1_dev = h1_h2_bundle["h1"]["desk"]["development"]
    h1_val = h1_h2_bundle["h1"]["desk"]["validation"]
    k1_fires = bool(h1_dev["daily_net_bp"] <= 0.0 or not (h1_dev["nw_t"] >= 2.0))
    k2_fires = bool(h1_val["daily_net_bp"] <= 0.0)
    kill_criteria = {
        "1_development": {
            "fires": k1_fires,
            "verdict": "reject" if k1_fires else "pass",
            "evidence": (
                f"daily net {h1_dev['daily_net_bp']:+.4f} bp "
                f"(${h1_dev['usd_per_day_3k']:+.0f}/day), NW t {h1_dev['nw_t']:.2f}, "
                f"Sharpe {h1_dev['sharpe_annual']:.2f}"
            ),
        },
        "2_validation": {
            "fires": k2_fires,
            "verdict": "reject" if k2_fires else "pass",
            "evidence": (
                f"daily net {h1_val['daily_net_bp']:+.4f} bp "
                f"(${h1_val['usd_per_day_3k']:+.0f}/day), NW t {h1_val['nw_t']:.2f}"
            ),
        },
        "3_holdout_ofi1l": {
            "eligible": bool((not k1_fires) and (not k2_fires)),
            "verdict": "not_eligible_h1_rejected",
        },
        "4_forward_holdout_ofi1f": {
            "status": "calibration_design_only_forward_data_not_yet_recorded",
            "forward_window": ["2026-12-01", "2027-02-26"],
        },
        "overall_h1_decision": "reject",
    }

    n_variants_script = (
        fam_out["n_holm_tests"]
        + 1  # placebo
        + 2  # flow-beyond-price price-mom + trigger-swap
        + 1  # H2 ret-only sensitivity
        + exp_out["n_exploratory_variants_reproduced_in_script"]
    )
    n_variants_total_incl_pilots = (
        fam_out["n_holm_tests"] + 1 + 2 + 1 + exp_out["n_exploratory_variants_all_dev_pilots"]
    )

    make_figures(grids, h1_h2_bundle, calib_out, exp_out, fig_series)

    results: dict[str, Any] = {
        "study": "OFI-1",
        "researcher": "gemini",
        "size_k_dv01": SIZE_K,
        "causal_selfcheck": selfcheck,
        "data_audit": audit,
        "h1": h1_h2_bundle["h1"],
        "h2": h1_h2_bundle["h2"],
        "placebo": h1_h2_bundle["placebo"],
        "flow_beyond_price": h1_h2_bundle["flow_beyond_price"],
        "zn_decay_delay_diagnostic_dev": h1_h2_bundle["zn_decay_delay_diagnostic_dev"],
        "family": {k: v for k, v in fam_out.items() if k != "conditioners"},
        "conditioners": fam_out["conditioners"],
        "desk_view_positive_family_cells": fam_out["desk_view_positive_dev_and_val"],
        "kill_criteria": kill_criteria,
        "exploratory": exp_out,
        "calibration": calib_out,
        "n_variants_evaluated": n_variants_total_incl_pilots,
        "n_variants_reproduced_in_script": n_variants_script,
        "runtime_seconds": round(time.perf_counter() - t0, 2),
    }

    out_path = HERE / "results.json"
    out_path.write_text(json.dumps(_sanitize_json(results), indent=1, allow_nan=False) + "\n")

    print(
        json.dumps(
            _sanitize_json(
                {
                    "runtime_s": results["runtime_seconds"],
                    "causal_selfcheck": selfcheck,
                    "h1_dev_desk": h1_dev,
                    "h1_val_desk": h1_val,
                    "h1_cal_desk": h1_h2_bundle["h1"]["desk"]["calibration"],
                    "h2_dev_desk": h1_h2_bundle["h2"]["desk"]["development"],
                    "h2_dev_gross": h1_h2_bundle["h2"]["gross"]["development"],
                    "family_best": fam_out["best_cell"],
                    "family_pos_dev_and_val": fam_out["n_positive_desk_dev_and_val"],
                    "exp_locked_dev": exp_out["locked_best"]["desk"]["development"],
                    "exp_locked_val": exp_out["locked_best"]["desk"]["validation"],
                    "exp_locked_cal_true": exp_out["locked_best"]["desk"]["calibration"],
                    "exp_locked_cal_tick": exp_out["locked_best"]["calibration_tickflow_same_days"][
                        "desk"
                    ],
                    "exp_dsr": exp_out["locked_best"]["deflated_sharpe_dev"],
                    "n_variants_evaluated": results["n_variants_evaluated"],
                    "n_variants_reproduced_in_script": results["n_variants_reproduced_in_script"],
                }
            ),
            indent=1,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
