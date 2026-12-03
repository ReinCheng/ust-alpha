#!/usr/bin/env python3
"""ATT-1 round 1 (Claude): pre-release attention and the days after BLS 08:30 releases.

Usage: uv run --locked python research/signals/ATT-1/claude/study.py

Implements ``research/signals/ATT-1/README.md`` on the study extract (``ustalpha.studies.att1``;
nothing after 2023-12-31). Attention A = front volume 06:00-08:25 New York over the median of the
same window on the previous 20 sessions without a BLS 08:30 release; reaction S = 08:29 close to
08:35 open (yield bp per unit long, price bps over duration); percentiles and medians over earlier
events only. H1: high A and large S, fade from 15:00 on T+1 to 15:00 on T+5. H2: low A and large
S, follow from 08:45 on T to 15:00 on T+5. Desk cost: two orders at USD 3k DV01; stress one tick +
USD 2.50 per contract per round trip. Writes ``results.json`` and ``trades.csv`` (dates, signals,
returns; no prices).
"""

from __future__ import annotations

import datetime as dt
import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import att1

HERE = Path(__file__).resolve().parent
NY = "America/New_York"
DURATION = {"ZF": 4.1, "ZN": 6.3, "ZB": 13.5}
FACE = 100_000
FEE_USD = 2.50
DECISION_K = 3.0
MIN_HISTORY = 24
MAIN = ("empsit", "cpi", "ppi")
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2023, 12, 31)),
}
CLOCKS = {"v0": 6 * 60, "v1": 8 * 60 + 25, "c829": 8 * 60 + 29, "o835": 8 * 60 + 35,
          "o845": 8 * 60 + 45, "o1500": 15 * 60}  # fmt: skip


# ---------------------------------------------------------------- data


def daily_table(root: str) -> pd.DataFrame:
    """Per (session, instrument): pre-release volume and realized variance, and the clock prices."""
    b = att1.bars_1m(root)
    t = b["ts"].dt.tz_convert(NY)
    b = b.assign(hm=(t.dt.hour * 60 + t.dt.minute).to_numpy())
    rows = []
    for (d, iid), grp in b.groupby(["session_date", "instrument_id"], sort=True):
        g = grp[grp["hm"] < 17 * 60]  # the day part (no 18:00-24:00 of the evening before)
        if g.empty:
            continue
        pre = g[(g["hm"] >= CLOCKS["v0"]) & (g["hm"] < CLOCKS["v1"])]
        lr = np.diff(np.log(pre["close"].to_numpy())) if len(pre) > 1 else np.array([])

        def at_open(hm: int, g: pd.DataFrame = g) -> float:
            x = g[g["hm"] == hm]
            if len(x):
                return float(x["open"].iloc[0])
            y = g[g["hm"] < hm]
            return float(y["close"].iloc[-1]) if len(y) else math.nan

        c829 = g[g["hm"] <= CLOCKS["c829"]]
        rows.append({
            "session_date": d, "instrument_id": int(iid), "symbol": g["symbol"].iloc[0],
            "is_front": bool(g["is_front"].iloc[0]),
            "pre_volume": float(pre["volume"].sum()), "pre_rv": float((lr ** 2).sum()),
            "c829": float(c829["close"].iloc[-1]) if len(c829) else math.nan,
            "o835": at_open(CLOCKS["o835"]), "o845": at_open(CLOCKS["o845"]),
            "o1500": at_open(CLOCKS["o1500"]),
        })  # fmt: skip
    return pd.DataFrame(rows)


def event_days(kinds: tuple[str, ...]) -> list[dt.date]:
    """Distinct release dates of the chosen BLS release types."""
    e = att1.events()
    return sorted(set(e.loc[e["event"].isin(kinds), "date"]))


# ---------------------------------------------------------------- events


def build_events(
    tab: pd.DataFrame, root: str, kinds: tuple[str, ...], measure: str
) -> pd.DataFrame:
    """One row per event: attention, reaction, front contract, and the session calendar index."""
    front = tab[tab["is_front"]].set_index("session_date")
    sessions = sorted(front.index)
    pos = {d: i for i, d in enumerate(sessions)}
    all_bls = set(att1.events()["date"])
    evs = [d for d in event_days(kinds) if d in pos]
    col = "pre_volume" if measure == "volume" else "pre_rv"
    quiet = [d for d in sessions if d not in all_bls]
    quiet_idx = {d: i for i, d in enumerate(quiet)}
    qvals = front.loc[quiet, col].to_numpy(float)
    out = []
    for d in evs:
        # previous 20 quiet sessions strictly before d
        k = int(np.searchsorted(np.array(quiet), d))
        base = qvals[max(0, k - 20) : k]
        if len(base) < 20 or not np.isfinite(base).all() or np.median(base) <= 0:
            continue
        r = front.loc[d]
        a = float(r[col]) / float(np.median(base))
        s = 1e4 * (r["o835"] / r["c829"] - 1.0) / DURATION[root]
        out.append({"date": d, "i": pos[d], "attention": a, "reaction_bp": float(s),
                    "instrument_id": int(r["instrument_id"])})  # fmt: skip
    ev = pd.DataFrame(out)
    ev["q_hi"] = ev["attention"].expanding().quantile(0.7).shift(1)
    ev["q_lo"] = ev["attention"].expanding().quantile(0.3).shift(1)
    ev["med_abs_s"] = ev["reaction_bp"].abs().expanding().median().shift(1)
    ev["n_before"] = np.arange(len(ev))
    del quiet_idx
    return ev


def price(tab_idx: dict[tuple[dt.date, int], pd.Series], d: dt.date, iid: int, col: str) -> float:
    """Clock price of one instrument on one session (NaN if the instrument did not trade)."""
    r = tab_idx.get((d, iid))
    return float(r[col]) if r is not None else math.nan


def trades(ev: pd.DataFrame, tab: pd.DataFrame, root: str, hyp: str, *, hi_q: float = 0.7,
           lo_q: float = 0.3, exit_k: int = 5, entry: str = "T+1") -> pd.DataFrame:  # fmt: skip
    """H1 (fade high attention) or H2 (follow low attention) trades with gross, desk and stress."""
    front = tab[tab["is_front"]].set_index("session_date")
    sessions = sorted(front.index)
    idx = {(r.session_date, r.instrument_id): r for r in tab.itertuples(index=False)}
    idx2 = {k: pd.Series(v._asdict()) for k, v in idx.items()}
    costs = desk_cost.load(att1.study_dir() / "desk_cost.toml")
    order_bp = costs[root].order_cost_bp(DECISION_K)
    ins = pd.read_parquet(att1.study_dir() / "instruments.parquet")
    tick = float(ins.loc[(ins["root"] == root) & ins["min_price_increment"].notna(),
                         "min_price_increment"].median())  # fmt: skip
    q_hi = ev["attention"].expanding().quantile(hi_q).shift(1)
    q_lo = ev["attention"].expanding().quantile(lo_q).shift(1)
    rows = []
    for j, e in enumerate(ev.itertuples(index=False)):
        if e.n_before < MIN_HISTORY or not math.isfinite(e.med_abs_s):
            continue
        large = abs(e.reaction_bp) >= e.med_abs_s and e.reaction_bp != 0
        if hyp == "H1":
            if not (large and e.attention >= q_hi.iloc[j]):
                continue
            side = -np.sign(e.reaction_bp)
            i0, c0 = (e.i + 1, "o1500") if entry == "T+1" else (e.i, "o1500")
        else:
            if not (large and e.attention <= q_lo.iloc[j]):
                continue
            side = np.sign(e.reaction_bp)
            i0, c0 = e.i, "o845"
        i1 = e.i + exit_k
        if i1 >= len(sessions) or i0 >= len(sessions):
            continue
        d0 = sessions[i0]
        iid = int(front.loc[d0, "instrument_id"])
        p0 = price(idx2, d0, iid, c0)
        # exit in the same contract; if it stopped trading (roll), the last 15:00 price before
        p1, d1 = math.nan, None
        for k in range(i1, i0, -1):
            p = price(idx2, sessions[k], iid, "o1500")
            if math.isfinite(p):
                p1, d1 = p, sessions[k]
                break
        if not (math.isfinite(p0) and math.isfinite(p1)):
            continue
        gross = side * 1e4 * (p1 / p0 - 1.0) / DURATION[root]
        stress_rt = (1e4 * tick / p0 + 1e4 * FEE_USD / (p0 / 100 * FACE)) / DURATION[root]
        rows.append({"date": e.date, "entry": d0, "exit": d1, "side": int(side),
                     "attention": e.attention, "reaction_bp": e.reaction_bp,
                     "gross_bp": gross, "net_bp": gross - 2 * order_bp,
                     "stress_bp": gross - stress_rt, "shortened": d1 != sessions[i1]})  # fmt: skip
    t = pd.DataFrame(rows)
    if not t.empty:
        t["window"] = [window_of(a, b) for a, b in zip(t["date"], t["exit"], strict=True)]
    return t


def window_of(d: dt.date, exit_d: dt.date) -> str:
    """Window of the event date; an event whose exit falls after its window moves to the next."""
    a, b = WINDOWS["development"]
    if a <= d <= b:
        return "development" if exit_d <= b else "validation"
    a, b = WINDOWS["validation"]
    if a <= d <= b:
        return "validation" if exit_d <= b else "holdout"
    return "other"


# ---------------------------------------------------------------- statistics


def nw_t(x: np.ndarray) -> float:
    """Newey-West t of the mean, lag max(floor(4 (T/100)^(2/9)), 4)."""
    n = len(x)
    if n < 6:
        return math.nan
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 4)
    e = x - x.mean()
    v = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        v += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else math.nan


def stats(t: pd.DataFrame) -> dict[str, object]:
    """Per-trade statistics."""
    if t.empty:
        return {"n_trades": 0}
    x = t["net_bp"].to_numpy(float)
    i_b, i_w = int(np.argmax(x)), int(np.argmin(x))
    return {"n_trades": len(x), "mean_net_bp": float(x.mean()), "nw_t": nw_t(x),
            "median_net_bp": float(np.median(x)), "hit_rate": float((x > 0).mean()),
            "mean_gross_bp": float(t["gross_bp"].mean()),
            "mean_stress_bp": float(t["stress_bp"].mean()),
            "best": [str(t["date"].iloc[i_b]), float(x[i_b])],
            "worst": [str(t["date"].iloc[i_w]), float(x[i_w])],
            "mean_without_best": float(np.delete(x, i_b).mean()) if len(x) > 1 else math.nan,
            "mean_without_worst": float(np.delete(x, i_w).mean()) if len(x) > 1 else math.nan,
            "usd_per_trade_3k": float(x.mean() * DECISION_K * 1000),
            "shortened": int(t["shortened"].sum())}  # fmt: skip


def by_window(t: pd.DataFrame) -> dict[str, object]:
    """Statistics per window."""
    return {w: stats(t[t["window"] == w]) if not t.empty else {"n_trades": 0} for w in WINDOWS}


def regime(d: dt.date) -> str:
    """Pre-declared regimes (README section 3)."""
    if d < dt.date(2016, 1, 1):
        return "2010-2015 zero lower bound"
    if d < dt.date(2022, 3, 1):
        return "2016-2022-02"
    if d <= dt.date(2024, 9, 30):
        return "2022-03..2024-09 hiking and plateau"
    return "later"


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(p.items(), key=lambda kv: kv[1])
    out, run, n = {}, 0.0, len(items)
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (n - i) * v))
        out[k] = run
    return out


# ---------------------------------------------------------------- main


def main() -> int:
    """H1, H2, the 12-test secondary family, reported rows; write results.json and trades.csv."""
    tabs = {r: daily_table(r) for r in DURATION}
    ev_vol = {r: build_events(tabs[r], r, MAIN, "volume") for r in DURATION}
    res: dict[str, object] = {"study": "ATT-1", "researcher": "claude", "dv01_usd_per_order": 3000,
                              "n_events_main": len(ev_vol["ZN"])}  # fmt: skip
    prim = {h: trades(ev_vol["ZN"], tabs["ZN"], "ZN", h) for h in ("H1", "H2")}
    for h, t in prim.items():
        res[h] = by_window(t)
        res[f"{h}_by_regime"] = (
            {k: stats(g) for k, g in t.groupby(t["date"].map(regime))} if not t.empty else {}
        )
        d, v = res[h]["development"], res[h]["validation"]  # type: ignore[index]
        k1 = not (d.get("mean_net_bp", -1) > 0 and d.get("nw_t", 0) >= 1.5)  # type: ignore[union-attr,operator]
        k2 = not (v.get("mean_net_bp", -1) > 0)  # type: ignore[union-attr,operator]
        res[f"{h}_kill"] = {"1_development": k1, "2_validation": k2,
                            "verdict": "rejected" if (k1 or k2) else "eligible"}  # fmt: skip
    # secondary family (12 cells, development)
    ev_rv = build_events(tabs["ZN"], "ZN", MAIN, "rv")
    ev_all = build_events(tabs["ZN"], "ZN", (*MAIN, "ximpim", "eci"), "volume")
    cells: dict[str, Callable[[], pd.DataFrame]] = {
        "H1_rv_attention": lambda: trades(ev_rv, tabs["ZN"], "ZN", "H1"),
        "H2_rv_attention": lambda: trades(ev_rv, tabs["ZN"], "ZN", "H2"),
        "H1_cut_80": lambda: trades(ev_vol["ZN"], tabs["ZN"], "ZN", "H1", hi_q=0.8),
        "H2_cut_20": lambda: trades(ev_vol["ZN"], tabs["ZN"], "ZN", "H2", lo_q=0.2),
        "H1_exit_T3": lambda: trades(ev_vol["ZN"], tabs["ZN"], "ZN", "H1", exit_k=3),
        "H1_entry_T": lambda: trades(ev_vol["ZN"], tabs["ZN"], "ZN", "H1", entry="T"),
        "H1_with_impim_eci": lambda: trades(ev_all, tabs["ZN"], "ZN", "H1"),
        "H2_with_impim_eci": lambda: trades(ev_all, tabs["ZN"], "ZN", "H2"),
        "H1_ZF": lambda: trades(ev_vol["ZF"], tabs["ZF"], "ZF", "H1"),
        "H2_ZF": lambda: trades(ev_vol["ZF"], tabs["ZF"], "ZF", "H2"),
        "H1_ZB": lambda: trades(ev_vol["ZB"], tabs["ZB"], "ZB", "H1"),
        "H2_ZB": lambda: trades(ev_vol["ZB"], tabs["ZB"], "ZB", "H2"),
    }
    sec = {k: by_window(f()) for k, f in cells.items()}
    p = {k: (0.5 * math.erfc(float(v["development"].get("nw_t", math.nan)) / math.sqrt(2))  # type: ignore[union-attr]
             if math.isfinite(float(v["development"].get("nw_t", math.nan))) else 1.0)  # type: ignore[union-attr]
         for k, v in sec.items()}  # fmt: skip
    hp = holm(p)
    for k, v in sec.items():
        v["holm_p"] = hp[k]
    res["secondary"] = sec
    # reported: by release type
    rep = {}
    for kind in ("cpi", "empsit"):
        ev_k = build_events(tabs["ZN"], "ZN", (kind,), "volume")
        rep[kind] = {h: by_window(trades(ev_k, tabs["ZN"], "ZN", h)) for h in ("H1", "H2")}
    res["reported_by_release"] = rep
    res["n_variants_evaluated"] = 2 + len(sec)
    out = pd.concat([t.assign(hyp=h) for h, t in prim.items() if not t.empty], ignore_index=True)
    out.round(4).to_csv(HERE / "trades.csv", index=False)
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    keys = ("n_trades", "mean_net_bp", "nw_t", "mean_gross_bp", "mean_stress_bp")
    for h in ("H1", "H2"):
        show = {w: {k: v for k, v in s.items() if k in keys} for w, s in res[h].items()}  # type: ignore[union-attr]
        print(h, show, res[f"{h}_kill"])
    for k, v in sec.items():
        dd = v["development"]
        print("sec", k, dd.get("n_trades"), round(float(dd.get("mean_net_bp", math.nan)), 3),  # type: ignore[union-attr]
              round(float(dd.get("nw_t", math.nan)), 2), "holm", round(float(v["holm_p"]), 3))  # type: ignore[arg-type,union-attr]  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
