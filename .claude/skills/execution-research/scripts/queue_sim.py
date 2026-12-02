#!/usr/bin/env python3
"""Causal queue-position limit-order fill simulator (FIFO and Pro-Rata).

Simulates resting passive limit orders against an L1 quote + trade event stream with:
  - Explicit order-entry latency (`entry_ts = decision_ts + latency_ms`).
  - Matching engines:
      * `fifo`    strict price-time priority (CME Treasury outrights, equities).
      * `prorata` proportional size allocation (CME Treasury spreads / K-algorithm).
  - Queue-cancellation assumptions (for FIFO L1 depth drops not caused by trades):
      * `conservative` 0% of cancels assumed ahead (lower bound on fill probability).
      * `proportional` fraction q_ahead / prev_depth assumed ahead (standard probabilistic).
      * `optimistic`   100% of cancels assumed ahead (upper bound on fill probability).
  - Fallback at TTL expiry (`cancel` vs `cross` aggressively) and side-by-side comparison
    against immediate aggressive crossing at `entry_ts`.
  - Conditional markout split between FILLED vs UNFILLED passive orders to quantify
    the passive winner's curse (adverse selection).

Dependencies: Python 3.11+, numpy, pandas, scipy only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

VALID_UNITS = ("bps", "ticks", "bp_yield")
VALID_MATCHING = ("fifo", "prorata")
VALID_CANCEL = ("conservative", "proportional", "optimistic")
VALID_FALLBACK = ("cancel", "cross")
SIDE_MAP: dict[str, int] = {"b": 1, "buy": 1, "1": 1, "+1": 1, "s": -1, "sell": -1, "-1": -1}
EPS = 1e-12


@dataclass
class OrderSimResult:
    """Simulation output for a single candidate limit order."""

    order_id: str
    side: int
    qty: float
    decision_ts: str
    entry_ts: str
    decision_mid: float
    entry_mid: float
    limit_px: float
    initial_q_ahead: float
    passive_filled_qty: float
    fallback_filled_qty: float
    unfilled_qty: float
    avg_fill_px: float
    passive_fill_rate: float
    time_to_first_fill_s: float
    was_marketable_at_entry: bool
    passive_cost_vs_decision_mid: float
    aggressive_cost_vs_decision_mid: float
    post_markout_from_decision: float
    post_markout_from_fill: float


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
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _parse_side(val: Any) -> int:
    """Parse buy/sell indicator to +1 or -1."""
    if isinstance(val, (int, np.integer, float, np.floating)):
        if float(val) == 1.0:
            return 1
        if float(val) == -1.0:
            return -1
    mapped = SIDE_MAP.get(str(val).strip().lower())
    if mapped is not None:
        return mapped
    raise ValueError(f"Invalid side value: {val!r}")


def _scale_diff(
    diff: float,
    ref_price: float,
    unit: str,
    tick_size: float | None,
    dv01: float | None,
) -> float:
    """Scale a raw price difference to bps, ticks, or bp_yield."""
    if not math.isfinite(diff):
        return math.nan
    if unit == "bps":
        return 1e4 * diff / ref_price
    if unit == "ticks":
        if tick_size is None or tick_size <= 0:
            raise ValueError("tick_size > 0 is required when unit='ticks'")
        return diff / tick_size
    if unit == "bp_yield":
        if dv01 is None or dv01 <= 0:
            raise ValueError("dv01 > 0 is required when unit='bp_yield'")
        return diff / dv01
    raise ValueError(f"Unsupported unit {unit!r}")


def _prepare_market_stream(quotes: pd.DataFrame, trades: pd.DataFrame) -> dict[str, np.ndarray]:
    """Validate and merge quote and trade tables into sorted numpy arrays."""
    for req in ("ts", "bid_px", "bid_sz", "ask_px", "ask_sz"):
        if req not in quotes.columns:
            raise ValueError(f"Quotes table missing column {req!r}")
    for req in ("ts", "trade_px", "trade_sz"):
        if req not in trades.columns:
            raise ValueError(f"Trades table missing column {req!r}")

    q = quotes[["ts", "bid_px", "bid_sz", "ask_px", "ask_sz"]].copy()
    q["ts"] = pd.to_datetime(q["ts"], utc=True, format="mixed", errors="raise").dt.as_unit("ns")
    q = q.sort_values("ts").reset_index(drop=True)
    if (q["bid_px"] > q["ask_px"]).any():
        raise ValueError("Quotes contain crossed book (bid_px > ask_px)")

    t = trades[["ts", "trade_px", "trade_sz"]].copy()
    t["ts"] = pd.to_datetime(t["ts"], utc=True, format="mixed", errors="raise").dt.as_unit("ns")
    t = t.sort_values("ts").reset_index(drop=True)

    return {
        "q_ns": q["ts"].astype("int64").to_numpy(),
        "bid_px": q["bid_px"].to_numpy(dtype=float),
        "bid_sz": q["bid_sz"].to_numpy(dtype=float),
        "ask_px": q["ask_px"].to_numpy(dtype=float),
        "ask_sz": q["ask_sz"].to_numpy(dtype=float),
        "mid_px": 0.5 * (q["bid_px"].to_numpy(dtype=float) + q["ask_px"].to_numpy(dtype=float)),
        "t_ns": t["ts"].astype("int64").to_numpy(),
        "trade_px": t["trade_px"].to_numpy(dtype=float),
        "trade_sz": t["trade_sz"].to_numpy(dtype=float),
    }


def _asof_quote_idx(q_ns: np.ndarray, ts_ns: int) -> int:
    """Return index of latest quote with timestamp <= ts_ns, or -1 if none."""
    return int(np.searchsorted(q_ns, ts_ns, side="right")) - 1


def _apply_fifo_cancel(
    q_ahead: float,
    prev_depth: float,
    new_depth: float,
    cancel_model: str,
) -> float:
    """Update FIFO queue-ahead size when resting depth decreases without a trade."""
    if new_depth >= prev_depth - EPS:
        return q_ahead
    drop = prev_depth - new_depth
    if cancel_model == "conservative":
        # Assume cancels happen behind us first; q_ahead only drops if it exceeds remaining depth.
        return min(q_ahead, new_depth)
    if cancel_model == "optimistic":
        return max(0.0, q_ahead - drop)
    # proportional
    frac = q_ahead / prev_depth if prev_depth > EPS else 0.0
    return max(0.0, min(new_depth, q_ahead - drop * frac))


@dataclass
class _QueueState:
    """Mutable state of a single resting passive limit order during queue simulation."""

    q_ahead: float
    prev_depth: float
    at_touch: bool
    initial_q_ahead: float
    rem: float
    filled: float = 0.0
    first_fill_ns: float = math.nan
    last_fill_ns: float = math.nan

    def record_fill(self, qty_now: float, ts_ns: int) -> None:
        """Record an executed quantity at timestamp `ts_ns`."""
        if qty_now <= EPS:
            return
        self.filled += qty_now
        self.rem = max(0.0, self.rem - qty_now)
        if math.isnan(self.first_fill_ns):
            self.first_fill_ns = float(ts_ns)
        self.last_fill_ns = float(ts_ns)


def _init_queue_state(
    side: int,
    qty: float,
    limit_px: float,
    cur_same_px: float,
    cur_same_sz: float,
) -> _QueueState:
    """Initialize queue state at `entry_ts` depending on whether order joins, improves, or trails."""
    if abs(cur_same_px - limit_px) <= EPS:
        return _QueueState(
            q_ahead=float(cur_same_sz),
            prev_depth=float(cur_same_sz),
            at_touch=True,
            initial_q_ahead=float(cur_same_sz),
            rem=float(qty),
        )
    improves = (side == 1 and limit_px > cur_same_px + EPS) or (
        side == -1 and limit_px < cur_same_px - EPS
    )
    if improves:
        return _QueueState(
            q_ahead=0.0, prev_depth=0.0, at_touch=True, initial_q_ahead=0.0, rem=float(qty)
        )
    return _QueueState(
        q_ahead=math.nan, prev_depth=math.nan, at_touch=False, initial_q_ahead=0.0, rem=float(qty)
    )


def _step_trade(
    state: _QueueState,
    *,
    side: int,
    limit_px: float,
    tr_px: float,
    tr_sz: float,
    tr_ts: int,
    matching: str,
) -> bool:
    """Apply one trade event; return True if order was completely cleared by a trade-through."""
    traded_through = (side == 1 and tr_px < limit_px - EPS) or (
        side == -1 and tr_px > limit_px + EPS
    )
    if traded_through:
        state.record_fill(state.rem, tr_ts)
        return True
    if abs(tr_px - limit_px) > EPS:
        return False

    if math.isnan(state.q_ahead):
        state.q_ahead = 0.0
        state.prev_depth = 0.0
    if matching == "fifo":
        if tr_sz <= state.q_ahead:
            state.q_ahead -= tr_sz
        else:
            fill_now = min(state.rem, tr_sz - state.q_ahead)
            state.q_ahead = 0.0
            state.record_fill(fill_now, tr_ts)
        if not math.isnan(state.prev_depth):
            state.prev_depth = max(0.0, state.prev_depth - tr_sz)
    else:
        # Pro-rata: proportional share of resting depth including our remaining qty
        denom = max(state.prev_depth, 0.0) + state.rem
        fill_now = min(state.rem, tr_sz * (state.rem / denom)) if denom > EPS else 0.0
        state.record_fill(fill_now, tr_ts)
        state.prev_depth = max(0.0, state.prev_depth - (tr_sz - fill_now))
    return False


def _step_quote(
    state: _QueueState,
    *,
    side: int,
    limit_px: float,
    b_px: float,
    b_sz: float,
    o_px: float,
    q_ts: int,
    matching: str,
    cancel_model: str,
) -> bool:
    """Apply one quote update; return True if market strictly crossed our limit price."""
    crossed = (side == 1 and o_px < limit_px - EPS) or (side == -1 and o_px > limit_px + EPS)
    moved_past = (side == 1 and b_px < limit_px - EPS) or (side == -1 and b_px > limit_px + EPS)
    if crossed or moved_past:
        state.record_fill(state.rem, q_ts)
        return True
    if abs(b_px - limit_px) > EPS:
        return False

    if not state.at_touch or math.isnan(state.q_ahead):
        state.q_ahead = b_sz
        state.prev_depth = b_sz
        if state.initial_q_ahead == 0.0 and not state.at_touch:
            state.initial_q_ahead = b_sz
        state.at_touch = True
    elif matching == "fifo":
        state.q_ahead = _apply_fifo_cancel(state.q_ahead, state.prev_depth, b_sz, cancel_model)
        state.prev_depth = b_sz
    else:
        state.prev_depth = b_sz
    return False


def _simulate_passive_path(
    stream: dict[str, np.ndarray],
    *,
    side: int,
    qty: float,
    limit_px: float,
    entry_ns: int,
    expiry_ns: int,
    matching: str,
    cancel_model: str,
) -> tuple[float, float, float, float]:
    """Advance queue state over [entry_ns, expiry_ns] and return fill metrics."""
    q_ns = stream["q_ns"]
    t_ns = stream["t_ns"]
    entry_qi = _asof_quote_idx(q_ns, entry_ns)

    same_px = stream["bid_px"] if side == 1 else stream["ask_px"]
    same_sz = stream["bid_sz"] if side == 1 else stream["ask_sz"]
    opp_px = stream["ask_px"] if side == 1 else stream["bid_px"]
    state = _init_queue_state(
        side, qty, limit_px, float(same_px[entry_qi]), float(same_sz[entry_qi])
    )

    qi = int(np.searchsorted(q_ns, entry_ns, side="right"))
    q_end = int(np.searchsorted(q_ns, expiry_ns, side="right"))
    ti = int(np.searchsorted(t_ns, entry_ns, side="right"))
    t_end = int(np.searchsorted(t_ns, expiry_ns, side="right"))

    while state.rem > EPS and (qi < q_end or ti < t_end):
        next_q = int(q_ns[qi]) if qi < q_end else expiry_ns + 1
        next_t = int(t_ns[ti]) if ti < t_end else expiry_ns + 1
        if next_t <= next_q:
            done = _step_trade(
                state,
                side=side,
                limit_px=limit_px,
                tr_px=float(stream["trade_px"][ti]),
                tr_sz=float(stream["trade_sz"][ti]),
                tr_ts=int(t_ns[ti]),
                matching=matching,
            )
            ti += 1
        else:
            done = _step_quote(
                state,
                side=side,
                limit_px=limit_px,
                b_px=float(same_px[qi]),
                b_sz=float(same_sz[qi]),
                o_px=float(opp_px[qi]),
                q_ts=int(q_ns[qi]),
                matching=matching,
                cancel_model=cancel_model,
            )
            qi += 1
        if done:
            break

    return state.initial_q_ahead, state.filled, state.first_fill_ns, state.last_fill_ns


def _resolve_limit_price(
    row: pd.Series,
    stream: dict[str, np.ndarray],
    *,
    side: int,
    dec_qi: int,
    has_limit_col: bool,
    tick_size: float | None,
) -> float:
    """Return explicit limit_px or compute limit price from offset_ticks at decision BBO."""
    if has_limit_col and pd.notna(row["limit_px"]):
        return float(row["limit_px"])
    if tick_size is None or tick_size <= 0:
        raise ValueError("tick_size > 0 required when specifying offset_ticks")
    dec_touch = float(stream["bid_px"][dec_qi]) if side == 1 else float(stream["ask_px"][dec_qi])
    return dec_touch + side * float(row["offset_ticks"]) * tick_size


def _simulate_single_order(
    row: pd.Series,
    stream: dict[str, np.ndarray],
    *,
    columns: set[str],
    matching: str,
    cancel_model: str,
    fallback: str,
    default_latency_ms: float,
    default_ttl_s: float,
    markout_horizon_s: float,
    unit: str,
    tick_size: float | None,
    dv01_per_price_unit: float | None,
    maker_fee: float,
    taker_fee: float,
) -> OrderSimResult:
    """Simulate execution and markout metrics for one candidate order row."""
    q_ns = stream["q_ns"]
    oid = str(row["order_id"])
    side = _parse_side(row["side"])
    qty = float(row["qty"])
    if qty <= 0:
        raise ValueError(f"Order {oid} has non-positive qty {qty}")

    raw_ts = pd.Timestamp(row["decision_ts"])
    dec_ts = (
        raw_ts.tz_convert("UTC").as_unit("ns")
        if raw_ts.tzinfo
        else raw_ts.tz_localize("UTC").as_unit("ns")
    )
    lat_ms = (
        float(row["latency_ms"])
        if ("latency_ms" in columns and pd.notna(row["latency_ms"]))
        else default_latency_ms
    )
    ttl_s = (
        float(row["ttl_s"]) if ("ttl_s" in columns and pd.notna(row["ttl_s"])) else default_ttl_s
    )
    if lat_ms < 0 or ttl_s <= 0:
        raise ValueError(f"Order {oid}: latency_ms must be >= 0 and ttl_s > 0")

    dec_ns = int(dec_ts.value)
    entry_ts = (dec_ts + pd.to_timedelta(lat_ms, unit="ms")).as_unit("ns")
    entry_ns = int(entry_ts.value)
    expiry_ns = int((entry_ts + pd.to_timedelta(ttl_s, unit="s")).as_unit("ns").value)

    dec_qi = _asof_quote_idx(q_ns, dec_ns)
    entry_qi = _asof_quote_idx(q_ns, entry_ns)
    if dec_qi < 0 or entry_qi < 0:
        raise ValueError(f"Order {oid}: no prior quote available before decision/entry timestamp")

    dec_mid = float(stream["mid_px"][dec_qi])
    entry_mid = float(stream["mid_px"][entry_qi])
    entry_bid = float(stream["bid_px"][entry_qi])
    entry_ask = float(stream["ask_px"][entry_qi])
    aggr_px = entry_ask if side == 1 else entry_bid
    limit_px = _resolve_limit_price(
        row,
        stream,
        side=side,
        dec_qi=dec_qi,
        has_limit_col="limit_px" in columns,
        tick_size=tick_size,
    )

    marketable = (side == 1 and limit_px >= entry_ask - EPS) or (
        side == -1 and limit_px <= entry_bid + EPS
    )
    if marketable:
        init_q, pass_filled, fb_filled, unfilled = 0.0, 0.0, qty, 0.0
        avg_px, ttf_s, fill_ref_ns, total_fee_raw = aggr_px, 0.0, entry_ns, taker_fee
    else:
        init_q, pass_filled, first_ns, last_ns = _simulate_passive_path(
            stream,
            side=side,
            qty=qty,
            limit_px=limit_px,
            entry_ns=entry_ns,
            expiry_ns=expiry_ns,
            matching=matching,
            cancel_model=cancel_model,
        )
        rem = qty - pass_filled
        if rem > EPS and fallback == "cross":
            exp_qi = _asof_quote_idx(q_ns, expiry_ns)
            fb_px = (
                float(stream["ask_px"][exp_qi]) if side == 1 else float(stream["bid_px"][exp_qi])
            )
            fb_filled, unfilled = rem, 0.0
            avg_px = (pass_filled * limit_px + fb_filled * fb_px) / qty
            total_fee_raw = (pass_filled * maker_fee + fb_filled * taker_fee) / qty
            fill_ref_ns = expiry_ns
        else:
            fb_filled, unfilled = 0.0, rem
            avg_px = limit_px if pass_filled > EPS else math.nan
            total_fee_raw = maker_fee if pass_filled > EPS else 0.0
            fill_ref_ns = int(last_ns) if not math.isnan(last_ns) else entry_ns
        ttf_s = (first_ns - entry_ns) / 1e9 if not math.isnan(first_ns) else math.nan

    dec_fut_ns = int((dec_ts + pd.to_timedelta(markout_horizon_s, unit="s")).as_unit("ns").value)
    dec_fut_mid = (
        float(stream["mid_px"][_asof_quote_idx(q_ns, dec_fut_ns)])
        if dec_fut_ns <= int(q_ns[-1])
        else math.nan
    )
    fill_fut_ns = int(fill_ref_ns + round(markout_horizon_s * 1e9))
    fill_fut_mid = (
        float(stream["mid_px"][_asof_quote_idx(q_ns, fill_fut_ns)])
        if (pass_filled + fb_filled > EPS and fill_fut_ns <= int(q_ns[-1]))
        else math.nan
    )

    # Cost vs decision mid (cancel fallback charges opportunity cost on unfilled qty)
    aggr_cost = _scale_diff(
        side * (aggr_px - dec_mid) + taker_fee, dec_mid, unit, tick_size, dv01_per_price_unit
    )
    if unfilled > EPS and math.isfinite(dec_fut_mid):
        filled_part = (pass_filled / qty) * (side * (limit_px - dec_mid) + maker_fee)
        unfilled_part = (unfilled / qty) * side * (dec_fut_mid - dec_mid)
        pass_cost = _scale_diff(
            filled_part + unfilled_part, dec_mid, unit, tick_size, dv01_per_price_unit
        )
    elif unfilled <= EPS:
        pass_cost = _scale_diff(
            side * (avg_px - dec_mid) + total_fee_raw,
            dec_mid,
            unit,
            tick_size,
            dv01_per_price_unit,
        )
    else:
        pass_cost = math.nan

    mo_dec = _scale_diff(
        side * (dec_fut_mid - dec_mid), dec_mid, unit, tick_size, dv01_per_price_unit
    )
    mo_fill = (
        _scale_diff(side * (fill_fut_mid - avg_px), dec_mid, unit, tick_size, dv01_per_price_unit)
        if math.isfinite(avg_px) and math.isfinite(fill_fut_mid)
        else math.nan
    )
    return OrderSimResult(
        order_id=oid,
        side=side,
        qty=qty,
        decision_ts=dec_ts.isoformat(),
        entry_ts=entry_ts.isoformat(),
        decision_mid=dec_mid,
        entry_mid=entry_mid,
        limit_px=limit_px,
        initial_q_ahead=init_q,
        passive_filled_qty=pass_filled,
        fallback_filled_qty=fb_filled,
        unfilled_qty=unfilled,
        avg_fill_px=avg_px,
        passive_fill_rate=pass_filled / qty,
        time_to_first_fill_s=ttf_s,
        was_marketable_at_entry=marketable,
        passive_cost_vs_decision_mid=pass_cost,
        aggressive_cost_vs_decision_mid=aggr_cost,
        post_markout_from_decision=mo_dec,
        post_markout_from_fill=mo_fill,
    )


def simulate_orders(
    orders: pd.DataFrame,
    quotes: pd.DataFrame,
    trades: pd.DataFrame,
    *,
    matching: str = "fifo",
    cancel_model: str = "proportional",
    fallback: str = "cancel",
    default_latency_ms: float = 5.0,
    default_ttl_s: float = 10.0,
    markout_horizon_s: float = 30.0,
    unit: str = "bps",
    tick_size: float | None = None,
    dv01_per_price_unit: float | None = None,
    maker_fee: float = 0.0,
    taker_fee: float = 0.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Simulate a table of candidate passive limit orders against L1 quotes and trades."""
    if matching not in VALID_MATCHING:
        raise ValueError(f"matching must be one of {VALID_MATCHING}")
    if cancel_model not in VALID_CANCEL:
        raise ValueError(f"cancel_model must be one of {VALID_CANCEL}")
    if fallback not in VALID_FALLBACK:
        raise ValueError(f"fallback must be one of {VALID_FALLBACK}")
    for req in ("order_id", "decision_ts", "side", "qty"):
        if req not in orders.columns:
            raise ValueError(f"Orders table missing column {req!r}")
    if "limit_px" not in orders.columns and "offset_ticks" not in orders.columns:
        raise ValueError("Orders table requires either 'limit_px' or 'offset_ticks'")

    stream = _prepare_market_stream(quotes, trades)
    cols = set(orders.columns)
    results = [
        _simulate_single_order(
            row,
            stream,
            columns=cols,
            matching=matching,
            cancel_model=cancel_model,
            fallback=fallback,
            default_latency_ms=default_latency_ms,
            default_ttl_s=default_ttl_s,
            markout_horizon_s=markout_horizon_s,
            unit=unit,
            tick_size=tick_size,
            dv01_per_price_unit=dv01_per_price_unit,
            maker_fee=maker_fee,
            taker_fee=taker_fee,
        )
        for _, row in orders.iterrows()
    ]
    out_df = pd.DataFrame([asdict(r) for r in results])
    summary = _summarize_sim(
        out_df,
        matching=matching,
        cancel_model=cancel_model,
        fallback=fallback,
        unit=unit,
        markout_horizon_s=markout_horizon_s,
    )
    return out_df, summary


def _summarize_sim(
    df: pd.DataFrame,
    *,
    matching: str,
    cancel_model: str,
    fallback: str,
    unit: str,
    markout_horizon_s: float,
) -> dict[str, Any]:
    """Summarize fill rates, conditional markouts (filled vs missed), and style comparison."""
    total_qty = float(df["qty"].sum())
    pass_qty = float(df["passive_filled_qty"].sum())
    fb_qty = float(df["fallback_filled_qty"].sum())
    unfill_qty = float(df["unfilled_qty"].sum())

    filled_mask = df["passive_filled_qty"] > EPS
    missed_mask = (df["passive_filled_qty"] <= EPS) & (~df["was_marketable_at_entry"])

    def _safe_mean(series: pd.Series) -> float:
        vals = series.to_numpy(dtype=float)
        fin = vals[np.isfinite(vals)]
        return float(np.mean(fin)) if len(fin) else math.nan

    filled_dec_mo = _safe_mean(df.loc[filled_mask, "post_markout_from_decision"])
    missed_dec_mo = _safe_mean(df.loc[missed_mask, "post_markout_from_decision"])
    # Selection gap: missed orders moving more favorably than filled orders = winner's curse (>0)
    selection_gap = (
        missed_dec_mo - filled_dec_mo
        if (math.isfinite(missed_dec_mo) and math.isfinite(filled_dec_mo))
        else math.nan
    )

    pass_cost = _safe_mean(df["passive_cost_vs_decision_mid"])
    aggr_cost = _safe_mean(df["aggressive_cost_vs_decision_mid"])
    return {
        "matching": matching,
        "cancel_model": cancel_model,
        "fallback": fallback,
        "unit": unit,
        "markout_horizon_s": markout_horizon_s,
        "n_orders": len(df),
        "total_qty": total_qty,
        "passive_fill_qty_share": pass_qty / total_qty if total_qty > 0 else math.nan,
        "fallback_fill_qty_share": fb_qty / total_qty if total_qty > 0 else math.nan,
        "unfilled_qty_share": unfill_qty / total_qty if total_qty > 0 else math.nan,
        "order_any_passive_fill_rate": float(filled_mask.mean()) if len(df) else math.nan,
        "marketable_at_entry_rate": float(df["was_marketable_at_entry"].mean())
        if len(df)
        else math.nan,
        "mean_time_to_first_fill_s": _safe_mean(df["time_to_first_fill_s"]),
        "filled_decision_markout": filled_dec_mo,
        "missed_decision_markout": missed_dec_mo,
        "adverse_selection_gap": selection_gap,
        "filled_post_fill_markout": _safe_mean(df.loc[filled_mask, "post_markout_from_fill"]),
        "passive_strategy_cost": pass_cost,
        "immediate_aggressive_cost": aggr_cost,
        "passive_advantage_over_aggressive": aggr_cost - pass_cost,
    }


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI parser for queue simulator."""
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--orders", required=True, help="Candidate orders CSV/Parquet.")
    ap.add_argument(
        "--quotes",
        required=True,
        help="L1 quotes CSV/Parquet (ts, bid_px, bid_sz, ask_px, ask_sz).",
    )
    ap.add_argument("--trades", required=True, help="Trades CSV/Parquet (ts, trade_px, trade_sz).")
    ap.add_argument("--matching", choices=VALID_MATCHING, default="fifo")
    ap.add_argument("--cancel-model", choices=VALID_CANCEL, default="proportional")
    ap.add_argument("--fallback", choices=VALID_FALLBACK, default="cancel")
    ap.add_argument("--latency-ms", type=float, default=5.0)
    ap.add_argument("--ttl-s", type=float, default=10.0)
    ap.add_argument("--markout-s", type=float, default=30.0)
    ap.add_argument("--unit", choices=VALID_UNITS, default="bps")
    ap.add_argument("--tick-size", type=float)
    ap.add_argument("--dv01", type=float)
    ap.add_argument(
        "--maker-fee", type=float, default=0.0, help="Explicit maker fee in raw price units."
    )
    ap.add_argument(
        "--taker-fee", type=float, default=0.0, help="Explicit taker fee in raw price units."
    )
    ap.add_argument("--out", help="Optional JSON summary path.")
    ap.add_argument("--orders-out", help="Optional CSV path for per-order simulation results.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for queue_sim."""
    args = _build_parser().parse_args(argv)
    out_df, summary = simulate_orders(
        orders=read_table(args.orders),
        quotes=read_table(args.quotes),
        trades=read_table(args.trades),
        matching=args.matching,
        cancel_model=args.cancel_model,
        fallback=args.fallback,
        default_latency_ms=args.latency_ms,
        default_ttl_s=args.ttl_s,
        markout_horizon_s=args.markout_s,
        unit=args.unit,
        tick_size=args.tick_size,
        dv01_per_price_unit=args.dv01,
        maker_fee=args.maker_fee,
        taker_fee=args.taker_fee,
    )
    if args.orders_out:
        out_df.to_csv(args.orders_out, index=False)
    if args.out:
        Path(args.out).write_text(json.dumps(_jsonable(summary), indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(_jsonable(summary), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
