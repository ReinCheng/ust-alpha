#!/usr/bin/env python3
"""REB-1 round 1 (Claude): front-running 60/40 rebalancing in Treasury futures.

Usage: uv run --locked python research/signals/REB-1/claude/study.py

Implements ``research/signals/REB-1/README.md`` (Amendment 1) on the study extract
(``ustalpha.studies.reb1``; nothing after 2023-03-17). Daily marks at 15:00 New York for ES and the
Treasury contracts; simulated 60/40 books (Threshold: 26 bands 0-2.5%; Calendar: month-end) driven
by ES and ZN returns; strategy weight w = (-Threshold/1.5% + m)/2 as in Harvey, Mazzoleni and Melone
(2025, section 5). H1: ZN position -sign(w_t) from 15:00 on session t to 15:00 on session t+1, with
the signal from prices through the 14:58 bar. Costs: the desk's cost per order at USD 3k DV01 (two
orders for a flip or a roll); stress one tick + USD 2.50 per contract per round trip. Writes
``results.json`` and ``days.csv`` (dates, signals, positions, returns; no prices).
"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import reb1

HERE = Path(__file__).resolve().parent
NY = "America/New_York"
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
FEE_USD = 2.50
DECISION_K = 3.0
BANDS = np.round(np.arange(0.0, 0.02501, 0.001), 4)
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2023, 3, 17)),
}


# ---------------------------------------------------------------- marks


def marks(bars: pd.DataFrame) -> pd.DataFrame:
    """Per (session, symbol): p15 (open of the 15:00 bar, else last close before) and p1458."""
    t = bars["ts"].dt.tz_convert(NY)
    hm = t.dt.hour * 60 + t.dt.minute
    b = bars.assign(hm=hm)[(hm >= 14 * 60 + 45) & (hm <= 15 * 60)]
    out = []
    for (d, sym), g in b.groupby(["session_date", "symbol"], sort=True):
        at15 = g[g["hm"] == 15 * 60]
        before = g[g["hm"] < 15 * 60]
        p15 = float(at15["open"].iloc[0]) if len(at15) else (
            float(before["close"].iloc[-1]) if len(before) else math.nan)  # fmt: skip
        dec = g[g["hm"] <= 14 * 60 + 58]
        p1458 = float(dec["close"].iloc[-1]) if len(dec) else math.nan
        out.append((d, sym, p15, p1458))
    return pd.DataFrame(out, columns=["session_date", "symbol", "p15", "p1458"])


def front_returns(root: str) -> pd.DataFrame:
    """Daily 15:00-to-15:00 return of the contract that is front on day t (never across a roll)."""
    bars = reb1.bars_1m(root)
    m = marks(bars)
    front = bars[bars["is_front"]].groupby("session_date")["symbol"].first()
    piv15 = m.pivot_table(
        index="session_date", columns="symbol", values="p15", aggfunc="first", dropna=False
    )
    piv58 = m.pivot_table(
        index="session_date", columns="symbol", values="p1458", aggfunc="first", dropna=False
    )
    days = list(piv15.index)
    rows = []
    for i in range(1, len(days)):
        d, prev = days[i], days[i - 1]
        sym = front.get(d)
        if sym is None or sym not in piv15.columns:
            continue
        p0, p1, p58 = piv15.loc[prev, sym], piv15.loc[d, sym], piv58.loc[d, sym]
        rows.append((d, sym, p1 / p0 - 1.0, p58 / p0 - 1.0, p0))
    return pd.DataFrame(rows, columns=["session_date", "symbol", "r", "r_dec", "p_prev"]).set_index(
        "session_date"
    )


def es_returns() -> pd.DataFrame:
    """ES daily returns in the day's contract; NaN when the contract changed (no prior mark)."""
    x = reb1.xbars_1m("ES")
    m = marks(x)
    m = m.sort_values("session_date").set_index("session_date")
    same = m["symbol"].eq(m["symbol"].shift(1))
    r = (m["p15"] / m["p15"].shift(1) - 1.0).where(same)
    r_dec = (m["p1458"] / m["p15"].shift(1) - 1.0).where(same)
    return pd.DataFrame({"r": r, "r_dec": r_dec})


# ---------------------------------------------------------------- signals


def month_end_flags(days: list[dt.date]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(last business day of month, in the last five business days, first business day)."""
    s = pd.Series(days)
    ym = s.map(lambda d: (d.year, d.month))
    rank_from_end = s.groupby(ym).cumcount(ascending=False).to_numpy()
    rank_from_start = s.groupby(ym).cumcount().to_numpy()
    return rank_from_end == 0, rank_from_end < 5, rank_from_start == 0


def signals(re: np.ndarray, rb: np.ndarray, re_dec: np.ndarray, rb_dec: np.ndarray,
            last_day: np.ndarray) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
    """Threshold and Calendar signals at the decision of each day (books through the day before).

    The decision on day t sees returns through the 14:58 bar of t (``*_dec``); the books carry the
    15:00 return of t into day t+1. A missing return (contract change) counts as zero.
    """
    n = len(re)
    re, rb = np.nan_to_num(re), np.nan_to_num(rb)
    re_dec, rb_dec = np.nan_to_num(re_dec), np.nan_to_num(rb_dec)
    thr = np.zeros(n)
    cal = np.zeros(n)
    e_b = np.full(len(BANDS), 0.6)  # start-of-day equity weights of the band books
    e_c = 0.6

    def drift(e: np.ndarray | float, a: float, b: float) -> np.ndarray | float:
        return e * (1 + a) / (e * (1 + a) + (1 - e) * (1 + b))

    for t in range(n):
        thr[t] = float(np.mean(drift(e_b, re_dec[t], rb_dec[t]) - 0.6))
        cal[t] = float(drift(e_c, re_dec[t], rb_dec[t])) - 0.6  # type: ignore[arg-type]
        e_end = drift(e_b, re[t], rb[t])
        e_b = np.where(np.abs(e_end - 0.6) > BANDS, 0.6, e_end)  # type: ignore[arg-type]
        e_c_end = float(drift(e_c, re[t], rb[t]))  # type: ignore[arg-type]
        e_c = 0.6 if last_day[t] else e_c_end
    return thr, cal


def weight(thr: np.ndarray, cal: np.ndarray, last5: np.ndarray, first: np.ndarray,
           part: str = "both") -> np.ndarray:  # fmt: skip
    """Paper section 5: w = (-Threshold/1.5% + m)/2; m from the Calendar signal near month end."""
    m = np.zeros(len(cal))
    m[last5] = np.sign(-cal[last5])
    lag4 = np.roll(cal, 4)
    lag4[:4] = 0.0
    m[first] = np.sign(lag4[first])
    t_part = -thr / 0.015
    if part == "threshold":
        return t_part
    if part == "calendar":
        return m
    return 0.5 * (t_part + m)


# ---------------------------------------------------------------- P&L


def pnl(pos: pd.Series, root: str, rr: pd.DataFrame, costs: dict[str, desk_cost.DeskCost],
        ticks: dict[str, float]) -> pd.DataFrame:  # fmt: skip
    """Daily P&L of a position held from 15:00 of day t to 15:00 of t+1 (dated t+1), yield bp."""
    dur = DURATION[root]
    r = rr.reindex(pos.index)
    nxt = r.shift(-1)  # the return of day t+1 in the contract front on t+1
    x = pos.fillna(0.0)
    gross = x * nxt["r"] * 1e4 / dur
    order_bp = costs[root].order_cost_bp(DECISION_K)
    prev_x = x.shift(1).fillna(0.0)
    held_sym = nxt["symbol"]
    roll = held_sym.ne(held_sym.shift(1)) & held_sym.shift(1).notna()
    orders = (x - prev_x).abs()
    orders = orders.where(~roll, prev_x.abs() + x.abs())  # roll: close old, open new
    p = nxt["p_prev"]
    tick_bp = (
        1e4 * ticks[root] / p + 1e4 * FEE_USD / (p / 100 * FACE[root])
    ) / dur  # per round trip
    out = pd.DataFrame({
        "x": x, "gross": gross, "orders": orders,
        "net": gross - orders * order_bp,
        "stress": gross - orders * tick_bp / 2.0,
        "ret_date": pd.Series([*list(r.index[1:]), None], index=r.index),
    })  # fmt: skip
    out = out.dropna(subset=["gross"])
    return out.set_index("ret_date")


def nw_t(x: np.ndarray) -> float:
    """Newey-West t of the mean, lag floor(4 (T/100)^(2/9))."""
    n = len(x)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    e = x - x.mean()
    v = float(e @ e) / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else math.nan


def summary(d: pd.DataFrame) -> dict[str, object]:
    """Daily statistics (flat days count as zeros)."""
    if d.empty:
        return {"n_days": 0}
    x = d["net"].to_numpy(float)
    i_b, i_w = int(np.argmax(x)), int(np.argmin(x))
    sd = float(x.std(ddof=1))
    years = max(len(x) / 252.0, 1e-9)
    loo = [nw_t(np.delete(x, i)) for i in (i_b, i_w)]
    return {
        "n_days": len(x), "mean_net_bp": float(x.mean()), "nw_t": nw_t(x),
        "sharpe": float(x.mean() / sd * math.sqrt(252)) if sd > 0 else math.nan,
        "mean_gross_bp": float(d["gross"].mean()), "gross_nw_t": nw_t(d["gross"].to_numpy(float)),
        "mean_stress_bp": float(d["stress"].mean()),
        "stress_nw_t": nw_t(d["stress"].to_numpy(float)),
        "hit_rate_active": float((x[d["x"].to_numpy() != 0] > 0).mean()),
        "orders_per_year": float(d["orders"].sum() / years),
        "usd_per_day_3k": float(x.mean() * DECISION_K * 1000),
        "best_day": str(d.index[i_b]), "best_bp": float(x[i_b]),
        "mean_without_best": float(np.delete(x, i_b).mean()),
        "worst_day": str(d.index[i_w]), "worst_bp": float(x[i_w]),
        "mean_without_worst": float(np.delete(x, i_w).mean()),
        "t_without_best_and_worst": loo,
    }  # fmt: skip


def window(d: pd.DataFrame, name: str) -> pd.DataFrame:
    """Rows whose return date lies in the window."""
    a, b = WINDOWS[name]
    idx = pd.Index(d.index)
    return d[(idx >= a) & (idx <= b)]


def by_year(d: pd.DataFrame) -> dict[str, float]:
    """Mean daily net by year."""
    return {str(y): float(g["net"].mean()) for y, g in d.groupby([x.year for x in d.index])}


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(p.items(), key=lambda kv: kv[1])
    out, run, n = {}, 0.0, len(items)
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (n - i) * v))
        out[k] = run
    return out


# ---------------------------------------------------------------- main


def one_sided_p(t: float) -> float:
    """P(Z > t) for a strategy cell whose sign the rule fixes."""
    return 0.5 * math.erfc(t / math.sqrt(2)) if math.isfinite(t) else 1.0


def kill(dv: dict[str, object], va: dict[str, object]) -> dict[str, object]:
    """Section 7 kill criteria 1-2 (3 is reported only)."""
    k1 = not (float(dv["mean_net_bp"]) > 0 and float(dv["nw_t"]) >= 2.0)  # type: ignore[arg-type]
    k2 = not float(va["mean_net_bp"]) > 0  # type: ignore[arg-type]
    verdict = "rejected" if (k1 or k2) else "eligible for the holdout"
    return {"1_development": k1, "2_validation": k2,
            "3_stress_dev_mean": dv["mean_stress_bp"], "verdict": verdict}  # fmt: skip


def replication(e: pd.DataFrame, zn: pd.DataFrame, w: pd.Series) -> dict[str, dict[str, float]]:
    """H2: the paper's book (rES - rZN) * w, gross price bp, dated t+1."""
    rep = (e["r"].shift(-1) - zn["r"].shift(-1)) * w * 1e4
    rep.index = pd.Index([*list(w.index[1:]), None])
    frame = rep.dropna().to_frame("net")
    out = {}
    for n in WINDOWS:
        x = window(frame, n)["net"].to_numpy(float)
        out[n] = {"mean": float(x.mean()), "nw_t": nw_t(x)}
    return out


def build() -> dict[str, object]:  # noqa: PLR0915
    """Everything: H1, secondary family, reported rows, H2 replication, checks."""
    costs = desk_cost.load(reb1.study_dir() / "desk_cost.toml")
    ins = pd.read_parquet(reb1.study_dir() / "instruments.parquet")
    inc = ins[ins["min_price_increment"].notna()]
    ticks = {r: float(inc.loc[inc["root"] == r, "min_price_increment"].median()) for r in DURATION}
    rates = {r: front_returns(r) for r in DURATION}
    es = es_returns()
    days = sorted(set(rates["ZN"].index) & set(es.index))
    zn, e = rates["ZN"].reindex(days), es.reindex(days)
    last_day, last5, first = month_end_flags(days)
    args = (e["r"].to_numpy(float), zn["r"].to_numpy(float), e["r_dec"].to_numpy(float))
    thr, cal = signals(*args, zn["r_dec"].to_numpy(float), last_day)
    idx = pd.Index(days)
    w = pd.Series(weight(thr, cal, last5, first), index=idx)
    pos = -np.sign(w)
    res: dict[str, object] = {"study": "REB-1", "researcher": "claude",
                              "dv01_usd_per_order": 3000, "n_days": len(days),
                              "es_missing_returns": int(e["r"].isna().sum())}  # fmt: skip

    def run(x: pd.Series, root: str = "ZN") -> pd.DataFrame:
        return pnl(x, root, rates[root], costs, ticks)

    h1 = run(pos)
    h1s = {n: summary(window(h1, n)) for n in WINDOWS}
    res |= {"h1": h1s, "h1_by_year": by_year(h1),
            "kill_criteria": kill(h1s["development"], h1s["validation"])}  # fmt: skip

    in5 = pd.Series(last5, index=idx)
    sec: dict[str, pd.DataFrame] = {
        "threshold_only": run(-np.sign(pd.Series(-thr / 0.015, index=idx))),
        "calendar_only": run(-np.sign(pd.Series(weight(thr, cal, last5, first, "calendar"),
                                                index=idx))),
    }  # fmt: skip
    for r in ("ZF", "TN", "ZB", "UB"):
        sec[f"{r}_instead_of_ZN"] = run(pos, r)
    big = w.abs() > w.abs().expanding(min_periods=60).median().shift(1)
    sec["abs_w_above_expanding_median"] = run(pos.where(big, 0.0))
    sec["last_five_days_only"] = run(pos.where(in5, 0.0))
    sec["non_month_end_only"] = run(pos.where(~in5, 0.0))
    # the 08:20-entry cell needs 08:20 marks; not run in round 1 (see REPORT)
    sec_stats = {k: summary(window(v, "development")) for k, v in sec.items()}
    hp = holm({k: one_sided_p(float(v["nw_t"])) for k, v in sec_stats.items()})  # type: ignore[arg-type]
    for k, v in sec_stats.items():
        v["holm_p"] = hp[k]
        v["validation"] = summary(window(sec[k], "validation"))
    res["secondary"] = sec_stats

    ym = pd.Series(days).map(lambda d: (d.year, d.month))
    last3 = pd.Series(pd.Series(days).groupby(ym).cumcount(ascending=False).to_numpy() < 3,
                      index=idx)  # fmt: skip
    next_is_eom = last3.shift(-1, fill_value=False)
    ex_eom = run(pos.where(~next_is_eom, 0.0))
    eom = run(pd.Series(1.0, index=idx).where(next_is_eom, 0.0))
    both = pd.concat([h1["net"], eom["net"]], axis=1).dropna()
    res["reported"] = {"h1_without_eom1_days": {n: summary(window(ex_eom, n)) for n in WINDOWS},
                       "corr_with_eom1_daily": float(both.corr().iloc[0, 1])}  # fmt: skip
    res["h2_replication_gross_pbps"] = replication(e, zn, w)

    zn2 = zn.copy()
    zn2.loc[zn2.index[-200:], ["r", "r_dec"]] = 9.0
    args2 = (e["r"].to_numpy(float), zn2["r"].to_numpy(float), e["r_dec"].to_numpy(float))
    thr2, cal2 = signals(*args2, zn2["r_dec"].to_numpy(float), last_day)
    w2 = weight(thr2, cal2, last5, first)
    same = bool(np.array_equal(np.sign(w2[:-200]), np.sign(w.to_numpy()[:-200])))
    res["causality_check"] = {"decisions_unchanged_before_corruption": same}
    res["n_variants_evaluated"] = 1 + len(sec)
    days_out = pd.DataFrame({"threshold": thr, "calendar": cal, "w": w.to_numpy(),
                             "position_zn": pos.to_numpy()}, index=idx)  # fmt: skip
    days_out.index.name = "session_date"
    days_out.round(6).to_csv(HERE / "days.csv")
    return res


def main() -> int:
    """Run and write results.json."""
    res = build()
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    for n in WINDOWS:
        s = res["h1"][n]  # type: ignore[index]
        print(n, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()
                  if k in ("n_days", "mean_net_bp", "nw_t", "sharpe", "mean_gross_bp", "gross_nw_t",
                           "mean_stress_bp", "orders_per_year", "usd_per_day_3k")})  # fmt: skip
    print("kill", res["kill_criteria"])
    for k, v in res["secondary"].items():  # type: ignore[attr-defined]
        print(
            "secondary", k, round(v["mean_net_bp"], 4), round(v["nw_t"], 2), round(v["holm_p"], 3)
        )
    print("h2", res["h2_replication_gross_pbps"], res["causality_check"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
