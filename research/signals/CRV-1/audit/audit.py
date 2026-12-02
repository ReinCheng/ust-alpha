#!/usr/bin/env python3
"""Independent audit of Gemini's CRV-1b Round-2 pick (V18) at the decision size.

Usage: ``uv run --locked python research/signals/CRV-1/audit/audit.py``

Re-implements V18 (``Port3_CurvRV``: ``2s5s10s``, ``5s10s30s_UB``, ``ZB_UB``; ``mday`` signal;
``sd20`` pooled scaling; ``08:35``-``14:00`` NY entries; skipping scheduled FOMC and BLS 08:30
release days; fade at ``|z| >= 2.5``; exit at ``15:00`` NY) independently from Gemini's
specification and evaluates it strictly at the decision size (USD 3k DV01 per wing / curve leg,
USD 6k DV01 on fly bellies).

Privacy guardrails: this script never writes desk cost parameters, fitted DV01 size bounds,
P&L at any size other than the decision size, or raw futures prices to disk or stdout.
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

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import crv1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")

V18_ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "ZB", "UB")
V18_STRUCTURES: dict[str, tuple[tuple[str, float], ...]] = {
    "2s5s10s": (("ZF", 2.0), ("ZT", -1.0), ("ZN", -1.0)),
    "5s10s30s_UB": (("ZN", 2.0), ("ZF", -1.0), ("UB", -1.0)),
    "ZB_UB": (("UB", 1.0), ("ZB", -1.0)),
}
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE_USD: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
DEFAULT_TICK: dict[str, float] = {
    "ZT": 1.0 / 128.0,
    "ZF": 1.0 / 128.0,
    "ZN": 1.0 / 64.0,
    "ZB": 1.0 / 32.0,
    "UB": 1.0 / 32.0,
}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}

DECISION_SIZE_K = 3.0  # USD 3k DV01 per 1.0 weight unit (USD 6k on a fly belly)
N_MIN = 540  # 07:00 .. 15:59 New York
K_DEC_LO = 95  # 08:35 NY
K_DEC_HI = 475  # 14:55 NY
K_V18_LO = 95  # 08:35 NY
K_V18_HI = 420  # 14:00 NY (inclusive)
K_1500 = 480  # 15:00 NY settlement
K_FOMC_LO = 419  # 13:59 NY
K_FOMC_HI = 450  # 14:30 NY
V18_THRESHOLD = 2.5
SD_LOOKBACK_DAYS = 20
SD_MIN_DAYS = 10

WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}

FloatArr = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
IntArr = npt.NDArray[np.int64]


@dataclass(frozen=True)
class RootPanel:
    """Dense trading-day x minute (07:00-15:59 NY) panel for one futures root."""

    root: str
    days: list[dt.date]
    iids: IntArr
    symbols: list[str]
    open_px: FloatArr
    close_px: FloatArr
    ff_close: FloatArr
    prev15_px: FloatArr
    p15_px: FloatArr
    p15_used_fallback: BoolArr
    p15_last_bar_k: IntArr
    stress_bp: FloatArr
    fnd_switches: int
    prev15_missing_days: int
    fnd_mismatches_vs_expiry: int
    memorial_day_fnd_exposure: list[str]


def window_of(day: dt.date) -> str | None:
    """Return ``'development'`` or ``'validation'`` for ``day``, else ``None``."""
    for name, (start, end) in WINDOWS.items():
        if start <= day <= end:
            return name
    return None


def load_trading_days() -> tuple[list[dt.date], list[dt.date]]:
    """Return eligible regular trading days and all session dates from ``sessions.parquet``."""
    sessions = crv1.sessions()
    all_dates = sorted(pd.to_datetime(sessions["session_date"]).dt.date.tolist())
    ok = sessions["regular"] & (sessions["last_hm_own_date"] >= "14:59")
    elig_dates = sorted(pd.to_datetime(sessions.loc[ok, "session_date"]).dt.date.tolist())
    return elig_dates, all_dates


def compute_first_notice_day(symbol: str, root: str, ref_date: dt.date) -> dt.date:
    """Last weekday of the calendar month before the delivery month (Gemini's rule)."""
    month = MONTH_CODE[symbol[len(root)]]
    year_digit = int(symbol[len(root) + 1 :][-1])
    year = ref_date.year + ((year_digit - ref_date.year % 10) % 10)
    return (pd.Timestamp(year, month - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def build_root_panel(  # noqa: PLR0912, PLR0915
    root: str,
    days: list[dt.date],
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
) -> RootPanel:
    """Build an independent dense minute panel for ``root`` with roll and FND audits."""
    n_days = len(days)
    rr = rolls[rolls["root"] == root].set_index("session_date")
    iids = np.full(n_days, -1, dtype=np.int64)
    symbols: list[str] = [""] * n_days
    fnd_switches = 0
    fnd_mismatches = 0
    memorial_exposure: list[str] = []

    # Reference expiration dates per (instrument_id, raw_symbol) to audit FND year resolution
    ins_f = instruments[(instruments["root"] == root) & (instruments["instrument_class"] == "F")]
    exp_map: dict[tuple[int, str], dt.date] = {}
    for row in ins_f.itertuples():
        if pd.notna(row.expiration):
            exp_map[(int(row.instrument_id), str(row.raw_symbol))] = pd.Timestamp(
                row.expiration
            ).date()

    for idx, day in enumerate(days):
        if day not in rr.index or pd.isna(rr.loc[day, "front_id"]):
            continue
        sym = str(rr.loc[day, "front_symbol"])
        iid_val = int(rr.loc[day, "front_id"])
        chosen_sym = sym

        if sym[len(root)] in MONTH_CODE:
            fnd = compute_first_notice_day(sym, root, day)
            exp_dt = exp_map.get((iid_val, sym))
            if exp_dt is not None:
                expected_fnd = (
                    pd.Timestamp(exp_dt.year, exp_dt.month - 1, 1) + pd.offsets.BMonthEnd(0)
                ).date()
                if fnd != expected_fnd:
                    fnd_mismatches += 1
            # Check Memorial Day Monday May 31 case: true CME FND would be Friday May 28
            if (
                fnd.month == 5
                and fnd.day == 31
                and fnd.weekday() == 0
                and day == dt.date(fnd.year, 5, 28)
            ):
                memorial_exposure.append(f"{day.isoformat()}({sym})")
            if fnd <= day:
                nxt = rr.loc[day, "second_id"]
                if pd.isna(nxt):
                    continue
                iid_val = int(nxt)
                chosen_sym = str(rr.loc[day, "second_symbol"])
                fnd_switches += 1

        iids[idx] = iid_val
        symbols[idx] = chosen_sym

    bars = crv1.bars_1m(root).copy()
    bars["day"] = pd.to_datetime(bars["session_date"]).dt.date
    ny_ts = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    bars["k"] = (ny_ts.dt.hour * 60 + ny_ts.dt.minute - 420).to_numpy(dtype=np.int64)
    in_win = (bars["k"] >= 0) & (bars["k"] < N_MIN) & (ny_ts.dt.date == bars["day"])
    bars = bars.loc[in_win]

    # Map (day, instrument_id) -> 15:00 open else last close < 15:00 (strictly same contract)
    bars_1500 = bars.loc[bars["k"] == K_1500, ["day", "instrument_id", "open"]]
    p15_open_map = {
        (row.day, int(row.instrument_id)): float(row.open) for row in bars_1500.itertuples()
    }
    bars_before_1500 = (
        bars.loc[bars["k"] < K_1500, ["day", "instrument_id", "k", "close"]]
        .sort_values("k")
        .drop_duplicates(subset=["day", "instrument_id"], keep="last")
    )
    p15_close_map = {
        (row.day, int(row.instrument_id)): (float(row.close), int(row.k))
        for row in bars_before_1500.itertuples()
    }

    day_to_idx = {d: i for i, d in enumerate(days)}
    traded_map = {days[i]: int(iids[i]) for i in range(n_days) if iids[i] >= 0}
    traded = bars[bars["day"].map(traded_map) == bars["instrument_id"]]
    ri = traded["day"].map(day_to_idx).to_numpy(dtype=np.int64)
    ci = traded["k"].to_numpy(dtype=np.int64)

    open_px = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    close_px = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    open_px[ri, ci] = traded["open"].to_numpy(dtype=np.float64)
    close_px[ri, ci] = traded["close"].to_numpy(dtype=np.float64)
    ff_close = pd.DataFrame(close_px).ffill(axis=1).to_numpy(dtype=np.float64)

    prev15_px = np.full(n_days, np.nan, dtype=np.float64)
    p15_px = np.full(n_days, np.nan, dtype=np.float64)
    p15_fallback = np.zeros(n_days, dtype=bool)
    p15_last_k = np.full(n_days, -1, dtype=np.int64)

    for idx in range(n_days):
        iid = int(iids[idx])
        if iid < 0:
            continue
        if idx > 0:
            prev_key = (days[idx - 1], iid)
            if prev_key in p15_open_map:
                prev15_px[idx] = p15_open_map[prev_key]
            elif prev_key in p15_close_map:
                prev15_px[idx] = p15_close_map[prev_key][0]
        if np.isfinite(open_px[idx, K_1500]):
            p15_px[idx] = open_px[idx, K_1500]
            p15_last_k[idx] = K_1500
        elif np.isfinite(ff_close[idx, K_1500 - 1]):
            p15_px[idx] = ff_close[idx, K_1500 - 1]
            p15_fallback[idx] = True
            cur_key = (days[idx], iid)
            if cur_key in p15_close_map:
                p15_last_k[idx] = p15_close_map[cur_key][1]

    # Tick size matched by (instrument_id, date) from instruments.parquet
    ins_sub = instruments[instruments["instrument_id"].isin(set(traded_map.values()))]
    tick_arr = np.full(n_days, DEFAULT_TICK[root], dtype=np.float64)
    for idx, day in enumerate(days):
        iid = int(iids[idx])
        if iid < 0:
            continue
        match = ins_sub[
            (ins_sub["instrument_id"] == iid)
            & (ins_sub["first_seen"] <= day)
            & (ins_sub["last_seen"] >= day)
        ]
        if len(match):
            tick_arr[idx] = float(match["min_price_increment"].iloc[0])

    stress_bp = (
        1e4 * tick_arr[:, None] / open_px + 1e4 * 2.50 / (open_px / 100.0 * FACE_USD[root])
    ) / DURATION[root]

    prev15_missing = int(np.sum((iids >= 0) & (~np.isfinite(prev15_px))))

    return RootPanel(
        root=root,
        days=days,
        iids=iids,
        symbols=symbols,
        open_px=open_px,
        close_px=close_px,
        ff_close=ff_close,
        prev15_px=prev15_px,
        p15_px=p15_px,
        p15_used_fallback=p15_fallback,
        p15_last_bar_k=p15_last_k,
        stress_bp=stress_bp,
        fnd_switches=fnd_switches,
        prev15_missing_days=prev15_missing,
        fnd_mismatches_vs_expiry=fnd_mismatches,
        memorial_day_fnd_exposure=memorial_exposure,
    )


def load_calendars(days: list[dt.date]) -> tuple[dict[str, BoolArr], dict[str, Any]]:
    """Load scheduled FOMC, BLS 08:30, unscheduled FOMC, and degraded-day masks with audit info."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc["date"] = pd.to_datetime(fomc["date"]).dt.date
    fomc_sched = set(fomc.loc[fomc["scheduled"] == 1, "date"])
    fomc_unsched = set(fomc.loc[fomc["scheduled"] == 0, "date"])

    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls["date"] = pd.to_datetime(bls["date"]).dt.date
    bls_days = set(bls["date"])

    dc = pd.read_parquet(crv1.study_dir() / "dataset_condition.parquet")
    dc["date"] = pd.to_datetime(dc["date"]).dt.date
    degraded = set(dc.loc[dc["condition"] != "available", "date"])

    masks = {
        "fomc_scheduled": np.array([d in fomc_sched for d in days], dtype=bool),
        "fomc_unscheduled": np.array([d in fomc_unsched for d in days], dtype=bool),
        "bls_0830": np.array([d in bls_days for d in days], dtype=bool),
        "degraded": np.array([d in degraded for d in days], dtype=bool),
    }
    audit_meta = {
        "fomc_scheduled_days_in_sample": int(masks["fomc_scheduled"].sum()),
        "fomc_unscheduled_days_in_sample": int(masks["fomc_unscheduled"].sum()),
        "fomc_unscheduled_dates_in_sample": [
            str(d) for d, flag in zip(days, masks["fomc_unscheduled"], strict=True) if flag
        ],
        "bls_0830_days_in_sample": int(masks["bls_0830"].sum()),
        "bls_events_all_0830": bool((bls["time_et"] == "08:30").all()),
        "bls_event_types": sorted(bls["event"].unique().tolist()),
        "degraded_days_in_sample": int(masks["degraded"].sum()),
    }
    return masks, audit_meta


def leg_mday_bp(panel: RootPanel) -> FloatArr:
    """Cumulative intraday yield-bp move from prev15 to close of minute k-1 (strictly < k)."""
    out = np.full_like(panel.ff_close, np.nan)
    out[:, 1:] = (
        1e4 * (panel.ff_close[:, :-1] / panel.prev15_px[:, None] - 1.0) / DURATION[panel.root]
    )
    return out


def leg_to_1500_bp(panel: RootPanel, delay: int = 0) -> FloatArr:
    """Forward yield-bp return from open of minute ``k + delay`` to 15:00 NY settlement."""
    if delay == 0:
        entry = panel.open_px
    else:
        entry = np.full_like(panel.open_px, np.nan)
        entry[:, : N_MIN - delay] = panel.open_px[:, delay:]
    out = 1e4 * (panel.p15_px[:, None] / entry - 1.0) / DURATION[panel.root]
    if delay > 0:
        out[:, K_1500 - delay :] = np.nan
    return out


def exact_rolling_pooled_sd(
    signal: FloatArr,
    scaling_mask: BoolArr,
    lookback_days: int = SD_LOOKBACK_DAYS,
    min_days: int = SD_MIN_DAYS,
) -> FloatArr:
    """Direct exact sample std (ddof=1) of masked ``signal`` over previous ``lookback_days``."""
    masked = np.where(scaling_mask, signal, np.nan)
    n_days = masked.shape[0]
    out = np.full(n_days, np.nan, dtype=np.float64)
    for idx in range(n_days):
        lo = max(0, idx - lookback_days)
        window = masked[lo:idx]
        if window.shape[0] == 0:
            continue
        valid_days = int(np.any(np.isfinite(window), axis=1).sum())
        if valid_days < min_days:
            continue
        vals = window[np.isfinite(window)]
        if vals.size <= 1:
            continue
        sd = float(np.std(vals, ddof=1))
        if sd > 0.0:
            out[idx] = sd
    return out


def structure_cost_bp_decision(
    legs: tuple[tuple[str, float], ...],
    costs: dict[str, desk_cost.DeskCost],
) -> float:
    """Round-trip desk cost in bp per USD 3k DV01 unit (each leg priced at its own order DV01)."""
    total = 0.0
    for root, weight in legs:
        abs_w = abs(weight)
        order_dv01_k = abs_w * DECISION_SIZE_K
        model = costs[root]
        if order_dv01_k < model.dv01_min_k or order_dv01_k > model.dv01_max_k:
            msg = f"{root}: decision order size is outside the cost model's fitted range"
            raise ValueError(msg)
        total += abs_w * model.round_trip_bp(order_dv01_k, extrapolate=False)
    return float(total)


@dataclass(frozen=True)
class MemberRun:
    """Trade and daily arrays for one portfolio member at the decision size."""

    name: str
    taken: FloatArr
    ok: BoolArr
    day_net_bp: FloatArr
    day_gross_bp: FloatArr
    day_stress_bp: FloatArr
    trade_net_bp: FloatArr
    trade_gross_bp: FloatArr
    trade_stress_bp: FloatArr
    dropped_missing_entry: int


def simulate_v18_member(  # noqa: PLR0917
    name: str,
    legs: tuple[tuple[str, float], ...],
    panels: dict[str, RootPanel],
    costs: dict[str, desk_cost.DeskCost],
    scaling_mask: BoolArr,
    event_allow_mask: BoolArr,
    *,
    delay: int = 0,
    non_blocking_missing: bool = False,
) -> tuple[MemberRun, FloatArr, FloatArr]:
    """Simulate one V18 structure independently at the decision size (USD 3k wing / 6k belly)."""
    n_days = len(panels["ZN"].days)
    mday = np.zeros((n_days, N_MIN), dtype=np.float64)
    fwd = np.zeros((n_days, N_MIN), dtype=np.float64)
    stress_c = np.zeros((n_days, N_MIN), dtype=np.float64)
    entry_finite = np.ones((n_days, N_MIN), dtype=bool)

    for root, weight in legs:
        p = panels[root]
        mday += weight * leg_mday_bp(p)
        fwd += weight * leg_to_1500_bp(p, delay=delay)
        if delay == 0:
            s_leg = p.stress_bp
            op_ok = np.isfinite(p.open_px)
        else:
            s_leg = np.full_like(p.stress_bp, np.nan)
            s_leg[:, : N_MIN - delay] = p.stress_bp[:, delay:]
            op_ok = np.zeros((n_days, N_MIN), dtype=bool)
            op_ok[:, : N_MIN - delay] = np.isfinite(p.open_px[:, delay:])
        stress_c += abs(weight) * s_leg
        entry_finite &= op_ok

    sd20 = exact_rolling_pooled_sd(mday, scaling_mask)
    z_all = np.where(scaling_mask, mday, np.nan) / sd20[:, None]

    # Entry window: 08:35..14:00 inclusive, excluding scheduled FOMC and BLS 08:30 release days
    z_entry = np.where(event_allow_mask[:, None], z_all, np.nan)
    z_entry[:, :K_V18_LO] = np.nan
    z_entry[:, K_V18_HI + 1 :] = np.nan

    raw_pos = np.where(
        np.isfinite(z_entry) & (np.abs(z_entry) >= V18_THRESHOLD),
        -np.sign(z_entry),
        0.0,
    )
    if non_blocking_missing:
        raw_pos = np.where(entry_finite, raw_pos, 0.0)

    # First qualifying minute per day (at most one trade per member per day, held to 15:00)
    nz = raw_pos != 0.0
    has_sig = nz.any(axis=1)
    first_k = np.argmax(nz, axis=1)
    taken = np.zeros_like(raw_pos)
    rows = np.flatnonzero(has_sig)
    taken[rows, first_k[rows]] = raw_pos[rows, first_k[rows]]

    c_desk = structure_cost_bp_decision(legs, costs)
    net_tr = taken * fwd - np.abs(taken) * c_desk
    gross_tr = taken * fwd
    stress_tr = taken * fwd - np.abs(taken) * stress_c

    ok = (taken != 0.0) & np.isfinite(net_tr) & np.isfinite(stress_tr)
    dropped = int(((taken != 0.0) & (~ok)).sum())

    day_net = np.where(ok, net_tr, 0.0).sum(axis=1)
    day_gross = np.where(ok, gross_tr, 0.0).sum(axis=1)
    day_stress = np.where(ok, stress_tr, 0.0).sum(axis=1)

    run = MemberRun(
        name=name,
        taken=taken,
        ok=ok,
        day_net_bp=day_net,
        day_gross_bp=day_gross,
        day_stress_bp=day_stress,
        trade_net_bp=net_tr,
        trade_gross_bp=gross_tr,
        trade_stress_bp=stress_tr,
        dropped_missing_entry=dropped,
    )
    return run, z_all, sd20


def summarize_portfolio_window(  # noqa: PLR0917
    day_net: FloatArr,
    day_gross: FloatArr,
    day_stress: FloatArr,
    trades_net: FloatArr,
    trades_gross: FloatArr,
    trades_stress: FloatArr,
) -> dict[str, float | int]:
    """Compute headline daily and per-trade metrics at the decision size (USD 3k unit)."""
    n_days = len(day_net)
    n_trades = len(trades_net)
    mean_net = float(np.mean(day_net)) if n_days else math.nan
    sd_net = float(np.std(day_net, ddof=1)) if n_days > 1 else math.nan
    sr_net = (
        mean_net / sd_net * math.sqrt(252.0) if (math.isfinite(sd_net) and sd_net > 0) else math.nan
    )

    mean_gross = float(np.mean(day_gross)) if n_days else math.nan
    sd_gross = float(np.std(day_gross, ddof=1)) if n_days > 1 else math.nan
    sr_gross = (
        mean_gross / sd_gross * math.sqrt(252.0)
        if (math.isfinite(sd_gross) and sd_gross > 0)
        else math.nan
    )

    mean_stress = float(np.mean(day_stress)) if n_days else math.nan
    sd_stress = float(np.std(day_stress, ddof=1)) if n_days > 1 else math.nan
    sr_stress = (
        mean_stress / sd_stress * math.sqrt(252.0)
        if (math.isfinite(sd_stress) and sd_stress > 0)
        else math.nan
    )

    scale_usd = 1000.0 * DECISION_SIZE_K
    return {
        "n_days": n_days,
        "n_trades": n_trades,
        "trades_per_day": n_trades / n_days if n_days else math.nan,
        "daily_net_bp": mean_net,
        "mean_net_per_trade_bp": float(np.mean(trades_net)) if n_trades else math.nan,
        "hit_rate": float(np.mean(trades_net > 0.0)) if n_trades else math.nan,
        "nw_t": desk_cost.nw_t(day_net),
        "sharpe_annual": sr_net,
        "usd_per_day": mean_net * scale_usd,
        "daily_gross_bp": mean_gross,
        "mean_gross_per_trade_bp": float(np.mean(trades_gross)) if n_trades else math.nan,
        "gross_nw_t": desk_cost.nw_t(day_gross),
        "gross_sharpe_annual": sr_gross,
        "gross_usd_per_day": mean_gross * scale_usd,
        "stress_daily_net_bp": mean_stress,
        "stress_mean_per_trade_bp": float(np.mean(trades_stress)) if n_trades else math.nan,
        "stress_nw_t": desk_cost.nw_t(day_stress),
        "stress_sharpe_annual": sr_stress,
        "stress_usd_per_day": mean_stress * scale_usd,
    }


def concentration_metrics(day_net: FloatArr, days: list[dt.date]) -> dict[str, Any]:
    """Median, 5% winsorised mean/t, largest |day|, mean/t without it, and top-20 LOO t range."""
    s = pd.Series(day_net, index=days)
    lo, hi = float(s.quantile(0.05)), float(s.quantile(0.95))
    wins = s.clip(lo, hi)
    top_day = s.abs().idxmax()
    without_top = s.drop(top_day)
    top20 = s.abs().nlargest(20).index
    loo_ts = [desk_cost.nw_t(s.drop(d).to_numpy(dtype=np.float64)) for d in top20]
    loo_fin = [t for t in loo_ts if math.isfinite(t)]
    scale_usd = 1000.0 * DECISION_SIZE_K
    return {
        "median_bp": float(s.median()),
        "winsorised_mean_bp": float(wins.mean()),
        "winsorised_t": desk_cost.nw_t(wins.to_numpy(dtype=np.float64)),
        "largest_abs_day": str(top_day),
        "largest_abs_day_bp": float(s.loc[top_day]),
        "largest_abs_day_usd": float(s.loc[top_day]) * scale_usd,
        "mean_without_it_bp": float(without_top.mean()),
        "mean_without_it_usd": float(without_top.mean()) * scale_usd,
        "t_without_it": desk_cost.nw_t(without_top.to_numpy(dtype=np.float64)),
        "loo_t_range_top20": (
            [float(min(loo_fin)), float(max(loo_fin))] if loo_fin else [math.nan, math.nan]
        ),
    }


def run_v18_portfolio(  # noqa: PLR0917
    panels: dict[str, RootPanel],
    costs: dict[str, desk_cost.DeskCost],
    scaling_mask: BoolArr,
    event_allow_mask: BoolArr,
    days: list[dt.date],
    window_arr: npt.NDArray[np.object_],
    *,
    delay: int = 0,
    non_blocking_missing: bool = False,
    day_subset_mask: BoolArr | None = None,
) -> tuple[dict[str, Any], dict[str, MemberRun], FloatArr]:
    """Run the 3-member V18 portfolio at the decision size and return full summaries."""
    n_days = len(days)
    day_net = np.zeros(n_days, dtype=np.float64)
    day_gross = np.zeros(n_days, dtype=np.float64)
    day_stress = np.zeros(n_days, dtype=np.float64)
    members: dict[str, MemberRun] = {}

    for m_name, legs in V18_STRUCTURES.items():
        m_run, _, _ = simulate_v18_member(
            m_name,
            legs,
            panels,
            costs,
            scaling_mask,
            event_allow_mask,
            delay=delay,
            non_blocking_missing=non_blocking_missing,
        )
        members[m_name] = m_run
        day_net += m_run.day_net_bp
        day_gross += m_run.day_gross_bp
        day_stress += m_run.day_stress_bp

    sub = np.ones(n_days, dtype=bool) if day_subset_mask is None else day_subset_mask

    def collect_window(mask: BoolArr) -> dict[str, float | int]:
        tr_net = np.concatenate([m.trade_net_bp[mask][m.ok[mask]] for m in members.values()])
        tr_gross = np.concatenate([m.trade_gross_bp[mask][m.ok[mask]] for m in members.values()])
        tr_stress = np.concatenate([m.trade_stress_bp[mask][m.ok[mask]] for m in members.values()])
        return summarize_portfolio_window(
            day_net[mask], day_gross[mask], day_stress[mask], tr_net, tr_gross, tr_stress
        )

    dev_m = (window_arr == "development") & sub
    val_m = (window_arr == "validation") & sub
    dev_days = [d for d, flag in zip(days, dev_m, strict=True) if flag]
    val_days = [d for d, flag in zip(days, val_m, strict=True) if flag]

    years_arr = np.array([d.year for d in days])
    by_year: dict[str, dict[str, float | int]] = {}
    for yr in sorted(set(years_arr.tolist())):
        ym = (years_arr == yr) & sub
        if ym.any():
            by_year[str(yr)] = collect_window(ym)

    member_summary: dict[str, Any] = {}
    for m_name, m_run in members.items():
        member_summary[m_name] = {
            "dropped_missing_entry_total": m_run.dropped_missing_entry,
            "development": summarize_portfolio_window(
                m_run.day_net_bp[dev_m],
                m_run.day_gross_bp[dev_m],
                m_run.day_stress_bp[dev_m],
                m_run.trade_net_bp[dev_m][m_run.ok[dev_m]],
                m_run.trade_gross_bp[dev_m][m_run.ok[dev_m]],
                m_run.trade_stress_bp[dev_m][m_run.ok[dev_m]],
            ),
            "validation": summarize_portfolio_window(
                m_run.day_net_bp[val_m],
                m_run.day_gross_bp[val_m],
                m_run.day_stress_bp[val_m],
                m_run.trade_net_bp[val_m][m_run.ok[val_m]],
                m_run.trade_gross_bp[val_m][m_run.ok[val_m]],
                m_run.trade_stress_bp[val_m][m_run.ok[val_m]],
            ),
        }

    out = {
        "development": collect_window(dev_m),
        "validation": collect_window(val_m),
        "concentration": {
            "development": concentration_metrics(day_net[dev_m], dev_days),
            "validation": concentration_metrics(day_net[val_m], val_days),
        },
        "by_year": by_year,
        "members": member_summary,
    }
    return out, members, day_net


def run_v18_causality_audit(
    panels: dict[str, RootPanel],
    costs: dict[str, desk_cost.DeskCost],
    scaling_mask: BoolArr,
    event_allow_mask: BoolArr,
) -> dict[str, Any]:
    """Corrupt all bars from (d, k) onward and verify V18 signals & positions are bit-identical."""
    base_results: dict[str, tuple[FloatArr, FloatArr, FloatArr]] = {}
    for m_name, legs in V18_STRUCTURES.items():
        m_run, z_arr, sd20 = simulate_v18_member(
            m_name, legs, panels, costs, scaling_mask, event_allow_mask
        )
        base_results[m_name] = (sd20, z_arr, m_run.taken)

    test_points = ((120, 95), (650, 210), (1500, 360), (2142, 120), (2600, 420))
    all_sd_ok = True
    all_z_ok = True
    all_taken_ok = True

    for d_idx, k_cut in test_points:
        corrupted: dict[str, RootPanel] = {}
        for r, p in panels.items():
            op2 = p.open_px.copy()
            cl2 = p.close_px.copy()
            op2[d_idx, k_cut:] = 999.0
            cl2[d_idx, k_cut:] = 999.0
            op2[d_idx + 1 :, :] = 999.0
            cl2[d_idx + 1 :, :] = 999.0
            ff2 = pd.DataFrame(cl2).ffill(axis=1).to_numpy(dtype=np.float64)
            prev15_2 = p.prev15_px.copy()
            prev15_2[d_idx + 1 :] = 999.0
            p15_2 = p.p15_px.copy()
            p15_2[d_idx:] = 999.0
            corrupted[r] = RootPanel(
                root=p.root,
                days=p.days,
                iids=p.iids,
                symbols=p.symbols,
                open_px=op2,
                close_px=cl2,
                ff_close=ff2,
                prev15_px=prev15_2,
                p15_px=p15_2,
                p15_used_fallback=p.p15_used_fallback,
                p15_last_bar_k=p.p15_last_bar_k,
                stress_bp=p.stress_bp,
                fnd_switches=p.fnd_switches,
                prev15_missing_days=p.prev15_missing_days,
                fnd_mismatches_vs_expiry=p.fnd_mismatches_vs_expiry,
                memorial_day_fnd_exposure=p.memorial_day_fnd_exposure,
            )

        for m_name, legs in V18_STRUCTURES.items():
            m_run_c, z_c, sd20_c = simulate_v18_member(
                m_name, legs, corrupted, costs, scaling_mask, event_allow_mask
            )
            sd_base, z_base, taken_base = base_results[m_name]
            all_sd_ok &= bool(np.isclose(sd20_c[d_idx], sd_base[d_idx], equal_nan=True))
            all_z_ok &= bool(np.isclose(z_c[d_idx, k_cut], z_base[d_idx, k_cut], equal_nan=True))
            all_taken_ok &= bool(
                np.array_equal(m_run_c.taken[d_idx, : k_cut + 1], taken_base[d_idx, : k_cut + 1])
            )

    return {
        "tested_cutoffs": [[d, k] for d, k in test_points],
        "sd20_strictly_causal": all_sd_ok,
        "z_strictly_causal": all_z_ok,
        "taken_strictly_causal": all_taken_ok,
        "all_passed": bool(all_sd_ok and all_z_ok and all_taken_ok),
    }


def analyze_structure_overlap(
    members: dict[str, MemberRun],
    days: list[dt.date],
    window_arr: npt.NDArray[np.object_],
) -> dict[str, Any]:
    """Quantify multi-member overlap, shared-leg reinforcement/offsetting, and correlations."""
    n_days = len(days)
    active_counts = np.zeros(n_days, dtype=np.int64)
    entry_k: dict[str, IntArr] = {}
    entry_dir: dict[str, FloatArr] = {}
    for m_name, m_run in members.items():
        has = m_run.ok.any(axis=1)
        active_counts += has.astype(np.int64)
        ks = np.full(n_days, -1, dtype=np.int64)
        dirs = np.zeros(n_days, dtype=np.float64)
        for i in np.flatnonzero(has):
            k0 = int(np.flatnonzero(m_run.ok[i])[0])
            ks[i] = k0
            dirs[i] = float(m_run.taken[i, k0])
        entry_k[m_name] = ks
        entry_dir[m_name] = dirs

    # Shared-root overlap analysis: ZF (2s5s10s, 5s10s30s_UB), ZN (same), UB (5s10s30s_UB, ZB_UB)
    pair_specs = (
        ("2s5s10s_vs_5s10s30s_UB", "2s5s10s", "5s10s30s_UB", ("ZF", "ZN")),
        ("5s10s30s_UB_vs_ZB_UB", "5s10s30s_UB", "ZB_UB", ("UB",)),
        ("2s5s10s_vs_ZB_UB", "2s5s10s", "ZB_UB", ()),
    )
    pair_overlap: dict[str, Any] = {}
    for label, m1, m2, shared_roots in pair_specs:
        both = (entry_k[m1] >= 0) & (entry_k[m2] >= 0)
        same_min = both & (entry_k[m1] == entry_k[m2])
        rec: dict[str, Any] = {
            "both_trade_same_day": int(both.sum()),
            "same_minute_entry": int(same_min.sum()),
        }
        w1 = dict(V18_STRUCTURES[m1])
        w2 = dict(V18_STRUCTURES[m2])
        for sr in shared_roots:
            pos1 = entry_dir[m1][both] * w1[sr]
            pos2 = entry_dir[m2][both] * w2[sr]
            rec[f"{sr}_reinforcing_days"] = int(np.sum((pos1 * pos2) > 0.0))
            rec[f"{sr}_offsetting_days"] = int(np.sum((pos1 * pos2) < 0.0))
            if same_min.any():
                p1m = entry_dir[m1][same_min] * w1[sr]
                p2m = entry_dir[m2][same_min] * w2[sr]
                rec[f"{sr}_reinforcing_same_min"] = int(np.sum((p1m * p2m) > 0.0))
                rec[f"{sr}_offsetting_same_min"] = int(np.sum((p1m * p2m) < 0.0))
        pair_overlap[label] = rec

    # Maximum simultaneous net DV01 (in USD k) per root on any trading day at the decision size
    max_net_dv01_k: dict[str, float] = {}
    for root in V18_ROOTS:
        net_units = np.zeros(n_days, dtype=np.float64)
        for m_name, legs in V18_STRUCTURES.items():
            w_map = dict(legs)
            if root in w_map:
                net_units += entry_dir[m_name] * w_map[root]
        max_net_dv01_k[root] = float(np.max(np.abs(net_units)) * DECISION_SIZE_K)

    dev_m = window_arr == "development"
    val_m = window_arr == "validation"
    m_names = list(V18_STRUCTURES.keys())
    dev_df = pd.DataFrame({m: members[m].day_net_bp[dev_m] for m in m_names})
    val_df = pd.DataFrame({m: members[m].day_net_bp[val_m] for m in m_names})

    return {
        "days_by_active_member_count": {str(c): int(np.sum(active_counts == c)) for c in range(4)},
        "pair_overlap": pair_overlap,
        "max_simultaneous_net_dv01_k_at_decision_size": max_net_dv01_k,
        "member_daily_corr_dev": {
            f"{a}_vs_{b}": float(dev_df[a].corr(dev_df[b]))
            for i, a in enumerate(m_names)
            for b in m_names[i + 1 :]
        },
        "member_daily_corr_val": {
            f"{a}_vs_{b}": float(val_df[a].corr(val_df[b]))
            for i, a in enumerate(m_names)
            for b in m_names[i + 1 :]
        },
    }


def check_special_days_exposure(
    members: dict[str, MemberRun],
    panels: dict[str, RootPanel],
    days: list[dt.date],
    all_session_dates: list[dt.date],
    cal: dict[str, BoolArr],
) -> dict[str, Any]:
    """Audit V18 trades on degraded, unscheduled FOMC, p15-fallback, and post-gap days."""
    n_days = len(days)
    any_trade = np.zeros(n_days, dtype=bool)
    for m_run in members.values():
        any_trade |= m_run.ok.any(axis=1)

    # Identify days where days[i-1] is NOT the immediately preceding session in sessions.parquet
    all_idx = {d: i for i, d in enumerate(all_session_dates)}
    post_skipped_session = np.zeros(n_days, dtype=bool)
    for i in range(1, n_days):
        if all_idx[days[i]] - all_idx[days[i - 1]] > 1:
            post_skipped_session[i] = True

    degraded_trade_days = [
        str(d) for d, t, deg in zip(days, any_trade, cal["degraded"], strict=True) if t and deg
    ]
    unsched_fomc_trade_days = [
        str(d)
        for d, t, uf in zip(days, any_trade, cal["fomc_unscheduled"], strict=True)
        if t and uf
    ]

    p15_fallback_on_trade_days: dict[str, list[dict[str, Any]]] = {}
    for root in V18_ROOTS:
        p = panels[root]
        fb_rows = []
        for i in np.flatnonzero(any_trade & p.p15_used_fallback):
            # Check if any member using this root traded on day i
            used = any(
                members[m_name].ok[i].any()
                for m_name, legs in V18_STRUCTURES.items()
                if any(r == root for r, _ in legs)
            )
            if used:
                fb_rows.append(
                    {
                        "date": str(days[i]),
                        "last_bar_k": int(p.p15_last_bar_k[i]),
                        "degraded": bool(cal["degraded"][i]),
                    }
                )
        p15_fallback_on_trade_days[root] = fb_rows

    return {
        "degraded_days_with_v18_trades": degraded_trade_days,
        "unscheduled_fomc_days_with_v18_trades": unsched_fomc_trade_days,
        "post_skipped_session_days_total": int(post_skipped_session.sum()),
        "post_skipped_session_days_with_v18_trades": int((any_trade & post_skipped_session).sum()),
        "p15_fallback_on_trade_days": p15_fallback_on_trade_days,
    }


def verify_gemini_implementation_match(
    panels: dict[str, RootPanel],
    costs: dict[str, desk_cost.DeskCost],
    scaling_mask: BoolArr,
    event_allow_mask: BoolArr,
    *,
    audit_members: dict[str, MemberRun],
    audit_day_net: FloatArr,
) -> dict[str, Any]:
    """Cross-check independent audit arrays against Gemini's exact formulas at decision size."""
    # Replicate Gemini's cumsum rolling_pooled_sd & exact_dynamic_cost_and_stress logic directly
    max_sd_diff = 0.0
    max_net_diff = 0.0
    exact_trade_match = True
    n_days = len(panels["ZN"].days)
    gem_day_net = np.zeros(n_days, dtype=np.float64)

    for m_name, legs in V18_STRUCTURES.items():
        mday = sum(w * leg_mday_bp(panels[r]) for r, w in legs)
        m_dec = np.where(scaling_mask, mday, np.nan)
        fin = np.isfinite(m_dec)
        x = np.where(fin, m_dec, 0.0)
        d_cnt = fin.sum(axis=1).astype(np.float64)
        d_has = (d_cnt > 0).astype(np.int64)
        c_cnt = np.concatenate(([0.0], np.cumsum(d_cnt)))
        c_has = np.concatenate(([0], np.cumsum(d_has)))
        c_s1 = np.concatenate(([0.0], np.cumsum(x.sum(axis=1))))
        c_s2 = np.concatenate(([0.0], np.cumsum((x * x).sum(axis=1))))
        idx = np.arange(n_days)
        lo = np.maximum(0, idx - SD_LOOKBACK_DAYS)
        v_days = c_has[idx] - c_has[lo]
        cnt = c_cnt[idx] - c_cnt[lo]
        s1 = c_s1[idx] - c_s1[lo]
        s2 = c_s2[idx] - c_s2[lo]
        sd_gem = np.full(n_days, np.nan, dtype=np.float64)
        ok_sd = (v_days >= SD_MIN_DAYS) & (cnt > 1.0)
        sd_gem[ok_sd] = np.sqrt(
            np.maximum((s2[ok_sd] - s1[ok_sd] * s1[ok_sd] / cnt[ok_sd]) / (cnt[ok_sd] - 1.0), 0.0)
        )
        sd_gem[sd_gem == 0.0] = np.nan

        sd_ind = exact_rolling_pooled_sd(mday, scaling_mask)
        both_fin = np.isfinite(sd_gem) & np.isfinite(sd_ind)
        if both_fin.any():
            max_sd_diff = max(
                max_sd_diff, float(np.max(np.abs(sd_gem[both_fin] - sd_ind[both_fin])))
            )

        z_gem = m_dec / sd_gem[:, None]
        z_use = np.where(event_allow_mask[:, None], z_gem, np.nan)
        z_use[:, :K_V18_LO] = np.nan
        z_use[:, K_V18_HI + 1 :] = np.nan
        pos = np.where(np.isfinite(z_use) & (np.abs(z_use) >= V18_THRESHOLD), -np.sign(z_use), 0.0)
        nz = pos != 0.0
        taken = np.zeros_like(pos)
        rows = np.flatnonzero(nz.any(axis=1))
        taken[rows, np.argmax(nz, axis=1)[rows]] = pos[rows, np.argmax(nz, axis=1)[rows]]

        fwd = sum(w * leg_to_1500_bp(panels[r], delay=0) for r, w in legs)
        c_desk = sum(
            abs(w) * 2.0 * costs[r].order_cost_bp(abs(w) * DECISION_SIZE_K, extrapolate=False)
            for r, w in legs
        )
        net_tr = taken * fwd - np.abs(taken) * c_desk
        ok = (taken != 0.0) & np.isfinite(net_tr)
        exact_trade_match &= bool(np.array_equal(ok, audit_members[m_name].ok))
        exact_trade_match &= bool(np.array_equal(taken, audit_members[m_name].taken))
        gem_day_net += np.where(ok, net_tr, 0.0).sum(axis=1)

    max_net_diff = float(np.max(np.abs(gem_day_net - audit_day_net)))
    return {
        "max_abs_sd20_diff": max_sd_diff,
        "max_abs_daily_net_bp_diff": max_net_diff,
        "exact_trade_and_position_match": exact_trade_match,
    }


def sanitize_json(obj: Any) -> Any:
    """Replace non-finite floats with None for strict RFC-8259 JSON."""
    if isinstance(obj, float):
        return None if not math.isfinite(obj) else obj
    if isinstance(obj, np.floating):
        val = float(obj)
        return None if not math.isfinite(val) else val
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    return obj


def main() -> int:
    """Run the independent audit of Gemini's V18 at the decision size and save ``results.json``."""
    days, all_session_dates = load_trading_days()
    n_days = len(days)
    window_arr = np.array([window_of(d) for d in days], dtype=object)

    costs = desk_cost.load(crv1.study_dir() / "desk_cost.toml")
    rolls = pd.read_parquet(crv1.study_dir() / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    instruments = pd.read_parquet(crv1.study_dir() / "instruments.parquet")
    instruments["first_seen"] = pd.to_datetime(instruments["first_seen"]).dt.date
    instruments["last_seen"] = pd.to_datetime(instruments["last_seen"]).dt.date

    panels = {r: build_root_panel(r, days, rolls, instruments) for r in V18_ROOTS}
    cal, cal_audit = load_calendars(days)

    # C1 scaling mask: 08:35..14:55 excluding 13:59..14:30 on scheduled FOMC days
    scaling_mask = np.zeros((n_days, N_MIN), dtype=bool)
    scaling_mask[:, K_DEC_LO : K_DEC_HI + 1] = True
    scaling_mask[cal["fomc_scheduled"], K_FOMC_LO : K_FOMC_HI + 1] = False

    event_allow_mask = (~cal["fomc_scheduled"]) & (~cal["bls_0830"])

    # Primary audit run at decision size (USD 3k wing / USD 6k belly)
    base_res, base_members, base_day_net = run_v18_portfolio(
        panels, costs, scaling_mask, event_allow_mask, days, window_arr, delay=0
    )
    delay1_res, _, _ = run_v18_portfolio(
        panels, costs, scaling_mask, event_allow_mask, days, window_arr, delay=1
    )

    # Sensitivities at decision size
    ex_deg_res, _, _ = run_v18_portfolio(
        panels,
        costs,
        scaling_mask,
        event_allow_mask,
        days,
        window_arr,
        delay=0,
        day_subset_mask=~cal["degraded"],
    )
    non_block_res, _, _ = run_v18_portfolio(
        panels,
        costs,
        scaling_mask,
        event_allow_mask,
        days,
        window_arr,
        delay=0,
        non_blocking_missing=True,
    )
    scaling_keep_fomc = np.zeros((n_days, N_MIN), dtype=bool)
    scaling_keep_fomc[:, K_DEC_LO : K_DEC_HI + 1] = True
    c1_keep_res, _, _ = run_v18_portfolio(
        panels, costs, scaling_keep_fomc, event_allow_mask, days, window_arr, delay=0
    )

    # Audit checks
    causality_audit = run_v18_causality_audit(panels, costs, scaling_mask, event_allow_mask)
    overlap_audit = analyze_structure_overlap(base_members, days, window_arr)
    special_days = check_special_days_exposure(base_members, panels, days, all_session_dates, cal)
    impl_match = verify_gemini_implementation_match(
        panels,
        costs,
        scaling_mask,
        event_allow_mask,
        audit_members=base_members,
        audit_day_net=base_day_net,
    )

    roll_audit = {
        r: {
            "fnd_switches": panels[r].fnd_switches,
            "prev15_missing_days": panels[r].prev15_missing_days,
            "fnd_mismatches_vs_expiry": panels[r].fnd_mismatches_vs_expiry,
            "memorial_day_may28_still_on_june_front": panels[r].memorial_day_fnd_exposure,
        }
        for r in V18_ROOTS
    }

    dev_nw_t = float(base_res["development"]["nw_t"])
    val_daily_net_bp = float(base_res["validation"]["daily_net_bp"])
    passes_dev_gate = bool(dev_nw_t >= 2.5)
    passes_val_gate = bool(val_daily_net_bp > 0.0)
    passes_amendment2_gate = bool(passes_dev_gate and passes_val_gate)

    results = {
        "audit": "CRV-1b V18 independent audit",
        "target_variant": (
            "V18|Port3_CurvRV|mday|sd20|08:35-14:00|ex_fomc_bls"
            "|to_1500|thr=2.5|fade|unit|3.0k|delay0"
        ),
        "decision_size_dv01_k_per_wing": DECISION_SIZE_K,
        "decision_size_dv01_k_per_belly": 2.0 * DECISION_SIZE_K,
        "sample": {
            "first_day": str(days[0]),
            "last_day": str(days[-1]),
            "n_days_total": n_days,
            "n_days_development": int((window_arr == "development").sum()),
            "n_days_validation": int((window_arr == "validation").sum()),
        },
        "gate_at_decision_size": {
            "dev_nw_t": dev_nw_t,
            "dev_nw_t_ge_2_5": passes_dev_gate,
            "val_daily_net_bp": val_daily_net_bp,
            "val_daily_net_gt_0": passes_val_gate,
            "passes_amendment2_gate": passes_amendment2_gate,
            "delay_1m_dev_nw_t": float(delay1_res["development"]["nw_t"]),
            "delay_1m_val_daily_net_bp": float(delay1_res["validation"]["daily_net_bp"]),
        },
        "v18_decision_size": base_res,
        "v18_delay_1m_decision_size": {
            "development": delay1_res["development"],
            "validation": delay1_res["validation"],
            "concentration": delay1_res["concentration"],
        },
        "sensitivities_decision_size": {
            "excluding_degraded_days": {
                "development": ex_deg_res["development"],
                "validation": ex_deg_res["validation"],
            },
            "non_blocking_missing_entry": {
                "development": non_block_res["development"],
                "validation": non_block_res["validation"],
            },
            "c1_keep_fomc_in_sd20": {
                "development": c1_keep_res["development"],
                "validation": c1_keep_res["validation"],
            },
        },
        "audit_checks": {
            "causality": causality_audit,
            "implementation_match_vs_gemini_formulas": impl_match,
            "calendars": cal_audit,
            "rolls": roll_audit,
            "overlap": overlap_audit,
            "special_days": special_days,
        },
    }

    (HERE / "results.json").write_text(
        json.dumps(sanitize_json(results), indent=2, allow_nan=False) + "\n"
    )

    console = {
        "gate_at_decision_size": results["gate_at_decision_size"],
        "development": base_res["development"],
        "validation": base_res["validation"],
        "delay_1m_dev": delay1_res["development"],
        "delay_1m_val": delay1_res["validation"],
        "concentration": base_res["concentration"],
        "audit_causality": causality_audit,
        "impl_match": impl_match,
    }
    print(json.dumps(sanitize_json(console), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
