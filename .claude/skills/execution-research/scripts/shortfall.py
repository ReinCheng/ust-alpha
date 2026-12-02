#!/usr/bin/env python3
"""Implementation Shortfall (IS) decomposition for parent and child orders.

Implements Perold (1988) paper-vs-real implementation shortfall and Kissell (2006)
expanded components with exact algebraic reconciliation:

  Total IS (per target unit Q) =
      delay_cost           = (Q_fill / Q) * side * (P_arrival - P_decision)
    + execution_cost       = (Q_fill / Q) * side * (P_avg_fill - P_arrival)
    + opportunity_cost     = (Q_unfill / Q) * side * (P_end - P_decision)
    + explicit_fee_cost    = total_fees / Q

Optional finer splits of execution_cost (still summing identically to execution_cost):
  - If child fills provide `fill_mid_px` (causal mid at each child fill):
      spread_cost = (1/Q) * sum(q_i * side * (p_i - fill_mid_i))
      intraday_drift_cost = (1/Q) * sum(q_i * side * (fill_mid_i - P_arrival))
  - If parent orders provide `post_trade_px` (reversion price after execution window):
      permanent_impact = (Q_fill / Q) * side * (P_post - P_arrival)
      temporary_impact = (Q_fill / Q) * side * (P_avg_fill - P_post)

Sign convention: positive IS / cost means WORSE execution than the paper benchmark.
Units: 'bps' (relative to decision_px), 'ticks' (div tick_size), 'bp_yield' (div dv01).

Dependencies: Python 3.11+, numpy, pandas, scipy only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

VALID_UNITS = ("bps", "ticks", "bp_yield")
SIDE_MAP: dict[str, int] = {"b": 1, "buy": 1, "1": 1, "+1": 1, "s": -1, "sell": -1, "-1": -1}
REQUIRED_PARENT_COLS = ("order_id", "side", "target_qty", "decision_px", "arrival_px", "end_px")


def read_table(path: str | Path) -> pd.DataFrame:
    """Read CSV or Parquet table."""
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


def _parse_side(val: Any) -> float:
    """Convert side value to +1.0 (buy) or -1.0 (sell)."""
    if isinstance(val, (int, np.integer, float, np.floating)):
        if float(val) == 1.0:
            return 1.0
        if float(val) == -1.0:
            return -1.0
    mapped = SIDE_MAP.get(str(val).strip().lower())
    if mapped is not None:
        return float(mapped)
    raise ValueError(f"Invalid side value: {val!r}")


def _scale_factor(
    ref_price: float,
    unit: str,
    tick_size: float | None,
    dv01_per_price_unit: float | None,
) -> float:
    """Return multiplier converting raw price difference to target unit."""
    if unit == "bps":
        if ref_price <= 0:
            raise ValueError("decision_px must be positive for unit='bps'")
        return 1e4 / ref_price
    if unit == "ticks":
        if tick_size is None or tick_size <= 0:
            raise ValueError("tick_size > 0 is required when unit='ticks'")
        return 1.0 / tick_size
    if unit == "bp_yield":
        if dv01_per_price_unit is None or dv01_per_price_unit <= 0:
            raise ValueError("dv01_per_price_unit > 0 is required when unit='bp_yield'")
        return 1.0 / dv01_per_price_unit
    raise ValueError(f"Unsupported unit {unit!r}; expected one of {VALID_UNITS}")


def decompose_single_order(
    *,
    side: int | float | str,
    target_qty: float,
    decision_px: float,
    arrival_px: float,
    end_px: float,
    filled_qty: float,
    avg_fill_px: float,
    total_fees: float = 0.0,
    unit: str = "bps",
    tick_size: float | None = None,
    dv01_per_price_unit: float | None = None,
    post_trade_px: float | None = None,
    interval_vwap_px: float | None = None,
    spread_cost_raw: float | None = None,
    intraday_drift_raw: float | None = None,
) -> dict[str, float]:
    """Decompose implementation shortfall for one parent order with exact reconciliation.

    Args:
        side: +1/'buy' or -1/'sell'.
        target_qty: Total intended parent-order quantity (> 0).
        decision_px: Mid-price when the investment/signal decision was made.
        arrival_px: Mid-price when the order reached the execution desk/venue.
        end_px: Mid-price at the end of the execution window (values unfilled shares).
        filled_qty: Executed quantity in [0, target_qty].
        avg_fill_px: Volume-weighted average execution price (ignored if filled_qty == 0).
        total_fees: Total explicit fees across all child fills in price*qty currency units
            (same price units as `decision_px` times quantity; negative = net maker rebate).
        unit: Output unit ('bps', 'ticks', 'bp_yield').
        tick_size: Instrument tick size (required if unit == 'ticks').
        dv01_per_price_unit: Yield sensitivity per 1.0 price unit (required if unit == 'bp_yield').
        post_trade_px: Optional post-execution reversion mid-price for permanent/temporary split.
        interval_vwap_px: Optional market VWAP over the execution interval.
        spread_cost_raw: Optional child-level spread cost per target unit in raw price units.
        intraday_drift_raw: Optional child-level arrival-to-fill-mid drift per target unit.
    """
    s = _parse_side(side)
    if target_qty <= 0:
        raise ValueError(f"target_qty must be > 0, got {target_qty}")
    if filled_qty < 0 or filled_qty > target_qty + 1e-9:
        raise ValueError(f"filled_qty ({filled_qty}) must lie in [0, target_qty ({target_qty})]")

    q_fill = min(float(filled_qty), float(target_qty))
    q_unfill = float(target_qty) - q_fill
    fill_rate = q_fill / float(target_qty)
    unfill_rate = q_unfill / float(target_qty)
    scale = _scale_factor(float(decision_px), unit, tick_size, dv01_per_price_unit)

    # Paper vs Real P&L per target unit (raw price units)
    paper_pnl_raw = s * (float(end_px) - float(decision_px))
    real_pnl_raw = (
        fill_rate * s * (float(end_px) - float(avg_fill_px)) - float(total_fees) / float(target_qty)
        if q_fill > 0
        else -float(total_fees) / float(target_qty)
    )
    total_is_raw = paper_pnl_raw - real_pnl_raw

    delay_raw = fill_rate * s * (float(arrival_px) - float(decision_px))
    exec_raw = fill_rate * s * (float(avg_fill_px) - float(arrival_px)) if q_fill > 0 else 0.0
    opp_raw = unfill_rate * s * (float(end_px) - float(decision_px))
    fee_raw = float(total_fees) / float(target_qty)

    # Arrival-benchmark IS (when decision_px == arrival_px, delay = 0)
    arrival_is_raw = exec_raw + unfill_rate * s * (float(end_px) - float(arrival_px)) + fee_raw

    res: dict[str, float] = {
        "fill_rate": fill_rate,
        "paper_return": paper_pnl_raw * scale,
        "real_return": real_pnl_raw * scale,
        "total_is": total_is_raw * scale,
        "delay_cost": delay_raw * scale,
        "execution_cost": exec_raw * scale,
        "opportunity_cost": opp_raw * scale,
        "explicit_fee_cost": fee_raw * scale,
        "reconciliation_error": (total_is_raw - (delay_raw + exec_raw + opp_raw + fee_raw)) * scale,
        "arrival_benchmark_is": arrival_is_raw * scale,
    }

    if post_trade_px is not None and math.isfinite(float(post_trade_px)):
        perm_raw = fill_rate * s * (float(post_trade_px) - float(arrival_px))
        temp_raw = (
            fill_rate * s * (float(avg_fill_px) - float(post_trade_px)) if q_fill > 0 else 0.0
        )
        res["permanent_impact"] = perm_raw * scale
        res["temporary_impact"] = temp_raw * scale
    else:
        res["permanent_impact"] = math.nan
        res["temporary_impact"] = math.nan

    if interval_vwap_px is not None and math.isfinite(float(interval_vwap_px)) and q_fill > 0:
        res["vwap_slippage_filled"] = s * (float(avg_fill_px) - float(interval_vwap_px)) * scale
    else:
        res["vwap_slippage_filled"] = math.nan

    if spread_cost_raw is not None and intraday_drift_raw is not None:
        res["spread_cost"] = spread_cost_raw * scale
        res["intraday_drift_cost"] = intraday_drift_raw * scale
    else:
        res["spread_cost"] = math.nan
        res["intraday_drift_cost"] = math.nan

    return res


def _aggregate_child_fills(
    parents: pd.DataFrame,
    children: pd.DataFrame,
) -> pd.DataFrame:
    """Aggregate child fill rows onto parent orders."""
    req_child = ("order_id", "qty", "fill_px")
    missing = [c for c in req_child if c not in children.columns]
    if missing:
        raise ValueError(f"Child fills table missing required columns: {missing}")

    c = children.copy()
    c["qty"] = pd.to_numeric(c["qty"]).astype(float)
    c["fill_px"] = pd.to_numeric(c["fill_px"]).astype(float)
    if (c["qty"] <= 0).any() or (c["fill_px"] <= 0).any():
        raise ValueError("Child fills must have positive qty and fill_px")
    c["fee_total"] = pd.to_numeric(c["fee"]).astype(float) if "fee" in c.columns else 0.0
    c["notional"] = c["qty"] * c["fill_px"]
    has_mid = "fill_mid_px" in c.columns

    p_map = parents.set_index("order_id")
    rows: list[dict[str, Any]] = []
    grouped = {oid: grp for oid, grp in c.groupby("order_id", sort=False)}  # noqa: C416 - dict(GroupBy) fails
    for oid, p_row in p_map.iterrows():
        grp = grouped.get(oid)
        if grp is None or grp.empty:
            rows.append(
                {
                    "order_id": oid,
                    "filled_qty": 0.0,
                    "avg_fill_px": float(p_row["arrival_px"]),
                    "total_fees": 0.0,
                    "spread_cost_raw": 0.0 if has_mid else math.nan,
                    "intraday_drift_raw": 0.0 if has_mid else math.nan,
                }
            )
            continue
        q_sum = float(grp["qty"].sum())
        avg_px = float(grp["notional"].sum() / q_sum)
        f_sum = float(grp["fee_total"].sum())
        spread_raw = math.nan
        drift_raw = math.nan
        if has_mid and grp["fill_mid_px"].notna().all():
            s = _parse_side(p_row["side"])
            q_arr = grp["qty"].to_numpy(dtype=float)
            p_arr = grp["fill_px"].to_numpy(dtype=float)
            m_arr = pd.to_numeric(grp["fill_mid_px"]).astype(float).to_numpy(dtype=float)
            tgt = float(p_row["target_qty"])
            spread_raw = float(np.sum(q_arr * s * (p_arr - m_arr)) / tgt)
            drift_raw = float(np.sum(q_arr * s * (m_arr - float(p_row["arrival_px"]))) / tgt)
        rows.append(
            {
                "order_id": oid,
                "filled_qty": q_sum,
                "avg_fill_px": avg_px,
                "total_fees": f_sum,
                "spread_cost_raw": spread_raw,
                "intraday_drift_raw": drift_raw,
            }
        )
    return parents.merge(pd.DataFrame(rows), on="order_id", how="left")


def decompose_orders(
    parents: pd.DataFrame,
    children: pd.DataFrame | None = None,
    unit: str = "bps",
    tick_size: float | None = None,
    dv01_per_price_unit: float | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Decompose implementation shortfall across a table of parent orders.

    If `children` is omitted, `parents` must contain `filled_qty` and `avg_fill_px`
    (and optionally `total_fees`).
    """
    missing = [c for c in REQUIRED_PARENT_COLS if c not in parents.columns]
    if missing:
        raise ValueError(f"Parent orders table missing required columns: {missing}")
    if parents["order_id"].duplicated().any():
        raise ValueError("Parent orders table contains duplicate order_id values")

    merged = _aggregate_child_fills(parents, children) if children is not None else parents.copy()
    if children is None:
        for req in ("filled_qty", "avg_fill_px"):
            if req not in merged.columns:
                raise ValueError(
                    f"Missing column {req!r} (provide --fills or pre-aggregated columns)"
                )
        if "total_fees" not in merged.columns:
            merged["total_fees"] = 0.0

    records: list[dict[str, Any]] = []
    for _, row in merged.iterrows():
        post_px = row["post_trade_px"] if "post_trade_px" in merged.columns else None
        vwap_px = row["interval_vwap_px"] if "interval_vwap_px" in merged.columns else None
        sp_raw = (
            float(row["spread_cost_raw"])
            if ("spread_cost_raw" in merged.columns and pd.notna(row["spread_cost_raw"]))
            else None
        )
        dr_raw = (
            float(row["intraday_drift_raw"])
            if ("intraday_drift_raw" in merged.columns and pd.notna(row["intraday_drift_raw"]))
            else None
        )
        decomp = decompose_single_order(
            side=row["side"],
            target_qty=float(row["target_qty"]),
            decision_px=float(row["decision_px"]),
            arrival_px=float(row["arrival_px"]),
            end_px=float(row["end_px"]),
            filled_qty=float(row["filled_qty"]),
            avg_fill_px=float(row["avg_fill_px"]),
            total_fees=float(row["total_fees"]),
            unit=unit,
            tick_size=tick_size,
            dv01_per_price_unit=dv01_per_price_unit,
            post_trade_px=None if pd.isna(post_px) else float(post_px),
            interval_vwap_px=None if pd.isna(vwap_px) else float(vwap_px),
            spread_cost_raw=sp_raw,
            intraday_drift_raw=dr_raw,
        )
        records.append(
            {"order_id": row["order_id"], "target_qty": float(row["target_qty"]), **decomp}
        )

    per_order = pd.DataFrame(records)
    summary = _summarize_shortfall(per_order, unit=unit)
    return per_order, summary


def _summarize_shortfall(per_order: pd.DataFrame, unit: str) -> dict[str, Any]:
    """Compute target-quantity-weighted and equal-weighted IS summary."""
    w = per_order["target_qty"].to_numpy(dtype=float)
    w_sum = float(np.sum(w))
    metric_cols = (
        "fill_rate",
        "paper_return",
        "real_return",
        "total_is",
        "delay_cost",
        "execution_cost",
        "opportunity_cost",
        "explicit_fee_cost",
        "arrival_benchmark_is",
        "permanent_impact",
        "temporary_impact",
        "spread_cost",
        "intraday_drift_cost",
        "vwap_slippage_filled",
    )
    weighted: dict[str, float] = {}
    equal: dict[str, float] = {}
    se_ew: dict[str, float] = {}
    for col in metric_cols:
        arr = per_order[col].to_numpy(dtype=float)
        mask = np.isfinite(arr)
        if not mask.any():
            weighted[col] = math.nan
            equal[col] = math.nan
            se_ew[col] = math.nan
            continue
        weighted[col] = float(np.sum(arr[mask] * w[mask]) / np.sum(w[mask]))
        equal[col] = float(np.mean(arr[mask]))
        se_ew[col] = (
            float(np.std(arr[mask], ddof=1) / math.sqrt(int(mask.sum())))
            if int(mask.sum()) > 1
            else math.nan
        )

    max_err = float(np.nanmax(np.abs(per_order["reconciliation_error"].to_numpy(dtype=float))))
    return {
        "unit": unit,
        "n_orders": len(per_order),
        "total_target_qty": w_sum,
        "qty_weighted": weighted,
        "equal_weighted": equal,
        "equal_weighted_se": se_ew,
        "max_reconciliation_error": max_err,
    }


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI parser for shortfall decomposition."""
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--orders", required=True, help="Parent orders CSV/Parquet.")
    ap.add_argument("--fills", help="Optional child fills CSV/Parquet keyed by order_id.")
    ap.add_argument("--unit", choices=VALID_UNITS, default="bps")
    ap.add_argument("--tick-size", type=float)
    ap.add_argument("--dv01", type=float, help="DV01 per price unit (for unit='bp_yield').")
    ap.add_argument("--out", help="Optional JSON output path for summary.")
    ap.add_argument("--orders-out", help="Optional CSV output path for per-order decomposition.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for shortfall decomposition."""
    args = _build_parser().parse_args(argv)
    parents = read_table(args.orders)
    children = read_table(args.fills) if args.fills else None
    per_order, summary = decompose_orders(
        parents,
        children,
        unit=args.unit,
        tick_size=args.tick_size,
        dv01_per_price_unit=args.dv01,
    )
    if args.orders_out:
        per_order.to_csv(args.orders_out, index=False)
    if args.out:
        Path(args.out).write_text(json.dumps(_jsonable(summary), indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(_jsonable(summary), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
