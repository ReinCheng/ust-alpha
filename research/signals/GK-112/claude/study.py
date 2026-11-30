#!/usr/bin/env python3
"""GK-112 study by Claude: post-release first-minute reversal (pre-registration: ../README.md).

Run: uv run --locked python research/signals/GK-112/claude/study.py
Reads only the study extract (``ustalpha.studies.gk112``; holdout absent) and writes
``results.json``, ``events.csv`` and figures next to this file.

Pipeline per root and event morning (times New York):
  P_-  = last trade in [08:25:00, 08:30:00)          (1-second bars)
  P_1  = last trade in [08:30:00, 08:31:00)          decision at 08:31:00
  r_1  = 1e4 (P_1 - P_-) / P_-                       price bps
  z_1  = r_1 / median(|r_1| of the previous 24 events), clipped to [-5, 5]
  s    = -z_1 (primary) or -sign(z_1) 1[|z_1| >= k] (secondary)
  P_in = first trade at/after 08:31:00 + delta;  P_out = last trade before 08:31:00 + delta + h
  net  = s * 1e4 (P_out - P_in) / P_in - |s| * cost
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.studies import gk112

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"]
PRIMARY_ROOT = "ZN"
TICK = {"ZT": 1 / 256, "ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
FEES_USD = 2.50  # per contract round trip
BURN_IN = 24
CLIP = 5.0
HORIZONS = (5, 15, 30)
DELAYS = (1, 5, 60)
FORMS = ("cont", "k0.5", "k1", "k2")
WINDOWS = {
    "development": ("2010-06-07", "2019-12-31"),
    "validation": ("2020-01-01", "2023-12-31"),
    "seen": ("2025-08-01", "2026-11-20"),
}
SEED = 20261130


@dataclass(frozen=True)
class Prices:
    """Trade prices needed for one event (NaN when the window has no trade)."""

    p_pre: float
    p_first: float


def ny(d: dt.date, hh: int, mm: int, ss: int = 0) -> pd.Timestamp:
    """A New York wall-clock time on date ``d`` as a UTC timestamp."""
    return pd.Timestamp(dt.datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=NY)).tz_convert(
        "UTC"
    )


def last_close(bars: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Last trade price in [start, end): close of the last 1-second bar starting in the window."""
    w = bars[(bars["ts"] >= start) & (bars["ts"] < end)]
    return float(w["close"].iloc[-1]) if len(w) else math.nan


def first_open(bars: pd.DataFrame, at: pd.Timestamp, until: pd.Timestamp) -> float:
    """First trade at or after ``at`` (before ``until``): open of the first bar from ``at`` on."""
    w = bars[(bars["ts"] >= at) & (bars["ts"] < until)]
    return float(w["open"].iloc[0]) if len(w) else math.nan


def event_prices(bars: pd.DataFrame, t0: pd.Timestamp) -> Prices:
    """Pre-release and first-minute prices for a release at ``t0`` (08:30:00 New York)."""
    return Prices(
        p_pre=last_close(bars, t0 - pd.Timedelta(minutes=5), t0),
        p_first=last_close(bars, t0, t0 + pd.Timedelta(minutes=1)),
    )


def fwd_return(bars: pd.DataFrame, t_dec: pd.Timestamp, delay_s: int, h_min: int) -> float:
    """Forward return in price bps from the first trade after t_dec+delay to the last before +h."""
    t_in = t_dec + pd.Timedelta(seconds=delay_s)
    t_out = t_in + pd.Timedelta(minutes=h_min)
    p_in = first_open(bars, t_in, t_out)
    p_out = last_close(bars, t_in, t_out)
    if not (p_in > 0 and p_out > 0):
        return math.nan
    return 1e4 * (p_out - p_in) / p_in


def scale(r1: pd.Series, burn_in: int = BURN_IN) -> pd.Series:
    """Median |r1| of the previous ``burn_in`` valid events (strictly earlier rows)."""
    return r1.abs().shift(1).rolling(burn_in, min_periods=burn_in).median()


def signal(z1: pd.Series, form: str) -> pd.Series:
    """Position per unit: -z1 (continuous) or -sign(z1) when |z1| >= k."""
    if form == "cont":
        return -z1
    k = float(form[1:])
    return -np.sign(z1) * (z1.abs() >= k)


def cost_pbps(root: str, price: float, spread_ticks: float) -> float:
    """Round-trip cost in price bps: one full quoted spread (two half-spreads) + fees."""
    notional = price / 100.0 * FACE[root]
    return 1e4 * (spread_ticks * TICK[root]) / price + 1e4 * FEES_USD / notional


def spread_ticks_by_root() -> dict[str, float]:
    """Median quoted spread (ticks) of the front contract, 08:31-09:01 on release days."""
    q = gk112.spreads()
    t = q["ts"].dt.tz_convert(NY)
    hm = t.dt.strftime("%H:%M")
    q = q[(hm >= "08:31") & (hm < "09:01") & (q["ask_px_00"] > q["bid_px_00"])]
    out = {}
    for root in ROOTS:
        g = q[q["root"] == root]
        out[root] = (
            float(((g["ask_px_00"] - g["bid_px_00"]) / TICK[root]).median()) if len(g) else 1.0
        )
    return out


def excluded_days() -> set[dt.date]:
    """Degraded days and blacklisted dates (all roots)."""
    d = gk112.study_dir()
    cond = pd.read_parquet(d / "dataset_condition.parquet")
    bad = set(pd.to_datetime(cond.loc[cond["condition"] != "available", "date"]).dt.date)
    qual = pd.read_csv(d / "quality.csv")
    for _, r in qual[(qual["action"] == "exclude") & (qual["root"] == "*")].iterrows():
        for x in pd.date_range(r["date_from"], r["date_to"]):
            bad.add(x.date())
    return bad


def build_events(root: str, days: pd.DataFrame) -> pd.DataFrame:
    """Per-event table for ``root``: prices, r1, z1 and forward returns for every (delay, h).

    Args:
        root: futures root.
        days: ``session_date`` plus optional ``hh``/``mm`` (the release clock; default 08:30).
    """
    bad = excluded_days()
    m1 = gk112.bars_1m(root)
    roll_days = set(m1.loc[m1["roll_session"], "session_date"])
    d = days.copy()
    if "hh" not in d:
        d["hh"], d["mm"] = 8, 30
    d = d[~d["session_date"].isin(bad | roll_days)].reset_index(drop=True)
    d["t0"] = [
        ny(x, int(h), int(m)) for x, h, m in zip(d["session_date"], d["hh"], d["mm"], strict=True)
    ]
    d["key"] = np.arange(len(d))
    win = pd.DataFrame(
        {
            "key": d["key"],
            "start": d["t0"] - pd.Timedelta(minutes=5),
            "end": d["t0"] + pd.Timedelta(minutes=1 + max(DELAYS) / 60 + max(HORIZONS) + 1),
        }
    )
    bars = gk112.bars_1s_windows(root, win)
    by_key = dict(tuple(bars.groupby("key", sort=False)))
    rows = []
    for _, e in d.iterrows():
        b = by_key.get(e["key"])
        if b is None or b.empty:
            continue
        t0 = e["t0"]
        pr = event_prices(b, t0)
        if not (pr.p_pre > 0 and pr.p_first > 0):
            continue
        t_dec = t0 + pd.Timedelta(minutes=1)
        row = {
            "session_date": e["session_date"],
            "t0": t0,
            "p_pre": pr.p_pre,
            "p_first": pr.p_first,
            "symbol": b["symbol"].iloc[-1],
        }
        for dl in DELAYS:
            for h in HORIZONS:
                row[f"fwd_d{dl}_h{h}"] = fwd_return(b, t_dec, dl, h)
        rows.append(row)
    ev = pd.DataFrame(rows)
    if ev.empty:
        return ev
    ev["r1_pbps"] = 1e4 * (ev["p_first"] - ev["p_pre"]) / ev["p_pre"]
    ev["sigma_pbps"] = scale(ev["r1_pbps"])
    ev["z1"] = (ev["r1_pbps"] / ev["sigma_pbps"]).clip(-CLIP, CLIP)
    return ev.dropna(subset=["z1"]).reset_index(drop=True)


def nw_t(x: np.ndarray, lags: int = 1) -> float:
    """Newey-West t-stat of the mean of ``x``."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 10:
        return math.nan
    e = x - x.mean()
    v = e @ e / n
    for lag in range(1, lags + 1):
        w = 1 - lag / (lags + 1)
        v += 2 * w * (e[lag:] @ e[:-lag]) / n
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else math.nan


def summarise(ev: pd.DataFrame, form: str, delay: int, h: int, cost: pd.Series) -> dict[str, float]:
    """Headline statistics for one specification on one set of events."""
    fwd = ev[f"fwd_d{delay}_h{h}"]
    ok = fwd.notna()
    e, f, c = ev[ok], fwd[ok], cost[ok]
    s = signal(e["z1"], form)
    gross = s * f
    net = gross - s.abs() * c
    traded = s != 0
    years = max((pd.Timestamp(e["t0"].max()) - pd.Timestamp(e["t0"].min())).days / 365.25, 1e-9)
    per_year = traded.sum() / years
    nn = net[traded]
    rank_ic = stats.spearmanr(-e["z1"], f).statistic if len(e) > 2 else math.nan
    rk_s = stats.rankdata(-e["z1"]) - (len(e) + 1) / 2
    rk_f = stats.rankdata(f) - (len(e) + 1) / 2
    ic_t = nw_t(rk_s * rk_f / (rk_s.std() * rk_f.std()))
    slope = float(np.polyfit(e["r1_pbps"], f, 1)[0]) if len(e) > 2 else math.nan
    sd = nn.std(ddof=1)
    return {
        "n_events": int(traded.sum()),
        "mean_net_pbps": float(nn.mean()),
        "median_net_pbps": float(nn.median()),
        "nw_t": nw_t(nn.to_numpy()),
        "hit_rate": float((nn > 0).mean()),
        "sharpe_ann": float(nn.mean() / sd * math.sqrt(per_year)) if sd > 0 else math.nan,
        "ic_spearman": float(rank_ic),
        "ic_nw_t": ic_t,
        "slope_fwd_on_r1": slope,
        "mean_gross_pbps": float(gross[traded].mean()),
        "cost_pbps_roundtrip": float((s.abs() * c)[traded].mean() / s.abs()[traded].mean()),
    }


def window(ev: pd.DataFrame, name: str) -> pd.DataFrame:
    """Rows of ``ev`` whose session date lies in the named window."""
    a, b = WINDOWS[name]
    d = pd.to_datetime(ev["session_date"])
    return ev[(d >= a) & (d <= b)]


def holm(pvals: list[float]) -> list[float]:
    """Holm-adjusted p-values (same order as input)."""
    order = np.argsort(pvals)
    m = len(pvals)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj.tolist()


def deflated_sharpe(sr_best: float, n: int, n_trials: int, skew: float, kurt: float) -> float:
    """Bailey & Lopez de Prado deflated Sharpe probability (per-observation Sharpe)."""
    if n_trials < 2 or n < 10:
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(1 / n) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / n_trials)
        + emc * stats.norm.ppf(1 - 1 / (n_trials * math.e))
    )
    den = math.sqrt(max(1 - skew * sr_best + (kurt - 1) / 4 * sr_best**2, 1e-12))
    return float(stats.norm.cdf((sr_best - sr0) * math.sqrt(n - 1) / den))


def causal_check(root: str, days: pd.DataFrame) -> bool:
    """Corrupt every bar after the decision time of one event; its signal inputs must not change."""
    d = days["session_date"].iloc[len(days) // 2]
    t0 = ny(d, 8, 30)
    t_dec = t0 + pd.Timedelta(minutes=1)
    win = pd.DataFrame(
        {
            "key": [0],
            "start": [t0 - pd.Timedelta(minutes=5)],
            "end": [t_dec + pd.Timedelta(minutes=32)],
        }
    )
    bars = gk112.bars_1s_windows(root, win)
    bad = bars.copy()
    bad.loc[bad["ts"] >= t_dec, ["open", "high", "low", "close"]] *= 1.5
    return event_prices(bars, t0) == event_prices(bad, t0)


def main() -> int:  # noqa: PLR0915  (one study, one script: steps are numbered in the docstring)
    """Run the whole study and write results.json."""
    rng = np.random.default_rng(SEED)
    days = gk112.events()
    spreads = spread_ticks_by_root()
    out: dict[str, object] = {"spread_ticks_median": spreads}
    out["causal_check_passed"] = all(causal_check(r, days) for r in ("ZN", "ZB"))

    per_root: dict[str, pd.DataFrame] = {}
    for root in ROOTS:
        ev = build_events(root, days)
        ev["cost_pbps"] = [cost_pbps(root, p, spreads[root]) for p in ev["p_pre"]]
        ev = ev.merge(days[["session_date", "kinds"]], on="session_date", how="left")
        per_root[root] = ev
        print(f"{root}: {len(ev)} events", flush=True)
    zn = per_root[PRIMARY_ROOT]
    zn.to_csv(HERE / "events_zn.csv", index=False)

    prim = {w: summarise(window(zn, w), "cont", 1, 30, window(zn, w)["cost_pbps"]) for w in WINDOWS}
    out["primary"] = prim

    secondary, pvals = [], []
    for root, ev in per_root.items():
        dev = window(ev, "development")
        for h in HORIZONS:
            for form in FORMS:
                for dl in DELAYS:
                    s = summarise(dev, form, dl, h, dev["cost_pbps"])
                    s.update(
                        {"root": root, "h": h, "form": form, "delay_s": dl, "window": "development"}
                    )
                    secondary.append(s)
                    t = s["nw_t"]
                    pvals.append(float(2 * stats.norm.sf(abs(t))) if np.isfinite(t) else 1.0)
    for s, p in zip(secondary, holm(pvals), strict=True):
        s["holm_p"] = p
    out["secondary"] = secondary
    out["n_variants_evaluated"] = len(secondary)

    best = max(secondary, key=lambda s: s["nw_t"] if np.isfinite(s["nw_t"]) else -1e9)
    b_ev = window(per_root[best["root"]], "development")
    bs = signal(b_ev["z1"], best["form"])
    bnet = (bs * b_ev[f"fwd_d{best['delay_s']}_h{best['h']}"] - bs.abs() * b_ev["cost_pbps"])[
        bs != 0
    ].dropna()
    sr = float(bnet.mean() / bnet.std(ddof=1))
    out["best_secondary"] = best
    out["deflated_sharpe_best"] = deflated_sharpe(
        sr,
        len(bnet),
        len(secondary),
        float(stats.skew(bnet)),
        float(stats.kurtosis(bnet, fisher=False)),
    )

    dev = window(zn, "development")
    out["delay_decay"] = {
        f"delay_{dl}s": summarise(dev, "cont", dl, 30, dev["cost_pbps"]) for dl in DELAYS
    }
    out["by_root"] = {
        r: {w: summarise(window(e, w), "cont", 1, 30, window(e, w)["cost_pbps"]) for w in WINDOWS}
        for r, e in per_root.items()
    }
    kinds = sorted({k for ks in zn["kinds"].dropna() for k in ks.split("+")})
    allz = pd.concat([window(zn, "development"), window(zn, "validation")])
    out["by_kind"] = {
        k: summarise(
            allz[allz["kinds"].str.contains(k)],
            "cont",
            1,
            30,
            allz[allz["kinds"].str.contains(k)]["cost_pbps"],
        )
        for k in kinds
    }
    yrs = pd.to_datetime(zn["session_date"]).dt.year
    out["by_year"] = {
        int(y): summarise(zn[yrs == y], "cont", 1, 30, zn[yrs == y]["cost_pbps"])
        for y in sorted(yrs.unique())
        if (yrs == y).sum() >= 10
    }
    era = pd.to_datetime(allz["session_date"]) < pd.Timestamp("2015-11-20")
    out["by_era"] = {
        "mdp2": summarise(allz[era], "cont", 1, 30, allz[era]["cost_pbps"]),
        "mdp3": summarise(allz[~era], "cont", 1, 30, allz[~era]["cost_pbps"]),
    }
    # volatility tercile: trailing |r1| scale relative to its own expanding history (causal)
    pct = (
        allz["sigma_pbps"]
        .expanding()
        .apply(lambda x: (x[:-1] < x[-1]).mean() if len(x) > 1 else 0.5, raw=True)
    )
    terc = pd.cut(pct, [-0.01, 1 / 3, 2 / 3, 1.01], labels=["low", "mid", "high"])
    out["by_vol_tercile"] = {
        str(t): summarise(allz[terc == t], "cont", 1, 30, allz[terc == t]["cost_pbps"])
        for t in ["low", "mid", "high"]
    }

    # placebo 1: 08:30 on non-release weekdays (development + validation), scale from those days
    rel = set(days["session_date"])
    d0 = pd.Timestamp(WINDOWS["development"][0]).date()
    d1 = pd.Timestamp(WINDOWS["validation"][1]).date()
    m1 = gk112.bars_1m(PRIMARY_ROOT)
    cand = sorted(
        {
            x
            for x in m1["session_date"].unique()
            if x not in rel and pd.Timestamp(x).weekday() < 5 and d0 <= x <= d1
        }
    )
    pl = build_events(PRIMARY_ROOT, pd.DataFrame({"session_date": cand}))
    pl["cost_pbps"] = [cost_pbps(PRIMARY_ROOT, p, spreads[PRIMARY_ROOT]) for p in pl["p_pre"]]
    out_pl = {"non_release_0830": summarise(pl, "cont", 1, 30, pl["cost_pbps"])}
    # placebo 2: release days, one random clock time in 09:30-10:59 per day (seeded)
    rd = allz[["session_date"]].copy()
    mm = rng.integers(0, 90, size=len(rd))
    rd["hh"], rd["mm"] = 9 + (30 + mm) // 60, (30 + mm) % 60
    p2 = build_events(PRIMARY_ROOT, rd)
    p2["cost_pbps"] = [cost_pbps(PRIMARY_ROOT, p, spreads[PRIMARY_ROOT]) for p in p2["p_pre"]]
    out_pl["release_day_random_minute"] = summarise(p2, "cont", 1, 30, p2["cost_pbps"])
    out["placebos"] = out_pl

    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps(out["primary"], indent=1, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
