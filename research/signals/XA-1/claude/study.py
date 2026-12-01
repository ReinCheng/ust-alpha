#!/usr/bin/env python3
"""XA-1 study (Claude): cross-asset moves leading Treasury futures, per the pre-registration.

Usage: uv run --locked python research/signals/XA-1/claude/study.py

Reads only the study extract (``ustalpha.studies.xa1``). Steps:
1. Dense day x minute grids (07:00-15:59 New York) of each rates target (traded contract) and
   each leader (the previous day's most traded outright).
2. Clock k decides at the end of minute k-1: L-minute returns of leader and target; beta from the
   previous 20 days' non-overlapping L-minute clocks; gap g = beta r_X - r_T; z = g over its
   trailing 20-day standard deviation; position sign(g) when |z| >= zmin, held h minutes.
3. H1 (ES -> ZN, L 5, h 5, |z| >= 2), contrast beta = 0, placebo, the 324-cell family,
   conditioners, desk view. Writes results.json.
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
from ustalpha.studies import xa1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
SIZE_K = 3.0
N_MIN, K0, K1 = 540, 95, 475
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}
LEADERS = ("ES", "NQ", "CL", "GC", "6E", "6J")
TARGETS = ("ZF", "ZN", "UB")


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
    s = xa1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "14:59")
    return [d for d in sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date) if window_of(d)]


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def dense(b: pd.DataFrame, days: list[dt.date]) -> tuple[np.ndarray, np.ndarray]:
    """Open and forward-filled close arrays (days x minutes) from bars with ``day`` and ``ts``."""
    ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
    k = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
    keep = (k >= 0) & (k < N_MIN) & (ny.dt.date == b["day"]).to_numpy()
    b, k = b[keep], k[keep]
    row = {d: i for i, d in enumerate(days)}
    ri = b["day"].map(row)
    ok = ri.notna().to_numpy()
    ri, k, b = ri[ok].astype(int).to_numpy(), k[ok], b[ok]
    op = np.full((len(days), N_MIN), np.nan)
    cl = np.full((len(days), N_MIN), np.nan)
    op[ri, k], cl[ri, k] = b["open"].to_numpy(), b["close"].to_numpy()
    return op, pd.DataFrame(cl).ffill(axis=1).to_numpy()


def rates(root: str, days: list[dt.date]) -> tuple[np.ndarray, np.ndarray]:
    """The traded contract's open and last-close grids (front, or second from first notice)."""
    r = pd.read_parquet(xa1.study_dir() / "rolls.parquet")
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
    b = xa1.bars_1m(root)
    b["day"] = pd.to_datetime(b["session_date"]).dt.date
    b = b[b["day"].map(iid) == b["instrument_id"]]
    return dense(b, days)


def leader(root: str, days: list[dt.date]) -> np.ndarray:
    """The leader's last-close grid."""
    b = xa1.xbars_1m(root)
    b["day"] = pd.to_datetime(b["session_date"]).dt.date
    return dense(b, days)[1]


def past(ff: np.ndarray, lb: int) -> np.ndarray:
    """Return from the last close of minute k-L-1 to that of minute k-1 (fraction)."""
    out = np.full(ff.shape, np.nan)
    out[:, lb + 1 :] = ff[:, lb:-1] / ff[:, : -lb - 1] - 1
    return out


def forward_bp(op: np.ndarray, ff: np.ndarray, h: int, dur: float) -> np.ndarray:
    """Yield bp per unit long from the open of minute k to the open of minute k+h."""
    nxt = np.full(op.shape, np.nan)
    prev = np.full(op.shape, np.nan)
    nxt[:, : N_MIN - h] = op[:, h:]
    prev[:, : N_MIN - h] = ff[:, h - 1 : N_MIN - 1]
    ex = np.where(np.isfinite(nxt), nxt, prev)
    return 1e4 * (ex / op - 1) / dur


def trailing_beta(x: np.ndarray, y: np.ndarray, lb: int, days: int = 20) -> np.ndarray:
    """Per day: OLS slope of y on x at the previous days' non-overlapping L-minute clocks."""
    ks = np.arange(K0, K1 + 1, lb)
    xs, ys = x[:, ks], y[:, ks]
    ok = np.isfinite(xs) & np.isfinite(ys)
    xs, ys = np.where(ok, xs, 0.0), np.where(ok, ys, 0.0)
    sums = np.column_stack([ok.sum(1), xs.sum(1), ys.sum(1), (xs * ys).sum(1), (xs * xs).sum(1)])
    c = pd.DataFrame(sums).rolling(days, min_periods=10).sum().shift(1).to_numpy()
    n, sx, sy, sxy, sxx = c.T
    with np.errstate(invalid="ignore", divide="ignore"):
        return (sxy - sx * sy / n) / (sxx - sx * sx / n)


def trailing_sd(g: np.ndarray, days: int = 20, min_days: int = 10) -> np.ndarray:
    """Per day: standard deviation of g at the previous ``days`` days' decision clocks."""
    a = g[:, K0 : K1 + 1]
    out = np.full(len(g), np.nan)
    for i in range(min_days, len(g)):
        w = a[max(0, i - days) : i]
        w = w[np.isfinite(w)]
        if w.size > 50:
            out[i] = w.std()
    return out


def simulate(pos: np.ndarray, h: int) -> np.ndarray:
    """One position at a time: an entry at clock k blocks clocks k+1..k+h-1."""
    taken = np.zeros_like(pos)
    for i in range(pos.shape[0]):
        nxt = K0
        for k in np.flatnonzero(pos[i, K0 : K1 + 1]) + K0:
            if k >= nxt:
                taken[i, k] = pos[i, k]
                nxt = k + h
    return taken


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


class Pair:
    """A leader and a target on common days."""

    def __init__(  # noqa: PLR0917
        self, lead_ff: np.ndarray, op: np.ndarray, ff: np.ndarray, root: str,
                 win: np.ndarray, excl: np.ndarray) -> None:  # fmt: skip
        self.lead, self.op, self.ff, self.root = lead_ff, op, ff, root
        self.dur, self.window, self.excl = DURATION[root], win, excl

    def gap(self, lb: int, beta_zero: bool = False, lead_rows: np.ndarray | None = None
            ) -> np.ndarray:  # fmt: skip
        """Gap beta r_X - r_T in yield bp (beta from the previous 20 days)."""
        rx = past(self.lead, lb) * 1e4
        ry = past(self.ff, lb) * 1e4 / self.dur
        beta = trailing_beta(rx, ry, lb)
        if beta_zero:
            beta = np.zeros_like(beta)
        if lead_rows is not None:
            rx = rx[lead_rows]
        return beta[:, None] * rx - ry

    def run(self, lb: int, h: int, zmin: float, cost: float, **kw: object) -> dict[str, object]:
        """Trade sign(g) when |z| >= zmin; one position at a time; daily net and statistics."""
        g = self.gap(lb, **kw)  # type: ignore[arg-type]
        z = g / trailing_sd(self.gap(lb, beta_zero=bool(kw.get("beta_zero", False))))[:, None]
        pos = np.where(np.abs(z) >= zmin, np.sign(g), 0.0)
        pos[:, :K0] = 0
        pos[:, K1 + 1 :] = 0
        pos[self.excl] = 0
        taken = simulate(pos, h)
        net = taken * forward_bp(self.op, self.ff, h, self.dur) - np.abs(taken) * cost
        ok = (taken != 0) & np.isfinite(net)
        day_net = np.where(ok, net, 0.0).sum(axis=1)
        st = {w: summary(day_net[self.window == w], net[self.window == w][ok[self.window == w]])
              for w in WINDOWS}  # fmt: skip
        beta = trailing_beta(past(self.lead, lb) * 1e4, past(self.ff, lb) * 1e4 / self.dur, lb)
        return {"stats": st, "day_net": day_net, "net": net, "ok": ok, "beta": beta}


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


def conditioners(p: Pair, r: dict[str, object], days: list[dt.date], cal: dict[str, set[dt.date]]
                 ) -> dict[str, object]:  # fmt: skip
    """Two-sided Welch contrasts of H1 development trades: subset versus the rest."""
    ok = r["ok"] & (p.window == "development")[:, None]  # type: ignore[operator]
    rows, cols = np.nonzero(ok)
    v = r["net"][ok]  # type: ignore[index]
    day = np.array(days, dtype=object)[rows]
    vol = pd.Series(np.nanstd(past(p.lead, 1)[:, K0:K1], axis=1)).shift(1)
    hi = (vol > vol.rolling(20, min_periods=10).median()).to_numpy()[rows]
    masks = {"beta_positive": (r["beta"] > 0)[rows],  # type: ignore[operator]
             "release_day": np.array([d in cal["release"] for d in day]),
             "fomc_day": np.array([d in cal["fomc"] for d in day]),
             "08:35-10:30": cols < 210, "10:30-13:30": (cols >= 210) & (cols < 390),
             "13:30-14:55": cols >= 390, "leader_high_vol": hi}  # fmt: skip
    out = {}
    for name, m in masks.items():
        a, b = v[m], v[~m]
        t, pv = (stats.ttest_ind(a, b, equal_var=False) if len(a) > 2 and len(b) > 2
                 else (math.nan, math.nan))  # fmt: skip
        out[name] = {"n": int(m.sum()), "mean_in": float(a.mean()) if len(a) else math.nan,
                     "mean_out": float(b.mean()) if len(b) else math.nan,
                     "t": float(t), "p_two_sided": float(pv)}  # fmt: skip
    return out


def main() -> int:
    """Run every step of the pre-registration and write results.json."""
    cost = desk_cost.load(xa1.study_dir() / "desk_cost.toml")
    days = trading_days()
    win = np.array([window_of(d) for d in days], dtype=object)
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    rel = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    cal = {"fomc": set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date),
           "release": set(pd.to_datetime(rel["date"]).dt.date)}  # fmt: skip
    excl = np.zeros((len(days), N_MIN), dtype=bool)
    for i, d in enumerate(days):
        if d in cal["fomc"]:
            excl[i, 419:450] = True
    tg = {r: rates(r, days) for r in TARGETS}
    ld = {x: leader(x, days) for x in LEADERS}
    pairs = {(x, r): Pair(ld[x], *tg[r], r, win, excl) for x in LEADERS for r in TARGETS}
    c = {r: cost[r].round_trip_bp(SIZE_K) for r in TARGETS}
    p = pairs[("ES", "ZN")]
    h1 = p.run(5, 5, 2.0, c["ZN"])
    rng = np.random.default_rng(7)
    back = np.clip(np.arange(len(days)) - rng.integers(1, 21, size=len(days)), 0, None)
    dev = win == "development"
    yr = pd.Series(h1["day_net"], index=[d.year for d in days])  # type: ignore[arg-type]
    res: dict[str, object] = {"study": "XA-1", "researcher": "claude", "size_k_dv01": SIZE_K}
    res["h1"] = {
        "desk": h1["stats"], "gross": p.run(5, 5, 2.0, 0.0)["stats"],
        "contrast_beta_zero": p.run(5, 5, 2.0, c["ZN"], beta_zero=True)["stats"],
        "placebo": p.run(5, 5, 2.0, c["ZN"], lead_rows=back)["stats"],
        "by_year": {str(k): float(v) for k, v in yr.groupby(level=0).mean().items()},
        "median_dev_day": float(np.median(h1["day_net"][dev])),  # type: ignore[index]
        "beta_mean_by_year": {str(y): float(np.nanmean(h1["beta"][[d.year == y for d in days]]))  # type: ignore[index]
                              for y in sorted({d.year for d in days})},
    }  # fmt: skip
    res["conditioners"] = conditioners(p, h1, days, cal)
    fam, pv, srs = [], [], []
    for (x, r), pr in pairs.items():
        for lb in (1, 5, 15):
            for h in (1, 5, 15):
                for zmin in (1.5, 2.5):
                    out = pr.run(lb, h, zmin, c[r])
                    d = out["stats"]["development"]  # type: ignore[index]
                    pv.append(1 - stats.norm.cdf(d["nw_t"]) if np.isfinite(d["nw_t"]) else 1.0)
                    v = out["day_net"][dev]  # type: ignore[index]
                    sd = v.std(ddof=1)
                    srs.append((v.mean() / sd if sd > 0 else 0.0, len(v), float(stats.skew(v)),
                                float(stats.kurtosis(v, fisher=False))))  # fmt: skip
                    fam.append(
                        {"leader": x, "target": r, "L": lb, "h": h, "z": zmin, **out["stats"]}
                    )  # type: ignore[dict-item]
    for f, a in zip(fam, holm(pv), strict=True):
        f["holm_p"] = a
    i = int(np.argmax([f["development"]["nw_t"] for f in fam]))
    sr, n, sk, ku = srs[i]
    var_sr = float(np.var([s[0] for s in srs], ddof=1))
    pos = [f for f in fam if f["development"]["daily_net_bp"] > 0
           and f["validation"]["daily_net_bp"] > 0]  # fmt: skip
    res["family"] = {"n_cells": len(fam), "cells": fam, "best": fam[i],
                     "best_deflated_sharpe": deflated_sharpe(sr, n, len(fam), sk, ku, var_sr),
                     "n_positive_dev_and_val": len(pos)}  # fmt: skip
    kd, kv = h1["stats"]["development"], h1["stats"]["validation"]  # type: ignore[index]
    res["kill_criteria"] = {
        "1_development": "fires" if kd["daily_net_bp"] <= 0 or kd["nw_t"] < 2.0 else "passes",
        "2_validation": "fires" if kv["daily_net_bp"] <= 0 else "passes",
    }
    res["n_variants_evaluated"] = 4 + len(fam) + 7
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps({"h1": h1["stats"], "best": fam[i], "n_pos": len(pos),
                      "gross": res["h1"]["gross"]}, indent=1, default=float))  # type: ignore[index]  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
