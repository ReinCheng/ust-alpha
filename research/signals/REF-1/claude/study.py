#!/usr/bin/env python3
"""REF-1 study (Claude): pre-refunding gains in Treasury futures, per the pre-registration.

Usage: uv run --locked python research/signals/REF-1/claude/study.py

Reads only the SEAS-2 all-hours extract (``ustalpha.studies.ref1``) and the public TRA calendar.
D = the last regular trading day before each TRA (Monday borrowing-estimates release). H1: long ZB
from 15:00 on the trading day before D to 15:00 on D. Placebo: the trading day before every other
Monday of the TRA months. Month-end split, the 30-cell family (Holm), by event. Writes results.json.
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
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import ref1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
spec = importlib.util.spec_from_file_location("seas2_claude", REPO / "research" / "signals"
                                              / "SEAS-2" / "claude" / "study.py")  # fmt: skip
if spec is None or spec.loader is None:
    raise ImportError("SEAS-2 study.py")
s2 = importlib.util.module_from_spec(spec)
sys.modules["seas2_claude"] = s2
spec.loader.exec_module(s2)

SIZE_K = 3.0
ROOTS = ("ZN", "TN", "ZB", "UB")
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}


def window_of(d: dt.date) -> str | None:
    """Development or validation, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def trading_days() -> list[dt.date]:
    """Regular sessions (at least 1,200 ZN bars and bars in the first and last hours)."""
    s = ref1.sessions()
    ok = (s["n_bars"] >= 1200) & s["has_first_hour"] & s["has_last_hour"]
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def event_days(days: list[dt.date], tra: list[dt.date]) -> list[tuple[dt.date, dt.date, dt.date]]:
    """(D-1, D, TRA day) for every TRA whose D and the day before are trading days."""
    out = []
    for t in tra:
        before = [d for d in days if d < t]
        if len(before) < 2 or t not in days:
            continue
        out.append((before[-2], before[-1], t))
    return out


def month_end(d: dt.date, days: list[dt.date]) -> bool:
    """D is among the last three trading days of its month."""
    same = [x for x in days if (x.year, x.month) == (d.year, d.month)]
    return d in same[-3:]


def summary(v: np.ndarray) -> dict[str, float]:
    """Per-event statistics (events are months apart: plain t)."""
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return {"n_events": n}
    sd = float(v.std(ddof=1))
    return {"n_events": n, "mean_bp": float(v.mean()), "t": float(v.mean() / (sd / math.sqrt(n))),
            "hit_rate": float((v > 0).mean()), "median_bp": float(np.median(v)),
            "usd_per_event_3k": float(v.mean() * 1000 * SIZE_K),
            "largest_abs_bp": float(v[np.argmax(np.abs(v))]),
            "mean_without_largest": float(np.delete(v, np.argmax(np.abs(v))).mean())}  # fmt: skip


class Prices:
    """Per root: the traded contract's price at a clock on each session, and its instrument id."""

    def __init__(self, root: str, days: list[dt.date]) -> None:
        self.g = s2.Grid(root, days)
        self.row = {d: i for i, d in enumerate(self.g.days)}
        self.root, self.dur = root, s2.DURATION[root]

    def at(self, d: dt.date, hm: str) -> float:
        """Price at a New York clock on session d (open of the minute, else the last close)."""
        i = self.row.get(d)
        return math.nan if i is None else float(self.g.price_at(s2.clock(hm))[i])

    def ret_bp(self, d0: dt.date, hm0: str, d1: dt.date, hm1: str) -> float:
        """Yield bp per unit long between two clocks (NaN if the contract changed between them)."""
        i0, i1 = self.row.get(d0), self.row.get(d1)
        if i0 is None or i1 is None or self.iid(d0) != self.iid(d1):
            return math.nan
        return 1e4 * (self.at(d1, hm1) / self.at(d0, hm0) - 1) / self.dur

    def iid(self, d: dt.date) -> int:
        """Traded instrument on session d (from the rolls the grid used)."""
        return IIDS[self.root].get(d, -1)


IIDS: dict[str, dict[dt.date, int]] = {}


def iids(root: str, days: list[dt.date]) -> dict[dt.date, int]:
    """The traded contract per session (front, or second from the front's first notice day)."""
    r = pd.read_parquet(ref1.study_dir() / "rolls.parquet")
    r = r[r["root"] == root].copy()
    r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
    r = r.set_index("session_date")
    out = {}
    for d in days:
        if d not in r.index or pd.isna(r.loc[d, "front_id"]):
            continue
        sym, i = str(r.loc[d, "front_symbol"]), r.loc[d, "front_id"]
        if sym[len(root)] in s2.MONTH_CODE and s2.first_notice(sym, root, d) <= d:
            i = r.loc[d, "second_id"]
        if not pd.isna(i):
            out[d] = int(i)
    return out


def trade(p: Prices, ev: tuple[dt.date, dt.date, dt.date], kind: str) -> float:
    """Gross yield bp of one event window."""
    dm1, d, t = ev
    if kind == "settle":
        return p.ret_bp(dm1, "15:00", d, "15:00")
    if kind == "ny_day":
        return p.ret_bp(d, "07:30", d, "15:00")
    return p.ret_bp(dm1, "15:00", t, "15:00")  # through the weekend to the TRA at 15:00


def main() -> int:
    """Run H1, placebo, month-end split, the family and write results.json."""
    cost = desk_cost.load(ref1.study_dir() / "desk_cost.toml")
    days = trading_days()
    cal = pd.read_csv(REPO / "configs" / "calendars" / "treasury_refunding.csv")
    tra = sorted(pd.to_datetime(cal["estimates_date"]).dt.date)
    tra = [t for t in tra if window_of(t)]
    evs = event_days(days, tra)
    for r in ROOTS:
        IIDS[r] = iids(r, days)
    px = {r: Prices(r, days) for r in ROOTS}
    rt = {r: cost[r].round_trip_bp(SIZE_K) for r in ROOTS}
    rt_basket = float(np.mean([cost[r].round_trip_bp(SIZE_K / 4) for r in ROOTS]))
    win = np.array([window_of(e[1]) for e in evs], dtype=object)
    me = np.array([month_end(e[1], days) for e in evs])

    def series(root: str, kind: str) -> np.ndarray:
        if root == "basket":
            g = np.nanmean([[trade(px[r], e, kind) for e in evs] for r in ROOTS], axis=0)
            return g - rt_basket
        return np.array([trade(px[root], e, kind) for e in evs]) - rt[root]

    h1 = series("ZB", "settle")
    gross = h1 + rt["ZB"]
    res: dict[str, object] = {"study": "REF-1", "researcher": "claude", "n_events": len(evs)}
    res["h1"] = {w: summary(h1[win == w]) for w in WINDOWS}
    res["h1_gross"] = {w: summary(gross[win == w]) for w in WINDOWS}
    res["h1_month_end_split"] = {
        w: {"month_end": summary(h1[(win == w) & me]), "other": summary(h1[(win == w) & ~me])}
        for w in WINDOWS
    }
    res["h1_events"] = [{"D": str(e[1]), "window": win[i], "month_end": bool(me[i]),
                         "net_bp": None if not np.isfinite(h1[i]) else round(float(h1[i]), 3)}
                        for i, e in enumerate(evs)]  # fmt: skip
    # placebo: the day before every other Monday of the TRA months
    months = {(t.year, t.month) for t in tra}
    mondays = [d for d in days if d.weekday() == 0 and (d.year, d.month) in months and d not in tra]
    pev = event_days(days, mondays)
    pv = np.array([trade(px["ZB"], e, "settle") for e in pev]) - rt["ZB"]
    pwin = np.array([window_of(e[1]) for e in pev], dtype=object)
    res["placebo_other_mondays"] = {w: summary(pv[pwin == w]) for w in WINDOWS}
    fam, pvals = [], []
    for root in (*ROOTS, "basket"):
        for kind in ("settle", "ny_day", "through_tra"):
            v = series(root, kind)
            for excl in (False, True):
                keep = ~me if excl else np.ones(len(v), dtype=bool)
                d = summary(v[(win == "development") & keep])
                pvals.append(1 - stats.t.cdf(d.get("t", 0.0), max(d["n_events"] - 1, 1))
                             if "t" in d else 1.0)  # fmt: skip
                fam.append({"root": root, "window": kind, "exclude_month_end": excl,
                            "development": d,
                            "validation": summary(v[(win == "validation") & keep])})  # fmt: skip
    order = np.argsort(pvals)
    adj, run = np.empty(len(pvals)), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(pvals) - rank) * pvals[i]))
        adj[i] = run
    for f, a in zip(fam, adj, strict=True):
        f["holm_p"] = float(a)
    res["family"] = fam
    kd, kv = res["h1"]["development"], res["h1"]["validation"]  # type: ignore[index]
    res["kill_criteria"] = {
        "1_development": "fires" if kd["mean_bp"] <= 0 or kd["t"] < 1.5 else "passes",
        "2_validation": "fires" if kv["mean_bp"] <= 0 else "passes",
    }
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps({k: res[k] for k in ("h1", "h1_gross", "h1_month_end_split",
                                          "placebo_other_mondays", "kill_criteria")},
                     indent=1, default=float))  # fmt: skip
    for f in fam:
        d, v = f["development"], f["validation"]
        print(f["root"], f["window"], f["exclude_month_end"], d.get("n_events"),
              round(d.get("mean_bp", math.nan), 3), round(d.get("t", math.nan), 2), "|",
              v.get("n_events"), round(v.get("mean_bp", math.nan), 3),
              round(v.get("t", math.nan), 2), round(f["holm_p"], 3))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
