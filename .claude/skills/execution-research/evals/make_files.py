#!/usr/bin/env python3
"""Generate deterministic eval input files for execution-research (not committed)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def _load_simulate() -> Any:
    """Load scripts/simulate.py without mutating sys.path."""
    sim_path = HERE.parent / "scripts" / "simulate.py"
    spec = importlib.util.spec_from_file_location("exr_eval_simulate", sim_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {sim_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["exr_eval_simulate"] = mod
    spec.loader.exec_module(mod)
    return mod


def main(out_root: Path | None = None) -> int:
    """Write every eval case's deterministic input files."""
    sim = _load_simulate()
    root = out_root if out_root is not None else HERE

    # Case 1: toxic-passive-markouts
    c1 = root / "toxic-passive-markouts" / "files"
    c1.mkdir(parents=True, exist_ok=True)
    fills, quotes = sim.sim_fills_and_quotes(
        n_fills=200,
        base_price=110.0,
        tick_size=0.015625,
        passive_share=0.5,
        passive_adverse_ticks=1.5,
        aggressive_impact_ticks=0.4,
        maker_fee_ticks=0.0,
        taker_fee_ticks=0.1,
        seed=31,
    )
    fills.to_csv(c1 / "fills.csv", index=False)
    quotes.to_csv(c1 / "quotes.csv", index=False)

    # Case 2: shortfall-and-schedule
    c2 = root / "shortfall-and-schedule" / "files"
    c2.mkdir(parents=True, exist_ok=True)
    parents, children = sim.sim_parent_orders(
        n_orders=40,
        base_price=100.0,
        delay_bps=4.0,
        exec_bps=3.0,
        unfilled_share=0.25,
        opp_drift_bps=12.0,
        fee_bps=0.5,
        seed=32,
    )
    profile = sim.sim_volume_profile(n_steps=12, total_volume=50_000.0)
    parents.to_csv(c2 / "parent_orders.csv", index=False)
    children.to_csv(c2 / "child_fills.csv", index=False)
    profile.to_csv(c2 / "volume_profile.csv", index=False)

    # Case 3: dirty-execution-audit
    c3 = root / "dirty-execution-audit" / "files"
    c3.mkdir(parents=True, exist_ok=True)
    dirty_fills, dirty_quotes, _ = sim.sim_dirty_execution(seed=33)
    dirty_fills.to_csv(c3 / "fills_dirty.csv", index=False)
    dirty_quotes.to_csv(c3 / "quotes_dirty.csv", index=False)
    orders, lob_quotes, lob_trades = sim.sim_lob_queue_study(
        n_orders=60,
        base_price=110.0,
        tick_size=0.015625,
        toxic_prob=0.5,
        seed=34,
    )
    orders.to_csv(c3 / "lob_orders.csv", index=False)
    lob_quotes.to_csv(c3 / "lob_quotes.csv", index=False)
    lob_trades.to_csv(c3 / "lob_trades.csv", index=False)

    print("execution-research eval files written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
