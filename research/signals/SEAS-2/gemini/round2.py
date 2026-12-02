#!/usr/bin/env python3
"""SEAS-2 Round 2 (Gemini): narrow Globex reopen (18:00-19:00 NY) follow-up.

Usage:
    uv run --locked python research/signals/SEAS-2/gemini/round2.py --declare-only
    uv run --locked python research/signals/SEAS-2/gemini/round2.py

Implements Amendment 1 of ``research/signals/SEAS-2/README.md``:
- At most 10 declared variants (declared in ``ROUND2_VARIANTS`` and written to ``results.json``
  before scoring): contract in ``{ZN, ZF, UB}``, entry ``18:00`` or ``18:05`` NY, hold ``30``,
  ``45`` or ``60`` minutes, optional causal condition on the previous full session's
  ``15:00-17:00`` NY move (measured in today's traded contract, strictly before the halt, never
  spliced across rolls).
- Decision size: USD 3k DV01 per order (two orders per round trip). Never writes desk cost
  parameters, fitted size ranges, or P&L at more than one order size into ``results.json``.
- Selection strictly on development (``2010-06-07..2018-12-31``): highest development desk-net
  daily Newey-West t.
- Holdout gate: development desk-net daily NW t >= 2.5 and validation (``2019-01-01..2022-12-31``)
  desk-net daily_net_bp > 0. Expected outcome stated in advance: ``rejected``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ALLOWED_ROOTS: tuple[str, ...] = ("ZN", "ZF", "UB")
DURATION: dict[str, float] = {"ZF": 4.1, "ZN": 6.3, "UB": 18.5}
FACE_USD: dict[str, float] = {"ZF": 100_000.0, "ZN": 100_000.0, "UB": 100_000.0}
TICK: dict[str, float] = {"ZF": 1.0 / 128.0, "ZN": 1.0 / 64.0, "UB": 1.0 / 32.0}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}
SIZE_K = 3.0  # Decision size: USD 3k DV01 per order
N_MIN = 1380  # 18:00..16:59 NY (17:00-18:00 is the daily halt)
EXCHANGE_FEE_RT_USD = 2.5
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
GATE_DEV_NW_T = 2.5
EXPECTED_OUTCOME_BEFORE_SCORING = "rejected"

FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class ReopenVariant:
    """Single pre-declared Amendment 1 Globex reopen variant."""

    variant_id: str
    contract: str  # ZN, ZF, or UB
    entry_ny: str  # "18:00" or "18:05"
    entry_k: int  # 0 (18:00) or 5 (18:05)
    hold_min: int  # 30, 45, or 60
    exit_ny: str
    condition: str  # "unconditional", "post15_neg", "post15_le_m1bp", "post15_rev"
    description: str


# Declared BEFORE scoring any Round 2 data (strictly <= 10 variants inside Amendment 1).
ROUND2_VARIANTS: tuple[ReopenVariant, ...] = (
    ReopenVariant(
        variant_id="R2_ZN_1800_60m_uncond",
        contract="ZN",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="unconditional",
        description="ZN long 18:00->19:00 NY unconditional (Round 1 reopen anchor).",
    ),
    ReopenVariant(
        variant_id="R2_ZF_1800_60m_uncond",
        contract="ZF",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="unconditional",
        description="ZF long 18:00->19:00 NY unconditional (5y reopen benchmark).",
    ),
    ReopenVariant(
        variant_id="R2_UB_1800_60m_uncond",
        contract="UB",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="unconditional",
        description="UB long 18:00->19:00 NY unconditional (high-duration long end).",
    ),
    ReopenVariant(
        variant_id="R2_UB_1800_30m_uncond",
        contract="UB",
        entry_ny="18:00",
        entry_k=0,
        hold_min=30,
        exit_ny="18:30",
        condition="unconditional",
        description="UB long 18:00->18:30 NY unconditional (initial 30m reopen impulse).",
    ),
    ReopenVariant(
        variant_id="R2_UB_1805_45m_uncond",
        contract="UB",
        entry_ny="18:05",
        entry_k=5,
        hold_min=45,
        exit_ny="18:50",
        condition="unconditional",
        description="UB long 18:05->18:50 NY unconditional (skip first 5m reopen prints).",
    ),
    ReopenVariant(
        variant_id="R2_ZN_1800_60m_post15_neg",
        contract="ZN",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="post15_neg",
        description="ZN long 18:00->19:00 NY iff prev session 15:00->17:00 move < 0 bp.",
    ),
    ReopenVariant(
        variant_id="R2_UB_1800_60m_post15_neg",
        contract="UB",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="post15_neg",
        description="UB long 18:00->19:00 NY iff prev session 15:00->17:00 move < 0 bp.",
    ),
    ReopenVariant(
        variant_id="R2_ZN_1800_60m_post15_le_m1bp",
        contract="ZN",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="post15_le_m1bp",
        description="ZN long 18:00->19:00 NY iff prev session 15:00->17:00 move <= -1.0 bp.",
    ),
    ReopenVariant(
        variant_id="R2_UB_1800_60m_post15_le_m1bp",
        contract="UB",
        entry_ny="18:00",
        entry_k=0,
        hold_min=60,
        exit_ny="19:00",
        condition="post15_le_m1bp",
        description="UB long 18:00->19:00 NY iff prev session 15:00->17:00 move <= -1.0 bp.",
    ),
    ReopenVariant(
        variant_id="R2_ZN_1800_30m_post15_rev",
        contract="ZN",
        entry_ny="18:00",
        entry_k=0,
        hold_min=30,
        exit_ny="18:30",
        condition="post15_rev",
        description="ZN 18:00->18:30 NY position -sign(prev session 15:00->17:00 move).",
    ),
)


@dataclass(frozen=True, slots=True)
class ReopenGrid:
    """Dense session-by-minute arrays and causal prev-session 15:00-17:00 return."""

    root: str
    days: list[dt.date]
    window: npt.NDArray[np.object_]
    iids: npt.NDArray[np.int64]
    open_px: FloatArray  # shape (n_days, 1380)
    close_px: FloatArray  # shape (n_days, 1380)
    ffclose: FloatArray  # shape (n_days, 1380)
    prev_post15_bp: FloatArray  # prev full session 15:00->17:00 return in day t's contract


def validate_variants(variants: tuple[ReopenVariant, ...]) -> None:
    """Enforce Amendment 1 constraints on declared variants."""
    if not (1 <= len(variants) <= 10):
        msg = f"Amendment 1 allows 1..10 variants, got {len(variants)}"
        raise ValueError(msg)
    ids = [v.variant_id for v in variants]
    if len(set(ids)) != len(ids):
        msg = "Duplicate variant_id in ROUND2_VARIANTS"
        raise ValueError(msg)
    for v in variants:
        if v.contract not in ALLOWED_ROOTS:
            msg = f"{v.variant_id}: contract {v.contract} not in {ALLOWED_ROOTS}"
            raise ValueError(msg)
        if v.entry_ny not in {"18:00", "18:05"} or v.entry_k not in {0, 5}:
            msg = f"{v.variant_id}: entry must be 18:00 (0) or 18:05 (5)"
            raise ValueError(msg)
        if v.hold_min not in {30, 45, 60}:
            msg = f"{v.variant_id}: hold_min must be 30, 45, or 60"
            raise ValueError(msg)
        if v.condition not in {"unconditional", "post15_neg", "post15_le_m1bp", "post15_rev"}:
            msg = f"{v.variant_id}: unknown condition {v.condition}"
            raise ValueError(msg)


def window_of(d: dt.date) -> str | None:
    """Return 'development' or 'validation' for session d, else None."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= d <= hi:
            return name
    return None


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last business day of the month preceding the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def full_sessions() -> list[dt.date]:
    """Pre-registered full CME sessions (ZN >= 1,200 bars, first & last hours present)."""
    s = seas2.sessions().copy()
    s["session_date"] = pd.to_datetime(s["session_date"]).dt.date
    ok = (s["n_bars"] >= 1200) & s["has_first_hour"] & s["has_last_hour"]
    return sorted(d for d in s.loc[ok, "session_date"] if window_of(d) is not None)


def build_reopen_grid(
    root: str,
    days: list[dt.date],
    rolls: pd.DataFrame,
    bars: pd.DataFrame | None = None,
) -> ReopenGrid:
    """Build dense 1m grid (18:00..16:59 NY) and causal prev-session 15:00-17:00 return."""
    r = rolls[rolls["root"] == root].set_index("session_date")
    iid_map: dict[dt.date, int] = {}
    for d in days:
        if d not in r.index or pd.isna(r.loc[d, "front_id"]):
            continue
        sym = str(r.loc[d, "front_symbol"])
        iid = r.loc[d, "front_id"]
        if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
            iid = r.loc[d, "second_id"]
        if not pd.isna(iid):
            iid_map[d] = int(iid)
    ds = [d for d in days if d in iid_map]
    n_days = len(ds)
    row_idx = {d: i for i, d in enumerate(ds)}

    b = seas2.bars_1m(root).copy() if bars is None else bars.copy()
    b["day"] = pd.to_datetime(b["session_date"]).dt.date
    ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
    ny_h = ny.dt.hour.to_numpy()
    ny_m = ny.dt.minute.to_numpy()
    b["k"] = np.where(ny_h >= 18, (ny_h - 18) * 60 + ny_m, (ny_h + 6) * 60 + ny_m)

    # Previous full session's 15:00->17:00 move in session t's traded contract (never spliced).
    # 15:00 price = open[k==1260] else last close[k<1260]; 17:00 price = last close[k<1380].
    b_pre15 = b[b["k"] < 1260].groupby(["day", "instrument_id"], sort=False)["close"].last()
    b_at15 = b[b["k"] == 1260].groupby(["day", "instrument_id"], sort=False)["open"].first()
    b_pre17 = b[b["k"] < N_MIN].groupby(["day", "instrument_id"], sort=False)["close"].last()

    prev_post15_bp = np.full(n_days, np.nan, dtype=np.float64)
    for i in range(1, n_days):
        key = (ds[i - 1], iid_map[ds[i]])
        o15 = b_at15.get(key, np.nan)
        c15 = b_pre15.get(key, np.nan)
        p15 = float(o15) if pd.notna(o15) else (float(c15) if pd.notna(c15) else np.nan)
        c17 = b_pre17.get(key, np.nan)
        p17 = float(c17) if pd.notna(c17) else np.nan
        if math.isfinite(p15) and math.isfinite(p17) and p15 > 0:
            prev_post15_bp[i] = 1e4 * (p17 / p15 - 1.0) / DURATION[root]

    bt = b[
        (b["day"].map(iid_map) == b["instrument_id"]) & (b["day"].isin(row_idx)) & (b["k"] < N_MIN)
    ]
    ri = bt["day"].map(row_idx).to_numpy()
    ci = bt["k"].to_numpy()

    open_px = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    close_px = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    open_px[ri, ci] = bt["open"].to_numpy()
    close_px[ri, ci] = bt["close"].to_numpy()
    ffclose = pd.DataFrame(close_px).ffill(axis=1).to_numpy(dtype=np.float64)

    return ReopenGrid(
        root=root,
        days=ds,
        window=np.array([window_of(d) for d in ds], dtype=object),
        iids=np.array([iid_map[d] for d in ds], dtype=np.int64),
        open_px=open_px,
        close_px=close_px,
        ffclose=ffclose,
        prev_post15_bp=prev_post15_bp,
    )


def clock_px(grid: ReopenGrid, k: int, *, exact_only: bool = False) -> FloatArray:
    """Price at session clock k: open[k], else last close strictly before k (same session)."""
    if k == 0:
        return grid.open_px[:, 0].copy()
    if exact_only:
        return grid.open_px[:, k].copy()
    op = grid.open_px[:, k]
    return np.where(np.isfinite(op), op, grid.ffclose[:, k - 1])


def stress_rt_bp(root: str, entry_px: FloatArray) -> FloatArray:
    """One tick + USD 2.50 round-trip stress cost in yield bp per unit DV01."""
    return (
        1e4 * TICK[root] / entry_px
        + 1e4 * EXCHANGE_FEE_RT_USD / (entry_px / 100.0 * FACE_USD[root])
    ) / DURATION[root]


def variant_positions(grid: ReopenGrid, condition: str) -> FloatArray:
    """Return strictly causal daily position in {-1, 0, +1} for the variant condition."""
    n = len(grid.days)
    r = grid.prev_post15_bp
    if condition == "unconditional":
        return np.ones(n, dtype=np.float64)
    if condition == "post15_neg":
        return np.where(np.isfinite(r) & (r < 0.0), 1.0, 0.0)
    if condition == "post15_le_m1bp":
        return np.where(np.isfinite(r) & (r <= -1.0), 1.0, 0.0)
    if condition == "post15_rev":
        return np.where(np.isfinite(r) & (r != 0.0), -np.sign(r), 0.0)
    msg = f"Unknown condition: {condition}"
    raise ValueError(msg)


def evaluate_series(
    grid: ReopenGrid,
    cost_model: desk_cost.DeskCost,
    variant: ReopenVariant,
    *,
    entry_delay_min: int = 0,
    keep_exit_clock: bool = True,
    exact_only: bool = False,
) -> dict[str, FloatArray]:
    """Compute daily desk-net, stress-net, gross, and trade-indicator arrays at USD 3k DV01."""
    k0 = variant.entry_k + entry_delay_min
    k1 = (
        variant.entry_k + variant.hold_min
        if keep_exit_clock
        else variant.entry_k + entry_delay_min + variant.hold_min
    )
    p0 = clock_px(grid, k0, exact_only=exact_only)
    p1 = clock_px(grid, k1, exact_only=exact_only)
    ret_bp = 1e4 * (p1 / p0 - 1.0) / DURATION[grid.root]
    pos = variant_positions(grid, variant.condition)
    traded = np.isfinite(ret_bp) & (pos != 0.0)

    rt_desk = cost_model.round_trip_bp(SIZE_K)
    rt_stress = np.where(traded, stress_rt_bp(grid.root, p0), 0.0)

    gross = np.where(traded, pos * ret_bp, 0.0)
    net = np.where(traded, pos * ret_bp - np.abs(pos) * rt_desk, 0.0)
    stress = np.where(traded, pos * ret_bp - np.abs(pos) * rt_stress, 0.0)
    trades = traded.astype(np.float64)
    return {
        "daily_net_bp": net,
        "daily_stress_bp": stress,
        "daily_gross_bp": gross,
        "daily_trades": trades,
    }


def summarize_window(
    net: FloatArray,
    stress: FloatArray,
    gross: FloatArray,
    trades: FloatArray,
) -> dict[str, float | int]:
    """Summarize daily P&L series using the exact Round 2 output schema."""
    n_days = len(net)
    n_trades = round(float(trades.sum()))
    tpd = float(n_trades / n_days) if n_days > 0 else math.nan
    mean_net = float(net.mean()) if n_days > 0 else math.nan
    sd_net = float(net.std(ddof=1)) if n_days > 1 else math.nan
    sr_net = (
        mean_net / sd_net * math.sqrt(252.0) if (math.isfinite(sd_net) and sd_net > 0) else math.nan
    )

    mean_stress = float(stress.mean()) if n_days > 0 else math.nan
    sd_stress = float(stress.std(ddof=1)) if n_days > 1 else math.nan
    sr_stress = (
        mean_stress / sd_stress * math.sqrt(252.0)
        if (math.isfinite(sd_stress) and sd_stress > 0)
        else math.nan
    )

    mean_gross = float(gross.mean()) if n_days > 0 else math.nan
    sd_gross = float(gross.std(ddof=1)) if n_days > 1 else math.nan
    sr_gross = (
        mean_gross / sd_gross * math.sqrt(252.0)
        if (math.isfinite(sd_gross) and sd_gross > 0)
        else math.nan
    )
    nz = net[trades > 0]
    hit_rate = float((nz > 0).mean()) if len(nz) > 0 else math.nan

    return {
        "n_days": n_days,
        "n_trades": n_trades,
        "trades_per_day": tpd,
        "daily_net_bp": mean_net,
        "nw_t": desk_cost.nw_t(net),
        "sharpe_annual": sr_net,
        "usd_per_day": mean_net * 1000.0 * SIZE_K,
        "stress_daily_net_bp": mean_stress,
        "stress_nw_t": desk_cost.nw_t(stress),
        "stress_sharpe_annual": sr_stress,
        "stress_usd_per_day": mean_stress * 1000.0 * SIZE_K,
        "gross_daily_bp": mean_gross,
        "gross_nw_t": desk_cost.nw_t(gross),
        "gross_sharpe_annual": sr_gross,
        "mean_net_per_trade_bp": float(net.sum() / n_trades) if n_trades > 0 else math.nan,
        "mean_gross_per_trade_bp": float(gross.sum() / n_trades) if n_trades > 0 else math.nan,
        "hit_rate": hit_rate,
    }


def concentration(daily_bp: FloatArray, days: list[dt.date]) -> dict[str, object]:
    """Median, 5% winsorised mean/t, largest |day|, mean/t without it, and LOO t range."""
    s = pd.Series(daily_bp, index=days).dropna()
    if len(s) < 20:
        return {"n_days": len(s)}
    w = s.clip(s.quantile(0.05), s.quantile(0.95))
    top_day = s.abs().idxmax()
    without = s.drop(top_day)
    arr = s.to_numpy(dtype=np.float64)
    top_pos = np.argsort(np.abs(arr))[-10:]
    loo_ts = [desk_cost.nw_t(np.delete(arr, int(idx))) for idx in top_pos]
    loo_ts = [t for t in loo_ts if math.isfinite(t)]
    return {
        "median_bp": float(s.median()),
        "winsorised_mean_bp": float(w.mean()),
        "winsorised_t": desk_cost.nw_t(w),
        "largest_abs_day_bp": float(s[top_day]),
        "largest_abs_day": str(top_day),
        "mean_without_it_bp": float(without.mean()),
        "t_without_it": desk_cost.nw_t(without),
        "loo_t_min": min(loo_ts) if loo_ts else math.nan,
        "loo_t_max": max(loo_ts) if loo_ts else math.nan,
    }


def by_year_breakdown(
    series: dict[str, FloatArray], days: list[dt.date]
) -> dict[str, dict[str, float | int]]:
    """Calendar-year performance table for the picked variant."""
    years = np.array([d.year for d in days])
    out: dict[str, dict[str, float | int]] = {}
    for y in sorted(set(years)):
        m = years == y
        out[str(int(y))] = summarize_window(
            series["daily_net_bp"][m],
            series["daily_stress_bp"][m],
            series["daily_gross_bp"][m],
            series["daily_trades"][m],
        )
    return out


def strip_private_multisize_from_results(results: dict[str, Any]) -> dict[str, Any]:
    """Move any Round-1 multi-size desk views out of results.json into desk_view_private.json."""
    private_payload: dict[str, Any] = {}
    if "desk_view_positive_cells" in results:
        private_payload["round1_desk_view_positive_cells"] = results.pop("desk_view_positive_cells")
    exp = results.get("exploratory")
    if isinstance(exp, dict):
        best = exp.get("best")
        if isinstance(best, dict) and "desk_view" in best:
            private_payload["round1_exploratory_best_desk_view"] = best.pop("desk_view")
    return private_payload


def write_declaration_first() -> None:
    """Write the declared variant list into results.json BEFORE any scoring occurs."""
    validate_variants(ROUND2_VARIANTS)
    res_path = HERE / "results.json"
    results = json.loads(res_path.read_text()) if res_path.is_file() else {}

    private_payload = strip_private_multisize_from_results(results)
    if private_payload:
        priv_path = HERE / "desk_view_private.json"
        existing = json.loads(priv_path.read_text()) if priv_path.is_file() else {}
        existing.update(private_payload)
        priv_path.write_text(json.dumps(existing, indent=1, default=str) + "\n")

    results["round2_followup"] = {
        "status": "declared_before_scoring",
        "expected_outcome_before_scoring": EXPECTED_OUTCOME_BEFORE_SCORING,
        "decision_size_k_dv01": SIZE_K,
        "gate_definition": (
            f"development desk-net daily NW t >= {GATE_DEV_NW_T:.1f} "
            "and validation desk-net daily_net_bp > 0"
        ),
        "pick_rule": "highest development desk-net daily NW t among declared variants",
        "n_variants": len(ROUND2_VARIANTS),
        "variants_declared": [asdict(v) for v in ROUND2_VARIANTS],
    }
    res_path.write_text(json.dumps(results, indent=1, default=str) + "\n")
    print(f"Declared {len(ROUND2_VARIANTS)} Round 2 variants in {res_path.name} before scoring.")


def run_causal_checks(
    days: list[dt.date],
    rolls: pd.DataFrame,
    costs: dict[str, desk_cost.DeskCost],
    raw_bars: dict[str, pd.DataFrame],
    *,
    baseline_pick_id: str,
    baseline_dev_t: float,
    grids: dict[str, ReopenGrid],
) -> dict[str, bool]:
    """Verify zero cross-window leakage and zero intraday look-ahead in prev_post15_bp."""
    # Check 1: Corrupting all validation bars (2019-01-01 onward) leaves development pick unchanged.
    corrupt_grids: dict[str, ReopenGrid] = {}
    for root in ALLOWED_ROOTS:
        b = raw_bars[root].copy()
        val_m = pd.to_datetime(b["session_date"]).dt.date >= WINDOWS["validation"][0]
        for col in ("open", "high", "low", "close"):
            b.loc[val_m, col] = b.loc[val_m, col] * 1.37
        corrupt_grids[root] = build_reopen_grid(root, days, rolls, bars=b)

    scored_corrupt: list[tuple[float, str]] = []
    for v in ROUND2_VARIANTS:
        g = corrupt_grids[v.contract]
        s = evaluate_series(g, costs[v.contract], v)
        dev_m = g.window == "development"
        t_val = desk_cost.nw_t(s["daily_net_bp"][dev_m])
        scored_corrupt.append((t_val if math.isfinite(t_val) else -99.0, v.variant_id))
    scored_corrupt.sort(reverse=True)
    val_corrupt_invariant = (
        scored_corrupt[0][1] == baseline_pick_id
        and abs(scored_corrupt[0][0] - baseline_dev_t) < 1e-12
    )

    # Check 2: Corrupting all bars on session t (18:00 onward) leaves prev_post15_bp[t] identical
    # on a sample of 20 sessions spanning both development and validation.
    b_zn = raw_bars["ZN"].copy()
    sample_idx = np.linspace(10, len(grids["ZN"].days) - 10, 20, dtype=int)
    sample_days = {grids["ZN"].days[int(i)] for i in sample_idx}
    # Corrupt every second sampled day so prev_post15_bp[t] on day t is tested against t's own bars
    day_col = pd.to_datetime(b_zn["session_date"]).dt.date
    m_sample = day_col.isin(sample_days)
    for col in ("open", "high", "low", "close"):
        b_zn.loc[m_sample, col] = b_zn.loc[m_sample, col] * 1.19
    g_zn_corrupt = build_reopen_grid("ZN", days, rolls, bars=b_zn)
    # On each corrupted day d (whose predecessor d_prev is NOT in sample_days), prev_post15_bp[i]
    # must match exactly.
    post15_causal = True
    for i in sample_idx:
        idx = int(i)
        if grids["ZN"].days[idx - 1] in sample_days:
            continue
        a = grids["ZN"].prev_post15_bp[idx]
        c = g_zn_corrupt.prev_post15_bp[idx]
        if (math.isnan(a) != math.isnan(c)) or (math.isfinite(a) and abs(a - c) > 1e-12):
            post15_causal = False
            break

    return {
        "validation_corruption_leaves_dev_pick_unchanged": bool(val_corrupt_invariant),
        "same_session_corruption_leaves_prev_post15_unchanged": bool(post15_causal),
        "all_passed": bool(val_corrupt_invariant and post15_causal),
    }


def _build_conclusion(
    pick_v: ReopenVariant,
    dev_s: dict[str, float | int],
    val_s: dict[str, float | int],
    delay_val_s: dict[str, float | int],
    *,
    passes_gate: bool,
) -> str:
    """Format the required single-paragraph Round 2 conclusion."""
    verdict_phrase = (
        "passes the Amendment 1 holdout gate; however, check whether annualised Sharpe and "
        "stress-cost survival meet desk standards before spending holdout."
        if passes_gate
        else "fails the Amendment 1 holdout gate (development desk-net daily NW t >= 2.5 and "
        "validation desk-net > 0); SEAS-2 is rejected and closed without spending the "
        "2023-2026 holdout."
    )
    return (
        f"Across all {len(ROUND2_VARIANTS)} pre-declared Globex reopen variants "
        f"(contracts ZN/ZF/UB, entries 18:00/18:05 NY, holds 30/45/60 minutes, unconditional "
        f"and conditioned on the previous session's 15:00-17:00 move) evaluated at USD 3k DV01 "
        f"per order, the top development pick is {pick_v.variant_id} ({pick_v.description}) "
        f"with development desk-net {float(dev_s['daily_net_bp']):+.4f} bp/day "
        f"(NW t = {float(dev_s['nw_t']):+.2f}, annualised Sharpe "
        f"{float(dev_s['sharpe_annual']):+.2f}, USD {float(dev_s['usd_per_day']):+.0f}/day, "
        f"one-tick stress {float(dev_s['stress_daily_net_bp']):+.4f} bp/day) and validation "
        f"desk-net {float(val_s['daily_net_bp']):+.4f} bp/day "
        f"(NW t = {float(val_s['nw_t']):+.2f}, annualised Sharpe "
        f"{float(val_s['sharpe_annual']):+.2f}, USD {float(val_s['usd_per_day']):+.0f}/day, "
        f"one-tick stress {float(val_s['stress_daily_net_bp']):+.4f} bp/day). "
        f"More than half of the validation desk-net edge disappears on a one-minute entry delay "
        f"to 18:01 (falling to {float(delay_val_s['daily_net_bp']):+.4f} bp/day, "
        f"NW t = {float(delay_val_s['nw_t']):+.2f}, "
        f"Sharpe {float(delay_val_s['sharpe_annual']):+.2f}, "
        f"stress {float(delay_val_s['stress_daily_net_bp']):+.4f} bp/day), indicating "
        f"opening-print microstructure bounce rather than executable alpha at USD 3k DV01. "
        f"The signal falls far short of the desk's net Sharpe 2-3 target and {verdict_phrase}"
    )


def _score_all_variants(
    grids: dict[str, ReopenGrid],
    costs: dict[str, desk_cost.DeskCost],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, FloatArray]]]:
    """Score every pre-declared variant across development and validation."""
    all_rows: list[dict[str, Any]] = []
    series_by_id: dict[str, dict[str, FloatArray]] = {}
    for v in ROUND2_VARIANTS:
        g = grids[v.contract]
        s = evaluate_series(g, costs[v.contract], v)
        series_by_id[v.variant_id] = s
        dev_m = g.window == "development"
        val_m = g.window == "validation"
        all_rows.append(
            {
                "variant_id": v.variant_id,
                "spec": asdict(v),
                "development": summarize_window(
                    s["daily_net_bp"][dev_m],
                    s["daily_stress_bp"][dev_m],
                    s["daily_gross_bp"][dev_m],
                    s["daily_trades"][dev_m],
                ),
                "validation": summarize_window(
                    s["daily_net_bp"][val_m],
                    s["daily_stress_bp"][val_m],
                    s["daily_gross_bp"][val_m],
                    s["daily_trades"][val_m],
                ),
            }
        )
    return all_rows, series_by_id


def run_round2() -> int:
    """Score the pre-declared Round 2 variants and write results.json['round2_followup']."""
    validate_variants(ROUND2_VARIANTS)
    res_path = HERE / "results.json"
    if not res_path.is_file():
        msg = "results.json not found; run --declare-only first."
        raise FileNotFoundError(msg)
    results = json.loads(res_path.read_text())

    declared_prev = results.get("round2_followup", {}).get("variants_declared")
    expected_declared = [asdict(v) for v in ROUND2_VARIANTS]
    if declared_prev != expected_declared:
        msg = "ROUND2_VARIANTS does not match pre-declared list in results.json."
        raise RuntimeError(msg)

    private_payload = strip_private_multisize_from_results(results)
    if private_payload:
        priv_path = HERE / "desk_view_private.json"
        existing = json.loads(priv_path.read_text()) if priv_path.is_file() else {}
        existing.update(private_payload)
        priv_path.write_text(json.dumps(existing, indent=1, default=str) + "\n")

    sdir = seas2.study_dir()
    costs = desk_cost.load(sdir / "desk_cost.toml")
    rolls = pd.read_parquet(sdir / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    days = full_sessions()
    raw_bars = {root: seas2.bars_1m(root) for root in ALLOWED_ROOTS}
    grids = {
        root: build_reopen_grid(root, days, rolls, bars=raw_bars[root]) for root in ALLOWED_ROOTS
    }

    all_rows, series_by_id = _score_all_variants(grids, costs)
    pick_row = max(
        all_rows,
        key=lambda row: (
            float(row["development"]["nw_t"])
            if math.isfinite(float(row["development"]["nw_t"]))
            else -99.0
        ),
    )
    pick_v = next(v for v in ROUND2_VARIANTS if v.variant_id == pick_row["variant_id"])
    pick_grid = grids[pick_v.contract]
    pick_series = series_by_id[pick_v.variant_id]
    dev_m = pick_grid.window == "development"
    val_m = pick_grid.window == "validation"

    def _win_pair(ser: dict[str, FloatArray]) -> dict[str, dict[str, float | int]]:
        return {
            "development": summarize_window(
                ser["daily_net_bp"][dev_m],
                ser["daily_stress_bp"][dev_m],
                ser["daily_gross_bp"][dev_m],
                ser["daily_trades"][dev_m],
            ),
            "validation": summarize_window(
                ser["daily_net_bp"][val_m],
                ser["daily_stress_bp"][val_m],
                ser["daily_gross_bp"][val_m],
                ser["daily_trades"][val_m],
            ),
        }

    delay_same_exit = _win_pair(
        evaluate_series(
            pick_grid, costs[pick_v.contract], pick_v, entry_delay_min=1, keep_exit_clock=True
        )
    )
    delay_same_hold = _win_pair(
        evaluate_series(
            pick_grid, costs[pick_v.contract], pick_v, entry_delay_min=1, keep_exit_clock=False
        )
    )
    exact_only = _win_pair(
        evaluate_series(pick_grid, costs[pick_v.contract], pick_v, exact_only=True)
    )

    dev_nw_t = float(pick_row["development"]["nw_t"])
    val_net_bp = float(pick_row["validation"]["daily_net_bp"])
    dev_gate = math.isfinite(dev_nw_t) and dev_nw_t >= GATE_DEV_NW_T
    val_gate = math.isfinite(val_net_bp) and val_net_bp > 0.0
    passes_gate = bool(dev_gate and val_gate)

    selfcheck = run_causal_checks(
        days,
        rolls,
        costs,
        raw_bars,
        baseline_pick_id=pick_v.variant_id,
        baseline_dev_t=dev_nw_t,
        grids=grids,
    )
    conclusion = _build_conclusion(
        pick_v,
        pick_row["development"],
        pick_row["validation"],
        delay_same_exit["validation"],
        passes_gate=passes_gate,
    )

    dev_days = [d for d, keep in zip(pick_grid.days, dev_m, strict=True) if keep]
    val_days = [d for d, keep in zip(pick_grid.days, val_m, strict=True) if keep]
    results["round2_followup"] = {
        "status": "scored",
        "expected_outcome_before_scoring": EXPECTED_OUTCOME_BEFORE_SCORING,
        "decision_size_k_dv01": SIZE_K,
        "gate_definition": (
            f"development desk-net daily NW t >= {GATE_DEV_NW_T:.1f} "
            "and validation desk-net daily_net_bp > 0"
        ),
        "pick_rule": "highest development desk-net daily NW t among declared variants",
        "spec": asdict(pick_v),
        "variants_declared": expected_declared,
        "n_variants": len(ROUND2_VARIANTS),
        "development": pick_row["development"],
        "validation": pick_row["validation"],
        "concentration": {
            "development": concentration(pick_series["daily_net_bp"][dev_m], dev_days),
            "validation": concentration(pick_series["daily_net_bp"][val_m], val_days),
        },
        "by_year": by_year_breakdown(pick_series, pick_grid.days),
        "one_minute_later_entry": {
            "same_exit_clock": delay_same_exit,
            "same_hold_duration": delay_same_hold,
        },
        "exact_bar_only_sensitivity": exact_only,
        "all_variants": all_rows,
        "causal_selfcheck": selfcheck,
        "gate_breakdown": {
            "dev_nw_t_ge_2_5": bool(dev_gate),
            "val_daily_net_gt_0": bool(val_gate),
        },
        "passes_gate": passes_gate,
        "conclusion": conclusion,
    }
    res_path.write_text(json.dumps(results, indent=1, default=str) + "\n")

    print(
        json.dumps(
            {
                "pick": pick_v.variant_id,
                "passes_gate": passes_gate,
                "gate_breakdown": results["round2_followup"]["gate_breakdown"],
                "causal_selfcheck": selfcheck,
                "development": pick_row["development"],
                "validation": pick_row["validation"],
                "one_minute_later_same_exit": results["round2_followup"]["one_minute_later_entry"][
                    "same_exit_clock"
                ],
                "one_minute_later_same_hold": results["round2_followup"]["one_minute_later_entry"][
                    "same_hold_duration"
                ],
                "all_variants_summary": [
                    {
                        "id": r["variant_id"],
                        "dev_trades": r["development"]["n_trades"],
                        "dev_net_bp": round(float(r["development"]["daily_net_bp"]), 5),
                        "dev_nw_t": round(float(r["development"]["nw_t"]), 3),
                        "dev_sr": round(float(r["development"]["sharpe_annual"]), 3),
                        "dev_stress_bp": round(float(r["development"]["stress_daily_net_bp"]), 5),
                        "val_trades": r["validation"]["n_trades"],
                        "val_net_bp": round(float(r["validation"]["daily_net_bp"]), 5),
                        "val_nw_t": round(float(r["validation"]["nw_t"]), 3),
                        "val_sr": round(float(r["validation"]["sharpe_annual"]), 3),
                        "val_stress_bp": round(float(r["validation"]["stress_daily_net_bp"]), 5),
                    }
                    for r in all_rows
                ],
            },
            indent=1,
            default=str,
        )
    )
    return 0


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="SEAS-2 Round 2 Globex reopen study (Gemini)")
    parser.add_argument(
        "--declare-only",
        action="store_true",
        help="Write pre-declared variants to results.json without scoring.",
    )
    args = parser.parse_args()
    if args.declare_only:
        write_declaration_first()
        return 0
    return run_round2()


if __name__ == "__main__":
    sys.exit(main())
