#!/usr/bin/env python3
"""Execution-research markout, TCA, validation, and alpha-survival toolkit.

Library functions and CLI subcommands for limit-order-book execution research
(futures, cash bonds, and equities):

  validate   Audit fill and quote tables before computing any execution metrics.
  markout    Compute causal multi-horizon markouts and adverse selection from fills & quotes.
  tca        Compute effective spread, realized spread, adverse selection, and fee summary.
  survival   Evaluate whether a signal's gross alpha survives realistic and stress execution.
  report     Run validate -> markout -> tca (and optional survival) and write report.md + JSON.

Sign convention (strictly enforced across all outputs):
  - side: +1 = BUY, -1 = SELL.
  - cost / slippage / effective_cost / realized_cost / adverse_selection: > 0 means WORSE execution.
  - spread_capture / mid_markout / fill_markout: > 0 means FAVORABLE to the filled position.
  - Exact identity at every horizon h:
      effective_cost = realized_cost(h) + mid_markout(h)
      fill_markout(h) = spread_capture + mid_markout(h) = -realized_cost(h)
      adverse_selection(h) = -mid_markout(h)

Units (--unit):
  - bps:      1e4 * signed_diff / ref_price (default for equities / general)
  - ticks:    signed_diff / tick_size (primary for CME Treasury futures)
  - bp_yield: signed_diff / dv01_per_price_unit (for cash bonds and DV01-normalized futures)

Dependencies: Python 3.11+, numpy, pandas, scipy only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_QUOTE_COLS = ("ts", "bid_px", "ask_px")
REQUIRED_FILL_COLS = ("ts", "side", "qty", "fill_px")
VALID_UNITS = ("bps", "ticks", "bp_yield")
SIDE_MAP: dict[str, int] = {"b": 1, "buy": 1, "1": 1, "+1": 1, "s": -1, "sell": -1, "-1": -1}


@dataclass(frozen=True)
class AuditIssue:
    """Single data-quality issue detected during execution audit."""

    check: str
    severity: str
    detail: str
    count: int


def read_table(path: str | Path) -> pd.DataFrame:
    """Read a CSV or Parquet table from disk."""
    p = Path(path)
    if p.suffix.lower() in (".parquet", ".pq"):
        return pd.read_parquet(p)
    return pd.read_csv(p)


def _jsonable(obj: Any) -> Any:
    """Convert numpy/pandas objects to finite JSON-serializable values."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        return None if not math.isfinite(val) else round(val, 10)
    if isinstance(obj, (np.integer, np.bool_)):
        return obj.item()
    return obj.isoformat() if isinstance(obj, (pd.Timestamp, datetime)) else obj


def write_json(obj: Any, path: str | Path) -> None:
    """Write an object as formatted JSON with non-finite floats mapped to null."""
    Path(path).write_text(json.dumps(_jsonable(obj), indent=2) + "\n", encoding="utf-8")


def parse_utc(series: pd.Series) -> pd.Series:
    """Parse timestamps as tz-aware UTC nanosecond pd.Timestamp series."""
    parsed = pd.to_datetime(series, utc=True, format="mixed", errors="coerce")
    return parsed.dt.as_unit("ns")


def normalize_side(series: pd.Series) -> pd.Series:
    """Normalize buy/sell side indicators to integer +1/-1 (NaN if invalid)."""
    out = np.full(len(series), np.nan, dtype=float)
    for idx, val in enumerate(series.tolist()):
        if pd.isna(val):
            continue
        if isinstance(val, (int, np.integer, float, np.floating)):
            if float(val) == 1.0:
                out[idx] = 1.0
            elif float(val) == -1.0:
                out[idx] = -1.0
            continue
        mapped = SIDE_MAP.get(str(val).strip().lower())
        if mapped is not None:
            out[idx] = float(mapped)
    return pd.Series(out, index=series.index, dtype=float)


def _scale_price_diff(
    diff: np.ndarray,
    ref_price: np.ndarray,
    unit: str,
    tick_size: float | None,
    dv01_per_price_unit: float | None,
) -> np.ndarray:
    """Convert raw price differences into the requested unit."""
    if unit == "bps":
        return 1e4 * diff / ref_price
    if unit == "ticks":
        if tick_size is None or tick_size <= 0:
            raise ValueError("tick_size > 0 is required when unit='ticks'")
        return diff / tick_size
    if unit == "bp_yield":
        if dv01_per_price_unit is None or dv01_per_price_unit <= 0:
            raise ValueError("dv01_per_price_unit > 0 is required when unit='bp_yield'")
        return diff / dv01_per_price_unit
    raise ValueError(f"Unsupported unit {unit!r}; expected one of {VALID_UNITS}")


def newey_west_mean_se(values: np.ndarray, lags: int = 5) -> tuple[float, float, float]:
    """Return (mean, Newey-West SE, Newey-West t-stat) for a 1-D finite array."""
    x = values[np.isfinite(values)]
    n = len(x)
    if n == 0:
        return math.nan, math.nan, math.nan
    mu = float(np.mean(x))
    if n < 2:
        return mu, math.nan, math.nan
    xc = x - mu
    max_lag = min(max(int(lags), 0), n - 1)
    gamma0 = float(np.dot(xc, xc) / n)
    lrv = gamma0
    for lag in range(1, max_lag + 1):
        weight = 1.0 - lag / (max_lag + 1.0)
        gamma_k = float(np.dot(xc[lag:], xc[:-lag]) / n)
        lrv += 2.0 * weight * gamma_k
    se = math.sqrt(max(lrv, 0.0) / n)
    t_stat = mu / se if se > 0 else math.nan
    return mu, se, t_stat


def _check_quote_table(quotes: pd.DataFrame) -> tuple[list[AuditIssue], pd.DataFrame]:
    """Validate quote table columns, timestamps, ordering, and BBO integrity."""
    issues: list[AuditIssue] = []
    missing = [c for c in REQUIRED_QUOTE_COLS if c not in quotes.columns]
    if missing:
        issues.append(
            AuditIssue("missing_quote_columns", "block", f"missing {missing}", len(missing))
        )
        return issues, quotes.copy()

    q = quotes.copy()
    q["ts"] = parse_utc(q["ts"])
    bad_ts = int(q["ts"].isna().sum())
    if bad_ts:
        issues.append(
            AuditIssue("unparseable_quote_ts", "block", "invalid quote timestamps", bad_ts)
        )

    group_cols = [c for c in ("instrument", "contract") if c in q.columns]
    if group_cols:
        gkey: str | list[str] = group_cols[0] if len(group_cols) == 1 else group_cols
        groups = list(q.groupby(gkey, sort=False))
    else:
        groups = [(None, q)]
    backward = sum(int((g["ts"].diff().dt.total_seconds() < 0).sum()) for _, g in groups)
    if backward:
        issues.append(
            AuditIssue("backward_quote_ts", "block", "quote timestamps go backwards", backward)
        )

    bid = pd.to_numeric(q["bid_px"], errors="coerce")
    ask = pd.to_numeric(q["ask_px"], errors="coerce")
    nonpos = int(((bid <= 0) | (ask <= 0) | bid.isna() | ask.isna()).sum())
    if nonpos:
        issues.append(
            AuditIssue("nonpositive_quote_px", "block", "non-positive or NaN quote price", nonpos)
        )

    crossed = int((bid > ask).sum())
    if crossed:
        issues.append(AuditIssue("crossed_quotes", "block", "bid_px > ask_px", crossed))
    locked = int((bid == ask).sum())
    if locked:
        issues.append(AuditIssue("locked_quotes", "warn", "bid_px == ask_px", locked))

    return issues, q


def _check_fill_table(
    fills: pd.DataFrame,
    quotes: pd.DataFrame,
    max_quote_age_s: float,
) -> list[AuditIssue]:
    """Validate fill columns, sides, quantities, IDs, and causal quote coverage."""
    issues: list[AuditIssue] = []
    missing = [c for c in REQUIRED_FILL_COLS if c not in fills.columns]
    if missing:
        issues.append(
            AuditIssue("missing_fill_columns", "block", f"missing {missing}", len(missing))
        )
        return issues

    f = fills.copy()
    f["ts"] = parse_utc(f["ts"])
    bad_ts = int(f["ts"].isna().sum())
    if bad_ts:
        issues.append(AuditIssue("unparseable_fill_ts", "block", "invalid fill timestamps", bad_ts))

    side_norm = normalize_side(f["side"])
    bad_side = int(side_norm.isna().sum())
    if bad_side:
        issues.append(
            AuditIssue("invalid_fill_side", "block", "side must be +1/-1 or buy/sell", bad_side)
        )

    qty = pd.to_numeric(f["qty"], errors="coerce")
    px = pd.to_numeric(f["fill_px"], errors="coerce")
    bad_qty = int(((qty <= 0) | qty.isna()).sum())
    bad_px = int(((px <= 0) | px.isna()).sum())
    if bad_qty:
        issues.append(AuditIssue("nonpositive_fill_qty", "block", "qty <= 0 or NaN", bad_qty))
    if bad_px:
        issues.append(AuditIssue("nonpositive_fill_px", "block", "fill_px <= 0 or NaN", bad_px))

    if "fill_id" in f.columns:
        dups = int(f["fill_id"].duplicated().sum())
        if dups:
            issues.append(AuditIssue("duplicate_fill_id", "block", "duplicate fill_id rows", dups))

    if "ts" in quotes.columns and quotes["ts"].notna().any() and f["ts"].notna().any():
        issues.extend(_check_fill_quote_alignment(f, quotes, max_quote_age_s))
    return issues


def _check_fill_quote_alignment(
    fills: pd.DataFrame,
    quotes: pd.DataFrame,
    max_quote_age_s: float,
) -> list[AuditIssue]:
    """Check causal quote availability, staleness, and BBO sanity for fills."""
    issues: list[AuditIssue] = []
    valid_q = quotes.dropna(subset=["ts", "bid_px", "ask_px"]).sort_values("ts")
    valid_f = fills.dropna(subset=["ts", "fill_px"]).sort_values("ts")
    if valid_q.empty or valid_f.empty:
        return issues

    by_cols = [
        c for c in ("instrument", "contract") if c in valid_f.columns and c in valid_q.columns
    ]
    merged = pd.merge_asof(
        valid_f,
        valid_q[[*by_cols, "ts", "bid_px", "ask_px"]].rename(columns={"ts": "quote_ts"}),
        left_on="ts",
        right_on="quote_ts",
        by=by_cols or None,
        direction="backward",
    )
    uncovered = int(merged["quote_ts"].isna().sum())
    if uncovered:
        issues.append(
            AuditIssue("fills_before_first_quote", "block", "fills have no prior quote", uncovered)
        )

    matched = merged.dropna(subset=["quote_ts"])
    if matched.empty:
        return issues

    age_s = (matched["ts"] - matched["quote_ts"]).dt.total_seconds()
    stale = int((age_s > max_quote_age_s).sum())
    if stale:
        issues.append(
            AuditIssue(
                "stale_quote_at_fill",
                "warn",
                f"prevailing quote older than {max_quote_age_s:g}s",
                stale,
            )
        )

    spread = (matched["ask_px"] - matched["bid_px"]).clip(lower=0.0)
    tol = np.maximum(2.0 * spread, 1e-9)
    outside = int(
        (
            (matched["fill_px"] < matched["bid_px"] - tol)
            | (matched["fill_px"] > matched["ask_px"] + tol)
        ).sum()
    )
    if outside:
        issues.append(
            AuditIssue(
                "fill_outside_bbo_band",
                "warn",
                "fill_px outside [bid - 2*spread, ask + 2*spread]",
                outside,
            )
        )
    return issues


def validate_execution_data(
    fills: pd.DataFrame,
    quotes: pd.DataFrame,
    max_quote_age_s: float = 60.0,
) -> dict[str, Any]:
    """Audit fill and quote tables; any 'block' issue must be resolved before TCA."""
    q_issues, q_parsed = _check_quote_table(quotes)
    f_issues = _check_fill_table(fills, q_parsed, max_quote_age_s)
    issues = [*q_issues, *f_issues]
    blocking = sum(1 for item in issues if item.severity == "block")
    return {
        "n_fills": len(fills),
        "n_quotes": len(quotes),
        "blocking": blocking,
        "ok": blocking == 0,
        "issues": [asdict(item) for item in issues],
    }


def _infer_liquidity_flag(
    fill_px: np.ndarray,
    side: np.ndarray,
    bid_px: np.ndarray,
    ask_px: np.ndarray,
    existing: pd.Series | None,
) -> np.ndarray:
    """Use explicit liquidity_flag when present; otherwise infer from BBO at fill time."""
    if existing is not None and existing.notna().all():
        return existing.astype(str).str.strip().str.lower().to_numpy()
    flags = np.full(len(fill_px), "mid", dtype=object)
    eps = 1e-12
    passive_mask = ((side > 0) & (fill_px <= bid_px + eps)) | (
        (side < 0) & (fill_px >= ask_px - eps)
    )
    aggr_mask = ((side > 0) & (fill_px >= ask_px - eps)) | ((side < 0) & (fill_px <= bid_px + eps))
    flags[passive_mask] = "passive"
    flags[aggr_mask] = "aggressive"
    if existing is not None:
        has_val = existing.notna().to_numpy()
        flags[has_val] = existing.astype(str).str.strip().str.lower().to_numpy()[has_val]
    return flags


def _assign_session_id(quotes: pd.DataFrame, by_cols: list[str], session_gap_s: float) -> pd.Series:
    """Assign monotonically increasing session IDs separated by gaps > session_gap_s."""
    if not by_cols:
        gaps = quotes["ts"].diff().dt.total_seconds().fillna(0.0) > session_gap_s
        return gaps.cumsum().astype(int)
    group_key: str | list[str] = by_cols[0] if len(by_cols) == 1 else by_cols
    session_ids = pd.Series(0, index=quotes.index, dtype=int)
    for idx in quotes.groupby(group_key, sort=False).groups.values():
        g_ts = quotes.loc[idx, "ts"]
        session_ids.loc[idx] = (g_ts.diff().dt.total_seconds().fillna(0.0) > session_gap_s).cumsum()
    return session_ids


def _horizon_label(h_sec: float) -> str:
    """Format a horizon in seconds into a stable column-safe label."""
    if h_sec < 1.0:
        return f"{round(h_sec * 1000)}ms"
    if float(h_sec).is_integer():
        return f"{int(h_sec)}s"
    return f"{h_sec:g}s"


def _attach_future_mids(
    aligned: pd.DataFrame,
    quotes: pd.DataFrame,
    by_cols: list[str],
    horizons_s: Sequence[float],
    max_quote_age_s: float,
) -> pd.DataFrame:
    """Attach causal mid prices at t_fill + h without crossing session or end-of-book boundaries."""
    out = aligned.copy()
    q_sub = quotes[[*by_cols, "ts", "mid_px", "session_id"]].rename(
        columns={"ts": "fut_q_ts", "mid_px": "fut_mid", "session_id": "fut_session"}
    )
    end_ts_map = quotes.groupby(by_cols)["ts"].max() if by_cols else quotes["ts"].max()
    for h_sec in horizons_s:
        lbl = _horizon_label(h_sec)
        target_col = f"_target_ts_{lbl}"
        out[target_col] = out["ts"] + pd.to_timedelta(h_sec, unit="s")
        # Sort by target_ts for merge_asof while keeping original row index
        tmp = out[[*by_cols, target_col, "session_id"]].copy()
        tmp["_orig_idx"] = out.index
        tmp_sorted = tmp.sort_values(target_col)
        matched = (
            pd.merge_asof(
                tmp_sorted,
                q_sub.sort_values("fut_q_ts"),
                left_on=target_col,
                right_on="fut_q_ts",
                by=by_cols or None,
                direction="backward",
            )
            .set_index("_orig_idx")
            .loc[out.index]
        )

        if by_cols:
            max_ts = (
                out[by_cols]
                .merge(end_ts_map.rename("_max_ts").reset_index(), on=by_cols, how="left")[
                    "_max_ts"
                ]
                .to_numpy()
            )
        else:
            max_ts = np.full(len(out), end_ts_map)

        in_range = out[target_col].to_numpy() <= max_ts
        same_session = (matched["fut_session"] == out["session_id"]).to_numpy()
        fresh = (
            (out[target_col] - matched["fut_q_ts"]).dt.total_seconds() <= max_quote_age_s
        ).to_numpy()
        valid = in_range & same_session & fresh & matched["fut_mid"].notna().to_numpy()
        out[f"mid_t_{lbl}"] = np.where(valid, matched["fut_mid"].to_numpy(dtype=float), np.nan)
        out = out.drop(columns=[target_col])
    return out


def compute_markouts(
    fills: pd.DataFrame,
    quotes: pd.DataFrame,
    *,
    horizons_s: Sequence[float] = (0.1, 1.0, 5.0, 30.0, 60.0),
    unit: str = "bps",
    tick_size: float | None = None,
    dv01_per_price_unit: float | None = None,
    max_quote_age_s: float = 60.0,
    session_gap_s: float = 1800.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compute per-fill and aggregated causal markout curves and TCA metrics."""
    audit = validate_execution_data(fills, quotes, max_quote_age_s=max_quote_age_s)
    if not audit["ok"]:
        raise ValueError(f"Execution data failed audit: {audit['issues']}")

    q = quotes.copy()
    q["ts"] = parse_utc(q["ts"])
    q["bid_px"] = pd.to_numeric(q["bid_px"]).astype(float)
    q["ask_px"] = pd.to_numeric(q["ask_px"]).astype(float)
    q["mid_px"] = 0.5 * (q["bid_px"] + q["ask_px"])
    by_cols = [c for c in ("instrument", "contract") if c in fills.columns and c in q.columns]
    q = q.sort_values([*by_cols, "ts"]).reset_index(drop=True)
    q["session_id"] = _assign_session_id(q, by_cols, session_gap_s)

    f = fills.copy()
    f["ts"] = parse_utc(f["ts"])
    f["side_sign"] = normalize_side(f["side"])
    f["qty"] = pd.to_numeric(f["qty"]).astype(float)
    f["fill_px"] = pd.to_numeric(f["fill_px"]).astype(float)
    f["fee_unit"] = pd.to_numeric(f["fee"]).astype(float) if "fee" in f.columns else 0.0
    f["_orig_order"] = np.arange(len(f))
    f_sorted = f.sort_values("ts")

    aligned = (
        pd.merge_asof(
            f_sorted,
            q[[*by_cols, "ts", "bid_px", "ask_px", "mid_px", "session_id"]].rename(
                columns={"ts": "quote_ts"}
            ),
            left_on="ts",
            right_on="quote_ts",
            by=by_cols or None,
            direction="backward",
        )
        .sort_values("_orig_order")
        .drop(columns=["_orig_order"])
        .reset_index(drop=True)
    )

    aligned["liquidity_flag"] = _infer_liquidity_flag(
        aligned["fill_px"].to_numpy(),
        aligned["side_sign"].to_numpy(),
        aligned["bid_px"].to_numpy(),
        aligned["ask_px"].to_numpy(),
        aligned["liquidity_flag"] if "liquidity_flag" in aligned.columns else None,
    )

    mid0 = aligned["mid_px"].to_numpy(dtype=float)
    side = aligned["side_sign"].to_numpy(dtype=float)
    fill_px = aligned["fill_px"].to_numpy(dtype=float)
    half_spread_raw = 0.5 * (
        aligned["ask_px"].to_numpy(dtype=float) - aligned["bid_px"].to_numpy(dtype=float)
    )

    aligned["quoted_half_spread"] = _scale_price_diff(
        half_spread_raw, mid0, unit, tick_size, dv01_per_price_unit
    )
    aligned["effective_cost"] = _scale_price_diff(
        side * (fill_px - mid0), mid0, unit, tick_size, dv01_per_price_unit
    )
    aligned["spread_capture"] = -aligned["effective_cost"]
    aligned["fee_cost"] = _scale_price_diff(
        aligned["fee_unit"].to_numpy(dtype=float), mid0, unit, tick_size, dv01_per_price_unit
    )
    aligned["total_effective_cost"] = aligned["effective_cost"] + aligned["fee_cost"]

    aligned = _attach_future_mids(aligned, q, by_cols, horizons_s, max_quote_age_s)
    for h_sec in horizons_s:
        lbl = _horizon_label(h_sec)
        fut_mid = aligned[f"mid_t_{lbl}"].to_numpy(dtype=float)
        mid_move = _scale_price_diff(
            side * (fut_mid - mid0), mid0, unit, tick_size, dv01_per_price_unit
        )
        fill_mo = _scale_price_diff(
            side * (fut_mid - fill_px), mid0, unit, tick_size, dv01_per_price_unit
        )
        aligned[f"mid_markout_{lbl}"] = mid_move
        aligned[f"adverse_selection_{lbl}"] = -mid_move
        aligned[f"fill_markout_{lbl}"] = fill_mo
        aligned[f"realized_cost_{lbl}"] = -fill_mo
        aligned[f"net_fill_markout_{lbl}"] = fill_mo - aligned["fee_cost"].to_numpy(dtype=float)

    summary = summarize_markouts(aligned, horizons_s=horizons_s, unit=unit)
    return aligned, summary


def _weighted_mean(values: np.ndarray, weights: np.ndarray) -> float:
    """Compute weight-normalized mean over finite entries."""
    mask = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    if not mask.any():
        return math.nan
    return float(np.sum(values[mask] * weights[mask]) / np.sum(weights[mask]))


def _summarize_slice(
    df: pd.DataFrame,
    horizons_s: Sequence[float],
    nw_lags: int = 5,
) -> dict[str, Any]:
    """Summarize TCA and markout curve for one subset of fills."""
    w = df["qty"].to_numpy(dtype=float)
    qhs = _weighted_mean(df["quoted_half_spread"].to_numpy(dtype=float), w)
    eff = _weighted_mean(df["effective_cost"].to_numpy(dtype=float), w)
    fee = _weighted_mean(df["fee_cost"].to_numpy(dtype=float), w)
    eq_ratio = eff / qhs if (math.isfinite(qhs) and qhs > 0) else math.nan

    curve: list[dict[str, Any]] = []
    for h_sec in horizons_s:
        lbl = _horizon_label(h_sec)
        mm_arr = df[f"mid_markout_{lbl}"].to_numpy(dtype=float)
        fm_arr = df[f"fill_markout_{lbl}"].to_numpy(dtype=float)
        nfm_arr = df[f"net_fill_markout_{lbl}"].to_numpy(dtype=float)
        _, mm_se, mm_t = newey_west_mean_se(mm_arr, lags=nw_lags)
        _, fm_se, fm_t = newey_west_mean_se(fm_arr, lags=nw_lags)
        curve.append(
            {
                "horizon_s": float(h_sec),
                "label": lbl,
                "n_valid": int(np.isfinite(mm_arr).sum()),
                "mid_markout_vw": _weighted_mean(mm_arr, w),
                "adverse_selection_vw": -_weighted_mean(mm_arr, w),
                "mid_markout_ew": float(np.nanmean(mm_arr))
                if np.isfinite(mm_arr).any()
                else math.nan,
                "mid_markout_nw_se": mm_se,
                "mid_markout_nw_t": mm_t,
                "fill_markout_vw": _weighted_mean(fm_arr, w),
                "realized_cost_vw": -_weighted_mean(fm_arr, w),
                "net_fill_markout_vw": _weighted_mean(nfm_arr, w),
                "fill_markout_nw_se": fm_se,
                "fill_markout_nw_t": fm_t,
            }
        )

    return {
        "n_fills": len(df),
        "total_qty": float(np.sum(w)),
        "quoted_half_spread_vw": qhs,
        "effective_cost_vw": eff,
        "spread_capture_vw": -eff,
        "effective_to_quoted_ratio": eq_ratio,
        "fee_cost_vw": fee,
        "total_effective_cost_vw": eff + fee,
        "markout_curve": curve,
    }


def summarize_markouts(
    aligned: pd.DataFrame,
    horizons_s: Sequence[float],
    unit: str,
    nw_lags: int = 5,
) -> dict[str, Any]:
    """Build full TCA and markout summary split by all, passive, aggressive, and mid."""
    total_qty = float(aligned["qty"].sum())
    passive_qty = float(aligned.loc[aligned["liquidity_flag"] == "passive", "qty"].sum())
    aggr_qty = float(aligned.loc[aligned["liquidity_flag"] == "aggressive", "qty"].sum())
    groups: dict[str, Any] = {"all": _summarize_slice(aligned, horizons_s, nw_lags=nw_lags)}
    for flag in ("passive", "aggressive", "mid"):
        sub = aligned[aligned["liquidity_flag"] == flag]
        if not sub.empty:
            groups[flag] = _summarize_slice(sub, horizons_s, nw_lags=nw_lags)
    return {
        "unit": unit,
        "n_fills": len(aligned),
        "total_qty": total_qty,
        "passive_qty_share": passive_qty / total_qty if total_qty > 0 else math.nan,
        "aggressive_qty_share": aggr_qty / total_qty if total_qty > 0 else math.nan,
        "by_liquidity": groups,
    }


def evaluate_alpha_survival(
    gross_alpha: float,
    *,
    unit: str = "bps",
    aggressive_cost: float = 0.0,
    passive_spread_capture: float = 0.0,
    passive_adverse_selection: float = 0.0,
    passive_fee: float = 0.0,
    passive_fill_prob: float = 1.0,
    passive_wait_s: float = 0.0,
    alpha_halflife_s: float | None = None,
    miss_policy: str = "cancel",
    passive_share: float = 0.0,
    stress_mult: float = 1.5,
    min_retention: float = 0.4,
) -> dict[str, Any]:
    """Assess whether gross alpha per one-way trade survives execution costs and stress.

    Args:
        gross_alpha: Expected gross edge per one-way trade in `unit`.
        unit: Unit label ('bps', 'ticks', 'bp_yield').
        aggressive_cost: Total aggressive one-way cost (half-spread + impact + taker fee) in `unit`.
        passive_spread_capture: Spread earned vs fill-time mid on a passive fill (>0 = earned).
        passive_adverse_selection: Adverse post-fill mid move on passive fills (positive = cost).
        passive_fee: Explicit maker fee (negative = rebate).
        passive_fill_prob: Probability a passive order fills within `passive_wait_s`, in [0, 1].
        passive_wait_s: Waiting time before cancel or aggressive fallback.
        alpha_halflife_s: Optional exponential half-life of alpha decay in seconds.
        miss_policy: 'cancel' (forfeit unfilled alpha) or 'cross' (cross aggressively after wait).
        passive_share: Fraction of order attempted passively in [0, 1].
        stress_mult: Multiplier applied to costs and adverse selection in the stress test.
        min_retention: Minimum base net/gross retention ratio for SURVIVES verdict.
    """
    if not (0.0 <= passive_fill_prob <= 1.0):
        raise ValueError("passive_fill_prob must be in [0, 1]")
    if not (0.0 <= passive_share <= 1.0):
        raise ValueError("passive_share must be in [0, 1]")
    if miss_policy not in ("cancel", "cross"):
        raise ValueError("miss_policy must be 'cancel' or 'cross'")

    decay = (
        0.5 ** (passive_wait_s / alpha_halflife_s)
        if (alpha_halflife_s is not None and alpha_halflife_s > 0 and passive_wait_s > 0)
        else 1.0
    )

    def _eval_scenario(mult: float) -> dict[str, float]:
        aggr_c = aggressive_cost * mult
        pass_as = passive_adverse_selection * mult
        pass_fill_net_cost = pass_as + passive_fee - passive_spread_capture
        aggr_net = gross_alpha - aggr_c

        if miss_policy == "cancel":
            # Filled part earns gross alpha minus passive net cost; missed part earns 0.
            passive_net = passive_fill_prob * (gross_alpha - pass_fill_net_cost)
            passive_exec_drag = gross_alpha - passive_net
        else:
            # Missed part crosses aggressively after waiting, with decayed alpha.
            filled_part = passive_fill_prob * (gross_alpha - pass_fill_net_cost)
            missed_part = (1.0 - passive_fill_prob) * (gross_alpha * decay - aggr_c)
            passive_net = filled_part + missed_part
            passive_exec_drag = gross_alpha - passive_net

        blended_net = passive_share * passive_net + (1.0 - passive_share) * aggr_net
        return {
            "aggressive_net": aggr_net,
            "passive_net": passive_net,
            "blended_net": blended_net,
            "passive_exec_drag": passive_exec_drag,
            "aggressive_exec_drag": aggr_c,
            "blended_exec_drag": gross_alpha - blended_net,
            "retention_ratio": blended_net / gross_alpha if gross_alpha > 0 else math.nan,
        }

    base = _eval_scenario(1.0)
    stress = _eval_scenario(stress_mult)

    # Breakeven passive fill probability (when miss_policy == 'cancel' vs aggressive)
    pass_fill_net_edge = gross_alpha - (
        passive_adverse_selection + passive_fee - passive_spread_capture
    )
    if miss_policy == "cancel" and pass_fill_net_edge > 0:
        be_fill_prob_vs_aggr = (gross_alpha - aggressive_cost) / pass_fill_net_edge
    else:
        be_fill_prob_vs_aggr = math.nan

    # Breakeven adverse selection at which passive_net == aggressive_net
    if passive_fill_prob > 0:
        if miss_policy == "cancel":
            be_as = (
                gross_alpha
                + passive_spread_capture
                - passive_fee
                - (gross_alpha - aggressive_cost) / passive_fill_prob
            )
        else:
            be_as = (
                passive_spread_capture
                - passive_fee
                + aggressive_cost
                - ((1.0 - passive_fill_prob) / passive_fill_prob) * gross_alpha * (1.0 - decay)
            )
    else:
        be_as = math.nan

    if base["blended_net"] <= 0:
        verdict = "FAILS_EXECUTION"
    elif stress["blended_net"] > 0 and base["retention_ratio"] >= min_retention:
        verdict = "SURVIVES"
    else:
        verdict = "MARGINAL"

    preferred_style = "passive" if base["passive_net"] > base["aggressive_net"] else "aggressive"
    return {
        "unit": unit,
        "gross_alpha": gross_alpha,
        "passive_share": passive_share,
        "miss_policy": miss_policy,
        "alpha_decay_factor": decay,
        "stress_mult": stress_mult,
        "base": base,
        "stress": stress,
        "breakeven_fill_prob_vs_aggressive": be_fill_prob_vs_aggr,
        "breakeven_adverse_selection_vs_aggressive": be_as,
        "preferred_style": preferred_style,
        "verdict": verdict,
    }


def render_report(
    audit: dict[str, Any],
    summary: dict[str, Any] | None,
    survival: dict[str, Any] | None = None,
) -> str:
    """Render a concise markdown execution-research report."""
    lines = ["# Execution Research Report", ""]
    status = "PASS" if audit["ok"] else "FIX_DATA"
    lines.append(
        f"- **Data Audit**: `{status}` ({audit['n_fills']} fills, "
        f"{audit['n_quotes']} quotes, {audit['blocking']} blocking issues)"
    )
    if audit["issues"]:
        lines.append("")
        lines.append("## Data Audit Findings")
        lines.append("| check | severity | count | detail |")
        lines.append("|---|---|---:|---|")
        for item in audit["issues"]:
            lines.append(
                f"| {item['check']} | {item['severity']} | {item['count']} | {item['detail']} |"
            )

    if summary is not None:
        unit = summary["unit"]
        lines.extend(["", f"## TCA Summary ({unit})", ""])
        lines.append(
            "| bucket | fills | qty | quoted half-spread | effective cost "
            "| E/Q | fees | total eff cost |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for bucket, stats in summary["by_liquidity"].items():
            lines.append(
                f"| {bucket} | {stats['n_fills']} | {stats['total_qty']:.1f} | "
                f"{stats['quoted_half_spread_vw']:.4f} | {stats['effective_cost_vw']:.4f} | "
                f"{stats['effective_to_quoted_ratio']:.3f} | {stats['fee_cost_vw']:.4f} | "
                f"{stats['total_effective_cost_vw']:.4f} |"
            )

        lines.extend(["", f"## Markout Curve ({unit}, volume-weighted)", ""])
        lines.append(
            "| bucket | horizon | n_valid | mid markout | adverse selection "
            "| fill markout | net fill markout | NW t (fill) |"
        )
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
        for bucket, stats in summary["by_liquidity"].items():
            for row in stats["markout_curve"]:
                lines.append(
                    f"| {bucket} | {row['label']} | {row['n_valid']} | "
                    f"{row['mid_markout_vw']:.4f} | {row['adverse_selection_vw']:.4f} | "
                    f"{row['fill_markout_vw']:.4f} | {row['net_fill_markout_vw']:.4f} | "
                    f"{row['fill_markout_nw_t']:.2f} |"
                )

    if survival is not None:
        lines.extend(["", f"## Alpha Survival Verdict: `{survival['verdict']}`", ""])
        stress_net = survival["stress"]["blended_net"]
        lines.append(
            f"- Gross alpha: `{survival['gross_alpha']:.4f}` {survival['unit']} | "
            f"Preferred style: `{survival['preferred_style']}` | "
            f"Base net: `{survival['base']['blended_net']:.4f}` | "
            f"Stress ({survival['stress_mult']:g}x) net: `{stress_net:.4f}` | "
            f"Retention: `{survival['base']['retention_ratio']:.1%}`"
        )
    return "\n".join(lines) + "\n"


def _parse_horizons(raw: str) -> list[float]:
    """Parse comma-separated horizon seconds string."""
    return [float(x.strip()) for x in raw.split(",") if x.strip()]


def _build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Audit fill and quote tables for execution integrity.")
    p_val.add_argument("--fills", required=True)
    p_val.add_argument("--quotes", required=True)
    p_val.add_argument("--max-quote-age", type=float, default=60.0)
    p_val.add_argument("--out", help="Optional JSON output path.")

    for name, help_text in (
        ("markout", "Compute causal multi-horizon markouts and adverse selection."),
        ("tca", "Compute effective/realized spread, adverse selection, and fee summary."),
        (
            "report",
            "Run audit + markouts + TCA (+ optional survival) and write report.md + results.json.",
        ),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--fills", required=True)
        p.add_argument("--quotes", required=True)
        p.add_argument("--horizons", default="0.1,1,5,30,60", help="Comma-separated seconds.")
        p.add_argument("--unit", choices=VALID_UNITS, default="bps")
        p.add_argument("--tick-size", type=float)
        p.add_argument("--dv01", type=float, help="DV01 per price unit (for unit='bp_yield').")
        p.add_argument("--max-quote-age", type=float, default=60.0)
        p.add_argument("--session-gap", type=float, default=1800.0)
        p.add_argument("--out", help="Output JSON path (or directory for 'report').")
        p.add_argument("--fills-out", help="Optional CSV path for enriched per-fill markouts.")
        if name == "report":
            p.add_argument(
                "--gross-alpha",
                type=float,
                help="Optional gross alpha per trade for survival check.",
            )
            p.add_argument("--passive-fill-prob", type=float, default=0.5)
            p.add_argument("--passive-wait", type=float, default=5.0)
            p.add_argument("--alpha-halflife", type=float)
            p.add_argument("--miss-policy", choices=["cancel", "cross"], default="cancel")
            p.add_argument("--stress-mult", type=float, default=1.5)

    p_surv = sub.add_parser("survival", help="Test whether gross alpha survives execution costs.")
    p_surv.add_argument("--gross-alpha", type=float, required=True)
    p_surv.add_argument("--unit", choices=VALID_UNITS, default="bps")
    p_surv.add_argument("--aggressive-cost", type=float, required=True)
    p_surv.add_argument("--passive-spread-capture", type=float, default=0.0)
    p_surv.add_argument("--passive-adverse-selection", type=float, default=0.0)
    p_surv.add_argument("--passive-fee", type=float, default=0.0)
    p_surv.add_argument("--passive-fill-prob", type=float, default=1.0)
    p_surv.add_argument("--passive-wait", type=float, default=0.0)
    p_surv.add_argument("--alpha-halflife", type=float)
    p_surv.add_argument("--miss-policy", choices=["cancel", "cross"], default="cancel")
    p_surv.add_argument("--passive-share", type=float, default=0.0)
    p_surv.add_argument("--stress-mult", type=float, default=1.5)
    p_surv.add_argument("--out", help="Optional JSON output path.")
    return ap


def _run_report_cmd(args: argparse.Namespace) -> int:
    """Execute the end-to-end report subcommand."""
    fills = read_table(args.fills)
    quotes = read_table(args.quotes)
    audit = validate_execution_data(fills, quotes, max_quote_age_s=args.max_quote_age)
    summary: dict[str, Any] | None = None
    survival: dict[str, Any] | None = None
    horizons = _parse_horizons(args.horizons)

    if audit["ok"]:
        aligned, summary = compute_markouts(
            fills,
            quotes,
            horizons_s=horizons,
            unit=args.unit,
            tick_size=args.tick_size,
            dv01_per_price_unit=args.dv01,
            max_quote_age_s=args.max_quote_age,
            session_gap_s=args.session_gap,
        )
        if args.fills_out:
            aligned.to_csv(args.fills_out, index=False)
        if args.gross_alpha is not None:
            by_liq = summary["by_liquidity"]
            aggr = by_liq.get("aggressive", by_liq["all"])
            pas = by_liq.get("passive", by_liq["all"])
            last_h = pas["markout_curve"][-1]
            survival = evaluate_alpha_survival(
                gross_alpha=args.gross_alpha,
                unit=args.unit,
                aggressive_cost=aggr["total_effective_cost_vw"],
                passive_spread_capture=pas["spread_capture_vw"],
                passive_adverse_selection=last_h["adverse_selection_vw"],
                passive_fee=pas["fee_cost_vw"],
                passive_fill_prob=args.passive_fill_prob,
                passive_wait_s=args.passive_wait,
                alpha_halflife_s=args.alpha_halflife,
                miss_policy=args.miss_policy,
                passive_share=summary["passive_qty_share"],
                stress_mult=args.stress_mult,
            )

    report_md = render_report(audit, summary, survival)
    payload = {"audit": audit, "summary": summary, "survival": survival}
    if args.out:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "report.md").write_text(report_md, encoding="utf-8")
        write_json(payload, out_dir / "results.json")
    else:
        print(report_md)
    return 0 if audit["ok"] else 2


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for markout_tca."""
    args = _build_parser().parse_args(argv)
    if args.cmd == "validate":
        res = validate_execution_data(
            read_table(args.fills), read_table(args.quotes), max_quote_age_s=args.max_quote_age
        )
        if args.out:
            write_json(res, args.out)
        else:
            print(json.dumps(_jsonable(res), indent=2))
        return 0 if res["ok"] else 2

    if args.cmd in ("markout", "tca"):
        aligned, summary = compute_markouts(
            read_table(args.fills),
            read_table(args.quotes),
            horizons_s=_parse_horizons(args.horizons),
            unit=args.unit,
            tick_size=args.tick_size,
            dv01_per_price_unit=args.dv01,
            max_quote_age_s=args.max_quote_age,
            session_gap_s=args.session_gap,
        )
        if args.fills_out:
            aligned.to_csv(args.fills_out, index=False)
        if args.out:
            write_json(summary, args.out)
        else:
            print(json.dumps(_jsonable(summary), indent=2))
        return 0

    if args.cmd == "survival":
        res = evaluate_alpha_survival(
            gross_alpha=args.gross_alpha,
            unit=args.unit,
            aggressive_cost=args.aggressive_cost,
            passive_spread_capture=args.passive_spread_capture,
            passive_adverse_selection=args.passive_adverse_selection,
            passive_fee=args.passive_fee,
            passive_fill_prob=args.passive_fill_prob,
            passive_wait_s=args.passive_wait,
            alpha_halflife_s=args.alpha_halflife,
            miss_policy=args.miss_policy,
            passive_share=args.passive_share,
            stress_mult=args.stress_mult,
        )
        if args.out:
            write_json(res, args.out)
        else:
            print(json.dumps(_jsonable(res), indent=2))
        return 0

    return _run_report_cmd(args)


if __name__ == "__main__":
    sys.exit(main())
