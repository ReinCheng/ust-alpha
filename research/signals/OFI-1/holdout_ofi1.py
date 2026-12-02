#!/usr/bin/env python3
r"""OFI-1b holdout run (Claude), exactly as fixed in ``HOLDOUT.md``; run once.

Usage:
    uv run --locked python scripts/study_extract_ofi1.py --holdout-run
    USTALPHA_DATA_DIR=data/studies/ofi1_full uv run --locked python \
        research/signals/OFI-1/holdout_ofi1.py --check-development
    USTALPHA_DATA_DIR=data/studies/ofi1_full uv run --locked python \
        research/signals/OFI-1/holdout_ofi1.py            # the one run

Reuses ``claude/round2.py`` (variant ``v01``); writes ``holdout_ofi1.json`` (aggregates at
USD 3k only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ofi1_r2", HERE / "claude" / "round2.py")
assert spec
assert spec.loader
r2 = importlib.util.module_from_spec(spec)
sys.modules["ofi1_r2"] = r2
spec.loader.exec_module(r2)
st, desk_cost, ofi1 = r2.st, r2.desk_cost, r2.ofi1
# The study helper knows only the windows the researchers could read; the holdout window comes
# from configs/holdouts.toml [ofi1] (2023-01-01 .. 2025-07-31). This adds no rule change.
st.WINDOWS["holdout"] = (dt.date(2023, 1, 1), dt.date(2025, 7, 31))


def strip(d: object) -> object:
    """Drop desk views by size (private) from an evaluate() result."""
    if isinstance(d, dict):
        return {k: strip(v) for k, v in d.items() if k != "desk_view"}
    return d


def main() -> int:
    """Check development, or run the holdout once."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check-development", action="store_true")
    a = ap.parse_args()
    cost = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")
    root = HERE.parents[2]
    fc = pd.read_csv(root / "configs" / "calendars" / "fomc_events.csv")
    fomc = set(pd.to_datetime(fc.loc[fc["scheduled"] == 1, "date"]).dt.date)
    v01 = next(v for v in r2.VARIANTS if v[0] == "v01")
    days = st.trading_days()
    if a.check_development:
        dev = [d for d in days if st.window_of(d) == "development"]
        res = r2.evaluate(r2.Panel(dev, "tick"), v01, fomc, cost, ("development",))["development"]
        print(f"development daily net {res['daily_net_bp']:+.4f} bp, NW t {res['nw_t']:.2f} "
              "(round 2: +0.056, t 4.01)")  # fmt: skip
        return 0
    hold = [d for d in days if st.window_of(d) == "holdout"]
    if not hold:
        print("no holdout days: point USTALPHA_DATA_DIR at data/studies/ofi1_full", file=sys.stderr)
        return 2
    out_path = HERE / "holdout_ofi1.json"
    if out_path.exists():
        print("holdout already run: holdout_ofi1.json exists", file=sys.stderr)
        return 3
    res = strip(r2.evaluate(r2.Panel(hold, "tick"), v01, fomc, cost, ("holdout",)))["holdout"]
    h = res
    verdict = (
        "rejected" if h["daily_net_bp"] <= 0 else ("validated" if h["nw_t"] >= 1.5 else "watch")
    )
    out = {
        "rule": "v01 (merged OFI-1b)",
        "spec": list(v01),
        "window": [str(hold[0]), str(hold[-1])],
        "holdout": h,
        "verdict": verdict,
    }
    out_path.write_text(json.dumps(out, indent=1, default=float) + "\n")
    line = f"{h['daily_net_bp']:+.4f} bp/day, t {h['nw_t']:.2f}, ${h['usd_per_day']:.0f}/day"
    print(f"holdout {line} -> {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
