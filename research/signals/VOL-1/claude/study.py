#!/usr/bin/env python3
"""VOL-1 round 1 (Claude): option-implied yield skewness and the next month of ZN.

Usage: uv run --locked python research/signals/VOL-1/claude/study.py

Implements ``research/signals/VOL-1/README.md`` (with Amendment 1) on the study extract
(``ustalpha.studies.vol1``; nothing after 2022-12-31). For each month-end M (the last ZN session of
the month): ISK = -rr25 of the OZN quarterly/serial expiry closest to 30 days (14-60), five-day mean
of rows with ``available_at`` at or before 14:59 New York on M, expanding z-score against at least
24 earlier month-ends. H1: z >= +0.84 short ZN, z <= -0.84 long ZN, from 15:00 on M to 15:00 on the
next month-end, in the front contract at entry, rolled at 15:00 on the switch day. Desk cost per
order at USD 3k DV01 (two per trade, two per roll); stress one tick + USD 2.50 per contract per
round trip. Writes ``results.json`` and ``trades.csv`` (dates, z-scores, positions, returns in bp;
no prices, no option values).
"""

from __future__ import annotations

import datetime as dt
import itertools
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import vol1

HERE = Path(__file__).resolve().parent
NY = "America/New_York"
DURATION = {"ZF": 4.1, "ZN": 6.3}
FACE = 100_000
FEE_USD = 2.50
K = 3.0  # USD thousand DV01 per order
Z_CUT = 0.84
MIN_HIST = 24
WINDOWS = {
    "development": (dt.date(2010, 7, 1), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 11, 30)),
}


# ---------------------------------------------------------------- futures


def marks(root: str) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """15:00 New York mark per (session, symbol), the front symbol per session, and mark quality.

    The mark is the open of the 15:00 bar, else the last close before 15:00 in that session (early
    closes); ``stale_min`` is how many minutes before 15:00 that close was.
    """
    b0 = vol1.bars_1m(root)
    b = b0
    t = b["ts"].dt.tz_convert(NY)
    hm = t.dt.hour * 60 + t.dt.minute
    day = t.dt.date
    same_day = day == pd.to_datetime(b["session_date"]).dt.date
    b = b.assign(hm=hm)[same_day & (hm <= 15 * 60)]
    at15 = b[b["hm"] == 15 * 60].groupby(["session_date", "symbol"])["open"].first()
    before = b[b["hm"] < 15 * 60].sort_values("ts").groupby(["session_date", "symbol"])
    last = before[["close", "hm"]].last()
    m = last.join(at15.rename("p15"), how="outer")
    m["mark"] = m["p15"].fillna(m["close"])
    m["stale_min"] = np.where(m["p15"].notna(), 0.0, 15 * 60 - m["hm"])
    front = b0[b0["is_front"]].groupby("session_date")["symbol"].first()
    return m[["mark", "stale_min"]], front, m


Marks = dict[tuple[dt.date, str], tuple[float, float]]


def holding(  # noqa: PLR0917
    root: str, entry: dt.date, exit_: dt.date, mk: Marks, front: pd.Series, days: list[dt.date]
) -> dict[str, object] | None:
    """Long one unit from 15:00 on entry to 15:00 on exit, in the front at entry.

    The extract keeps only the front and second contracts, so the old contract has no bars on the
    switch day: the roll is at 15:00 on the last session before the switch (two orders). A switch
    on the session after entry means entering the new front directly (no roll).
    """
    i0, i1 = days.index(entry), days.index(exit_)
    sym = front.get(entry)
    if sym is None:
        return None
    if i0 + 1 <= i1 and front.get(days[i0 + 1], sym) != sym:
        sym = front[days[i0 + 1]]
    r, rolls, stale = 1.0, 0, 0
    leg_start = entry
    p_first = mk.get((entry, sym))
    for k in range(i0 + 2, i1 + 1):
        f = front.get(days[k], sym)
        if f != sym:
            d = days[k - 1]
            p0, p1 = mk.get((leg_start, sym)), mk.get((d, sym))
            if p0 is None or p1 is None or (d, f) not in mk:
                return None
            r *= p1[0] / p0[0]
            stale += int(p0[1] > 15) + int(p1[1] > 15)
            rolls += 1
            sym, leg_start = f, d
    p0, p1 = mk.get((leg_start, sym)), mk.get((exit_, sym))
    if p0 is None or p1 is None or p_first is None:
        return None
    r *= p1[0] / p0[0]
    stale += int(p0[1] > 15) + int(p1[1] > 15)
    return {"ret": r - 1.0, "rolls": rolls, "stale_marks": stale, "p_entry": p_first[0]}


# ---------------------------------------------------------------- options


def decision_utc(d: dt.date) -> pd.Timestamp:
    """14:59 New York on d, in UTC."""
    return pd.Timestamp(dt.datetime.combine(d, dt.time(14, 59)), tz=NY).tz_convert("UTC")


def daily_isk(pick: str = "nearest_then_drop") -> pd.DataFrame:
    """Per trade date: ISK = -rr25 of the OZN expiry closest to 30 days (14-60), and available_at.

    ``nearest_then_drop`` (as written): choose the expiry, drop the date if a 25-delta wing is
    stale or zero-OI. ``clean_then_nearest`` (sensitivity): choose among unflagged expiries.
    """
    e = vol1.expiries()
    e = e[(e["option_root"] == "OZN") & e["family"].isin(["quarterly", "serial_monthly"])]
    e = e[(e["time_to_expiry_days"] >= 14) & (e["time_to_expiry_days"] <= 60)].copy()
    flags = ["call25_stale", "put25_stale", "call25_zero_oi", "put25_zero_oi"]
    e["bad"] = e[flags].fillna(False).astype(bool).any(axis=1) | ~np.isfinite(e["rr25_iv_ann"])
    if pick == "clean_then_nearest":
        e = e[~e["bad"]]
    e["dist"] = (e["time_to_expiry_days"] - 30).abs()
    e = e.sort_values(["trade_date", "dist", "expiry_at"]).groupby("trade_date").head(1)
    e = e[~e["bad"]]
    return pd.DataFrame({"trade_date": e["trade_date"].to_numpy(),
                         "available_at": e["available_at"].to_numpy(),
                         "isk": -e["rr25_iv_ann"].to_numpy(float),
                         "tte": e["time_to_expiry_days"].to_numpy(float)})  # fmt: skip


def daily_iv30() -> pd.DataFrame:
    """Per trade date: 30-day constant-maturity ATM implied volatility (annual, price terms)."""
    c = vol1.constant_maturity()
    c = c[(c["target_days"] == 30) & np.isfinite(c["atm_iv_ann"])]
    return pd.DataFrame({"trade_date": c["trade_date"].to_numpy(),
                         "available_at": c["available_at"].to_numpy(),
                         "iv": c["atm_iv_ann"].to_numpy(float)})  # fmt: skip


def five_day_mean(tab: pd.DataFrame, col: str, month_ends: list[dt.date]) -> pd.Series:
    """Mean of ``col`` over the last five trade dates available by 14:59 New York on each M."""
    tab = tab.sort_values("trade_date")
    out = {}
    for d in month_ends:
        ok = tab[tab["available_at"] <= decision_utc(d)].tail(5)
        out[d] = float(ok[col].mean()) if len(ok) == 5 else math.nan
    return pd.Series(out)


def expanding_z(x: pd.Series, min_hist: int = MIN_HIST) -> pd.Series:
    """Z-score of each value against the mean and sd of all earlier finite values (>= min_hist)."""
    out = {}
    hist: list[float] = []
    for d, v in x.items():
        if math.isfinite(v) and len(hist) >= min_hist:
            a = np.asarray(hist)
            out[d] = (v - a.mean()) / a.std(ddof=1)
        else:
            out[d] = math.nan
        if math.isfinite(v):
            hist.append(v)
    return pd.Series(out)


def expanding_resid(y: pd.Series, x: pd.Series) -> pd.Series:
    """Residual of y on x at each M from OLS on all month-ends up to and including M."""
    out = {}
    ys: list[float] = []
    xs: list[float] = []
    for d in y.index:
        if math.isfinite(y[d]) and math.isfinite(x[d]):
            ys.append(y[d])
            xs.append(x[d])
            if len(ys) >= MIN_HIST:
                b, a = np.polyfit(np.asarray(xs), np.asarray(ys), 1)
                out[d] = y[d] - (a + b * x[d])
                continue
        out[d] = math.nan
    return pd.Series(out)


def expanding_median_below(x: pd.Series) -> pd.Series:
    """True when x is below the median of all earlier finite values (>= MIN_HIST)."""
    out = {}
    hist: list[float] = []
    for d, v in x.items():
        out[d] = bool(len(hist) >= MIN_HIST and math.isfinite(v) and v < np.median(hist))
        if math.isfinite(v):
            hist.append(v)
    return pd.Series(out)


# ---------------------------------------------------------------- statistics


def nw_t(x: np.ndarray) -> float:
    """Newey-West t of the mean, lag max(floor(4 (T/100)^(2/9)), 2)."""
    n = len(x)
    if n < 8:
        return math.nan
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    e = x - x.mean()
    v = float(e @ e) / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else math.nan


def window_of(d: dt.date) -> str:
    """Window of an entry month-end."""
    for n, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return n
    return "outside"


def stats(m: pd.DataFrame) -> dict[str, object]:
    """Per-trade and per-month statistics of a monthly frame (pos, gross, net, stress)."""
    tr = m[m["pos"] != 0]
    out: dict[str, object] = {"months": len(m), "trades": len(tr)}
    if len(tr) == 0:
        return out
    x = tr["net"].to_numpy(float)
    ib, iw = int(np.argmax(x)), int(np.argmin(x))
    out |= {
        "mean_net_bp": float(x.mean()), "nw_t": nw_t(x),
        "mean_gross_bp": float(tr["gross"].mean()),
        "gross_nw_t": nw_t(tr["gross"].to_numpy(float)),
        "median_net_bp": float(np.median(x)), "hit_rate": float((x > 0).mean()),
        "mean_stress_bp": float(tr["stress"].mean()),
        "stress_nw_t": nw_t(tr["stress"].to_numpy(float)),
        "usd_per_trade_3k": float(x.mean() * K * 1000),
        "best": str(tr.index[ib]), "best_bp": float(x[ib]),
        "mean_without_best": float(np.delete(x, ib).mean()) if len(x) > 1 else math.nan,
        "worst": str(tr.index[iw]), "worst_bp": float(x[iw]),
        "mean_without_worst": float(np.delete(x, iw).mean()) if len(x) > 1 else math.nan,
        "longs": int((tr["pos"] > 0).sum()), "shorts": int((tr["pos"] < 0).sum()),
        "mean_net_per_month_bp": float(m["net"].mean()),
        "nw_t_per_month": nw_t(m["net"].to_numpy(float)),
        "usd_per_month_3k": float(m["net"].mean() * K * 1000),
        "sharpe_annual_months": float(m["net"].mean() / m["net"].std(ddof=1) * math.sqrt(12))
        if m["net"].std(ddof=1) > 0 else math.nan,
    }  # fmt: skip
    return out


def by_window(m: pd.DataFrame) -> dict[str, Any]:
    """Statistics per window and by year (development and validation)."""
    out: dict[str, Any] = {n: stats(m[m["window"] == n]) for n in WINDOWS}
    ins = m[m["window"].isin(list(WINDOWS))]
    yrs = {}
    years = pd.Series([d.year for d in ins.index], index=ins.index)
    for y in sorted(set(years)):
        g = ins[years == y]
        tr = g[g["pos"] != 0]
        yrs[y] = {"trades": len(tr), "net_bp": float(tr["net"].sum()),
                       "mean_net_bp": float(tr["net"].mean()) if len(tr) else math.nan}  # fmt: skip
    out["by_year"] = yrs
    return out


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(p.items(), key=lambda kv: kv[1])
    out, run, n = {}, 0.0, len(items)
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (n - i) * v))
        out[k] = run
    return out


def one_sided_p(t: float) -> float:
    """P(Z > t)."""
    return 0.5 * math.erfc(t / math.sqrt(2)) if math.isfinite(t) else 1.0


# ---------------------------------------------------------------- main


class Book:
    """Monthly holding returns and costs of one root."""

    def __init__(self, root: str, costs: desk_cost.DeskCost, tick: float) -> None:
        self.root = root
        mk, self.front, self.raw = marks(root)
        self.mk = {
            k: (float(v[0]), float(v[1])) for k, v in zip(mk.index, mk.to_numpy(), strict=True)
        }
        self.days = sorted(self.front.index)
        self.order_bp = costs.order_cost_bp(K)
        self.tick = tick

    def months(self, month_ends: list[dt.date]) -> pd.DataFrame:
        """Long-one-unit return (yield bp) from each month-end to the next, rolls, stress cost."""
        rows = []
        for a, b in itertools.pairwise(month_ends):
            h = holding(self.root, a, b, self.mk, self.front, self.days)
            if h is None:
                rows.append({"month_end": a, "exit": b, "long_bp": math.nan})
                continue
            p0 = float(h["p_entry"])  # type: ignore[arg-type]
            stress_rt = (1e4 * self.tick / p0 + 1e4 * FEE_USD / (p0 / 100 * FACE)) / DURATION[
                self.root
            ]
            rows.append({"month_end": a, "exit": b,
                         "long_bp": 1e4 * float(h["ret"]) / DURATION[self.root],  # type: ignore[arg-type]
                         "rolls": h["rolls"], "stale_marks": h["stale_marks"],
                         "stress_rt_bp": stress_rt})  # fmt: skip
        return pd.DataFrame(rows).set_index("month_end")


def per_trade(pos: pd.Series, mo: pd.DataFrame, order_bp: float) -> pd.DataFrame:
    """Each month a separate trade: two orders, two more per roll (pre-registration)."""
    f = mo.join(pos.rename("pos"), how="inner").dropna(subset=["long_bp", "pos"])
    a = f["pos"].abs()
    f["gross"] = f["pos"] * f["long_bp"]
    f["net"] = f["gross"] - a * order_bp * (2 + 2 * f["rolls"])
    f["stress"] = f["gross"] - a * f["stress_rt_bp"] * (1 + f["rolls"])
    f["window"] = [window_of(d) for d in f.index]
    return f


def netted(pos: pd.Series, mo: pd.DataFrame, order_bp: float) -> pd.DataFrame:
    """Continuous position: |change| orders at each month-end, two per roll per unit held."""
    f = mo.join(pos.rename("pos"), how="inner").dropna(subset=["long_bp", "pos"])
    a = f["pos"].abs()
    dp = (f["pos"] - f["pos"].shift(1).fillna(0.0)).abs()
    f["gross"] = f["pos"] * f["long_bp"]
    f["net"] = f["gross"] - order_bp * (dp + 2 * a * f["rolls"])
    f["stress"] = f["gross"] - f["stress_rt_bp"] * (dp / 2 + a * f["rolls"])
    f["window"] = [window_of(d) for d in f.index]
    return f


def rule(z: pd.Series) -> pd.Series:
    """H1: short when z >= +0.84, long when z <= -0.84, else flat."""
    return pd.Series(
        np.where(z >= Z_CUT, -1.0, np.where(z <= -Z_CUT, 1.0, 0.0)), index=z.index
    ).where(z.notna())


def eom1_corr(h1: pd.DataFrame) -> dict[str, object]:
    """Correlation of H1 monthly net (flat months zero) with Claude's EOM-1 ZN monthly net."""
    e = pd.read_csv(REPO_ROOT / "research/signals/EOM-1/claude/events_zn.csv")
    e["ym"] = e["month"]
    v = h1[["net"]].copy()
    out: dict[str, object] = {}
    for name, ym in (("same_holding_month", [d.strftime("%Y-%m") for d in h1["exit"]]),
                     ("entry_month", [d.strftime("%Y-%m") for d in h1.index])):  # fmt: skip
        v["ym"] = ym
        j = v.merge(e[["ym", "net_bp"]], on="ym", how="inner")
        out[name] = {"months": len(j), "corr": float(j["net"].corr(j["net_bp"]))}
    return out


def main() -> int:  # noqa: PLR0915
    """Run H1, the six secondary tests and the sensitivities; write results.json and trades.csv."""
    costs = desk_cost.load(vol1.study_dir() / "desk_cost.toml")
    ins = pd.read_parquet(vol1.study_dir() / "instruments.parquet")
    inc = ins[ins["min_price_increment"].notna()]
    ticks = {r: float(inc.loc[inc["root"] == r, "min_price_increment"].median()) for r in DURATION}
    books = {r: Book(r, costs[r], ticks[r]) for r in DURATION}
    days = books["ZN"].days
    s = pd.Series(days)
    month_ends = list(s.groupby(s.map(lambda d: (d.year, d.month))).max())
    month_ends = [d for d in month_ends if d >= dt.date(2010, 6, 1)]
    mo = {r: books[r].months(month_ends) for r in DURATION}

    isk = five_day_mean(daily_isk(), "isk", month_ends)
    iv = five_day_mean(daily_iv30(), "iv", month_ends)
    z = expanding_z(isk)
    pos = rule(z)
    ob = {r: books[r].order_bp for r in DURATION}
    h1 = per_trade(pos, mo["ZN"], ob["ZN"])
    h1["z"] = z.reindex(h1.index)

    # secondary family (development decides; Holm over six)
    sec: dict[str, pd.DataFrame] = {}
    sec["S1_ZF"] = per_trade(pos, mo["ZF"], ob["ZF"])
    sec["S2_always_in"] = netted(-np.sign(z).where(z.notna()), mo["ZN"], ob["ZN"])
    tr3 = pos.fillna(0.0)
    p3 = ((tr3 + tr3.shift(1).fillna(0.0) + tr3.shift(2).fillna(0.0)) / 3).where(pos.notna())
    sec["S3_three_month_tranches"] = netted(p3, mo["ZN"], ob["ZN"])
    sec["S4_residual_on_iv"] = per_trade(
        rule(expanding_z(expanding_resid(isk, iv))), mo["ZN"], ob["ZN"]
    )
    low = expanding_median_below(iv)
    sec["S5_low_iv_only"] = per_trade(pos.where(low.reindex(pos.index).fillna(False), 0.0).where(
        pos.notna()), mo["ZN"], ob["ZN"])  # fmt: skip
    # S6: variance premium = 30d ATM implied variance - trailing 21-session realized variance (ZN)
    daily = []
    b = books["ZN"]
    for d0, d1 in itertools.pairwise(days):
        sym = b.front.get(d0)
        p0, p1 = b.mk.get((d0, sym)), b.mk.get((d1, sym))
        daily.append((d1, p1[0] / p0[0] - 1.0 if p0 and p1 else math.nan))
    rd = pd.Series(dict(daily))
    rv = {}
    for d in month_ends:
        prior = rd[rd.index < d].dropna().tail(21)  # returns through 15:00 on the session before M
        rv[d] = float(252 * (prior**2).mean()) if len(prior) == 21 else math.nan
    vrp = iv**2 - pd.Series(rv)
    zv = expanding_z(vrp)
    sec["S6_variance_premium_long"] = per_trade(
        pd.Series(np.where(zv >= Z_CUT, 1.0, 0.0), index=zv.index).where(zv.notna()),
        mo["ZN"], ob["ZN"])  # fmt: skip

    res: dict[str, Any] = {"H1": by_window(h1)}
    dv, va = res["H1"]["development"], res["H1"]["validation"]
    k1 = not (float(dv.get("mean_net_bp", -1)) > 0 and float(dv.get("nw_t", 0)) >= 1.5)
    k2 = not float(va.get("mean_net_bp", -1)) > 0
    res["kill"] = {"1_development": k1, "2_validation": k2,
                   "verdict": "rejected" if (k1 or k2) else "eligible for the holdout"}  # fmt: skip
    secres: dict[str, Any] = {k: by_window(v) for k, v in sec.items()}
    hp = holm({k: one_sided_p(float(v["development"].get("nw_t", math.nan)))
               for k, v in secres.items()})  # fmt: skip
    for k, v in secres.items():
        v["holm_p_dev"] = hp[k]
    res["secondary"] = secres
    # reported, not counted
    alt = expanding_z(five_day_mean(daily_isk("clean_then_nearest"), "isk", month_ends))
    res["sensitivity"] = {
        "clean_then_nearest_expiry": by_window(per_trade(rule(alt), mo["ZN"], ob["ZN"])),
        "H1_signal_sign_flipped": by_window(per_trade(-pos, mo["ZN"], ob["ZN"])),
        "corr_isk_z_with_next_long_bp": {
            n: float(h1.loc[h1["window"] == n, "z"].corr(h1.loc[h1["window"] == n, "long_bp"]))
            for n in WINDOWS
        },
    }
    res["eom1_correlation"] = eom1_corr(h1)
    res["data"] = {
        "month_ends": len(month_ends),
        "isk_months_finite": int(isk.notna().sum()),
        "z_first": str(z.dropna().index[0]),
        "months_missing_return": int(mo["ZN"]["long_bp"].isna().sum()),
        "stale_entry_or_exit_marks": int(mo["ZN"]["stale_marks"].fillna(0).sum()),
        "rolls_in_trades": int(h1.loc[h1["pos"] != 0, "rolls"].sum()),
        "desk_order_cost_bp_note": "private; not written",
    }
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    cols = ["exit", "window", "z", "pos", "long_bp", "gross", "net", "stress", "rolls"]
    h1[cols].round(4).to_csv(HERE / "trades.csv", index_label="month_end")
    for n in WINDOWS:
        r = res["H1"][n]
        print("H1", n, {k: r.get(k) for k in ("trades", "mean_net_bp", "nw_t", "mean_gross_bp",
                                               "hit_rate", "mean_stress_bp")})  # fmt: skip
    print("kill", res["kill"])
    for k, v in secres.items():
        a, c = v["development"], v["validation"]
        print(k, a.get("trades"), a.get("mean_net_bp"), a.get("nw_t"), "| val", c.get("trades"),
              c.get("mean_net_bp"), c.get("nw_t"), "| holm", round(v["holm_p_dev"], 3))  # fmt: skip
    print("sens", json.dumps(res["sensitivity"]["corr_isk_z_with_next_long_bp"]))
    print("eom1", res["eom1_correlation"], res["data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
