#!/usr/bin/env python3
"""CRV-1 study (Claude): intraday curve and butterfly mean reversion, per the pre-registration.

Usage: uv run --locked python research/signals/CRV-1/claude/study.py

Reads only the SEAS-1 extract (``ustalpha.studies.crv1``). Steps:
1. Per contract, a dense grid of trading days x minutes 07:00-15:59 New York in the traded contract;
   leg returns in yield bp per unit long (price bps / duration).
2. Structures (DV01 weights): curves x = r_long - r_short, flies x = 2 r_belly - r_short - r_long.
   Clock k decides at the end of minute k-1: move over minutes k-L..k-1 scaled by its trailing
   20-day standard deviation; entry at the open of minute k, exit at the open of minute k+h.
3. H1 (2s10s, L 60, |z| >= 2, fade, h 60), the 252-cell family, conditioners, placebo, desk view.
   Writes results.json.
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
from ustalpha.studies import crv1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0
N_MIN, K0, K1, K_CLOSE = 540, 95, 475, 480  # 07:00..15:59; clocks 08:35..14:55; 15:00
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}
# name: [(root, weight in units of USD 3k DV01; + = long)]
STRUCTURES = {
    "2s10s": [("ZN", 1.0), ("ZT", -1.0)],
    "2s5s": [("ZF", 1.0), ("ZT", -1.0)],
    "5s10s": [("ZN", 1.0), ("ZF", -1.0)],
    "10s30s": [("ZB", 1.0), ("ZN", -1.0)],
    "5s30s": [("UB", 1.0), ("ZF", -1.0)],
    "2s5s10s": [("ZF", 2.0), ("ZT", -1.0), ("ZN", -1.0)],
    "5s10s30s": [("ZN", 2.0), ("ZF", -1.0), ("ZB", -1.0)],
}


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


def trading_days() -> list[dt.date]:
    """Regular sessions with a bar at or after 14:59 on their own date, inside a window."""
    s = crv1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "14:59")
    return [d for d in sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date) if window_of(d)]


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


class Leg:
    """Dense day x minute open and last-close arrays of one contract on the given days."""

    def __init__(self, root: str, days: list[dt.date]) -> None:
        r = pd.read_parquet(crv1.study_dir() / "rolls.parquet")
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
        b = crv1.bars_1m(root)
        b["day"] = pd.to_datetime(b["session_date"]).dt.date
        b = b[b["day"].map(iid) == b["instrument_id"]]
        ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
        b["k"] = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
        b = b[(b["k"] >= 0) & (b["k"] < N_MIN) & (ny.dt.date == b["day"])]
        row = {d: i for i, d in enumerate(days)}
        self.open = np.full((len(days), N_MIN), np.nan)
        close = np.full((len(days), N_MIN), np.nan)
        ri, ci = b["day"].map(row).to_numpy(), b["k"].to_numpy()
        self.open[ri, ci] = b["open"].to_numpy()
        close[ri, ci] = b["close"].to_numpy()
        self.ff = pd.DataFrame(close).ffill(axis=1).to_numpy()
        self.d = DURATION[root]
        self.root = root

    def past_bp(self, lb: int) -> np.ndarray:
        """Yield bp per unit long from the last close of minute k-L-1 to that of minute k-1."""
        out = np.full(self.ff.shape, np.nan)
        out[:, lb + 1 :] = 1e4 * (self.ff[:, lb:-1] / self.ff[:, : -lb - 1] - 1) / self.d
        return out

    def exit_price(self, h: int | None) -> np.ndarray:
        """Exit price for an entry at clock k: the open of minute k+h (or of 15:00 when None)."""
        out = np.full(self.ff.shape, np.nan)
        if h is None:
            ex = np.where(np.isfinite(self.open[:, K_CLOSE]), self.open[:, K_CLOSE],
                          self.ff[:, K_CLOSE - 1])  # fmt: skip
            out[:, :K_CLOSE] = ex[:, None]
            return out
        nxt = np.full(self.ff.shape, np.nan)
        prev = np.full(self.ff.shape, np.nan)
        nxt[:, : N_MIN - h] = self.open[:, h:]
        prev[:, : N_MIN - h] = self.ff[:, h - 1 : N_MIN - 1]
        return np.where(np.isfinite(nxt), nxt, prev)

    def forward_bp(self, h: int | None) -> np.ndarray:
        """Yield bp per unit long from the open of minute k to the exit."""
        return 1e4 * (self.exit_price(h) / self.open - 1) / self.d

    def stress_bp(self, ticks: pd.DataFrame, days: list[dt.date], iid_of: dict[dt.date, int]
                  ) -> np.ndarray:  # fmt: skip
        """One tick + USD 2.50 per round trip, yield bp per unit, at the entry price."""
        tk = []
        for d in days:
            m = ticks[(ticks["instrument_id"] == iid_of.get(d, -1))
                      & (ticks["first_seen"] <= d) & (ticks["last_seen"] >= d)]  # fmt: skip
            tk.append(float(m["min_price_increment"].iloc[0]) if len(m) else math.nan)
        p = self.open
        return (1e4 * np.array(tk)[:, None] / p + 1e4 * 2.5 / (p / 100 * FACE[self.root])) / self.d


def threshold_sd(x: np.ndarray, days: int = 20, min_days: int = 10) -> np.ndarray:
    """Per day: standard deviation of x at the decision clocks of the previous ``days`` days."""
    a = x[:, K0 : K1 + 1]
    out = np.full(len(x), np.nan)
    for i in range(min_days, len(x)):
        w = a[max(0, i - days) : i]
        w = w[np.isfinite(w)]
        if w.size > 50:
            out[i] = w.std()
    return out


def simulate(pos: np.ndarray, h: int | None) -> np.ndarray:
    """One position at a time: an entry at clock k blocks clocks up to k+h-1 (to 15:00 if None)."""
    taken = np.zeros_like(pos)
    for i in range(pos.shape[0]):
        nxt = K0
        for k in np.flatnonzero(pos[i, K0 : K1 + 1]) + K0:
            if k >= nxt:
                taken[i, k] = pos[i, k]
                nxt = k + h if h is not None else K_CLOSE
    return taken


class Structure:
    """A DV01-weighted curve or fly on the days all its legs trade."""

    def __init__(self, name: str, legs: dict[str, Leg], days: list[dt.date],
                 cost: dict[str, desk_cost.DeskCost]) -> None:  # fmt: skip
        self.name, self.days = name, days
        self.w = STRUCTURES[name]
        self.legs = [(legs[r], wt) for r, wt in self.w]
        self.window = np.array([window_of(d) for d in days], dtype=object)
        self.cost = sum(abs(wt) * cost[r].round_trip_bp(SIZE_K * abs(wt)) for r, wt in self.w)

    def move(self, lb: int) -> np.ndarray:
        """Structure move over the L minutes ending at clock k (yield bp per unit)."""
        return np.sum([wt * leg.past_bp(lb) for leg, wt in self.legs], axis=0)

    def forward(self, h: int | None) -> np.ndarray:
        """Structure return from the open of minute k to the exit (yield bp per unit)."""
        return np.sum([wt * leg.forward_bp(h) for leg, wt in self.legs], axis=0)


def summary(day_net: np.ndarray, trades: np.ndarray) -> dict[str, float]:
    """Daily and per-trade statistics of one window."""
    n = len(day_net)
    sd = float(np.std(day_net, ddof=1)) if n > 1 else math.nan
    m = float(np.mean(day_net)) if n else math.nan
    tpd = len(trades) / n if n else math.nan
    return {"n_days": n, "n_trades": len(trades), "trades_per_day": tpd,
            "mean_net_per_trade_bp": float(trades.mean()) if len(trades) else math.nan,
            "hit_rate": float((trades > 0).mean()) if len(trades) else math.nan,
            "daily_net_bp": m, "nw_t": nw_t(day_net),
            "sharpe_annual": m / sd * math.sqrt(252) if sd and sd > 0 else math.nan,
            "usd_per_day_3k": m * 1000 * SIZE_K}  # fmt: skip


def run_cell(  # noqa: PLR0917
    s: Structure, lb: int, h: int | None, zmin: float, direction: int,
    cost: float | np.ndarray, exclude: np.ndarray, sig: np.ndarray | None = None,
) -> dict[str, object]:  # fmt: skip
    """Fade (direction -1) or follow (+1) the structure when |z_L| >= zmin."""
    m = s.move(lb) if sig is None else sig
    sd = threshold_sd(s.move(lb))
    z = m / sd[:, None]
    pos = np.where(np.abs(z) >= zmin, direction * np.sign(z), 0.0)
    pos[:, :K0] = 0
    pos[:, K1 + 1 :] = 0
    pos[exclude] = 0
    taken = simulate(pos, h)
    net = taken * s.forward(h) - np.abs(taken) * cost
    ok = (taken != 0) & np.isfinite(net)
    day_net = np.where(ok, net, 0.0).sum(axis=1)
    st = {}
    for w in WINDOWS:
        sel = s.window == w
        st[w] = summary(day_net[sel], net[sel][ok[sel]])
    return {"stats": st, "day_net": day_net, "taken": taken, "net": net, "ok": ok}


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


def deflated_sharpe(sr: float, n: int, trials: int, skew: float, kurt: float, var: float) -> float:  # noqa: PLR0917
    """Bailey and Lopez de Prado (2014), per-observation Sharpe."""
    emc = 0.5772156649
    sr0 = math.sqrt(var) * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                            + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def calendars(days: list[dt.date]) -> dict[str, set[dt.date]]:
    """Event days used by the exclusions and conditioners."""
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    rel = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    auc = pd.read_csv(REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    s = pd.Series(days)
    month_end = set(
        s.groupby([s.map(lambda d: (d.year, d.month))]).apply(lambda x: x.tail(3)).explode()
    )
    out = {"fomc": set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date),
           "release": set(pd.to_datetime(rel["date"]).dt.date), "month_end": month_end}  # fmt: skip
    dcol = next(c for c in auc.columns if "auction" in c.lower() and "date" in c.lower())
    tcol = next(c for c in auc.columns if "term" in c.lower() or "tenor" in c.lower())
    auc["d"] = pd.to_datetime(auc[dcol]).dt.date
    for tenor, key in (("2-Year", "auction_2y"), ("10-Year", "auction_10y")):
        out[key] = set(auc.loc[auc[tcol].astype(str).str.startswith(tenor), "d"])
    return out


def conditioners(
    s: Structure, r: dict[str, object], cal: dict[str, set[dt.date]]
) -> dict[str, object]:
    """Two-sided Welch contrasts of H1 development trades: subset versus the rest."""
    dev = s.window == "development"
    ok = r["ok"] & dev[:, None]  # type: ignore[operator]
    rows, _ = np.nonzero(ok)
    v = r["net"][ok]  # type: ignore[index]
    day = np.array(s.days, dtype=object)[rows]
    rv = pd.Series(np.nanstd(s.forward(1)[:, K0:K1], axis=1))
    hi = (rv.shift(1) > rv.shift(1).rolling(20, min_periods=10).median()).to_numpy()[rows]
    masks = {k: np.array([d in cal[k] for d in day]) for k in
             ("auction_2y", "auction_10y", "release", "fomc", "month_end")}  # fmt: skip
    masks["high_vol"] = hi
    out = {}
    for name, m in masks.items():
        a, b = v[m], v[~m]
        t, p = (stats.ttest_ind(a, b, equal_var=False) if len(a) > 2 and len(b) > 2
                else (math.nan, math.nan))  # fmt: skip
        out[name] = {"n": int(m.sum()), "mean_in": float(a.mean()) if len(a) else math.nan,
                     "mean_out": float(b.mean()) if len(b) else math.nan,
                     "t": float(t), "p_two_sided": float(p)}  # fmt: skip
    return out


def main() -> int:
    """Run every step of the pre-registration and write results.json."""
    cost = desk_cost.load(crv1.study_dir() / "desk_cost.toml")
    days = trading_days()
    legs = {r: Leg(r, days) for r in ("ZT", "ZF", "ZN", "ZB", "UB")}
    cal = calendars(days)
    excl = np.zeros((len(days), N_MIN), dtype=bool)
    for i, d in enumerate(days):
        if d in cal["fomc"]:
            excl[i, 419:450] = True  # 13:59-14:30 on statement days
    structs = {n: Structure(n, legs, days, cost) for n in STRUCTURES}
    s = structs["2s10s"]
    h1 = run_cell(s, 60, 60, 2.0, -1, s.cost, excl)
    res: dict[str, object] = {
        "study": "CRV-1",
        "researcher": "claude",
        "size_k_dv01_per_leg": SIZE_K,
    }
    gross = run_cell(s, 60, 60, 2.0, -1, 0.0, excl)
    rng = np.random.default_rng(7)
    back = np.clip(np.arange(len(days)) - rng.integers(1, 21, size=len(days)), 0, None)
    plc = run_cell(s, 60, 60, 2.0, -1, s.cost, excl, sig=s.move(60)[back])
    dev = s.window == "development"
    yr = pd.Series(h1["day_net"], index=[d.year for d in days])  # type: ignore[arg-type]
    res["h1"] = {"desk": h1["stats"], "gross": gross["stats"], "placebo": plc["stats"],
                 "by_year": {str(k): float(v) for k, v in yr.groupby(level=0).mean().items()},
                 "median_dev_day": float(np.median(h1["day_net"][dev]))}  # type: ignore[index]  # fmt: skip
    res["conditioners"] = conditioners(s, h1, cal)

    fam, pv, srs = [], [], []
    for name, st in structs.items():
        for lb in (15, 60, 180):
            for h in (15, 60, None):
                for zmin in (1.5, 2.5):
                    for direction in (-1, 1):
                        r = run_cell(st, lb, h, zmin, direction, st.cost, excl)
                        d = r["stats"]["development"]  # type: ignore[index]
                        pv.append(1 - stats.norm.cdf(d["nw_t"]) if np.isfinite(d["nw_t"]) else 1.0)
                        v = r["day_net"][st.window == "development"]  # type: ignore[index]
                        sd = v.std(ddof=1)
                        srs.append((v.mean() / sd if sd > 0 else 0.0, len(v), float(stats.skew(v)),
                                    float(stats.kurtosis(v, fisher=False))))  # fmt: skip
                        fam.append({"structure": name, "L": lb, "h": h or "15:00", "z": zmin,
                                    "direction": "fade" if direction < 0 else "follow",
                                    **r["stats"]})  # type: ignore[dict-item]  # fmt: skip
    for f, a in zip(fam, holm(pv), strict=True):
        f["holm_p"] = a
    i = int(np.argmax([f["development"]["nw_t"] for f in fam]))
    sr, n, sk, ku = srs[i]
    pos = [
        f
        for f in fam
        if f["development"]["daily_net_bp"] > 0 and f["validation"]["daily_net_bp"] > 0
    ]
    var_sr = float(np.var([x[0] for x in srs], ddof=1))
    keys = ("structure", "L", "h", "z", "direction")
    res["family"] = {
        "n_cells": len(fam), "cells": fam, "best": fam[i],
        "best_deflated_sharpe": deflated_sharpe(sr, n, len(fam), sk, ku, var_sr),
        "n_positive_dev_and_val": len(pos),
        "positive_dev_and_val": [{k: f[k] for k in keys} for f in pos],
    }  # fmt: skip
    kd, kv = h1["stats"]["development"], h1["stats"]["validation"]  # type: ignore[index]
    res["kill_criteria"] = {
        "1_development": "fires" if kd["daily_net_bp"] <= 0 or kd["nw_t"] < 2.0 else "passes",
        "2_validation": "fires" if kv["daily_net_bp"] <= 0 else "passes",
    }
    res["n_variants_evaluated"] = 3 + len(fam) + 6
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(
        json.dumps({"h1": h1["stats"], "best": fam[i], "n_pos": len(pos)}, indent=1, default=float)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
