#!/usr/bin/env python3
"""CRV-1 round 2 (Claude): the CRV-1b follow-up search, 20 variants declared before running.

Usage: uv run --locked python research/signals/CRV-1/claude/round2.py

Round 1 found a real but small gross reversion that two or three legs of cost overwhelm, strongest
for long lookbacks and large moves, worst on news days, and cheaper per unit at smaller leg sizes.
The 20 variants below (declared in VARIANTS before any is scored) all FADE: fewer, larger, slower
trades; whole days skipped when news moves the curve for good (scheduled FOMC statement days, 08:30
BLS release days, nominal coupon auction days); legs of USD 1k-3k DV01 with the desk cost at that
size; exits at 60 minutes, at 15:00, or at the next trading day's 15:00 settlement. Pick: the
highest development daily net NW t. Gate (README amendment 2): development t >= 2.5 and
validation net > 0.
Reported for the pick: one-minute-later entry (C2), the one-tick stress, concentration.
Writes round2.json.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import crv1

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("crv1_claude", HERE / "study.py")
if spec is None or spec.loader is None:
    raise ImportError("study.py")
st = importlib.util.module_from_spec(spec)
sys.modules["crv1_claude"] = st
spec.loader.exec_module(st)

BOOK = ("2s5s", "5s30s", "2s5s10s", "10s30s")
# (name, structure or "book", L, |z|, hold: int minutes | "15:00" | "next", leg size USD k)
VARIANTS: list[tuple[str, str, int, float, int | str, float]] = [
    ("v01", "2s10s", 180, 2.5, "15:00", 1.0),
    ("v02", "2s10s", 180, 2.5, "15:00", 3.0),
    ("v03", "2s5s", 180, 2.5, 60, 1.0),
    ("v04", "2s5s", 180, 2.5, "15:00", 1.0),
    ("v05", "5s30s", 180, 2.5, 60, 1.0),
    ("v06", "5s30s", 180, 2.5, "15:00", 1.0),
    ("v07", "10s30s", 180, 2.5, 60, 1.0),
    ("v08", "2s5s10s", 180, 2.5, "15:00", 1.0),
    ("v09", "5s10s30s", 180, 2.5, "15:00", 1.0),
    ("v10", "2s5s10s", 180, 2.5, "next", 1.0),
    ("v11", "5s30s", 180, 2.5, "next", 1.0),
    ("v12", "2s10s", 180, 2.5, "next", 1.0),
    ("v13", "2s5s10s", 60, 3.0, "15:00", 1.0),
    ("v14", "5s10s30s", 60, 3.0, 60, 1.0),
    ("v15", "2s10s", 60, 3.0, 60, 1.0),
    ("v16", "5s30s", 60, 3.0, "15:00", 1.0),
    ("v17", "book", 180, 2.5, "15:00", 1.0),
    ("v18", "book", 180, 2.5, "15:00", 2.0),
    ("v19", "book", 180, 2.5, "next", 1.0),
    ("v20", "book", 180, 2.0, "15:00", 1.0),
]


def news_days(days: list[dt.date]) -> set[dt.date]:
    """Scheduled FOMC statement days, 08:30 BLS release days and nominal coupon auction days."""
    cal = st.calendars(days)
    auc = pd.read_csv(st.REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    ok = auc["security_type"].isin(["Note", "Bond"]) & (auc["inflation_index_security"] == "No")
    coupons = auc[ok & (auc["floating_rate"] == "No")]
    return cal["fomc"] | cal["release"] | set(pd.to_datetime(coupons["auction_date"]).dt.date)


def next_close(leg: st.Leg, days: list[dt.date]) -> np.ndarray:
    """Per day: the next trading day's 15:00 price (open, else last close), if consecutive."""
    p = np.where(np.isfinite(leg.open[:, st.K_CLOSE]), leg.open[:, st.K_CLOSE],
                 leg.ff[:, st.K_CLOSE - 1])  # fmt: skip
    out = np.full(len(days), np.nan)
    for i in range(len(days) - 1):
        if (days[i + 1] - days[i]).days <= 4:
            out[i] = p[i + 1]
    return out


def forward(s: st.Structure, hold: int | str, nxt: dict[str, np.ndarray], delay: int) -> np.ndarray:
    """Structure return (yield bp per unit) from the open of minute k+delay to the exit."""
    out = []
    for leg, wt in s.legs:
        entry = np.full(leg.open.shape, np.nan)
        entry[:, : st.N_MIN - delay] = leg.open[:, delay:]
        if hold == "next":
            ex = np.repeat(nxt[leg.root][:, None], st.N_MIN, axis=1)
        else:
            ex = leg.exit_price(None if hold == "15:00" else int(hold) + delay)
        out.append(wt * 1e4 * (ex / entry - 1) / leg.d)
    return np.sum(out, axis=0)


def cost_at(name: str, k: float, cost: dict[str, desk_cost.DeskCost]) -> float:
    """Round trip of every leg at its own DV01 (k per unit weight), bp per unit of k."""
    return sum(abs(w) * cost[r].round_trip_bp(k * abs(w)) for r, w in st.STRUCTURES[name])


def run(  # noqa: PLR0917
    s: st.Structure, lb: int, zmin: float, hold: int | str, k: float, skip: np.ndarray,
        nxt: dict[str, np.ndarray], cost: dict[str, desk_cost.DeskCost], delay: int = 0,
        stress: bool = False) -> np.ndarray:  # fmt: skip
    """Daily net (yield bp per USD k DV01 per leg unit) of one fade."""
    m = s.move(lb)
    z = m / st.threshold_sd(m)[:, None]
    pos = np.where(np.abs(z) >= zmin, -np.sign(z), 0.0)
    pos[:, : st.K0] = 0
    pos[:, st.K1 + 1 :] = 0
    pos[skip] = 0
    h = None if hold in ("15:00", "next") else int(hold)
    taken = st.simulate(pos, h if hold != "next" else None)
    if hold == "next":  # one trade a day at most: the first signal, held to tomorrow's 15:00
        first = np.zeros_like(taken)
        for i in range(len(taken)):
            nz = np.flatnonzero(taken[i])
            if nz.size:
                first[i, nz[0]] = taken[i, nz[0]]
        taken = first
    fwd = forward(s, hold, nxt, delay)
    c = cost_at(s.name, k, cost) if not stress else None
    if stress:
        tick = sum(abs(w) * TICK_BP[r] for r, w in st.STRUCTURES[s.name])
        net = taken * fwd - np.abs(taken) * tick
    else:
        net = taken * fwd - np.abs(taken) * c
    return np.where((taken != 0) & np.isfinite(net), net, 0.0).sum(axis=1)


# One tick + USD 2.50 per round trip in yield bp per unit at typical prices (stress only).
TICK_BP = {"ZT": 0.21, "ZF": 0.19, "ZN": 0.23, "ZB": 0.25, "UB": 0.26}


def stats(v: np.ndarray, win: np.ndarray, w: str, k: float) -> dict[str, float]:
    """Daily statistics of one window."""
    x = v[win == w]
    sd = float(np.std(x, ddof=1))
    return {"n_days": len(x), "daily_net_bp": float(x.mean()), "nw_t": st.nw_t(x),
            "sharpe_annual": float(x.mean() / sd * math.sqrt(252)) if sd > 0 else math.nan,
            "usd_per_day": float(x.mean() * 1000 * k),
            "active_days": int((x != 0).sum())}  # fmt: skip


def main() -> int:
    """Score the 20 declared variants, pick, gate, and write round2.json."""
    cost = desk_cost.load(crv1.study_dir() / "desk_cost.toml")
    days = st.trading_days()
    win = np.array([st.window_of(d) for d in days], dtype=object)
    legs = {r: st.Leg(r, days) for r in ("ZT", "ZF", "ZN", "ZB", "UB")}
    structs = {n: st.Structure(n, legs, days, cost) for n in st.STRUCTURES}
    nxt = {r: next_close(leg, days) for r, leg in legs.items()}
    news = news_days(days)
    skip = np.array([d in news for d in days])
    out = {"declared": [list(v) for v in VARIANTS], "n_variants": len(VARIANTS),
           "skipped_days": {w: int(skip[win == w].sum()) for w in ("development", "validation")},
           "variants": {}}  # fmt: skip
    series = {}
    for vid, name, lb, zmin, hold, k in VARIANTS:
        names = BOOK if name == "book" else (name,)
        v = np.mean([run(structs[n], lb, zmin, hold, k, skip, nxt, cost) for n in names], axis=0)
        series[vid] = v
        out["variants"][vid] = {w: stats(v, win, w, k) for w in ("development", "validation")}
    pick = max(out["variants"], key=lambda x: out["variants"][x]["development"]["nw_t"])
    vid, name, lb, zmin, hold, k = next(v for v in VARIANTS if v[0] == pick)
    names = BOOK if name == "book" else (name,)
    delayed = np.mean(
        [run(structs[n], lb, zmin, hold, k, skip, nxt, cost, delay=1) for n in names], 0
    )
    stress = np.mean([run(structs[n], lb, zmin, hold, k, skip, nxt, cost, stress=True)
                      for n in names], axis=0)  # fmt: skip
    pv = out["variants"][pick]
    ws = ("development", "validation")
    out["pick"] = {"id": pick, "spec": [name, lb, zmin, hold, k], **pv,
                   "one_minute_later": {w: stats(delayed, win, w, k) for w in ws},
                   "stress": {w: stats(stress, win, w, k) for w in ws}}  # fmt: skip
    out["passes_gate"] = bool(
        pv["development"]["nw_t"] >= 2.5 and pv["validation"]["daily_net_bp"] > 0
    )
    (HERE / "round2.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    for v_id, r in out["variants"].items():
        d, va = r["development"], r["validation"]
        a = f"{d['daily_net_bp']:+.4f} t {d['nw_t']:5.2f} ${d['usd_per_day']:7.1f}"
        b = f"{va['daily_net_bp']:+.4f} t {va['nw_t']:5.2f} ${va['usd_per_day']:7.1f}"
        print(f"{v_id} dev {a} | val {b}")
    print("pick", pick, "gate", out["passes_gate"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
