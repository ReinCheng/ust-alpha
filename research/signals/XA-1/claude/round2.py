#!/usr/bin/env python3
"""XA-1 round 2 (Claude): larger gaps, longer holds, non-equity leaders, cheapest targets.

Usage: uv run --locked python research/signals/XA-1/claude/round2.py

Amendment 1 of the pre-registration: at most 20 variants, declared below before any is scored;
pick = highest development desk-net Newey-West t; holdout only if that t >= 2.5 and validation
desk net > 0. Same construction as round 1 (``study.py``): gap g = beta r_X - r_T in yield bp,
z = g over its trailing 20-day sd, position sign(g) when |z| >= zmin at the open of minute k, held
h minutes, one position at a time, 08:35-14:55 New York, FOMC 14:00-14:30 blocked; desk cost at
USD 3k DV01 per order. For the pick also: gross, one tick + USD 2.50 stress, entry one minute
later, and results by year. Writes ``round2.json``.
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
from ustalpha.studies import xa1

HERE = Path(__file__).resolve().parent
GATE_T = 2.5
TICK = {"ZF": 1 / 128, "ZN": 1 / 64, "UB": 1 / 32}
FACE = 100_000

# id, leader, target, L (minutes), h (minutes), |z| threshold. Declared 2026-12-02 before scoring.
FIELDS = (
    "id",
    "leader",
    "target",
    "L",
    "h",
    "z",
)  # declared variants are written as labelled records
VARIANTS: list[tuple[str, str, str, int, int, float]] = [
    ("V01", "6J", "ZF", 15, 15, 2.5),  # Grok's best round-1 cell, the reference point
    ("V02", "6J", "ZF", 15, 30, 3.0),
    ("V03", "6J", "ZF", 15, 15, 3.5),
    ("V04", "6J", "ZN", 15, 30, 3.0),
    ("V05", "6J", "UB", 15, 15, 3.0),
    ("V06", "6J", "ZF", 30, 30, 3.0),
    ("V07", "GC", "ZF", 15, 15, 3.0),
    ("V08", "GC", "ZF", 15, 30, 3.0),
    ("V09", "GC", "UB", 15, 30, 3.0),
    ("V10", "6E", "ZF", 15, 15, 3.0),
    ("V11", "6E", "ZF", 15, 30, 3.0),
    ("V12", "ES", "ZF", 15, 15, 3.0),
    ("V13", "ES", "ZF", 15, 30, 3.5),
    ("V14", "ES", "ZN", 15, 15, 3.0),
    ("V15", "ES", "ZN", 5, 15, 3.5),
    ("V16", "ES", "UB", 15, 30, 3.0),
    ("V17", "ES", "ZF", 30, 30, 3.0),
    ("V18", "NQ", "ZF", 15, 15, 3.0),
    ("V19", "CL", "ZF", 15, 15, 3.0),
    ("V20", "6J", "ZF", 5, 15, 4.0),
]


def record(v: tuple[object, ...]) -> dict[str, object]:
    """A declared variant as a labelled record."""
    return dict(zip(FIELDS, v, strict=True))


def score(p: s1.Pair, lb: int, h: int, zmin: float, cost: float) -> dict[str, np.ndarray]:
    """Taken positions and per-trade forward returns (desk cost is subtracted by the caller)."""
    g = p.gap(lb)
    z = g / s1.trailing_sd(g)[:, None]
    pos = np.where(np.abs(z) >= zmin, np.sign(g), 0.0)
    pos[:, : s1.K0] = 0
    pos[:, s1.K1 + 1 :] = 0
    pos[p.excl] = 0
    taken = s1.simulate(pos, h)
    fwd = s1.forward_bp(p.op, p.ff, h, p.dur)
    late = np.concatenate([fwd[:, 1:], np.full((len(fwd), 1), np.nan)], axis=1)
    tick_bp = 1e4 * TICK[p.root] / p.op + 1e4 * 2.5 / (p.op / 100 * FACE)
    stress = tick_bp / p.dur
    return {"taken": taken, "fwd": fwd, "late": late, "stress": stress, "cost": np.full(1, cost)}


def window_stats(p: s1.Pair, taken: np.ndarray, ret: np.ndarray, cost: np.ndarray
                 ) -> dict[str, dict[str, float]]:  # fmt: skip
    """Daily net per window for one cost (scalar array or per-minute grid)."""
    net = taken * ret - np.abs(taken) * cost
    ok = (taken != 0) & np.isfinite(net)
    day = np.where(ok, net, 0.0).sum(axis=1)
    return {w: s1.summary(day[p.window == w], net[p.window == w][ok[p.window == w]])
            for w in s1.WINDOWS}  # fmt: skip


def main() -> int:
    """Score the declared variants, pick by development t, apply the gate, write round2.json."""
    cost = desk_cost.load(xa1.study_dir() / "desk_cost.toml")
    days = s1.trading_days()
    win = np.array([s1.window_of(d) for d in days], dtype=object)
    fomc = pd.read_csv(s1.REPO / "configs" / "calendars" / "fomc_events.csv")
    fomc_days = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)
    excl = np.zeros((len(days), s1.N_MIN), dtype=bool)
    for i, d in enumerate(days):
        if d in fomc_days:
            excl[i, 419:450] = True
    targets = sorted({v[2] for v in VARIANTS})
    leaders = sorted({v[1] for v in VARIANTS})
    tg = {r: s1.rates(r, days) for r in targets}
    ld = {x: s1.leader(x, days) for x in leaders}
    rt = {r: cost[r].round_trip_bp(s1.SIZE_K) for r in targets}
    out: dict[str, object] = {"study": "XA-1", "round": 2, "researcher": "claude",
                              "size_k_dv01": s1.SIZE_K, "declared": [record(v) for v in VARIANTS],
                              "n_variants": len(VARIANTS), "variants": {}}  # fmt: skip
    grids: dict[str, tuple[s1.Pair, dict[str, np.ndarray]]] = {}
    for vid, x, r, lb, h, zmin in VARIANTS:
        p = s1.Pair(ld[x], *tg[r], r, win, excl)
        sc = score(p, lb, h, zmin, rt[r])
        grids[vid] = (p, sc)
        out["variants"][vid] = window_stats(p, sc["taken"], sc["fwd"], sc["cost"])  # type: ignore[index]
        d = out["variants"][vid]["development"]  # type: ignore[index]
        print(
            f"{vid} {x}->{r} L{lb} h{h} z{zmin}: dev {d['daily_net_bp']:+.4f} (t {d['nw_t']:+.2f})"
            f" val {out['variants'][vid]['validation']['daily_net_bp']:+.4f}"
        )  # type: ignore[index]
    var = out["variants"]  # type: ignore[assignment]
    pick = max(var, key=lambda v: var[v]["development"]["nw_t"]  # type: ignore[index]
               if np.isfinite(var[v]["development"]["nw_t"]) else -math.inf)  # type: ignore[index]  # fmt: skip
    p, sc = grids[pick]
    dev, val = var[pick]["development"], var[pick]["validation"]  # type: ignore[index]
    gate = bool(dev["nw_t"] >= GATE_T and val["daily_net_bp"] > 0)
    zero = np.zeros(1)
    by_year: dict[str, float] = {}
    net = sc["taken"] * sc["fwd"] - np.abs(sc["taken"]) * sc["cost"]
    day = np.where((sc["taken"] != 0) & np.isfinite(net), net, 0.0).sum(axis=1)
    for y, v in pd.Series(day, index=[d.year for d in days]).groupby(level=0).mean().items():
        by_year[str(y)] = float(v)
    out["pick"] = {
        "id": pick, "spec": next(record(v) for v in VARIANTS if v[0] == pick),
        "desk": var[pick], "gross": window_stats(p, sc["taken"], sc["fwd"], zero),  # type: ignore[index]
        "stress_one_tick": window_stats(p, sc["taken"], sc["fwd"], sc["stress"]),
        "entry_one_minute_later": window_stats(p, sc["taken"], sc["late"], sc["cost"]),
        "by_year_daily_net_bp": by_year,
        "gate": {"dev_t_min": GATE_T, "passes": gate},
    }  # fmt: skip
    n_pos = sum(1 for v in var.values() if v["development"]["daily_net_bp"] > 0  # type: ignore[index]
                and v["validation"]["daily_net_bp"] > 0)  # type: ignore[index]  # fmt: skip
    out["n_positive_dev_and_val"] = n_pos
    out["verdict"] = "holdout candidate" if gate else "rejected (round 2 gate)"
    out["written"] = dt.date.today().isoformat()
    (HERE / "round2.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({"pick": pick, "dev": dev, "val": val, "gate": gate, "n_pos": n_pos},
                     indent=1, default=float))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
