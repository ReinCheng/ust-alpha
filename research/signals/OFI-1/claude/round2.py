#!/usr/bin/env python3
"""OFI-1 round 2 (Claude): OFI-1b and OFI-1F, 20 variants declared before any is scored.

Usage: uv run --locked python research/signals/OFI-1/claude/round2.py

Round 1 (review_r1.md): flow does not continue; the only edge is liquidity-provision reversion after
extreme, broad flow. Signal: for each contract of a set, the signed volume of the last L minutes
divided by its trailing 20-day root-mean-square at the same clock (previous days only, at least 10);
the strip score is the mean over the set (at least all but one contract present). When |score| >= z,
FADE in the traded unit at the open of the next minute, hold h minutes, one position at a time.
C1: no entries 13:59-14:55 on scheduled FOMC days. Desk cost at USD 3k DV01 per order (v16: 1k).
Pick: highest development daily NW t (OFI-1b). OFI-1F = the OFI-1b pick unchanged, on true flow in
the calibration year (one rule, no second search). Writes round2.json; desk views by size
(which with the gross reveal the private cost curve) go to data/private/desk_view only.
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
from ustalpha.studies import ofi1

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ofi1_claude", HERE / "study.py")
if spec is None or spec.loader is None:
    raise ImportError("study.py")
st = importlib.util.module_from_spec(spec)
sys.modules["ofi1_claude"] = st
spec.loader.exec_module(st)

STRIP = ("ZT", "ZF", "ZN", "ZB", "UB")
BASKET = ("ZF", "ZN", "ZB", "UB")
K_FOMC = 419  # 13:59
# (id, traded unit, L, z, h, strip set, filter, size k)
VARIANTS: list[tuple[str, str, int, float, int, str, str, float]] = [
    ("v01", "ZF", 10, 3.0, 10, "strip", "none", 3.0),
    ("v02", "ZF", 10, 3.0, 30, "strip", "none", 3.0),
    ("v03", "ZF", 15, 3.0, 15, "strip", "none", 3.0),
    ("v04", "ZF", 10, 4.0, 10, "strip", "none", 3.0),
    ("v05", "ZF", 10, 2.5, 10, "strip", "none", 3.0),
    ("v06", "ZN", 10, 3.0, 10, "strip", "none", 3.0),
    ("v07", "ZN", 10, 3.0, 30, "strip", "none", 3.0),
    ("v08", "ZT", 10, 3.0, 10, "strip", "none", 3.0),
    ("v09", "ZT", 10, 3.0, 30, "strip", "none", 3.0),
    ("v10", "ZB", 10, 3.0, 10, "strip", "none", 3.0),
    ("v11", "UB", 10, 3.0, 10, "strip", "none", 3.0),
    ("v12", "basket", 10, 3.0, 10, "strip", "none", 3.0),
    ("v13", "basket", 10, 3.0, 30, "strip", "none", 3.0),
    ("v14", "ZF", 5, 3.0, 10, "strip", "none", 3.0),
    ("v15", "ZF", 30, 3.0, 30, "strip", "none", 3.0),
    ("v16", "ZF", 10, 3.0, 10, "strip", "none", 1.0),
    ("v17", "ZF", 10, 3.0, 10, "own", "none", 3.0),
    ("v18", "ZF", 10, 3.0, 10, "others", "none", 3.0),
    ("v19", "ZF", 10, 3.0, 10, "strip", "price_agrees", 3.0),
    ("v20", "ZN", 15, 4.0, 30, "strip", "none", 3.0),
]
DESK_SIZES = (1.0, 2.0, 3.0, 5.0)  # inside every futures contract's fitted range


class Panel:
    """Grids of the strip contracts aligned to the ZN grid's days (rows) and minutes."""

    def __init__(self, days: list[dt.date], flow: str) -> None:
        self.g = {r: st.Grid(r, days, flow=flow) for r in STRIP}
        self.days = self.g["ZN"].days
        self.window = self.g["ZN"].window
        self.row = {r: np.array([{d: i for i, d in enumerate(g.days)}.get(d, -1)
                                 for d in self.days]) for r, g in self.g.items()}  # fmt: skip

    def align(self, r: str, a: np.ndarray) -> np.ndarray:
        """Rows of an array of contract r moved onto the panel's days (NaN where missing)."""
        idx = self.row[r]
        out = np.full((len(self.days), a.shape[1]), np.nan)
        out[idx >= 0] = a[idx[idx >= 0]]
        return out

    def signed(self, r: str, lb: int) -> np.ndarray:
        """Signed volume of minutes k-L..k-1 (NaN on missing days)."""
        g = self.g[r]
        cn = np.cumsum(np.pad(g.net, ((0, 0), (1, 0))), axis=1)
        k = np.arange(st.N_MIN)
        s = cn[:, k] - cn[:, np.clip(k - lb, 0, None)]
        s[:, :lb] = np.nan
        return self.align(r, s)

    def zscore(self, r: str, lb: int) -> np.ndarray:
        """Signed volume over its trailing 20-day same-clock RMS (previous days only, >= 10)."""
        s = self.signed(r, lb)
        sq = np.where(np.isfinite(s), s * s, 0.0)
        n = np.isfinite(s).astype(float)
        csq = np.cumsum(np.pad(sq, ((1, 0), (0, 0))), axis=0)
        cn = np.cumsum(np.pad(n, ((1, 0), (0, 0))), axis=0)
        i = np.arange(len(s))
        lo = np.clip(i - 20, 0, None)
        num, cnt = csq[i] - csq[lo], cn[i] - cn[lo]
        with np.errstate(invalid="ignore", divide="ignore"):
            rms = np.where(cnt >= 10, np.sqrt(num / cnt), np.nan)
            return np.where(rms > 0, s / rms, np.nan)

    def score(self, lb: int, kind: str, traded: str) -> np.ndarray:
        """Strip score: mean z over the set, at least all but one contract present."""
        roots = {"strip": STRIP, "own": (traded,),
                 "others": tuple(r for r in STRIP if r != traded)}[kind]  # fmt: skip
        z = np.stack([self.zscore(r, lb) for r in roots])
        need = max(1, len(roots) - 1)
        with np.errstate(invalid="ignore"):
            m = np.nanmean(z, axis=0)
        return np.where(np.isfinite(z).sum(axis=0) >= need, m, np.nan)

    def fwd(self, unit: str, h: int, delay: int = 0) -> np.ndarray:
        """Yield bp per unit long from the open of minute k+delay to h minutes later."""
        roots = BASKET if unit == "basket" else (unit,)
        out = []
        for r in roots:
            f = self.align(r, self.g[r].forward_bp(h))
            if delay:
                f = np.concatenate([f[:, delay:], np.full((len(f), delay), np.nan)], axis=1)
            out.append(f)
        return np.mean(out, axis=0)

    def stress(self, unit: str) -> np.ndarray:
        """One tick + USD 2.50 per round trip (yield bp per unit)."""
        roots = BASKET if unit == "basket" else (unit,)
        return np.mean([self.align(r, self.g[r].stress_bp()) for r in roots], axis=0)

    def past_ret(self, unit: str, lb: int) -> np.ndarray:
        """Past L-minute price return of the traded unit (sign only matters)."""
        roots = BASKET if unit == "basket" else (unit,)
        return np.mean([self.align(r, self.g[r].past_return(lb)) for r in roots], axis=0)


def rt_cost(unit: str, k: float, cost: dict[str, desk_cost.DeskCost]) -> float:
    """Desk round trip, yield bp per unit at k USD k DV01 per order (basket: k/4 per leg)."""
    if unit == "basket":
        return float(np.mean([cost[r].round_trip_bp(k / 4) for r in BASKET]))
    return cost[unit].round_trip_bp(k)


def positions(p: Panel, v: tuple, fomc: set[dt.date]) -> np.ndarray:
    """Signals of one variant (fade), before one-position-at-a-time."""
    _, unit, lb, z, h, kind, filt, _k = v
    s = p.score(lb, kind, unit if unit != "basket" else "ZF")
    pos = np.where(np.abs(s) >= z, -np.sign(s), 0.0)
    if filt == "price_agrees":
        pos = np.where(np.sign(p.past_ret(unit, lb)) == np.sign(s), pos, 0.0)
    pos[:, : st.K0] = 0
    pos[:, st.K1 + 1 :] = 0
    f = np.array([d in fomc for d in p.days])
    pos[np.ix_(f, np.arange(K_FOMC, st.N_MIN))] = 0
    return st.simulate(pos, h)


def score_days(
    taken: np.ndarray, fwd: np.ndarray, c: float | np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Daily net and per-trade net."""
    net = taken * fwd - np.abs(taken) * c
    ok = (taken != 0) & np.isfinite(net)
    return np.where(ok, net, 0.0).sum(axis=1), net[ok]


def stats(  # noqa: PLR0917
    p: Panel, day: np.ndarray, taken: np.ndarray, net: np.ndarray, w: str, k: float
) -> dict[str, float]:
    """Window statistics; USD at k per order."""
    m = p.window == w
    t, nt = taken[m], net[m]
    tr = nt[(t != 0) & np.isfinite(nt)]
    s = st.summary(day[m], tr, int(m.sum()))
    s["usd_per_day"] = s["daily_net_bp"] * 1000 * k
    s.pop("usd_per_day_3k", None)
    return s


def evaluate(p: Panel, v: tuple, fomc: set[dt.date], cost: dict[str, desk_cost.DeskCost],
             windows: tuple[str, ...]) -> dict[str, object]:  # fmt: skip
    """Desk, one-minute-later, gross split, stress and concentration for one variant."""
    _, unit, _lb, _z, h, _kind, _f, k = v
    taken = positions(p, v, fomc)
    c = rt_cost(unit, k, cost)
    f = p.fwd(unit, h)
    day, _ = score_days(taken, f, c)
    net = taken * f - np.abs(taken) * c
    dl = p.fwd(unit, h, delay=1)
    dday = score_days(taken, dl, c)[0]
    dnet = taken * dl - np.abs(taken) * c
    sday = score_days(taken, f, p.stress(unit))[0]
    g01 = taken * p.fwd(unit, 1)
    g1h = taken * p.fwd(unit, h - 1, delay=1)
    out: dict[str, object] = {}
    for w in windows:
        m = p.window == w
        tk = (taken[m] != 0) & np.isfinite(net[m])
        d = stats(p, day, taken, net, w, k)
        d["stress_daily_net_bp"] = float(sday[m].mean())
        d["one_minute_later"] = stats(p, dday, taken, dnet, w, k)
        d["gross_0_1m_per_trade_bp"] = float(np.nanmean(np.where(tk, g01[m], np.nan)))
        d["gross_1_hm_per_trade_bp"] = float(np.nanmean(np.where(tk, g1h[m], np.nan)))
        d["concentration"] = st.concentration(day[m], list(np.array(p.days, dtype=object)[m]))
        yrs = np.array([x.year for x in np.array(p.days)[m]])
        d["by_year"] = {str(y): float(day[m][yrs == y].mean()) for y in sorted(set(yrs))}
        gross = float(np.nanmean(np.where(tk, (taken * f)[m], np.nan)))
        d["gross_per_trade_bp"] = gross
        if unit != "basket":
            dv = {}
            for kk in DESK_SIZES:
                rt = cost[unit].round_trip_bp(kk)
                dd = np.where(tk, (taken * f)[m] - np.abs(taken[m]) * rt, 0.0).sum(axis=1)
                sd = float(dd.std(ddof=1))
                sr = float(dd.mean() / sd * math.sqrt(252)) if sd else math.nan
                dv[f"{kk:g}k"] = {"usd_per_day": float(dd.mean() * 1000 * kk), "sharpe_annual": sr}
            ks, usd = cost[unit].max_pnl_size(gross)
            capped = ks >= cost[unit].dv01_max_k - 1e-9
            dv["max_pnl_size_k"] = "the largest fitted size" if capped else round(ks, 1)
            dv["max_pnl_usd_per_day"] = float(usd * d["trades_per_day"])
            d["desk_view"] = dv
        out[w] = d
    return out


def split_desk_views(d: object, path: str, private: dict[str, object]) -> None:
    """Move every desk view (USD by size, max-P&L size) out of the public results (private)."""
    if isinstance(d, dict):
        if "desk_view" in d:
            private[path] = d.pop("desk_view")
        for k, v in d.items():
            split_desk_views(v, f"{path}/{k}", private)


def main() -> int:
    """Score the declared variants, pick on development, gate, OFI-1F on true flow."""
    cost = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")
    days = st.trading_days()
    root = Path(__file__).resolve().parents[4]
    fc = pd.read_csv(root / "configs" / "calendars" / "fomc_events.csv")
    fomc = set(pd.to_datetime(fc.loc[fc["scheduled"] == 1, "date"]).dt.date)
    hist = [d for d in days if st.window_of(d) in ("development", "validation")]
    p = Panel(hist, "tick")
    out: dict[str, object] = {"declared": [list(v) for v in VARIANTS], "n_variants": len(VARIANTS),
                              "variants": {}}  # fmt: skip
    ws = ("development", "validation")
    for v in VARIANTS:
        _, unit, *_rest, k = v
        taken = positions(p, v, fomc)
        f = p.fwd(unit, v[4])
        c = rt_cost(unit, k, cost)
        day = score_days(taken, f, c)[0]
        net = taken * f - np.abs(taken) * c
        out["variants"][v[0]] = {w: stats(p, day, taken, net, w, k) for w in ws}  # type: ignore[index]
        r = out["variants"][v[0]]  # type: ignore[index]
        line = [
            f"{w[:3]} {r[w]['daily_net_bp']:+.4f} t {r[w]['nw_t']:5.2f}"
            f" ${r[w]['usd_per_day']:6.0f} n/d {r[w]['trades_per_day']:.2f}"
            for w in ws
        ]
        print(v[0], *line, flush=True)
    var = out["variants"]  # type: ignore[assignment]
    pick = max(var, key=lambda x: var[x]["development"]["nw_t"])  # type: ignore[index]
    # Desk-cost privacy: public results only at the decision size (USD 3k). If the declared pick
    # runs at another size, the public candidate is the same rule at USD 3k (v16 -> v01).
    pv = next(v for v in VARIANTS if v[0] == pick)
    if pv[-1] != st.SIZE_K:
        pv = next(v for v in VARIANTS if v[1:-1] == pv[1:-1] and v[-1] == st.SIZE_K)
    full = evaluate(p, pv, fomc, cost, ws)
    d, va = full["development"], full["validation"]  # type: ignore[index]
    out["round2_followup"] = {"declared_pick": pick, "candidate": pv[0], "spec": list(pv), **full,
                              "passes_gate": bool(d["nw_t"] >= 2.5 and va["daily_net_bp"] > 0)}  # type: ignore[index]  # fmt: skip
    cal = [d0 for d0 in days if st.window_of(d0) == "calibration"]
    pc = Panel(cal, "true")
    pt = Panel(cal, "tick")
    cw = ("calibration",)
    out["round2_ofi1f"] = {
        "rule": pv[0],
        "spec": list(pv),
        "calibration_true_flow": evaluate(pc, pv, fomc, cost, cw),
        "calibration_tick_flow": evaluate(pt, pv, fomc, cost, cw),
    }
    private: dict[str, object] = {}
    split_desk_views(out, "", private)
    off = {v[0] for v in VARIANTS if v[-1] != st.SIZE_K}  # results at other sizes stay private
    private["variants_other_sizes"] = {k: out["variants"].pop(k) for k in off}  # type: ignore[attr-defined]
    out["declared"] = [v for v in out["declared"] if v[0] not in off]  # type: ignore[attr-defined]
    out["note"] = (f"{len(VARIANTS)} variants were declared (13424ed); results of {sorted(off)} "
                   "(other order sizes) are private.")  # fmt: skip
    priv = root / "data" / "private" / "desk_view" / "ofi1_claude_r2.json"
    priv.parent.mkdir(parents=True, exist_ok=True)
    priv.write_text(json.dumps(private, indent=1, default=float) + "\n")
    (HERE / "round2.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    print("pick", pick, "gate", out["round2_followup"]["passes_gate"])  # type: ignore[index]
    return 0


if __name__ == "__main__":
    sys.exit(main())
