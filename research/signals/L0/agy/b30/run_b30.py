# ruff: noqa: PLR0912, PLR0915, E501, PD008, PLC1802, PLR0917, F401
"""Independent L0 screen of batch 30 (NOWCPI-0..3 and CTACRD-1 H1).

Reads only ``$USTALPHA_DATA_DIR/studies/l0b30/`` (nothing from 2025-01-01 on exists in the extract
or is read). Writes ``results.json``, ``trials.jsonl`` and up to three aggregate figures into this
directory. Never writes or logs raw prices or ``desk_cost.toml`` parameters.
"""

import argparse
import hashlib
import json
import logging
import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import matplotlib
import numpy as np
import pandas as pd
import statsmodels.api as sm

from ustalpha.book import ledger
from ustalpha.data.positioning import tff_available_at
from ustalpha.eval import desk_cost
from ustalpha.screen.engine import LegMarks, Simulation, simulate, treasury
from ustalpha.screen.reference import eom1_on_marks
from ustalpha.screen.verdict import (
    ADMIT_DEV_T,
    ADMIT_DEV_YEAR_SHARE,
    ADMIT_MAX_CORR,
    ADMIT_VAL_YEAR_SHARE,
    GROSS_MULTIPLE,
    MDE_TRADE_Z,
    SUBPERIODS,
    T_GATE,
    booked_on_exit,
    check_candidate_id,
    dumps_rows,
    l0_verdict,
    newey_west_t,
    sleeve_admission,
)
from ustalpha.screen.windows import HOLDOUT_START, SAMPLES, WINDOWS, HoldoutSealedError, check_day

matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOG = logging.getLogger(__name__)

NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "agy-r0-20261208"
COST_ID: Final = "desk-v1"
CFTC_ZN_CODE: Final = "043602"
EVENT_NW_LAG: Final = 5
DAILY_NW_LAG: Final = 10
MIN_POWERED_TRADES: Final = 100
CTACRD_HOLD_SESSIONS: Final = 10
CTACRD_COT_WINDOW: Final = 156
CTACRD_ZC_THRESH: Final = 1.5
CTACRD_VOL_WIN: Final = 10
CTACRD_VOL_MED_WIN: Final = 63
NOWCPI_DEV_START: Final = date(2013, 9, 17)
# Fixed duration proxies from REL-1 (research/signals/L0/batch_2026-12-07_evt.md).
DURATION_PROXY: Final[dict[str, float]] = {
    "ZT": 1.9,
    "ZF": 4.5,
    "ZN": 6.3,
    "ZB": 15.0,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class EventTrade:
    """One completed event trade for NOWCPI-1, NOWCPI-2 or NOWCPI-3."""

    release_date: date
    entry_date: date
    exit_date: date
    sample: str
    root: str
    direction: int
    gross_bp: float
    net_bp: float
    gross_over_rt: float
    s_core: float
    s_head: float
    dy_0829_0844_bp: float


def default_extract_dir() -> Path:
    """Resolve ``$USTALPHA_DATA_DIR/studies/l0b30``."""
    base = os.environ.get("USTALPHA_DATA_DIR")
    if base:
        return Path(base) / "studies" / "l0b30"
    return Path(__file__).resolve().parents[5] / "data" / "studies" / "l0b30"


def sample_of_date(day: date) -> str:
    """Assign a session or release date to development, validation, or recent."""
    check_day(day, "event date")
    for name in SAMPLES:
        if WINDOWS[name].contains(day):
            return name
    msg = f"date {day} falls outside development/validation/recent windows"
    raise ValueError(msg)


def _ny_hm(ts_utc: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Return New York calendar date and minute-of-day (hour*60 + minute) from UTC timestamps."""
    ts_ny = pd.to_datetime(ts_utc, utc=True).dt.tz_convert(NY)
    return ts_ny.dt.date, ts_ny.dt.hour * 60 + ts_ny.dt.minute


def extract_named_close_bars(bars: pd.DataFrame, close_hm: tuple[int, int]) -> pd.DataFrame:
    """Extract the 1-minute bar closing at ``close_hm`` New York (bar starting 1 minute earlier).

    Args:
        bars: 1-minute bars with ``ts`` (UTC tz-aware), ``session_date``, ``instrument_id``,
            ``symbol``, ``close``.
        close_hm: Named close ``(hour, minute)`` in New York time (e.g. ``(8, 44)`` selects the
            1-minute bar starting ``08:43`` NY; ``(15, 0)`` selects the bar starting ``14:59`` NY).

    Returns:
        DataFrame indexed by ``session_date`` with ``instrument_id``, ``symbol``, ``bar_ts_utc``,
        ``bar_close_utc``, and ``close_px``. Never reads any bar starting at or after ``close_hm``.
    """
    if bars.empty:
        return pd.DataFrame(
            columns=["instrument_id", "symbol", "bar_ts_utc", "bar_close_utc", "close_px"],
            index=pd.Index([], name="session_date"),
        )
    target_start_min = close_hm[0] * 60 + close_hm[1] - 1
    if target_start_min < 0:
        msg = f"invalid named close {close_hm}"
        raise ValueError(msg)
    sdate = pd.to_datetime(bars["session_date"]).dt.date
    if max(sdate) >= HOLDOUT_START:
        msg = f"bars contain sealed holdout date {max(sdate)}"
        raise HoldoutSealedError(msg)
    ny_date, ny_min = _ny_hm(bars["ts"])
    # Strictly filter to same-day bars starting at target_start_min (never read later bars).
    keep = (ny_date == sdate) & (ny_min == target_start_min)
    sub = bars.loc[keep, ["ts", "session_date", "instrument_id", "symbol", "close"]].copy()
    sub["session_date"] = pd.to_datetime(sub["session_date"]).dt.date
    sub = sub.sort_values(["session_date", "ts"])
    if sub["session_date"].duplicated().any():
        msg = f"duplicate bars at named close {close_hm}"
        raise ValueError(msg)
    bar_ts = pd.to_datetime(sub["ts"], utc=True)
    out = pd.DataFrame(
        {
            "instrument_id": sub["instrument_id"].to_numpy(dtype=np.int64),
            "symbol": sub["symbol"].astype(str).to_numpy(),
            "bar_ts_utc": bar_ts.to_numpy(),
            "bar_close_utc": (bar_ts + pd.Timedelta(minutes=1)).to_numpy(),
            "close_px": sub["close"].to_numpy(dtype=np.float64),
        },
        index=pd.Index(sub["session_date"], name="session_date"),
    )
    return out.sort_index()


def identify_early_closes(bars: pd.DataFrame) -> set[date]:
    """Return session dates whose last same-day bar starts before 15:00 NY (no 14:59 bar)."""
    sdate = pd.to_datetime(bars["session_date"]).dt.date
    ny_date, ny_min = _ny_hm(bars["ts"])
    same_day = pd.DataFrame({"session_date": sdate, "ny_min": ny_min}).loc[ny_date == sdate]
    last_min = same_day.groupby("session_date")["ny_min"].max()
    # Early close: last same-day bar starts strictly before 14:59 (899 minutes).
    return set(last_min.loc[last_min < 14 * 60 + 59].index)


def build_daily_marks(
    bars: pd.DataFrame,
    rolls: pd.DataFrame,
    root: str,
    order_cost_bp: float,
) -> tuple[pd.DataFrame, LegMarks]:
    """Build 15:00 New York daily marks and ``LegMarks`` from extract 1-minute bars only.

    A roll day (``instrument_id`` change, matching ``rolls.parquet``) produces a ``NaN`` 1-day
    return so two contracts are never differenced. ``roll_out`` marks the last session of the old
    contract so ``engine.simulate`` charges roll exit and entry orders cleanly.
    """
    duration = DURATION_PROXY[root]
    close_1500 = extract_named_close_bars(bars, (15, 0)).sort_index()
    if close_1500.empty:
        msg = f"{root}: no 15:00 bars found"
        raise ValueError(msg)
    roll_days = set(
        pd.to_datetime(
            rolls.loc[(rolls["root"] == root) & (rolls["rolled"]), "session_date"]
        ).dt.date
    )
    ids = close_1500["instrument_id"]
    prev_id = ids.shift(1)
    next_id = ids.shift(-1)
    same_as_prev = prev_id.notna() & (ids == prev_id)
    roll_in = prev_id.notna() & (ids != prev_id)
    roll_out = next_id.notna() & (ids != next_id)

    px = close_1500["close_px"].astype(float)
    prev_px = px.shift(1).where(same_as_prev)
    log_ret = np.log(px / prev_px)
    long_ret_bp = 1e4 * (px - prev_px) / (duration * prev_px)

    marks_df = close_1500.assign(
        prev_px=prev_px,
        log_ret=log_ret,
        long_ret_bp=long_ret_bp,
        roll_in=roll_in.to_numpy(dtype=bool),
        roll_out=roll_out.to_numpy(dtype=bool),
        roll_flag_matches=pd.Series(
            [d in roll_days for d in close_1500.index], index=close_1500.index
        ),
    )
    mark_ns = np.asarray(
        pd.DatetimeIndex(marks_df["bar_close_utc"]).tz_convert("UTC").as_unit("ns").asi8,
        dtype=np.int64,
    )
    leg = LegMarks(
        session_date=tuple(marks_df.index),
        mark_ns=mark_ns,
        long_ret_bp=marks_df["long_ret_bp"].to_numpy(dtype=np.float64),
        roll_fraction=marks_df["roll_out"].to_numpy(dtype=np.float64),
        order_cost_bp=np.full(len(marks_df), order_cost_bp, dtype=np.float64),
    )
    return marks_df, leg


def prepare_nowcast_table(releases: pd.DataFrame) -> pd.DataFrame:
    """Validate and align CPI and core CPI nowcast releases with strict causality.

    Raises:
        ValueError: If any ``nowcast_date >= release_date`` or CPI/core rows fail to align.
        HoldoutSealedError: If any ``release_date >= 2025-01-01``.
    """
    sub = releases.loc[releases["measure"].isin(["cpi", "core_cpi"])].copy()
    sub["rdate"] = pd.to_datetime(sub["release_date"]).dt.date
    sub["ndate"] = pd.to_datetime(sub["nowcast_date"]).dt.date
    if max(sub["rdate"]) >= HOLDOUT_START:
        msg = f"nowcast releases contain sealed date {max(sub['rdate'])}"
        raise HoldoutSealedError(msg)
    if not (sub["ndate"] < sub["rdate"]).all():
        bad = sub.loc[
            sub["ndate"] >= sub["rdate"], ["target_month", "release_date", "nowcast_date"]
        ]
        msg = f"nowcast_date must be strictly before release_date; violations:\n{bad}"
        raise ValueError(msg)
    cpi = sub.loc[sub["measure"] == "cpi"].sort_values("rdate").reset_index(drop=True)
    core = sub.loc[sub["measure"] == "core_cpi"].sort_values("rdate").reset_index(drop=True)
    merged = cpi.merge(
        core,
        on=["target_month", "rdate", "ndate"],
        suffixes=("_head", "_core"),
        validate="one_to_one",
    )
    if len(merged) != len(cpi) or len(merged) != len(core):
        msg = "headline CPI and core CPI nowcast rows do not align 1-to-1"
        raise ValueError(msg)
    merged = merged.sort_values("rdate").reset_index(drop=True)
    merged["s_head"] = merged["actual_pct_head"] - merged["nowcast_pct_head"]
    merged["s_core"] = merged["actual_pct_core"] - merged["nowcast_pct_core"]
    merged["prev3_head"] = merged["actual_pct_head"].shift(1).rolling(3, min_periods=3).mean()
    merged["prev3_core"] = merged["actual_pct_core"].shift(1).rolling(3, min_periods=3).mean()
    merged["g_head"] = merged["nowcast_pct_head"] - merged["prev3_head"]
    merged["g_core"] = merged["nowcast_pct_core"] - merged["prev3_core"]
    merged["sample"] = [sample_of_date(d) for d in merged["rdate"]]
    return merged


def prepare_cot_table(cot_raw: pd.DataFrame, code: str = CFTC_ZN_CODE) -> pd.DataFrame:
    """Filter legacy COT to ``code``, compute causal 156-week z-score and release ``available_at``."""
    df = cot_raw.copy()
    df["code"] = df["code"].astype(str).str.strip()
    sub = df.loc[df["code"] == code].copy()
    if sub.empty:
        msg = f"no COT rows for code {code!r}"
        raise ValueError(msg)
    sub["rdate"] = pd.to_datetime(sub["report_date"]).dt.date
    if max(sub["rdate"]) >= HOLDOUT_START:
        msg = f"COT table contains sealed date {max(sub['rdate'])}"
        raise HoldoutSealedError(msg)
    sub = sub.sort_values("rdate").reset_index(drop=True)
    if sub["rdate"].duplicated().any():
        msg = f"duplicate COT report_date for code {code!r}"
        raise ValueError(msg)
    oi = sub["open_interest"].astype(float)
    if (oi <= 0).any() or oi.isna().any():
        msg = "invalid open_interest in COT table"
        raise ValueError(msg)
    net_share = (sub["noncomm_long"].astype(float) - sub["noncomm_short"].astype(float)) / oi
    roll_mean = net_share.rolling(CTACRD_COT_WINDOW, min_periods=CTACRD_COT_WINDOW).mean()
    roll_std = net_share.rolling(CTACRD_COT_WINDOW, min_periods=CTACRD_COT_WINDOW).std(ddof=1)
    zc = (net_share - roll_mean) / roll_std
    avail = tff_available_at(sub["report_date"])
    return sub.assign(
        net_share=net_share,
        zc=zc,
        available_at=avail["available_at"],
        release_estimated=avail["release_estimated"],
    )


def direction_from_surprise(value: float, threshold: float) -> int:
    """Return trade direction: hot inflation (>= +threshold) -> short (-1), cool -> long (+1)."""
    if not math.isfinite(value):
        return 0
    if value >= threshold:
        return -1
    if value <= -threshold:
        return 1
    return 0


def compute_trade_return_bp(
    entry_px: float,
    exit_px: float,
    direction: int,
    duration: float,
    round_trip_bp: float,
) -> tuple[float, float, float]:
    """Compute ``(long_ret_bp, gross_bp, net_bp)`` per USD 3k DV01 unit."""
    if entry_px <= 0 or exit_px <= 0 or duration <= 0:
        msg = "prices and duration must be positive"
        raise ValueError(msg)
    long_ret_bp = 1e4 * (exit_px - entry_px) / (duration * entry_px)
    gross_bp = float(direction) * long_ret_bp
    net_bp = gross_bp - round_trip_bp
    return long_ret_bp, gross_bp, net_bp


def build_ctacrd_targets(
    marks_df: pd.DataFrame,
    cot_df: pd.DataFrame,
    *,
    hold_sessions: int = CTACRD_HOLD_SESSIONS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Construct causal CTACRD-1 H1 target positions indexed by decision timestamp (UTC).

    Returns:
        ``(targets, diagnostics)`` where ``targets`` has column ``ZN`` indexed by UTC decision
        timestamps (1 minute before each mark, strictly after the governing COT ``available_at``),
        and ``diagnostics`` logs weekly evaluation timing and trigger flags without raw prices.
    """
    m = marks_df.sort_index()
    log_r = m["log_ret"].astype(float)

    def _comp_ret(window_len: int, min_valid: int) -> pd.Series:
        s = log_r.rolling(window_len, min_periods=min_valid).sum()
        return pd.Series(np.expm1(s.to_numpy(dtype=float)), index=m.index)

    r21 = _comp_ret(21, 20)
    r63 = _comp_ret(63, 60)
    r126 = _comp_ret(126, 120)
    trend_s = np.sign(r21) + np.sign(r63) + np.sign(r126)
    vol10 = log_r.rolling(CTACRD_VOL_WIN, min_periods=8).std(ddof=1)
    vol10_med63 = vol10.rolling(CTACRD_VOL_MED_WIN, min_periods=CTACRD_VOL_MED_WIN).median()
    vol_high = (vol10 > vol10_med63) & vol10.notna() & vol10_med63.notna()

    mark_close_utc = pd.DatetimeIndex(m["bar_close_utc"]).tz_convert("UTC")
    mark_ns = np.asarray(mark_close_utc.as_unit("ns").asi8, dtype=np.int64)
    n_marks = len(m)

    # Deduplicate COT reports sharing the same available_at (shutdown catch-up bounds): keep latest.
    cot_clean = (
        cot_df.sort_values(["available_at", "rdate"])
        .groupby("available_at", as_index=False)
        .last()
        .sort_values("available_at")
        .reset_index(drop=True)
    )

    trigger_by_exec: dict[int, float] = {}
    eval_rows: list[dict[str, Any]] = []
    for row in cot_clean.itertuples():
        avail_ts = pd.Timestamp(row.available_at).tz_convert("UTC")
        avail_ns = int(avail_ts.as_unit("ns").value)
        exec_idx = int(np.searchsorted(mark_ns, avail_ns, side="right"))
        obs_idx = exec_idx - 1
        if obs_idx < 0 or exec_idx >= n_marks:
            continue
        zc_val = float(row.zc)
        s_val = float(trend_s.iloc[obs_idx])
        vh = bool(vol_high.iloc[obs_idx])
        sig = 0.0
        if math.isfinite(zc_val) and math.isfinite(s_val) and vh:
            if s_val == 3.0 and zc_val >= CTACRD_ZC_THRESH:
                sig = -1.0
            elif s_val == -3.0 and zc_val <= -CTACRD_ZC_THRESH:
                sig = 1.0
        if sig != 0.0:
            trigger_by_exec[exec_idx] = sig
        obs_day = m.index[obs_idx]
        exec_day = m.index[exec_idx]
        eval_rows.append(
            {
                "report_date": row.rdate.isoformat(),
                "available_at_utc": avail_ts.isoformat(),
                "obs_session": obs_day.isoformat(),
                "exec_session": exec_day.isoformat(),
                "exec_weekday": exec_day.strftime("%A"),
                "release_estimated": bool(row.release_estimated),
                "trend_s": None if not math.isfinite(s_val) else s_val,
                "zc": None if not math.isfinite(zc_val) else zc_val,
                "vol_high": vh,
                "signal": sig,
            }
        )

    desired = np.zeros(n_marks, dtype=np.float64)
    active_dir = 0.0
    active_until = -1
    for i in range(n_marks):
        if i in trigger_by_exec:
            active_dir = trigger_by_exec[i]
            active_until = i + hold_sessions - 1
        elif i > active_until:
            active_dir = 0.0
        desired[i] = active_dir

    # Emit decision timestamps 1 minute before each mark (strictly after previous mark & COT release).
    decision_ts = mark_close_utc - pd.Timedelta(minutes=1)
    targets = pd.DataFrame({"ZN": desired}, index=decision_ts)
    return targets, pd.DataFrame(eval_rows)


def run_n0_regression(events: pd.DataFrame) -> dict[str, Any]:
    """OLS of ZN 08:29-08:44 yield change (bp) on ``s_core`` and ``s_head`` with HC1 errors."""
    out: dict[str, Any] = {}
    for sample in SAMPLES:
        sub = events.loc[events["sample"] == sample].dropna(
            subset=["dy_0829_0844_bp", "s_core", "s_head"]
        )
        n = len(sub)
        if n < 5:
            out[sample] = {"n": n, "status": "insufficient_obs"}
            continue
        y = sub["dy_0829_0844_bp"].to_numpy(dtype=float)
        x = sm.add_constant(sub[["s_core", "s_head"]].to_numpy(dtype=float))
        fit = sm.OLS(y, x).fit(cov_type="HC1")
        beta_core = float(fit.params[1])
        se_core = float(fit.bse[1])
        t_core = float(fit.tvalues[1])
        p_core = float(fit.pvalues[1])
        beta_head = float(fit.params[2])
        se_head = float(fit.bse[2])
        t_head = float(fit.tvalues[2])
        p_head = float(fit.pvalues[2])
        r2 = float(fit.rsquared)
        adj_r2 = float(fit.rsquared_adj)
        usable = bool((beta_core > 0.0 and abs(t_core) >= 2.0) or r2 >= 0.10)
        out[sample] = {
            "n": n,
            "const_bp": float(fit.params[0]),
            "const_se_hc1": float(fit.bse[0]),
            "const_t_hc1": float(fit.tvalues[0]),
            "beta_core_bp_per_pp": beta_core,
            "se_core_hc1": se_core,
            "t_core_hc1": t_core,
            "p_core_hc1": p_core,
            "beta_head_bp_per_pp": beta_head,
            "se_head_hc1": se_head,
            "t_head_hc1": t_head,
            "p_head_hc1": p_head,
            "r2": r2,
            "adj_r2": adj_r2,
            "corr_dy_s_core": float(np.corrcoef(y, sub["s_core"].to_numpy(dtype=float))[0, 1]),
            "corr_dy_s_head": float(np.corrcoef(y, sub["s_head"].to_numpy(dtype=float))[0, 1]),
            "proxy_usable": usable,
        }
    return out


def _clean_float(x: float | None) -> float | None:
    if x is None or not math.isfinite(float(x)):
        return None
    return float(x)


def _ex_best5_mean(values: Sequence[float] | np.ndarray) -> float:
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) <= 5:
        return math.nan
    return float(np.sort(arr)[:-5].mean())


def _top5_share(values: Sequence[float] | np.ndarray) -> float:
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    total = float(arr.sum())
    if len(arr) == 0 or total <= 0.0:
        return math.nan
    return float(np.sort(arr)[-min(5, len(arr)) :].sum()) / total


def _event_side_stats(trades: list[EventTrade], direction: int) -> dict[str, Any]:
    sub = [t for t in trades if t.direction == direction]
    if not sub:
        return {
            "trades": 0,
            "gross_bp_per_trade": None,
            "net_bp_per_trade": None,
            "net_sum_bp": 0.0,
            "hit_rate": None,
        }
    g = np.array([t.gross_bp for t in sub], dtype=float)
    n = np.array([t.net_bp for t in sub], dtype=float)
    return {
        "trades": len(sub),
        "gross_bp_per_trade": _clean_float(float(g.mean())),
        "net_bp_per_trade": _clean_float(float(n.mean())),
        "net_sum_bp": _clean_float(float(n.sum())),
        "hit_rate": _clean_float(float((n > 0.0).mean())),
    }


def _event_by_year(trades: list[EventTrade], years: Sequence[int]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for yr in years:
        sub = [t for t in trades if t.release_date.year == yr]
        g = np.array([t.gross_bp for t in sub], dtype=float)
        n = np.array([t.net_bp for t in sub], dtype=float)
        rows.append(
            {
                "year": yr,
                "trades": len(sub),
                "gross_sum_bp": float(g.sum()) if len(sub) else 0.0,
                "net_sum_bp": float(n.sum()) if len(sub) else 0.0,
                "net_bp_per_trade": _clean_float(float(n.mean())) if len(sub) else None,
                "hit_rate": _clean_float(float((n > 0.0).mean())) if len(sub) else None,
            }
        )
    return rows


def evaluate_event_card(
    card_id: str,
    trades: list[EventTrade],
    zn_calendar: Mapping[str, pd.Index],
    eom1_mtm_by_sample: Mapping[str, pd.Series],
    *,
    active_dev_start: date = NOWCPI_DEV_START,
    proxy_failed: bool = False,
) -> dict[str, Any]:
    """Compute per-window statistics, L0 gates, book-admission and recent checks for a NOWCPI card."""
    check_candidate_id(card_id)
    windows_out: dict[str, Any] = {}
    daily_net_by_sample: dict[str, pd.Series] = {}

    for sample in SAMPLES:
        w = WINDOWS[sample]
        cal = zn_calendar[sample]
        sub = sorted([t for t in trades if t.sample == sample], key=lambda t: t.release_date)
        n_tr = len(sub)
        g_arr = np.array([t.gross_bp for t in sub], dtype=float)
        n_arr = np.array([t.net_bp for t in sub], dtype=float)
        ratio_arr = np.array([t.gross_over_rt for t in sub], dtype=float)

        # Exit-booked daily net series on the ZN marked-session calendar (flat sessions = 0).
        daily_net = pd.Series(0.0, index=cal, dtype=float)
        daily_gross = pd.Series(0.0, index=cal, dtype=float)
        for tr in sub:
            if tr.exit_date in daily_net.index:
                daily_net.loc[tr.exit_date] += tr.net_bp
                daily_gross.loc[tr.exit_date] += tr.gross_bp
        daily_net_by_sample[sample] = daily_net

        active_years = (
            ((w.end - active_dev_start).days + 1) / 365.25 if sample == "development" else w.years
        )
        mean_g = float(g_arr.mean()) if n_tr else math.nan
        mean_n = float(n_arr.mean()) if n_tr else math.nan
        sd_n = float(n_arr.std(ddof=1)) if n_tr > 1 else math.nan
        mean_ratio = float(ratio_arr.mean()) if n_tr else math.nan
        nw_event = newey_west_t(n_arr, lag=EVENT_NW_LAG)
        nw_event_gross = newey_west_t(g_arr, lag=EVENT_NW_LAG)
        nw_daily = newey_west_t(daily_net, lag=DAILY_NW_LAG)
        nw_ledger = ledger.nw_t(daily_net.to_numpy(dtype=float))
        yr_share, top_yr = ledger.year_share(daily_net)

        n_val_expected = (
            (n_tr / active_years) * WINDOWS["validation"].years if active_years > 0 else 0.0
        )
        mde_trade = (
            MDE_TRADE_Z * sd_n / math.sqrt(n_val_expected)
            if n_val_expected > 0 and math.isfinite(sd_n)
            else math.nan
        )

        # Sub-periods in development
        subperiods: dict[str, Any] = {}
        if sample == "development":
            for pname, (p0, p1) in SUBPERIODS.items():
                psub = [t for t in sub if p0 <= t.release_date <= p1]
                pn = np.array([t.net_bp for t in psub], dtype=float)
                subperiods[pname] = {
                    "trades": len(psub),
                    "net_sum_bp": float(pn.sum()) if len(psub) else 0.0,
                    "net_bp_per_trade": _clean_float(float(pn.mean())) if len(psub) else None,
                    "positive": bool(len(psub) > 0 and float(pn.mean()) > 0.0),
                }

        years_in_w = list(
            range(
                max(
                    w.start.year, active_dev_start.year if sample == "development" else w.start.year
                ),
                w.end.year + 1,
            )
        )
        windows_out[sample] = {
            "trades": n_tr,
            "trades_per_active_year": _clean_float(n_tr / active_years)
            if active_years > 0
            else None,
            "gross_bp_per_trade": _clean_float(mean_g),
            "net_bp_per_trade": _clean_float(mean_n),
            "net_sum_bp": _clean_float(float(n_arr.sum())) if n_tr else 0.0,
            "sd_trade_net_bp": _clean_float(sd_n),
            "hit_rate": _clean_float(float((n_arr > 0.0).mean())) if n_tr else None,
            "gross_over_round_trip": _clean_float(mean_ratio),
            "nw_t_event_net": _clean_float(nw_event),
            "nw_t_event_gross": _clean_float(nw_event_gross),
            "nw_t_daily_net": _clean_float(nw_daily),
            "nw_t_ledger_daily": _clean_float(nw_ledger),
            "mean_daily_net_bp": _clean_float(float(daily_net.mean())),
            "mean_daily_ex_best5_bp": _clean_float(_ex_best5_mean(daily_net.to_numpy(dtype=float))),
            "mean_trade_ex_best5_bp": _clean_float(_ex_best5_mean(n_arr)),
            "top5_trade_share": _clean_float(_top5_share(n_arr)),
            "best_trade_share": _clean_float(
                float(n_arr.max()) / float(n_arr.sum())
                if n_tr and float(n_arr.sum()) > 0
                else math.nan
            ),
            "max_year_share": _clean_float(yr_share),
            "top_year": top_yr,
            "mde_4yr_bp_per_trade": _clean_float(mde_trade),
            "long": _event_side_stats(sub, 1),
            "short": _event_side_stats(sub, -1),
            "subperiods": subperiods,
            "by_year": _event_by_year(sub, years_in_w),
        }

    # L0 gates (development only)
    dev = windows_out["development"]
    underpowered = dev["trades"] < MIN_POWERED_TRADES
    pos_subs = sum(1 for v in dev["subperiods"].values() if v["positive"])
    pos_2016_18 = bool(dev["subperiods"]["2016-18"]["positive"])
    l0_gates = {
        "event_net_t_ge_2": bool(
            dev["nw_t_event_net"] is not None and dev["nw_t_event_net"] >= T_GATE
        ),
        "daily_net_t_ge_2": bool(
            dev["nw_t_daily_net"] is not None and dev["nw_t_daily_net"] >= T_GATE
        ),
        "sign_right_2_of_3": pos_subs >= 2,
        "positive_2016_18": pos_2016_18,
        "gross_ge_3x_round_trip": bool(
            dev["gross_over_round_trip"] is not None
            and dev["gross_over_round_trip"] >= GROSS_MULTIPLE
        ),
        "mde_4yr_le_dev_mean": bool(
            dev["mde_4yr_bp_per_trade"] is not None
            and dev["net_bp_per_trade"] is not None
            and dev["mde_4yr_bp_per_trade"] <= dev["net_bp_per_trade"]
        ),
        "powered_ge_100_trades": not underpowered,
    }
    l0_passed = all(
        [
            l0_gates["event_net_t_ge_2"],
            l0_gates["sign_right_2_of_3"],
            l0_gates["positive_2016_18"],
            l0_gates["gross_ge_3x_round_trip"],
            l0_gates["mde_4yr_le_dev_mean"],
            l0_gates["powered_ge_100_trades"],
        ]
    )

    # Book admission (batch 16, development + validation)
    val = windows_out["validation"]
    rec = windows_out["recent"]
    pooled_net = pd.concat([daily_net_by_sample["development"], daily_net_by_sample["validation"]])
    pooled_eom = pd.concat([eom1_mtm_by_sample["development"], eom1_mtm_by_sample["validation"]])
    joined = pd.concat(
        [pooled_net.rename("s"), pooled_eom.rename("e")], axis=1, join="inner"
    ).dropna()
    corr_eom1 = (
        float(joined["s"].corr(joined["e"]))
        if len(joined) >= 250 and joined["s"].std() > 0 and joined["e"].std() > 0
        else math.nan
    )
    adm_checks = {
        "dev_mean_net_gt_0": bool(
            dev["mean_daily_net_bp"] is not None and dev["mean_daily_net_bp"] > 0.0
        ),
        "val_mean_net_gt_0": bool(
            val["mean_daily_net_bp"] is not None and val["mean_daily_net_bp"] > 0.0
        ),
        "dev_nw_t_ge_1": bool(
            dev["nw_t_ledger_daily"] is not None and dev["nw_t_ledger_daily"] >= ADMIT_DEV_T
        ),
        "dev_ex_best5_gt_0": bool(
            dev["mean_daily_ex_best5_bp"] is not None and dev["mean_daily_ex_best5_bp"] > 0.0
        ),
        "val_ex_best5_gt_0": bool(
            val["mean_daily_ex_best5_bp"] is not None and val["mean_daily_ex_best5_bp"] > 0.0
        ),
        "dev_year_share_le_40pct": bool(
            dev["max_year_share"] is not None and dev["max_year_share"] <= ADMIT_DEV_YEAR_SHARE
        ),
        "val_year_share_le_60pct": bool(
            val["max_year_share"] is not None and val["max_year_share"] <= ADMIT_VAL_YEAR_SHARE
        ),
        "corr_eom1_lt_0.30": bool(math.isfinite(corr_eom1) and corr_eom1 < ADMIT_MAX_CORR),
    }
    book_candidate = all(adm_checks.values())
    recent_checks = {
        "recent_mean_net_gt_0": bool(
            rec["mean_daily_net_bp"] is not None and rec["mean_daily_net_bp"] > 0.0
        ),
        "recent_ex_best5_gt_0": bool(
            rec["mean_daily_ex_best5_bp"] is not None and rec["mean_daily_ex_best5_bp"] > 0.0
        ),
    }

    return {
        "card_id": card_id,
        "cost_id": COST_ID,
        "underpowered": underpowered,
        "proxy_failed_flag": proxy_failed,
        "windows": windows_out,
        "l0_gates": l0_gates,
        "l0_passed": l0_passed,
        "book_admission": {
            "checks": adm_checks,
            "corr_eom1_mtm": _clean_float(corr_eom1),
            "book_candidate": book_candidate,
        },
        "recent_checks": recent_checks,
    }


def evaluate_ctacrd(
    targets: pd.DataFrame,
    zn_leg: LegMarks,
    eom1_mtm_by_sample: Mapping[str, pd.Series],
) -> tuple[dict[str, Any], dict[str, Simulation]]:
    """Run CTACRD-1 H1 via ``ustalpha.screen.engine.simulate`` across all three samples."""
    card_id = "CTACRD-1/H1/fade10"
    legs = {"ZN": treasury("ZN")}
    sims: dict[str, Simulation] = {}
    verdicts: dict[str, Any] = {}
    windows_out: dict[str, Any] = {}

    for sample in SAMPLES:
        w = WINDOWS[sample]
        clipped = w.clip(targets)
        sim = simulate(clipped, legs, sample=sample, marks={"ZN": zn_leg})
        sims[sample] = sim
        v = l0_verdict(
            sim.daily,
            sim.trades,
            card_id,
            COST_ID,
            sample=sample,
            eom1_mtm=eom1_mtm_by_sample[sample],
            eom1_book=pd.Series(dtype=float),
        )
        verdicts[sample] = v
        tr = sim.trades
        n_tr = len(tr)
        t_net = tr["net_bp"].to_numpy(dtype=float) if n_tr else np.array([], dtype=float)
        t_gross = tr["gross_bp"].to_numpy(dtype=float) if n_tr else np.array([], dtype=float)
        dn = sim.daily["net_bp"].astype(float)
        yr_share, top_yr = ledger.year_share(dn)
        subperiods_d = {
            p.name: {
                "trades": p.trades,
                "net_sum_bp": _clean_float(p.net_bp),
                "net_bp_per_trade": _clean_float(p.net_per_trade_bp),
                "mean_daily_net_bp": _clean_float(p.mean_daily_net_bp),
                "positive": p.positive,
            }
            for p in v.subperiods
        }
        by_year_d = [
            {
                "year": int(p.name),
                "trades": p.trades,
                "gross_sum_bp": _clean_float(p.gross_bp),
                "net_sum_bp": _clean_float(p.net_bp),
                "net_bp_per_trade": _clean_float(p.net_per_trade_bp),
                "mean_daily_net_bp": _clean_float(p.mean_daily_net_bp),
            }
            for p in v.by_year
        ]
        windows_out[sample] = {
            "sessions": v.sessions,
            "active_sessions": v.active_sessions,
            "trades": n_tr,
            "roll_orders": sim.roll_orders,
            "roll_gaps": sim.roll_gaps,
            "gross_bp_per_trade": _clean_float(v.gross_per_trade_bp),
            "net_bp_per_trade": _clean_float(v.net_per_trade_bp),
            "net_sum_bp": _clean_float(float(dn.sum())),
            "hit_rate": _clean_float(float((t_net > 0.0).mean())) if n_tr else None,
            "gross_over_round_trip": _clean_float(v.gross_over_round_trip),
            "nw_t_daily_net": _clean_float(v.nw_t_net),
            "nw_t_daily_gross": _clean_float(v.nw_t_gross),
            "nw_t_event_net": _clean_float(newey_west_t(t_net, lag=EVENT_NW_LAG)),
            "nw_t_event_gross": _clean_float(newey_west_t(t_gross, lag=EVENT_NW_LAG)),
            "nw_t_ledger_daily": _clean_float(ledger.nw_t(dn.to_numpy(dtype=float))),
            "sharpe_annual": _clean_float(v.sharpe_annual),
            "mean_daily_net_bp": _clean_float(v.net_per_day_bp),
            "mean_daily_ex_best5_bp": _clean_float(_ex_best5_mean(dn.to_numpy(dtype=float))),
            "mean_trade_ex_best5_bp": _clean_float(_ex_best5_mean(t_net)),
            "top5_trade_share": _clean_float(v.top5_trade_share),
            "best_day_share": _clean_float(v.best_day_share),
            "max_year_share": _clean_float(yr_share),
            "top_year": top_yr,
            "mde_4yr_bp_per_trade": _clean_float(v.mde_per_trade_bp),
            "long": {
                "trades": v.long.trades,
                "gross_bp_per_trade": _clean_float(v.long.gross_per_trade_bp),
                "net_bp_per_trade": _clean_float(v.long.net_per_trade_bp),
                "net_sum_bp": _clean_float(v.long.net_sum_bp),
            },
            "short": {
                "trades": v.short.trades,
                "gross_bp_per_trade": _clean_float(v.short.gross_per_trade_bp),
                "net_bp_per_trade": _clean_float(v.short.net_per_trade_bp),
                "net_sum_bp": _clean_float(v.short.net_sum_bp),
            },
            "subperiods": subperiods_d,
            "by_year": by_year_d,
        }

    pooled_eom = pd.concat([eom1_mtm_by_sample["development"], eom1_mtm_by_sample["validation"]])
    adm = sleeve_admission(
        sims["development"].daily,
        sims["development"].trades,
        sims["validation"].daily,
        sims["validation"].trades,
        card_id=card_id,
        eom1_mtm=pooled_eom,
        eom1_book=pd.Series(dtype=float),
    )
    adm_map = {c.name: c.passed for c in adm.checks}
    corr_val = next(c.value for c in adm.checks if c.name == "corr_eom1_mtm")

    dev_v = verdicts["development"]
    underpowered = dev_v.trades < MIN_POWERED_TRADES
    l0_gates = {**dev_v.gates, "powered_ge_100_trades": not underpowered}
    l0_passed = bool(dev_v.passed) and not underpowered

    rec = windows_out["recent"]
    recent_checks = {
        "recent_mean_net_gt_0": bool(
            rec["mean_daily_net_bp"] is not None and rec["mean_daily_net_bp"] > 0.0
        ),
        "recent_ex_best5_gt_0": bool(
            rec["mean_daily_ex_best5_bp"] is not None and rec["mean_daily_ex_best5_bp"] > 0.0
        ),
    }

    # Also compute exit-booked correlation with EOM-1 as an extra transparency note.
    booked_dev = booked_on_exit(
        sims["development"].trades, pd.Index(sims["development"].daily.index)
    )
    booked_val = booked_on_exit(sims["validation"].trades, pd.Index(sims["validation"].daily.index))
    pooled_booked = pd.concat([booked_dev, booked_val])
    j_bk = pd.concat(
        [pooled_booked.rename("s"), pooled_eom.rename("e")], axis=1, join="inner"
    ).dropna()
    corr_booked_vs_mtm = (
        float(j_bk["s"].corr(j_bk["e"]))
        if len(j_bk) >= 250 and j_bk["s"].std() > 0 and j_bk["e"].std() > 0
        else math.nan
    )

    result = {
        "card_id": card_id,
        "cost_id": COST_ID,
        "underpowered": underpowered,
        "windows": windows_out,
        "l0_gates": l0_gates,
        "l0_passed": l0_passed,
        "book_admission": {
            "checks": {
                k: v for k, v in adm_map.items() if k not in {"corr_eom1_booked", "corr_eom1_mtm"}
            },
            "corr_eom1_mtm": _clean_float(corr_val),
            "corr_eom1_exit_booked_vs_mtm": _clean_float(corr_booked_vs_mtm),
            "book_candidate": adm.book_candidate,
        },
        "recent_checks": recent_checks,
    }
    return result, sims


def _make_trial_row(
    *,
    candidate_id: str,
    sample: str,
    metric: str,
    value: float | bool | None,
    unit: str,
    n_obs: int,
    code: str,
    note: str,
) -> dict[str, Any] | None:
    if value is None:
        return None
    fval = float(value)
    if not math.isfinite(fval):
        return None
    return {
        "candidate_id": candidate_id,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": fval,
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": note,
    }


def collect_trial_rows(
    n0_res: Mapping[str, Any],
    cards: Mapping[str, Mapping[str, Any]],
    code: str,
) -> list[dict[str, Any]]:
    """Build all ``trials.jsonl`` records with no null values."""
    rows: list[dict[str, Any]] = []

    def _add(
        cid: str,
        sample: str,
        metric: str,
        value: float | bool | None,
        unit: str,
        n_obs: int,
        note: str,
    ) -> None:
        r = _make_trial_row(
            candidate_id=cid,
            sample=sample,
            metric=metric,
            value=value,
            unit=unit,
            n_obs=n_obs,
            code=code,
            note=note,
        )
        if r is not None:
            rows.append(r)

    # N0 diagnostic regression rows
    for sample in SAMPLES:
        d = n0_res.get(sample, {})
        n = int(d.get("n", 0))
        note = f"N0 NOWCPI-0 HC1 regression (dy_bp on s_core, s_head), {sample}"
        for metric, key, unit in [
            ("n_events", "n", "count"),
            ("beta_core_bp_per_pp", "beta_core_bp_per_pp", "bp/pp"),
            ("t_core_hc1", "t_core_hc1", "t"),
            ("beta_head_bp_per_pp", "beta_head_bp_per_pp", "bp/pp"),
            ("t_head_hc1", "t_head_hc1", "t"),
            ("r2", "r2", "ratio"),
            ("proxy_usable", "proxy_usable", "pass"),
        ]:
            if key in d:
                _add("NOWCPI-0/H1/diag", sample, metric, d[key], unit, n, note)

    # Trade cards
    for card in cards.values():
        cid = str(card["card_id"])
        check_candidate_id(cid)
        for sample in SAMPLES:
            w = card["windows"][sample]
            n_tr = int(w["trades"])
            note = f"L0 batch 30 {cid} {sample}"
            specs: list[tuple[str, Any, str, int]] = [
                ("trades", n_tr, "count", n_tr),
                ("gross_bp_per_trade", w["gross_bp_per_trade"], "bp", n_tr),
                ("net_bp_per_trade", w["net_bp_per_trade"], "bp", n_tr),
                ("gross_over_round_trip", w["gross_over_round_trip"], "ratio", n_tr),
                ("nw_t_event_net", w["nw_t_event_net"], "t", n_tr),
                ("nw_t_event_gross", w["nw_t_event_gross"], "t", n_tr),
                ("nw_t_daily_net", w["nw_t_daily_net"], "t", n_tr),
                ("nw_t_ledger_daily", w["nw_t_ledger_daily"], "t", n_tr),
                ("mean_daily_net_bp", w["mean_daily_net_bp"], "bp", n_tr),
                ("top5_trade_share", w["top5_trade_share"], "share", n_tr),
                ("hit_rate", w["hit_rate"], "ratio", n_tr),
                ("mde_4yr_bp_per_trade", w["mde_4yr_bp_per_trade"], "bp", n_tr),
                (
                    "long_net_bp_per_trade",
                    w["long"]["net_bp_per_trade"],
                    "bp",
                    int(w["long"]["trades"]),
                ),
                (
                    "short_net_bp_per_trade",
                    w["short"]["net_bp_per_trade"],
                    "bp",
                    int(w["short"]["trades"]),
                ),
            ]
            for metric, val, unit, n_obs in specs:
                _add(cid, sample, metric, val, unit, n_obs, note)

        dev_n = int(card["windows"]["development"]["trades"])
        val_n = int(card["windows"]["validation"]["trades"])
        rec_n = int(card["windows"]["recent"]["trades"])
        for gname, gok in card["l0_gates"].items():
            _add(cid, "development", f"l0_{gname}", gok, "pass", dev_n, f"L0 gate {gname}")
        _add(
            cid, "development", "l0_passed", card["l0_passed"], "pass", dev_n, "L0 overall verdict"
        )
        for aname, aok in card["book_admission"]["checks"].items():
            asamp = "development" if aname.startswith("dev_") else "validation"
            an = dev_n if asamp == "development" else val_n
            _add(cid, asamp, f"adm_{aname}", aok, "pass", an, f"Book admission {aname}")
        _add(
            cid,
            "validation",
            "corr_eom1_mtm",
            card["book_admission"]["corr_eom1_mtm"],
            "corr",
            dev_n + val_n,
            "Pooled dev+val correlation with EOM-1 MTM proxy",
        )
        _add(
            cid,
            "validation",
            "book_candidate",
            card["book_admission"]["book_candidate"],
            "pass",
            dev_n + val_n,
            "Book admission overall verdict",
        )
        for rname, rok in card["recent_checks"].items():
            _add(cid, "recent", rname, rok, "pass", rec_n, f"Recent check {rname}")

    return rows


def plot_figures(
    out_dir: Path,
    n0_events: pd.DataFrame,
    n0_res: Mapping[str, Any],
    cards: Mapping[str, Mapping[str, Any]],
    event_trades: Mapping[str, list[EventTrade]],
    ctacrd_sims: Mapping[str, Simulation],
) -> list[str]:
    """Save at most three aggregate figures (no raw prices, no desk-cost parameters)."""
    created: list[str] = []

    # Figure 1: N0 diagnostic scatter (ZN 08:29-08:44 yield change bp vs core CPI surprise)
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), sharey=True)
    for ax, sample in zip(axes, SAMPLES, strict=True):
        sub = n0_events.loc[n0_events["sample"] == sample].dropna(
            subset=["s_core", "dy_0829_0844_bp"]
        )
        ax.axhline(0.0, color="#999999", lw=0.8, ls="--")
        ax.axvline(0.0, color="#999999", lw=0.8, ls="--")
        ax.scatter(sub["s_core"], sub["dy_0829_0844_bp"], alpha=0.75, s=28, color="#1f5a8a")
        if len(sub) >= 3:
            xs = np.linspace(float(sub["s_core"].min()), float(sub["s_core"].max()), 50)
            slope, intercept = np.polyfit(sub["s_core"], sub["dy_0829_0844_bp"], 1)
            ax.plot(xs, intercept + slope * xs, color="#b22222", lw=1.6)
        r = n0_res[sample]
        title = (
            f"{sample.title()} (n={r['n']})\n"
            f"beta_core={r['beta_core_bp_per_pp']:.1f} (t={r['t_core_hc1']:.2f}), R2={r['r2']:.2f}"
        )
        ax.set_title(title, fontsize=9.5)
        ax.set_xlabel("Core CPI nowcast surprise s_core (pp)")
    axes[0].set_ylabel("ZN 08:29-08:44 yield change (bp)")
    fig.suptitle("NOWCPI-0: ZN 15-Minute Yield Reaction vs Core CPI Nowcast Surprise", fontsize=11)
    fig.tight_layout()
    p1 = out_dir / "fig1_n0_nowcast_proxy.png"
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    created.append(p1.name)

    # Figure 2: Net bp/trade and NW t across all batch 30 cards by sample
    order = [
        "NOWCPI-1/H1/zn",
        "NOWCPI-1/S1/next",
        "NOWCPI-1/S2/zt",
        "NOWCPI-2/H1/fade",
        "NOWCPI-2/S1/agree",
        "NOWCPI-3/H1/pre",
        "NOWCPI-3/S1/core",
        "CTACRD-1/H1/fade10",
    ]
    labels = [c.replace("NOWCPI-", "N").replace("CTACRD-1/H1/fade10", "CTACRD-1 H1") for c in order]
    x = np.arange(len(order))
    width = 0.26
    colors = {"development": "#1f5a8a", "validation": "#d97706", "recent": "#2f855a"}

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12.5, 7.2), sharex=True)
    for j, sample in enumerate(SAMPLES):
        nets = [float(cards[c]["windows"][sample]["net_bp_per_trade"] or 0.0) for c in order]
        ts = [
            float(
                (
                    cards[c]["windows"][sample]["nw_t_daily_net"]
                    if c.startswith("CTACRD")
                    else cards[c]["windows"][sample]["nw_t_event_net"]
                )
                or 0.0
            )
            for c in order
        ]
        offset = (j - 1) * width
        ax1.bar(x + offset, nets, width, label=sample.title(), color=colors[sample], alpha=0.88)
        ax2.bar(x + offset, ts, width, label=sample.title(), color=colors[sample], alpha=0.88)
    ax1.axhline(0.0, color="#333333", lw=0.8)
    ax1.set_ylabel("Net bp / trade (desk-v1)")
    ax1.set_title("Batch 30 Cards: Net Yield bp per Trade and Newey-West t by Sample")
    ax1.legend(loc="upper right", frameon=False)
    ax2.axhline(0.0, color="#333333", lw=0.8)
    ax2.axhline(2.0, color="#b22222", lw=0.9, ls="--", label="L0 t = 2.0")
    ax2.axhline(1.0, color="#7c3aed", lw=0.9, ls=":", label="Admission t = 1.0")
    ax2.set_ylabel("NW t (event lag 5; CTACRD daily lag 10)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, rotation=22, ha="right", fontsize=9)
    ax2.legend(loc="upper right", frameon=False)
    fig.tight_layout()
    p2 = out_dir / "fig2_card_net_and_t.png"
    fig.savefig(p2, dpi=140)
    plt.close(fig)
    created.append(p2.name)

    # Figure 3: Cumulative net yield bp of primary H1 cards across dev / val / recent
    fig, ax = plt.subplots(figsize=(12.0, 4.8))
    for cid, label in [
        ("NOWCPI-1/H1/zn", "NOWCPI-1 H1 (ZN post-CPI)"),
        ("NOWCPI-2/H1/fade", "NOWCPI-2 H1 (Disagree fade)"),
        ("NOWCPI-3/H1/pre", "NOWCPI-3 H1 (Pre-CPI gap)"),
    ]:
        trs = sorted(event_trades[cid], key=lambda t: t.exit_date)
        if trs:
            dates = [pd.Timestamp(t.exit_date) for t in trs]
            cum = np.cumsum([t.net_bp for t in trs])
            ax.step(dates, cum, where="post", lw=1.6, label=label)
    cta_daily = pd.concat([ctacrd_sims[s].daily["net_bp"] for s in SAMPLES]).sort_index()
    ax.plot(
        [pd.Timestamp(d) for d in cta_daily.index],
        cta_daily.cumsum().to_numpy(dtype=float),
        lw=1.8,
        color="#111111",
        label="CTACRD-1 H1 (10d fade)",
    )
    ax.axhline(0.0, color="#888888", lw=0.8, ls="--")
    for cut, lbl in [
        (pd.Timestamp("2019-01-01"), "Validation"),
        (pd.Timestamp("2023-01-01"), "Recent"),
    ]:
        ax.axvline(cut, color="#b22222", lw=0.9, ls="--")
        ax.text(
            cut + pd.Timedelta(days=25), ax.get_ylim()[1] * 0.9, lbl, fontsize=8.5, color="#b22222"
        )
    ax.set_ylabel("Cumulative net yield bp (USD 3k DV01)")
    ax.set_xlabel("Date")
    ax.set_title(
        "Batch 30 Primary H1 Sleeves: Cumulative Net P&L Across Development, Validation, Recent"
    )
    ax.legend(loc="lower left", frameon=False, fontsize=9)
    fig.tight_layout()
    p3 = out_dir / "fig3_cumulative_net_bp.png"
    fig.savefig(p3, dpi=140)
    plt.close(fig)
    created.append(p3.name)

    return created


def run_screen(extract_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Execute the full L0 batch 30 screen and write artifacts into ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    script_path = Path(__file__).resolve()
    code_sha = hashlib.sha256(script_path.read_bytes()).hexdigest()

    # Load desk-v1 cost helper strictly from the extract (never logged or printed).
    costs = desk_cost.load(extract_dir / "desk_cost.toml")
    zn_order_cost = costs["ZN"].order_cost_bp(desk_cost.DECISION_K)
    zn_rt_cost = costs["ZN"].round_trip_bp(desk_cost.DECISION_K)
    zt_rt_cost = costs["ZT"].round_trip_bp(desk_cost.DECISION_K)

    # Load extract tables only.
    rolls = pd.read_parquet(extract_dir / "rolls.parquet")
    rolls["sdate"] = pd.to_datetime(rolls["session_date"]).dt.date
    fomc = pd.read_csv(extract_dir / "calendars" / "fomc_dates.csv")
    fomc_stmt = set(pd.to_datetime(fomc.loc[fomc["kind"] == "statement", "date"]).dt.date)
    releases_raw = pd.read_csv(extract_dir / "calendars" / "clevelandfed_nowcast_releases.csv")
    cot_raw = pd.read_csv(
        extract_dir / "cot_legacy_positions.csv", dtype={"code": str}, low_memory=False
    )

    zn_bars = pd.read_parquet(extract_dir / "bars_1m" / "root=ZN" / "part.parquet")
    zt_bars = pd.read_parquet(extract_dir / "bars_1m" / "root=ZT" / "part.parquet")

    # Daily marks and EOM-1 proxy strictly from extract bars.
    zn_marks_df, zn_leg = build_daily_marks(zn_bars, rolls, "ZN", zn_order_cost)
    zn_calendar: dict[str, pd.Index] = {}
    eom1_mtm_by_sample: dict[str, pd.Series] = {}
    for sample in SAMPLES:
        w = WINDOWS[sample]
        sub_days = [d for d in zn_marks_df.index if w.contains(d)]
        zn_calendar[sample] = pd.Index(sub_days, name="session_date")
        eom1_mtm_by_sample[sample] = (
            eom1_on_marks(zn_leg, sample=sample).daily["net_bp"].rename("eom1_mtm")
        )

    # Named intraday closes for ZN and ZT (strictly no bar after named close read).
    zn_0829 = extract_named_close_bars(zn_bars, (8, 29))
    zn_0844 = extract_named_close_bars(zn_bars, (8, 44))
    zn_1500 = extract_named_close_bars(zn_bars, (15, 0))
    zt_0844 = extract_named_close_bars(zt_bars, (8, 44))
    zt_1500 = extract_named_close_bars(zt_bars, (15, 0))

    zn_early = identify_early_closes(zn_bars)
    zt_early = identify_early_closes(zt_bars)
    zn_roll_days = set(rolls.loc[(rolls["root"] == "ZN") & (rolls["rolled"]), "sdate"])
    zt_roll_days = set(rolls.loc[(rolls["root"] == "ZT") & (rolls["rolled"]), "sdate"])

    # Prepare nowcast releases.
    nowcast = prepare_nowcast_table(releases_raw)
    marked_zn_dates = list(zn_1500.index)
    zn_pos = {d: i for i, d in enumerate(marked_zn_dates)}

    # Build N0 dataset & exclusion audit counts.
    excl_counts: dict[str, dict[str, int]] = {
        s: {
            "total_cpi": 0,
            "fomc_statement": 0,
            "early_close_zn": 0,
            "roll_day_zn": 0,
            "missing_bar_zn": 0,
            "eligible_zn": 0,
            "missing_bar_zt_extra": 0,
            "eligible_zt": 0,
        }
        for s in SAMPLES
    }

    n0_rows: list[dict[str, Any]] = []
    event_trades: dict[str, list[EventTrade]] = {
        "NOWCPI-1/H1/zn": [],
        "NOWCPI-1/S1/next": [],
        "NOWCPI-1/S2/zt": [],
        "NOWCPI-1/D1/head": [],
        "NOWCPI-2/H1/fade": [],
        "NOWCPI-2/S1/agree": [],
        "NOWCPI-3/H1/pre": [],
        "NOWCPI-3/S1/core": [],
    }

    n3_diag_rows: list[dict[str, Any]] = []

    for row in nowcast.itertuples():
        rd: date = row.rdate
        nd: date = row.ndate
        samp: str = row.sample
        excl_counts[samp]["total_cpi"] += 1

        if rd in fomc_stmt:
            excl_counts[samp]["fomc_statement"] += 1
            continue
        if rd in zn_early:
            excl_counts[samp]["early_close_zn"] += 1
            continue
        if rd in zn_roll_days:
            excl_counts[samp]["roll_day_zn"] += 1
            continue
        if rd not in zn_0829.index or rd not in zn_0844.index or rd not in zn_1500.index:
            excl_counts[samp]["missing_bar_zn"] += 1
            continue
        excl_counts[samp]["eligible_zn"] += 1

        # Same-contract check within release day.
        id_0829 = int(zn_0829.at[rd, "instrument_id"])
        id_0844 = int(zn_0844.at[rd, "instrument_id"])
        id_1500 = int(zn_1500.at[rd, "instrument_id"])
        if not (id_0829 == id_0844 == id_1500):
            msg = f"ZN contract changed intraday on {rd}"
            raise ValueError(msg)

        px_0829 = float(zn_0829.at[rd, "close_px"])
        px_0844 = float(zn_0844.at[rd, "close_px"])
        px_1500 = float(zn_1500.at[rd, "close_px"])
        s_core = float(row.s_core)
        s_head = float(row.s_head)

        long_0829_0844_bp, _, _ = compute_trade_return_bp(
            px_0829, px_0844, 1, DURATION_PROXY["ZN"], 0.0
        )
        dy_0829_0844_bp = -long_0829_0844_bp
        n0_rows.append(
            {
                "release_date": rd,
                "sample": samp,
                "s_core": s_core,
                "s_head": s_head,
                "dy_0829_0844_bp": dy_0829_0844_bp,
            }
        )

        # N1 H1 (ZN, core surprise) & N2 (disagree vs agree)
        d_core = direction_from_surprise(s_core, 0.05)
        if d_core != 0:
            _, g_bp, n_bp = compute_trade_return_bp(
                px_0844, px_1500, d_core, DURATION_PROXY["ZN"], zn_rt_cost
            )
            tr_h1 = EventTrade(
                release_date=rd,
                entry_date=rd,
                exit_date=rd,
                sample=samp,
                root="ZN",
                direction=d_core,
                gross_bp=g_bp,
                net_bp=n_bp,
                gross_over_rt=g_bp / zn_rt_cost,
                s_core=s_core,
                s_head=s_head,
                dy_0829_0844_bp=dy_0829_0844_bp,
            )
            event_trades["NOWCPI-1/H1/zn"].append(tr_h1)

            # N2 split: nonzero reaction
            if dy_0829_0844_bp != 0.0:
                if dy_0829_0844_bp * s_core < 0.0:
                    event_trades["NOWCPI-2/H1/fade"].append(tr_h1)
                else:
                    event_trades["NOWCPI-2/S1/agree"].append(tr_h1)

            # N1 S1: exit next marked ZN session's 15:00 close (same contract required)
            idx_rd = zn_pos[rd]
            if idx_rd + 1 < len(marked_zn_dates):
                next_d = marked_zn_dates[idx_rd + 1]
                if int(zn_1500.at[next_d, "instrument_id"]) == id_0844 and next_d < HOLDOUT_START:
                    px_next = float(zn_1500.at[next_d, "close_px"])
                    _, g_next, n_next = compute_trade_return_bp(
                        px_0844, px_next, d_core, DURATION_PROXY["ZN"], zn_rt_cost
                    )
                    event_trades["NOWCPI-1/S1/next"].append(
                        EventTrade(
                            release_date=rd,
                            entry_date=rd,
                            exit_date=next_d,
                            sample=samp,
                            root="ZN",
                            direction=d_core,
                            gross_bp=g_next,
                            net_bp=n_next,
                            gross_over_rt=g_next / zn_rt_cost,
                            s_core=s_core,
                            s_head=s_head,
                            dy_0829_0844_bp=dy_0829_0844_bp,
                        )
                    )

        # N1 diagnostic: headline surprise in place of core
        d_head = direction_from_surprise(s_head, 0.05)
        if d_head != 0:
            _, g_hd, n_hd = compute_trade_return_bp(
                px_0844, px_1500, d_head, DURATION_PROXY["ZN"], zn_rt_cost
            )
            event_trades["NOWCPI-1/D1/head"].append(
                EventTrade(
                    release_date=rd,
                    entry_date=rd,
                    exit_date=rd,
                    sample=samp,
                    root="ZN",
                    direction=d_head,
                    gross_bp=g_hd,
                    net_bp=n_hd,
                    gross_over_rt=g_hd / zn_rt_cost,
                    s_core=s_core,
                    s_head=s_head,
                    dy_0829_0844_bp=dy_0829_0844_bp,
                )
            )

        # N1 S2: H1 in ZT
        if (
            rd not in zt_early
            and rd not in zt_roll_days
            and rd in zt_0844.index
            and rd in zt_1500.index
        ):
            excl_counts[samp]["eligible_zt"] += 1
            if d_core != 0 and int(zt_0844.at[rd, "instrument_id"]) == int(
                zt_1500.at[rd, "instrument_id"]
            ):
                zt_p0 = float(zt_0844.at[rd, "close_px"])
                zt_p1 = float(zt_1500.at[rd, "close_px"])
                _, g_zt, n_zt = compute_trade_return_bp(
                    zt_p0, zt_p1, d_core, DURATION_PROXY["ZT"], zt_rt_cost
                )
                event_trades["NOWCPI-1/S2/zt"].append(
                    EventTrade(
                        release_date=rd,
                        entry_date=rd,
                        exit_date=rd,
                        sample=samp,
                        root="ZT",
                        direction=d_core,
                        gross_bp=g_zt,
                        net_bp=n_zt,
                        gross_over_rt=g_zt / zt_rt_cost,
                        s_core=s_core,
                        s_head=s_head,
                        dy_0829_0844_bp=dy_0829_0844_bp,
                    )
                )
        else:
            excl_counts[samp]["missing_bar_zt_extra"] += 1

        # N3: entry at 15:00 close of previous marked ZN session -> exit at release day 15:00 close
        idx_rd = zn_pos[rd]
        if idx_rd > 0:
            prev_d = marked_zn_dates[idx_rd - 1]
            if nd <= prev_d and int(zn_1500.at[prev_d, "instrument_id"]) == id_1500:
                g_head = float(row.g_head)
                g_core = float(row.g_core)
                if math.isfinite(g_head) and math.isfinite(g_core):
                    n3_diag_rows.append(
                        {
                            "release_date": rd,
                            "sample": samp,
                            "g_head": g_head,
                            "s_head": s_head,
                            "g_core": g_core,
                            "s_core": s_core,
                        }
                    )
                px_prev = float(zn_1500.at[prev_d, "close_px"])
                d_n3_h1 = direction_from_surprise(g_head, 0.10)
                if d_n3_h1 != 0:
                    _, g_p, n_p = compute_trade_return_bp(
                        px_prev, px_1500, d_n3_h1, DURATION_PROXY["ZN"], zn_rt_cost
                    )
                    event_trades["NOWCPI-3/H1/pre"].append(
                        EventTrade(
                            release_date=rd,
                            entry_date=prev_d,
                            exit_date=rd,
                            sample=samp,
                            root="ZN",
                            direction=d_n3_h1,
                            gross_bp=g_p,
                            net_bp=n_p,
                            gross_over_rt=g_p / zn_rt_cost,
                            s_core=s_core,
                            s_head=s_head,
                            dy_0829_0844_bp=dy_0829_0844_bp,
                        )
                    )
                d_n3_s1 = direction_from_surprise(g_core, 0.05)
                if d_n3_s1 != 0:
                    _, g_c, n_c = compute_trade_return_bp(
                        px_prev, px_1500, d_n3_s1, DURATION_PROXY["ZN"], zn_rt_cost
                    )
                    event_trades["NOWCPI-3/S1/core"].append(
                        EventTrade(
                            release_date=rd,
                            entry_date=prev_d,
                            exit_date=rd,
                            sample=samp,
                            root="ZN",
                            direction=d_n3_s1,
                            gross_bp=g_c,
                            net_bp=n_c,
                            gross_over_rt=g_c / zn_rt_cost,
                            s_core=s_core,
                            s_head=s_head,
                            dy_0829_0844_bp=dy_0829_0844_bp,
                        )
                    )

    n0_df = pd.DataFrame(n0_rows)
    n0_res = run_n0_regression(n0_df)
    proxy_failed = not bool(n0_res["development"].get("proxy_usable", False))

    # N3 gap-vs-surprise diagnostic
    n3_diag_df = pd.DataFrame(n3_diag_rows)
    n3_diag: dict[str, Any] = {}
    for sample in SAMPLES:
        sub = n3_diag_df.loc[n3_diag_df["sample"] == sample]
        if len(sub) >= 3:
            c_h = float(np.corrcoef(sub["g_head"], sub["s_head"])[0, 1])
            c_c = float(np.corrcoef(sub["g_core"], sub["s_core"])[0, 1])
            nz_h = sub.loc[(sub["g_head"] != 0) & (sub["s_head"] != 0)]
            nz_c = sub.loc[(sub["g_core"] != 0) & (sub["s_core"] != 0)]
            hit_h = (
                float((np.sign(nz_h["g_head"]) == np.sign(nz_h["s_head"])).mean())
                if len(nz_h)
                else math.nan
            )
            hit_c = (
                float((np.sign(nz_c["g_core"]) == np.sign(nz_c["s_core"])).mean())
                if len(nz_c)
                else math.nan
            )
        else:
            c_h = c_c = hit_h = hit_c = math.nan
        n3_diag[sample] = {
            "n": len(sub),
            "corr_g_head_s_head": _clean_float(c_h),
            "sign_hit_head": _clean_float(hit_h),
            "corr_g_core_s_core": _clean_float(c_c),
            "sign_hit_core": _clean_float(hit_c),
        }

    # Evaluate all NOWCPI cards
    cards_out: dict[str, Any] = {}
    for cid, trs in event_trades.items():
        flag = proxy_failed if cid.startswith(("NOWCPI-1/", "NOWCPI-2/")) else False
        cards_out[cid] = evaluate_event_card(
            cid,
            trs,
            zn_calendar,
            eom1_mtm_by_sample,
            proxy_failed=flag,
        )

    # Evaluate CTACRD-1 H1
    cot_df = prepare_cot_table(cot_raw, code=CFTC_ZN_CODE)
    cta_targets, cta_eval = build_ctacrd_targets(
        zn_marks_df, cot_df, hold_sessions=CTACRD_HOLD_SESSIONS
    )
    cta_res, cta_sims = evaluate_ctacrd(cta_targets, zn_leg, eom1_mtm_by_sample)
    cards_out["CTACRD-1/H1/fade10"] = cta_res

    # CTACRD-1 weekly timing summary (no prices)
    cta_timing = {
        "total_weekly_evals": len(cta_eval),
        "exec_weekday_counts": cta_eval["exec_weekday"].value_counts().to_dict(),
        "triggers_total": int((cta_eval["signal"] != 0.0).sum()),
        "triggers_by_weekday": (
            cta_eval.loc[cta_eval["signal"] != 0.0, "exec_weekday"].value_counts().to_dict()
        ),
        "triggers_on_shutdown_estimated": int(
            ((cta_eval["signal"] != 0.0) & cta_eval["release_estimated"]).sum()
        ),
    }

    figures = plot_figures(out_dir, n0_df, n0_res, cards_out, event_trades, cta_sims)
    trial_rows = collect_trial_rows(n0_res, cards_out, code_sha)

    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_sha,
        "windows": {
            s: {"start": WINDOWS[s].start.isoformat(), "end": WINDOWS[s].end.isoformat()}
            for s in SAMPLES
        },
        "exclusions": excl_counts,
        "n0_regression": n0_res,
        "n3_gap_diagnostic": n3_diag,
        "ctacrd_timing_diagnostic": cta_timing,
        "cards": cards_out,
        "figures": figures,
    }

    (out_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    (out_dir / "trials.jsonl").write_text(dumps_rows(trial_rows))
    LOG.info(
        "Wrote results.json, trials.jsonl (%d rows), and %d figures.", len(trial_rows), len(figures)
    )
    return results


def main() -> None:
    """CLI entry point for L0 batch 30 screen."""
    parser = argparse.ArgumentParser(description="Run L0 batch 30 screen (Antigravity).")
    parser.add_argument("--extract", type=Path, default=default_extract_dir())
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run_screen(args.extract, args.out)


if __name__ == "__main__":
    main()
