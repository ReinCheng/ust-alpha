#!/usr/bin/env python3
"""SEAS-1 holdout run (Claude), exactly as fixed in ``HOLDOUT.md``; run once.

Usage:
    uv run --locked python scripts/study_extract_seas1.py --holdout-run
    uv run --locked python research/signals/SEAS-1/holdout_seas1.py --check-development
    uv run --locked python research/signals/SEAS-1/holdout_seas1.py            # the one run

Reads ``data/studies/seas1_full`` through Claude's round-1 helpers (``claude/study.py``).
``--check-development`` scores only 2010-2018 and must reproduce the round-2 development numbers of
the SEAS-1b rule (UB, z-sized, all days: +0.0687 bp, NW t 3.37 with the round-2 cost convention).
Writes ``holdout_seas1.json`` (aggregates only, no prices).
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

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import _extract, seas1

HERE = Path(__file__).resolve().parent
FULL = DATA_DIR / "studies" / "seas1_full"
HOLD = (dt.date(2023, 1, 1), dt.date(2026, 11, 20))
UNIT_K = 3.0  # USD 3k DV01 per unit of position

spec = importlib.util.spec_from_file_location("seas1_claude", HERE / "claude" / "study.py")
if spec is None or spec.loader is None:
    raise ImportError("study.py")
st = importlib.util.module_from_spec(spec)
sys.modules["seas1_claude"] = st
spec.loader.exec_module(st)

seas1.study_dir = lambda: FULL  # type: ignore[assignment]
seas1.bars_1m = lambda root: _extract.bars_1m("seas1_full", seas1.ROOTS, root)  # type: ignore[assignment]
seas1.sessions = lambda: pd.read_parquet(FULL / "sessions.parquet")  # type: ignore[assignment]
st.CLOCKS = ("08:50", "11:00", "11:30", "14:29", "14:30", "14:55", "15:00")


def table(root: str, days: list[dt.date], cost: dict[str, desk_cost.DeskCost]) -> pd.DataFrame:
    """Prices at every clock, the signals and returns (yield bp per unit position)."""
    ticks = pd.read_parquet(FULL / "instruments.parquet")
    ticks["first_seen"] = pd.to_datetime(ticks["first_seen"]).dt.date
    ticks["last_seen"] = pd.to_datetime(ticks["last_seen"]).dt.date
    px = st.price_table(root, days)
    if root == "TN":
        px = px[px["date"] >= st.TN_FROM]
    st.TARGETS = {"LH": "14:30"}
    x = st.returns(px, root, ticks, cost[root]).set_index("date")
    d = st.DURATION[root]

    def ret(a: str, b: str) -> pd.Series:
        return 1e4 * (x[f"p_{b}"] / x[f"p_{a}"] - 1) / d

    x["r1430"] = x["p_14:30"] / x["p_prev"] - 1
    x["r1429"] = x["p_14:29"] / x["p_prev"] - 1
    x["r1455"] = x["p_14:55"] / x["p_prev"] - 1
    x["r0850"] = x["p_08:50"] / x["p_prev"] - 1
    x["r1100"] = x["p_11:00"] / x["p_prev"] - 1
    x["g_1430_1500"] = ret("14:30", "15:00")
    x["g_1430_1455"] = ret("14:30", "14:55")
    x["g_1455_1500"] = ret("14:55", "15:00")
    x["g_1100_1130"] = ret("11:00", "11:30")
    return x


def zsize(sig: pd.Series) -> pd.Series:
    """sign(sig) x min(|sig| / sd of its previous 60 values (at least 40), 2)."""
    sd = sig.rolling(60, min_periods=40).std().shift(1)
    return np.sign(sig) * np.minimum((sig / sd).abs(), 2.0)


def net(pos: pd.Series, gross: pd.Series, dc: desk_cost.DeskCost, k: float = UNIT_K) -> pd.Series:
    """Net yield bp per unit (USD k DV01), each order at the decision-size cost times its weight.

    Public convention since 2026-12-03 (HOLDOUT.md amendment): a size-dependent charge for sized
    orders would publish the cost at sizes other than USD 3k; that view is kept in the private
    file (``net_size_dependent``).
    """
    return pos * gross - 2.0 * pos.abs() * dc.order_cost_bp(k)


def net_size_dependent(
    pos: pd.Series, gross: pd.Series, dc: desk_cost.DeskCost, k: float = UNIT_K
) -> pd.Series:
    """The plan's convention (private): each order at its own size."""
    order = pos.abs().map(lambda a: dc.order_cost_bp(k * a, extrapolate=True) if a > 0 else 0.0)
    return pos * gross - 2.0 * pos.abs() * order


def stress(pos: pd.Series, gross: pd.Series, x: pd.DataFrame) -> pd.Series:
    """One tick + USD 2.50 per contract round trip."""
    return pos * gross - pos.abs() * x["cost_tick_bp"]


def rules(xs: dict[str, pd.DataFrame], cost: dict[str, desk_cost.DeskCost], sched: set[dt.date]
          ) -> dict[str, tuple[pd.Series, pd.Series, pd.Series]]:  # fmt: skip
    """Every rule of HOLDOUT.md: (position, gross per unit, desk net)."""
    ub, zn, tn = xs["UB"], xs["ZN"], xs["TN"]
    out: dict[str, tuple[pd.Series, pd.Series, pd.Series]] = {}

    def add(name: str, pos: pd.Series, g: pd.Series, root: str) -> None:
        ok = pos.notna() & g.notna()
        p, gg = pos[ok], g[ok]
        out[name] = (p, gg, net(p, gg, cost[root]))
        out[name + "|stress"] = (p, gg, stress(p, gg, xs[root].loc[p.index]))

    z = zsize(ub["r1430"])
    add("SEAS-1b", z, ub["g_1430_1500"], "UB")
    sgn = np.sign(ub["r1430"]).where([d not in sched for d in ub.index], 0.0)
    add("codex_pick_UB_sign_skipFOMC", sgn, ub["g_1430_1500"], "UB")
    add("latency_1min", zsize(ub["r1429"]), ub["g_1430_1500"], "UB")
    add("exit_1455", z, ub["g_1430_1455"], "UB")
    add("part_1455_1500", z, ub["g_1455_1500"], "UB")
    agree = np.sign(tn["r1455"]).where(np.sign(tn["r0850"]) == np.sign(tn["r1455"]), 0.0)
    big = tn["r1455"].abs() >= tn["r1455"].rolling(60, min_periods=60).std().shift(1)
    add("SEAS-1c_TN_1455", agree.where(big, 0.0).where(big.notna()), tn["g_1455_1500"], "TN")
    add("H1_ZN_sign", np.sign(zn["r1430"]), zn["g_1430_1500"], "ZN")
    add("placebo_UB_1100_1130", np.sign(ub["r1100"]), ub["g_1100_1130"], "UB")
    return out


def stats_of(v: pd.Series) -> dict[str, object]:
    """Summary and concentration of a daily net series (yield bp per unit)."""
    s = st.summary(v)
    s["usd_per_day_3k"] = s.get("mean_net_bp", math.nan) * 1000 * UNIT_K
    if len(v.dropna()) > 20:
        s["concentration"] = st.concentration(v)
    return s


def desk_view(pos: pd.Series, g: pd.Series, dc: desk_cost.DeskCost) -> list[dict[str, float]]:
    """Mean USD per day and annual Sharpe at several unit sizes (USD k DV01)."""
    rows = []
    for k in (1, 2, 3, 5, 8, 10, 15, 20):
        usd = net_size_dependent(pos, g, dc, float(k)) * 1000 * k
        sd = float(usd.std(ddof=1))
        rows.append({"unit_k": k, "usd_per_day": float(usd.mean()),
                     "sharpe": float(usd.mean() / sd * math.sqrt(252)) if sd > 0 else math.nan,
                     "max_order_k": float(k * pos.abs().max()),
                     "beyond_fit": bool(k * pos.abs().max() > dc.dv01_max_k)})  # fmt: skip
    return rows


def main() -> int:
    """Development check, or the one holdout run."""
    check = "--check-development" in sys.argv
    if check:
        st.WINDOWS.pop("holdout", None)
    else:
        st.WINDOWS["holdout"] = HOLD
    cost = desk_cost.load(FULL / "desk_cost.toml")
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    sched = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)
    days = st.trading_days()
    xs = {r: table(r, days, cost) for r in ("UB", "ZN", "TN")}
    out = rules(xs, cost, sched)
    win = "development" if check else "holdout"

    def part(s: pd.Series, w: str) -> pd.Series:
        return s[[st.window_of(d) == w for d in s.index]]

    if check:
        pos, g, _ = out["SEAS-1b"]
        r2 = pos * g - pos.abs() * xs["UB"].loc[pos.index, "cost_desk_bp"]
        print("round-2 cost convention:", st.summary(part(r2, "development")))
        print("plan cost (size-dependent):", st.summary(part(out["SEAS-1b"][2], "development")))
        return 0
    res: dict[str, object] = {"window": [str(HOLD[0]), str(HOLD[1])], "rules": {}}
    rr: dict[str, object] = {}
    private: dict[str, object] = {}  # desk views by size reveal the cost curve: never public
    for name, (pos, g, v) in out.items():
        h = part(v, win)
        e: dict[str, object] = {"holdout": stats_of(h)}
        e["by_year"] = {str(y): float(h[[d.year == y for d in h.index]].mean())
                        for y in sorted({d.year for d in h.index})}  # fmt: skip
        e["development"] = st.summary(part(v, "development"))
        e["validation"] = st.summary(part(v, "validation"))
        e["trade_days"] = int((part(pos, win).abs() > 0).sum())
        if not name.endswith("|stress"):
            root = "TN" if "TN" in name else "ZN" if "ZN" in name else "UB"
            private[name] = desk_view(part(pos, win), part(g, win), cost[root])
            sd = net_size_dependent(pos, g, cost[root])
            private[f"{name}|size_dependent"] = {
                w: st.summary(part(sd, w)) for w in ("development", "validation", "holdout")
            }
        rr[name] = e
    res["rules"] = rr
    h = rr["SEAS-1b"]["holdout"]  # type: ignore[index]
    m, t = h["mean_net_bp"], h["nw_t"]  # type: ignore[index]
    res["verdict"] = "reject" if m <= 0 else ("validated" if t >= 1.5 else "watch")
    (HERE / "holdout_seas1.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    priv = HERE.parents[2] / "data" / "private" / "desk_view" / "holdout_seas1.json"
    priv.parent.mkdir(parents=True, exist_ok=True)
    priv.write_text(json.dumps(private, indent=1, default=str) + "\n")
    for name, e in rr.items():
        s = e["holdout"]  # type: ignore[index]
        print(f"{name:34s} n {s.get('n_days', 0):5d} mean {s.get('mean_net_bp', math.nan):+.4f} "
              f"t {s.get('nw_t', math.nan):5.2f} SR {s.get('sharpe_annual', math.nan):5.2f} "
              f"$/d {s.get('usd_per_day_3k', math.nan):+8.1f}")  # fmt: skip
    print("SEAS-1b verdict:", res["verdict"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
