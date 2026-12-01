#!/usr/bin/env python3
"""SEAS-2 study (Claude): time-of-day drift across the 23-hour session, per the pre-registration.

Usage: uv run --locked python research/signals/SEAS-2/claude/study.py

Reads only the study extract (``ustalpha.studies.seas2``). Steps:
1. Per contract, a dense grid of sessions x 1,380 minutes from 18:00 the previous evening to 17:00
   New York, in the traded contract (front, or second from its first notice day).
2. Bucket returns (60 or 30 minutes): from the open of the bucket's first minute (else the last
   close before it) to the same price of the next bucket; yield bp per unit long.
3. H1 (ZN hour book chosen on development, |t| >= 2), H2 (overnight reversal), the family of 24
   hour books and 18 reversal variants, conditioners. Writes results.json.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0
N_MIN = 1380  # 18:00 .. 16:59
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}


def clock(hm: str) -> int:
    """Minutes after 18:00 the previous evening of a New York clock."""
    h, m = (int(x) for x in hm.split(":"))
    return (h - 18) * 60 + m if h >= 18 else (h + 6) * 60 + m


def window_of(d: dt.date) -> str | None:
    """Development or validation, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def nw_t(x: np.ndarray) -> float:
    """Newey-West t of the mean, Bartlett weights, lag floor(4 (T/100)^(2/9)); NaN under 10."""
    v = np.asarray(x, float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    e = v - v.mean()
    s = e @ e / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def sessions_ok() -> list[dt.date]:
    """Full sessions: at least 1,200 ZN bars and bars in the first and last hours."""
    s = seas2.sessions()
    ok = (s["n_bars"] >= 1200) & s["has_first_hour"] & s["has_last_hour"]
    days = sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)
    return [d for d in days if window_of(d)]


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


class Grid:
    """Sessions x minutes (from 18:00) of the traded contract: open, last close, tick."""

    def __init__(self, root: str, days: list[dt.date]) -> None:
        if root == "TN":
            days = [d for d in days if d >= TN_FROM]
        r = pd.read_parquet(seas2.study_dir() / "rolls.parquet")
        r = r[r["root"] == root].copy()
        r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
        r = r.set_index("session_date")
        iid = {}
        for d in days:
            if d not in r.index or pd.isna(r.loc[d, "front_id"]):
                continue
            sym, i = str(r.loc[d, "front_symbol"]), r.loc[d, "front_id"]
            if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
                i = r.loc[d, "second_id"]
            if not pd.isna(i):
                iid[d] = int(i)
        self.days = [d for d in days if d in iid]
        self.root, self.dur = root, DURATION[root]
        b = seas2.bars_1m(root)
        b["day"] = pd.to_datetime(b["session_date"]).dt.date
        b = b[b["day"].map(iid) == b["instrument_id"]]
        ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
        start = pd.to_datetime(b["day"].astype(str)).dt.tz_localize(NY) - pd.Timedelta(hours=6)
        k = ((ny - start).dt.total_seconds() // 60).astype(int).to_numpy()
        row = {d: i for i, d in enumerate(self.days)}
        ri = b["day"].map(row)
        keep = (k >= 0) & (k < N_MIN) & ri.notna().to_numpy()
        self.open = np.full((len(self.days), N_MIN), np.nan)
        close = np.full((len(self.days), N_MIN), np.nan)
        self.open[ri[keep].astype(int), k[keep]] = b["open"].to_numpy()[keep]
        close[ri[keep].astype(int), k[keep]] = b["close"].to_numpy()[keep]
        self.ff = pd.DataFrame(close).ffill(axis=1).to_numpy()
        self.window = np.array([window_of(d) for d in self.days], dtype=object)
        ins = pd.read_parquet(seas2.study_dir() / "instruments.parquet")
        ins["first_seen"] = pd.to_datetime(ins["first_seen"]).dt.date
        ins["last_seen"] = pd.to_datetime(ins["last_seen"]).dt.date
        tk = []
        for d in self.days:
            m = ins[(ins["instrument_id"] == iid[d]) & (ins["first_seen"] <= d)
                    & (ins["last_seen"] >= d)]  # fmt: skip
            tk.append(float(m["min_price_increment"].iloc[0]) if len(m) else math.nan)
        self.tick = np.array(tk)

    def price_at(self, k: int) -> np.ndarray:
        """Per session: the open of minute k, else the last close before it (k = N_MIN: last)."""
        if k >= N_MIN:
            return self.ff[:, N_MIN - 1]
        prev = self.ff[:, k - 1] if k > 0 else np.full(len(self.days), np.nan)
        return np.where(np.isfinite(self.open[:, k]), self.open[:, k], prev)

    def bucket_returns(self, width: int) -> np.ndarray:
        """Sessions x buckets: yield bp per unit long from each bucket's start to the next's."""
        edges = list(range(0, N_MIN + 1, width))
        p = np.column_stack([self.price_at(k) for k in edges])
        return 1e4 * (p[:, 1:] / p[:, :-1] - 1) / self.dur

    def stress_bp(self, k: int) -> np.ndarray:
        """One tick + USD 2.50 per round trip at the price of minute k, yield bp per unit."""
        p = self.price_at(k)
        return (1e4 * self.tick / p + 1e4 * 2.5 / (p / 100 * FACE[self.root])) / self.dur


def summary(day_net: np.ndarray, n_trades: int) -> dict[str, float]:
    """Daily statistics of one window."""
    v = day_net[np.isfinite(day_net)]
    n = len(v)
    sd = float(np.std(v, ddof=1)) if n > 1 else math.nan
    m = float(np.mean(v)) if n else math.nan
    return {"n_days": n, "n_trades": n_trades, "trades_per_day": n_trades / n if n else math.nan,
            "daily_net_bp": m, "nw_t": nw_t(v),
            "hit_rate": float((v > 0).mean()) if n else math.nan,
            "sharpe_annual": m / sd * math.sqrt(252) if sd and sd > 0 else math.nan,
            "usd_per_day_3k": m * 1000 * SIZE_K}  # fmt: skip


def hour_book(g: Grid, width: int, tmin: float, cost: float) -> dict[str, object]:
    """Buckets chosen on development (|t| >= tmin), held every session in the development sign."""
    r = g.bucket_returns(width)
    dev = g.window == "development"
    per = []
    for j in range(r.shape[1]):
        x = r[dev, j]
        per.append({"bucket": j, "start": f"{(18 + j * width // 60) % 24:02d}:{j * width % 60:02d}",
                    "dev_mean_bp": float(np.nanmean(x)), "dev_t": nw_t(x)})  # fmt: skip
    sel = [p for p in per if np.isfinite(p["dev_t"]) and abs(p["dev_t"]) >= tmin]
    out: dict[str, object] = {"width": width, "tmin": tmin, "buckets": per,
                              "selected": [p["start"] for p in sel]}  # fmt: skip
    if not sel:
        out["stats"] = None
        return out
    cols = [p["bucket"] for p in sel]
    sgn = np.array([np.sign(p["dev_mean_bp"]) for p in sel])
    gross = (r[:, cols] * sgn).copy()
    stress = np.column_stack([g.stress_bp(p["bucket"] * width) for p in sel])
    net = gross - cost
    net_s = gross - stress
    day = {k: np.nansum(v, axis=1) for k, v in (("desk", net), ("stress", net_s), ("gross", gross))}
    ok = np.isfinite(gross).all(axis=1)
    out["stats"] = {k: {w: summary(np.where(ok, v, np.nan)[g.window == w],
                                   int(ok[g.window == w].sum()) * len(cols)) for w in WINDOWS}
                    for k, v in day.items()}  # fmt: skip
    out["per_selected_validation"] = {
        p["start"]: {"mean_bp": float(np.nanmean(r[g.window == "validation", p["bucket"]] * s)),
                     "t": nw_t(r[g.window == "validation", p["bucket"]] * s)}
        for p, s in zip(sel, sgn, strict=True)}  # fmt: skip
    out["_day_desk"] = np.where(ok, day["desk"], np.nan)
    return out


def reversal(g: Grid, exit_hm: str, cost: float) -> dict[str, object]:
    """H2: -sign(previous session's 15:00 -> 08:19 return), held 08:20 -> exit."""
    p15 = g.price_at(clock("15:00"))
    prev = np.full(len(g.days), np.nan)
    for i in range(1, len(g.days)):
        if (g.days[i] - g.days[i - 1]).days <= 4:  # consecutive sessions (weekends allowed)
            prev[i] = p15[i - 1]
    p0819 = g.ff[:, clock("08:20") - 1]
    pos = -np.sign(p0819 / prev - 1)
    a, b = g.price_at(clock("08:20")), g.price_at(clock(exit_hm))
    gross = pos * 1e4 * (b / a - 1) / g.dur
    net = np.where(pos != 0, gross - cost, 0.0)
    net_s = np.where(pos != 0, gross - g.stress_bp(clock("08:20")), 0.0)
    ok = np.isfinite(gross)
    st = {
        k: {
            w: summary(np.where(ok, v, np.nan)[g.window == w], int(ok[g.window == w].sum()))
            for w in WINDOWS
        }
        for k, v in (("desk", net), ("stress", net_s), ("gross", gross))
    }
    return {"exit": exit_hm, "stats": st, "_day_desk": np.where(ok, net, np.nan)}  # fmt: skip


def holm(p: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def conditioners(g: Grid, day_net: np.ndarray, cal: dict[str, set[dt.date]]) -> dict[str, object]:
    """Two-sided Welch contrasts of the H1 book's development days: subset versus the rest."""
    dev = (g.window == "development") & np.isfinite(day_net)
    v = day_net[dev]
    days = np.array(g.days, dtype=object)[dev]
    s = pd.Series(days)
    month_end = set(
        s.groupby(s.map(lambda d: (d.year, d.month))).apply(lambda x: x.tail(3)).explode()
    )
    rv = pd.Series(np.nanstd(g.bucket_returns(60), axis=1)).shift(1)
    hi = (rv > rv.rolling(20, min_periods=10).median()).to_numpy()[dev]
    masks = {"fomc": np.array([d in cal["fomc"] for d in days]),
             "release": np.array([d in cal["release"] for d in days]),
             "month_end": np.array([d in month_end for d in days]),
             "monday": np.array([d.weekday() == 0 for d in days]), "high_vol": hi}  # fmt: skip
    out = {}
    for name, m in masks.items():
        a, b = v[m], v[~m]
        t, p = (stats.ttest_ind(a, b, equal_var=False) if len(a) > 2 and len(b) > 2
                else (math.nan, math.nan))  # fmt: skip
        out[name] = {"n": int(m.sum()), "mean_in": float(a.mean()), "mean_out": float(b.mean()),
                     "t": float(t), "p_two_sided": float(p)}  # fmt: skip
    return out


def strip(d: dict[str, object]) -> dict[str, object]:
    """Drop the private arrays before writing JSON."""
    return {k: v for k, v in d.items() if not k.startswith("_")}


def main() -> int:
    """Run every step of the pre-registration and write results.json."""
    cost = desk_cost.load(seas2.study_dir() / "desk_cost.toml")
    days = sessions_ok()
    grids = {r: Grid(r, days) for r in ROOTS}
    c = {r: cost[r].round_trip_bp(SIZE_K) for r in ROOTS}
    zn = grids["ZN"]
    h1 = hour_book(zn, 60, 2.0, c["ZN"])
    h2 = reversal(zn, "15:00", c["ZN"])
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    rel = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    cal = {"fomc": set(pd.to_datetime(fomc["date"]).dt.date),
           "release": set(pd.to_datetime(rel["date"]).dt.date)}  # fmt: skip
    res: dict[str, object] = {"study": "SEAS-2", "researcher": "claude", "size_k_dv01": SIZE_K,
                              "n_sessions": {w: int((zn.window == w).sum()) for w in WINDOWS},
                              "h1": strip(h1), "h2": strip(h2)}  # fmt: skip
    if h1.get("stats"):
        res["conditioners"] = conditioners(zn, h1["_day_desk"], cal)  # type: ignore[arg-type]
    fam, pv = [], []
    for r, g in grids.items():
        for width in (60, 30):
            for tmin in (2.0, 3.0):
                b = hour_book(g, width, tmin, c[r])
                st = b.get("stats")
                v = st["desk"]["validation"] if st else None  # type: ignore[index]
                pv.append(1 - stats.norm.cdf(v["nw_t"]) if v and np.isfinite(v["nw_t"]) else 1.0)
                fam.append({"kind": "hour_book", "root": r, "width": width, "tmin": tmin,
                            "selected": b["selected"], "stats": st})  # fmt: skip
        for ex in ("10:00", "12:00", "15:00"):
            h = reversal(g, ex, c[r])
            v = h["stats"]["desk"]["validation"]  # type: ignore[index]
            pv.append(1 - stats.norm.cdf(v["nw_t"]) if np.isfinite(v["nw_t"]) else 1.0)
            fam.append({"kind": "overnight_reversal", "root": r, "exit": ex, "stats": h["stats"]})
    for f, a in zip(fam, holm(pv), strict=True):
        f["holm_p_validation"] = a
    res["family"] = fam
    passed = [f for f in fam if f["stats"] and f["stats"]["desk"]["validation"]["daily_net_bp"] > 0
              and f["stats"]["stress"]["validation"]["daily_net_bp"] > 0]  # fmt: skip
    res["family_validation_desk_and_stress_positive"] = [
        {k: f[k] for k in f if k not in ("stats",)} | {"val": f["stats"]["desk"]["validation"]}
        for f in passed]  # fmt: skip
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps({"h1_selected": h1["selected"], "h1": h1.get("stats"), "h2": h2["stats"],
                      "n_pass": len(passed)}, indent=1, default=float))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
