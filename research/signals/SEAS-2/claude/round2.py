#!/usr/bin/env python3
"""SEAS-2 round 2 (Claude): the Globex reopen hour only.

Usage: uv run --locked python research/signals/SEAS-2/claude/round2.py

Amendment 1 of the pre-registration: at most 10 variants, declared below before any is scored
(contract ZN, ZF or UB; entry 18:00 or 18:05; hold 30, 45 or 60 minutes; optional condition on the
previous session's 15:00-17:00 move, known at 18:00). Pick = highest development desk-net
Newey-West t; holdout only if that t >= 2.5 and validation desk net > 0, else SEAS-2 is closed.
Prices as in round 1 (``study.py``): the open of the entry minute, else the last close before it.
Desk cost at USD 3k DV01 per order; for the pick also gross, one tick + USD 2.50, entry one minute
later and results by year. Writes ``round2.json``.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import study as s1  # round-1 code, unchanged

from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

HERE = Path(__file__).resolve().parent
GATE_T = 2.5

# id, contract, entry, hold (minutes), condition on the previous 15:00-17:00 move. Declared
# 2026-12-02 before scoring. Conditions: "long" always long; "after_down" long only after a
# falling close; "after_up" long only after a rising close; "big" long only after a move larger
# than its trailing 60-session median; "fade" position = -sign(previous move).
FIELDS = (
    "id",
    "contract",
    "entry",
    "hold",
    "condition",
)  # declared variants are written as labelled records
VARIANTS: list[tuple[str, str, str, int, str]] = [
    ("V01", "ZN", "18:00", 60, "long"),  # the round-1 hour, the reference point
    ("V02", "ZN", "18:00", 45, "long"),
    ("V03", "ZN", "18:00", 30, "long"),
    ("V04", "ZN", "18:05", 60, "long"),
    ("V05", "ZF", "18:00", 60, "long"),
    ("V06", "UB", "18:00", 60, "long"),
    ("V07", "ZN", "18:00", 60, "after_down"),
    ("V08", "ZN", "18:00", 60, "after_up"),
    ("V09", "ZN", "18:00", 60, "big"),
    ("V10", "ZN", "18:00", 60, "fade"),
]


def record(v: tuple[object, ...]) -> dict[str, object]:
    """A declared variant as a labelled record."""
    return dict(zip(FIELDS, v, strict=True))


def prev_close_move(g: s1.Grid) -> np.ndarray:
    """Per session: the previous session's 15:00 -> 17:00 return (NaN if not consecutive)."""
    p15, p17 = g.price_at(s1.clock("15:00")), g.ff[:, s1.N_MIN - 1]
    out = np.full(len(g.days), np.nan)
    for i in range(1, len(g.days)):
        if (g.days[i] - g.days[i - 1]).days <= 4:
            out[i] = p17[i - 1] / p15[i - 1] - 1
    return out


def position(g: s1.Grid, cond: str) -> np.ndarray:
    """Position per session (+1 long, -1 short, 0 flat) from information known at 18:00."""
    m = prev_close_move(g)
    ones = np.ones(len(g.days))
    match cond:
        case "long":
            return ones
        case "after_down":
            return np.where(m < 0, 1.0, 0.0)
        case "after_up":
            return np.where(m > 0, 1.0, 0.0)
        case "big":
            med = pd.Series(np.abs(m)).rolling(60, min_periods=20).median().shift(1).to_numpy()
            return np.where(np.abs(m) > med, 1.0, 0.0)
        case "fade":
            return -np.sign(np.nan_to_num(m))
    msg = f"unknown condition {cond}"
    raise ValueError(msg)


def trade(g: s1.Grid, entry: str, hold: int, pos: np.ndarray, delay: int = 0) -> np.ndarray:
    """Gross yield bp per session of ``pos`` held from entry (+delay) for ``hold`` minutes."""
    k = s1.clock(entry) + delay
    a, b = g.price_at(k), g.price_at(k + hold)
    return pos * 1e4 * (b / a - 1) / g.dur


def stats(g: s1.Grid, pos: np.ndarray, gross: np.ndarray, cost: np.ndarray | float
          ) -> dict[str, dict[str, float]]:  # fmt: skip
    """Daily net per window; flat sessions count as zero, unpriced sessions are dropped."""
    net = np.where(pos != 0, gross - np.abs(pos) * cost, 0.0)
    net = np.where(np.isfinite(gross) | (pos == 0), net, np.nan)
    traded = (pos != 0) & np.isfinite(gross)
    return {w: s1.summary(net[g.window == w], int(traded[g.window == w].sum())) for w in s1.WINDOWS}


def main() -> int:
    """Score the declared variants, pick by development t, apply the gate, write round2.json."""
    cost = desk_cost.load(seas2.study_dir() / "desk_cost.toml")
    days = s1.sessions_ok()
    grids = {r: s1.Grid(r, days) for r in sorted({v[1] for v in VARIANTS})}
    rt = {r: cost[r].round_trip_bp(s1.SIZE_K) for r in grids}
    out: dict[str, object] = {"study": "SEAS-2", "round": 2, "researcher": "claude",
                              "size_k_dv01": s1.SIZE_K, "declared": [record(v) for v in VARIANTS],
                              "n_variants": len(VARIANTS), "variants": {}}  # fmt: skip
    res = out["variants"]
    for vid, r, entry, hold, cond in VARIANTS:
        g = grids[r]
        pos = position(g, cond)
        res[vid] = stats(g, pos, trade(g, entry, hold, pos), rt[r])  # type: ignore[index]
        d, v = res[vid]["development"], res[vid]["validation"]  # type: ignore[index]
        print(f"{vid} {r} {entry} h{hold} {cond}: dev {d['daily_net_bp']:+.4f} (t {d['nw_t']:+.2f})"
              f" val {v['daily_net_bp']:+.4f} (t {v['nw_t']:+.2f})")  # fmt: skip
    pick = max(res, key=lambda k: res[k]["development"]["nw_t"]  # type: ignore[index]
               if np.isfinite(res[k]["development"]["nw_t"]) else -math.inf)  # type: ignore[index]  # fmt: skip
    _, r, entry, hold, cond = next(v for v in VARIANTS if v[0] == pick)
    g = grids[r]
    pos = position(g, cond)
    gross = trade(g, entry, hold, pos)
    dev, val = res[pick]["development"], res[pick]["validation"]  # type: ignore[index]
    gate = bool(dev["nw_t"] >= GATE_T and val["daily_net_bp"] > 0)
    net = np.where(pos != 0, gross - np.abs(pos) * rt[r], 0.0)
    yr = pd.Series(net, index=[d.year for d in g.days]).groupby(level=0).mean()
    out["pick"] = {
        "id": pick, "spec": record((pick, r, entry, hold, cond)), "desk": res[pick],  # type: ignore[index]
        "gross": stats(g, pos, gross, 0.0),
        "stress_one_tick": stats(g, pos, gross, g.stress_bp(s1.clock(entry))),
        "entry_one_minute_later": stats(g, pos, trade(g, entry, hold, pos, delay=1), rt[r]),
        "by_year_daily_net_bp": {str(k): float(v) for k, v in yr.items()},
        "gate": {"dev_t_min": GATE_T, "passes": gate},
    }  # fmt: skip
    out["n_positive_dev_and_val"] = sum(
        1
        for v in res.values()  # type: ignore[union-attr]
        if v["development"]["daily_net_bp"] > 0 and v["validation"]["daily_net_bp"] > 0
    )
    out["verdict"] = "holdout candidate" if gate else "rejected (round 2 gate); SEAS-2 closed"
    out["written"] = dt.date.today().isoformat()
    (HERE / "round2.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({"pick": pick, "dev": dev, "val": val, "gate": gate}, indent=1, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
