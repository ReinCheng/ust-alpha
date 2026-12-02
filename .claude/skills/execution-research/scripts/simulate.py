#!/usr/bin/env python3
"""Deterministic synthetic LOB & execution datasets with KNOWN ground-truth answers.

Generates test tables so researchers can verify every execution-research script
before trusting it on real fills or market data:

  fills          UTC quotes + fills with controllable spread, passive share, and adverse selection.
  lob            UTC L1 quotes + trades + passive orders with FIFO/winner's-curse dynamics.
  parent-orders  Parent orders + child fills with exact delay, impact, opportunity cost, and fees.
  profile        Intraday expected volume & volatility curve (futures / equity U-shape).
  dirty          Quotes + fills with injected execution data bugs and ground-truth manifest.

Dependencies: Python 3.11+, numpy, pandas, scipy only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd


def sim_fills_and_quotes(
    *,
    n_fills: int = 200,
    base_price: float = 110.0,
    tick_size: float = 0.015625,
    passive_share: float = 0.5,
    passive_adverse_ticks: float = 1.5,
    aggressive_impact_ticks: float = 0.4,
    maker_fee_ticks: float = 0.0,
    taker_fee_ticks: float = 0.1,
    seed: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate deterministic quote and fill tables with known adverse selection and spread.

    Each fill occurs on a 1-second quote grid separated by 120s so markout windows up to 60s
    never overlap between fills.
    """
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2025-01-06T13:30:00Z")
    half_spread = 0.5 * tick_size

    q_rows: list[dict[str, object]] = []
    f_rows: list[dict[str, object]] = []
    mid = base_price

    for idx in range(n_fills):
        base_ts = t0 + pd.Timedelta(seconds=idx * 120)
        side = 1 if rng.random() < 0.5 else -1
        is_passive = rng.random() < passive_share
        qty = float(rng.integers(5, 30))

        # Pre-fill quote at t=0
        q_rows.append(
            {
                "ts": base_ts.isoformat(),
                "instrument": "TY",
                "bid_px": mid - half_spread,
                "bid_sz": 250.0,
                "ask_px": mid + half_spread,
                "ask_sz": 250.0,
            }
        )

        fill_px = (mid - side * half_spread) if is_passive else (mid + side * half_spread)
        fee = (maker_fee_ticks if is_passive else taker_fee_ticks) * tick_size
        f_rows.append(
            {
                "fill_id": f"F{idx:05d}",
                "ts": (base_ts + pd.Timedelta(milliseconds=50)).isoformat(),
                "instrument": "TY",
                "side": side,
                "qty": qty,
                "fill_px": fill_px,
                "fee": fee,
                "liquidity_flag": "passive" if is_passive else "aggressive",
            }
        )

        # Controlled post-fill trajectory across horizons 0.1s, 1s, 5s, 30s, 60s
        # Passive fills suffer adverse drift (-side * passive_adverse_ticks);
        # Aggressive fills realize positive permanent impact (+side * aggressive_impact_ticks).
        target_shift = (
            -side * passive_adverse_ticks * tick_size
            if is_passive
            else side * aggressive_impact_ticks * tick_size
        )
        noise = rng.normal(0.0, 0.15 * tick_size)
        for sec, frac in ((0.1, 0.2), (1.0, 0.5), (5.0, 0.8), (30.0, 1.0), (60.0, 1.0)):
            m_h = mid + frac * target_shift + noise * frac
            q_rows.append(
                {
                    "ts": (
                        base_ts + pd.Timedelta(milliseconds=50) + pd.Timedelta(seconds=sec)
                    ).isoformat(),
                    "instrument": "TY",
                    "bid_px": m_h - half_spread,
                    "bid_sz": 250.0,
                    "ask_px": m_h + half_spread,
                    "ask_sz": 250.0,
                }
            )
        mid = mid + target_shift + rng.normal(0.0, 0.25 * tick_size)

    return pd.DataFrame(f_rows), pd.DataFrame(q_rows)


def sim_lob_queue_study(
    n_orders: int = 80,
    base_price: float = 110.0,
    tick_size: float = 0.015625,
    toxic_prob: float = 0.45,
    seed: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate L1 quotes, trades, and candidate passive orders exhibiting winner's curse.

    In `toxic` episodes, informed sellers sweep through our bid queue -> we get filled and
    mid drops by 2 ticks. In `favorable` episodes, price runs away +2 ticks before our
    resting bid fills -> we miss the fill and forfeit the favorable move.
    """
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2025-01-07T14:00:00Z")
    half = 0.5 * tick_size

    q_rows: list[dict[str, object]] = []
    t_rows: list[dict[str, object]] = []
    o_rows: list[dict[str, object]] = []
    mid = base_price

    for idx in range(n_orders):
        base_ts = t0 + pd.Timedelta(seconds=idx * 90)
        side = 1 if idx % 2 == 0 else -1
        qty = 10.0
        touch_px = mid - half if side == 1 else mid + half
        init_depth = 50.0

        q_rows.append(
            {
                "ts": base_ts.isoformat(),
                "bid_px": mid - half,
                "bid_sz": init_depth,
                "ask_px": mid + half,
                "ask_sz": init_depth,
            }
        )
        o_rows.append(
            {
                "order_id": f"ORD{idx:04d}",
                "decision_ts": (base_ts + pd.Timedelta(milliseconds=10)).isoformat(),
                "side": side,
                "qty": qty,
                "limit_px": touch_px,
                "latency_ms": 5.0,
                "ttl_s": 10.0,
            }
        )

        is_toxic = rng.random() < toxic_prob
        if is_toxic:
            # Informed sweep clears 50 ahead + our 10 -> fills us, then moves mid -2 ticks
            t_rows.append(
                {
                    "ts": (base_ts + pd.Timedelta(seconds=1)).isoformat(),
                    "trade_px": touch_px,
                    "trade_sz": 65.0,
                }
            )
            new_mid = mid - side * 2.0 * tick_size
            q_rows.append(
                {
                    "ts": (base_ts + pd.Timedelta(seconds=2)).isoformat(),
                    "bid_px": new_mid - half,
                    "bid_sz": init_depth,
                    "ask_px": new_mid + half,
                    "ask_sz": init_depth,
                }
            )
            q_rows.append(
                {
                    "ts": (base_ts + pd.Timedelta(seconds=35)).isoformat(),
                    "bid_px": new_mid - half,
                    "bid_sz": init_depth,
                    "ask_px": new_mid + half,
                    "ask_sz": init_depth,
                }
            )
            mid = new_mid
        else:
            # Favorable move: small trade misses our queue, then price runs +2 ticks away
            t_rows.append(
                {
                    "ts": (base_ts + pd.Timedelta(seconds=1)).isoformat(),
                    "trade_px": touch_px,
                    "trade_sz": 15.0,
                }
            )
            new_mid = mid + side * 2.0 * tick_size
            q_rows.append(
                {
                    "ts": (base_ts + pd.Timedelta(seconds=2)).isoformat(),
                    "bid_px": new_mid - half,
                    "bid_sz": init_depth,
                    "ask_px": new_mid + half,
                    "ask_sz": init_depth,
                }
            )
            q_rows.append(
                {
                    "ts": (base_ts + pd.Timedelta(seconds=35)).isoformat(),
                    "bid_px": new_mid - half,
                    "bid_sz": init_depth,
                    "ask_px": new_mid + half,
                    "ask_sz": init_depth,
                }
            )
            mid = new_mid

    return pd.DataFrame(o_rows), pd.DataFrame(q_rows), pd.DataFrame(t_rows)


def sim_parent_orders(
    *,
    n_orders: int = 40,
    base_price: float = 100.0,
    delay_bps: float = 4.0,
    exec_bps: float = 3.0,
    unfilled_share: float = 0.2,
    opp_drift_bps: float = 12.0,
    fee_bps: float = 0.5,
    seed: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate parent orders and child fills with known IS decomposition components."""
    rng = np.random.default_rng(seed)
    p_rows: list[dict[str, object]] = []
    c_rows: list[dict[str, object]] = []

    for idx in range(n_orders):
        oid = f"P{idx:04d}"
        side = 1 if idx % 2 == 0 else -1
        target_qty = float(rng.integers(500, 2000))
        dec_px = base_price * (1.0 + rng.normal(0.0, 0.01))
        arr_px = dec_px * (1.0 + side * (delay_bps + rng.normal(0.0, 0.4)) / 1e4)
        end_px = dec_px * (1.0 + side * (opp_drift_bps + rng.normal(0.0, 1.0)) / 1e4)
        post_px = arr_px * (1.0 + side * (0.6 * exec_bps) / 1e4)
        vwap_px = arr_px * (1.0 + side * (0.8 * exec_bps) / 1e4)

        filled_total = target_qty * (1.0 - unfilled_share)
        n_children = 4
        child_qtys = np.full(n_children, filled_total / n_children)
        p_rows.append(
            {
                "order_id": oid,
                "side": side,
                "target_qty": target_qty,
                "decision_px": round(dec_px, 6),
                "arrival_px": round(arr_px, 6),
                "end_px": round(end_px, 6),
                "post_trade_px": round(post_px, 6),
                "interval_vwap_px": round(vwap_px, 6),
            }
        )
        for j, q_c in enumerate(child_qtys):
            # Progressive intraday drift + spread across children
            mid_c = arr_px * (1.0 + side * (exec_bps * 0.6 * (j + 1) / n_children) / 1e4)
            fill_c = mid_c * (1.0 + side * (exec_bps * 0.4) / 1e4)
            fee_c = q_c * dec_px * (fee_bps / 1e4)
            c_rows.append(
                {
                    "order_id": oid,
                    "child_id": f"{oid}_C{j}",
                    "qty": round(float(q_c), 6),
                    "fill_px": round(float(fill_c), 6),
                    "fill_mid_px": round(float(mid_c), 6),
                    "fee": round(float(fee_c), 6),
                }
            )

    return pd.DataFrame(p_rows), pd.DataFrame(c_rows)


def sim_volume_profile(n_steps: int = 12, total_volume: float = 12000.0) -> pd.DataFrame:
    """Generate a realistic U-shaped intraday expected volume and volatility profile."""
    grid = np.linspace(-1.0, 1.0, n_steps)
    raw_weights = 1.0 + 1.5 * (grid**2)
    weights = raw_weights / np.sum(raw_weights)
    vols = total_volume * weights
    sig_mult = 0.85 + 0.45 * (grid**2)
    return pd.DataFrame(
        {
            "step": np.arange(1, n_steps + 1),
            "expected_volume": np.round(vols, 2),
            "volume_share": np.round(weights, 6),
            "vol_multiplier": np.round(sig_mult, 4),
        }
    )


def sim_dirty_execution(seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Generate execution tables with known injected bugs for audit verification."""
    fills, quotes = sim_fills_and_quotes(n_fills=40, seed=seed)
    injected: dict[str, int] = {}

    # 1. Crossed quotes (bid > ask) on 3 rows
    quotes.loc[quotes.index[5:8], "bid_px"] = quotes.loc[quotes.index[5:8], "ask_px"] + 0.05
    injected["crossed_quotes"] = 3

    # 2. Backward quote timestamp on 1 row
    quotes.loc[quotes.index[20], "ts"] = quotes.loc[quotes.index[18], "ts"]
    injected["backward_quote_ts"] = 1

    # 3. Duplicate fill_id (2 duplicates)
    dups = fills.iloc[[3, 4]].copy()
    fills = pd.concat([fills, dups], ignore_index=True)
    injected["duplicate_fill_id"] = 2

    # 4. Invalid side on 2 rows
    fills["side"] = fills["side"].astype(object)
    fills.loc[fills.index[10:12], "side"] = "UNKNOWN"
    injected["invalid_fill_side"] = 2

    # 5. Fill before first quote (1 row)
    early_ts = pd.Timestamp(quotes["ts"].iloc[0]) - pd.Timedelta(seconds=30)
    fills.loc[fills.index[0], "ts"] = early_ts.isoformat()
    injected["fills_before_first_quote"] = 1

    # 6. Fill far outside BBO band (1 row)
    fills.loc[fills.index[15], "fill_px"] = float(fills.loc[fills.index[15], "fill_px"]) + 2.0
    injected["fill_outside_bbo_band"] = 1

    return fills, quotes, injected


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI parser for execution data simulator."""
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("kind", choices=["fills", "lob", "parent-orders", "profile", "dirty"])
    ap.add_argument("--out-dir", required=True, help="Directory where CSVs are written.")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, help="Number of fills, orders, or steps.")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for simulate."""
    args = _build_parser().parse_args(argv)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    if args.kind == "fills":
        fills, quotes = sim_fills_and_quotes(n_fills=args.n or 200, seed=args.seed)
        fills.to_csv(out / "fills.csv", index=False)
        quotes.to_csv(out / "quotes.csv", index=False)
        print(f"wrote fills.csv ({len(fills)}) and quotes.csv ({len(quotes)})")
    elif args.kind == "lob":
        orders, quotes, trades = sim_lob_queue_study(n_orders=args.n or 80, seed=args.seed)
        orders.to_csv(out / "orders.csv", index=False)
        quotes.to_csv(out / "quotes.csv", index=False)
        trades.to_csv(out / "trades.csv", index=False)
        print(
            f"wrote orders.csv ({len(orders)}), quotes.csv ({len(quotes)}), "
            f"trades.csv ({len(trades)})"
        )
    elif args.kind == "parent-orders":
        parents, children = sim_parent_orders(n_orders=args.n or 40, seed=args.seed)
        parents.to_csv(out / "parent_orders.csv", index=False)
        children.to_csv(out / "child_fills.csv", index=False)
        print(f"wrote parent_orders.csv ({len(parents)}) and child_fills.csv ({len(children)})")
    elif args.kind == "profile":
        prof = sim_volume_profile(n_steps=args.n or 12)
        prof.to_csv(out / "volume_profile.csv", index=False)
        print(f"wrote volume_profile.csv ({len(prof)})")
    else:
        fills, quotes, injected = sim_dirty_execution(seed=args.seed)
        fills.to_csv(out / "fills_dirty.csv", index=False)
        quotes.to_csv(out / "quotes_dirty.csv", index=False)
        print(json.dumps(injected, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
