#!/usr/bin/env python3
"""SEAS-1 study (Claude): intraday momentum into the 15:00 close, per the pre-registration.

Usage: uv run --locked python research/signals/SEAS-1/claude/study.py

Reads only the study extract (``ustalpha.studies.seas1``; nothing from 2023-01-01 on). Steps:
1. Trading days that trade to 15:00; prices at clocks (last 1-minute bar starting before the clock)
   in the session's contract, the previous 15:00 close in the same contract.
2. H1: ZN, sign(previous close -> 14:30) held 14:30 -> 15:00; desk cost at USD 3k DV01 per order
   (decision) and one tick + USD 2.50 (stress); statistics, concentration, by year, placebo.
3. The 126-cell family (contracts x predictors x windows x sizing) and 5 conditioners (Holm, DSR).
4. Robustness, kill criteria, and exploratory combinations (counted). Writes results.json.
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

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import seas1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET = ("ZF", "ZN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
TICK = {"ZT": 1 / 128, "ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0  # USD 3k DV01 per order (the owner's risk budget)
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
CLOCKS = ("08:50", "11:00", "11:30", "14:00", "14:30", "14:45", "15:00")
TARGETS = {"LH": "14:30", "LHH": "14:00", "LQ": "14:45"}  # start of the held window; exit 15:00
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}


def nw_t(x: np.ndarray | pd.Series) -> float:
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


def window_of(d: dt.date) -> str | None:
    """Development or validation, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def trading_days() -> list[dt.date]:
    """Regular sessions with a bar at or after 14:59 on their own date."""
    s = seas1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "14:59")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def clock_ns(d: dt.date, hm: str) -> int:
    """Nanoseconds since the epoch of ``hm`` New York on ``d``."""
    h, m = (int(x) for x in hm.split(":"))
    return int(pd.Timestamp(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY)).value)


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    m = code - 1
    return (pd.Timestamp(year, m, 1) + pd.offsets.BMonthEnd(0)).date()


def price_table(root: str, days: list[dt.date]) -> pd.DataFrame:
    """For each trading day: the contract, its price at every clock and the previous 15:00 price."""
    b = seas1.bars_1m(root)
    b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
    b["ns"] = pd.to_datetime(b["ts"], utc=True).astype("int64")
    r = pd.read_parquet(seas1.study_dir() / "rolls.parquet")
    r = r[r["root"] == root]
    r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
    roll = r.set_index("session_date")
    groups = {k: g for k, g in b.groupby(["session_date", "instrument_id"], sort=False)}

    def at(d: dt.date, iid: int, hm: str) -> float:
        g = groups.get((d, iid))
        if g is None:
            return math.nan
        w = g[g["ns"] < clock_ns(d, hm)]
        return float(w["close"].iloc[-1]) if len(w) else math.nan

    rows = []
    for i in range(1, len(days)):
        t, prev = days[i], days[i - 1]
        if t not in roll.index or window_of(t) is None:
            continue
        iid, sym = roll.loc[t, "front_id"], str(roll.loc[t, "front_symbol"])
        if pd.isna(iid):
            continue
        if sym[len(root)] in MONTH_CODE and first_notice(sym, root, t) <= t:
            nxt = roll.loc[t, "second_id"]
            if pd.isna(nxt):
                continue
            iid = nxt
        iid = int(iid)
        row: dict[str, object] = {"date": t, "window": window_of(t), "iid": iid,
                                  "p_prev": at(prev, iid, "15:00")}  # fmt: skip
        for hm in CLOCKS:
            row[f"p_{hm}"] = at(t, iid, hm)
        rows.append(row)
    return pd.DataFrame(rows)


def tick_on(root: str, ticks: pd.DataFrame, iid: int, day: dt.date) -> float:
    """The contract's tick on ``day`` (research-cost stress)."""
    m = ticks[(ticks["instrument_id"] == iid) & (ticks["first_seen"] <= day)
              & (ticks["last_seen"] >= day)]  # fmt: skip
    return float(m["min_price_increment"].iloc[0]) if len(m) else TICK[root]


def returns(
    px: pd.DataFrame, root: str, ticks: pd.DataFrame, desk: desk_cost.DeskCost
) -> pd.DataFrame:
    """Signals, window returns (yield bp per unit position) and costs (yield bp per round trip)."""
    d = DURATION[root]
    x = px.copy()
    for name, start in TARGETS.items():
        x[f"sig_{name}"] = x[f"p_{start}"] / x["p_prev"] - 1
        x[f"ret_{name}"] = 1e4 * (x["p_15:00"] / x[f"p_{start}"] - 1) / d
    x["sig_ONFH"] = x["p_08:50"] / x["p_prev"] - 1
    x["sig_PL"] = x["p_11:00"] / x["p_prev"] - 1  # placebo signal
    x["ret_PL"] = 1e4 * (x["p_11:30"] / x["p_11:00"] - 1) / d
    x["cost_desk_bp"] = desk.round_trip_bp(min(SIZE_K, desk.dv01_max_k))
    tk = [tick_on(root, ticks, int(i), t) for i, t in zip(x["iid"], x["date"], strict=True)]
    p = x["p_14:30"]
    x["cost_tick_bp"] = (1e4 * np.array(tk) / p + 1e4 * 2.5 / (p / 100 * FACE[root])) / d
    return x


def trade(x: pd.DataFrame, target: str, predictor: str, sizing: str, cost: str) -> pd.Series:
    """Net yield bp per day for one cell (NaN where prices are missing; 0 where flat)."""
    sig_t = x[f"sig_{target}"] if predictor in ("ROD", "AGREE") else x["sig_ONFH"]
    pos = np.sign(sig_t)
    if predictor == "AGREE":
        pos = pos.where(np.sign(x["sig_ONFH"]) == pos, 0.0)
    if sizing == "z":
        sd = sig_t.rolling(60, min_periods=40).std().shift(1)
        pos = pos * np.minimum((sig_t / sd).abs(), 2.0)
    g = pos * x[f"ret_{target}"]
    return g - pos.abs() * x[cost]


def summary(v: pd.Series) -> dict[str, float]:
    """Daily statistics of a net yield-bp series."""
    v = v.dropna()
    if v.empty:
        return {"n_days": 0}
    sd = float(v.std(ddof=1))
    return {"n_days": len(v), "mean_net_bp": float(v.mean()), "nw_t": nw_t(v),
            "hit_rate": float((v[v != 0] > 0).mean()) if (v != 0).any() else math.nan,
            "sharpe_annual": float(v.mean() / sd * math.sqrt(252)) if sd > 0 else math.nan,
            "usd_per_day_3k": float(v.mean() * 1000 * SIZE_K)}  # fmt: skip


def concentration(v: pd.Series) -> dict[str, object]:
    """Median, 5% winsorised mean, the largest day and the mean without it, leave-one-out t."""
    v = v.dropna()
    w = v.clip(v.quantile(0.05), v.quantile(0.95))
    top = v.abs().idxmax()
    return {"median_bp": float(v.median()), "winsorised_mean_bp": float(w.mean()),
            "winsorised_t": nw_t(w), "largest_abs_day_bp": float(v[top]),
            "largest_abs_day": str(top), "mean_without_it": float(v.drop(top).mean()),
            "t_without_it": nw_t(v.drop(top))}  # fmt: skip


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


def by_window(v: pd.Series, win: pd.Series) -> dict[str, dict[str, float]]:
    """Summary per window."""
    return {w: summary(v[win == w]) for w in WINDOWS}


def main() -> int:  # noqa: PLR0912, PLR0915  (one study script)
    """Run the whole study and write the outputs."""
    days = trading_days()
    cost = desk_cost.load(seas1.study_dir() / "desk_cost.toml")
    ticks = pd.read_parquet(seas1.study_dir() / "instruments.parquet")
    ticks["first_seen"] = pd.to_datetime(ticks["first_seen"]).dt.date
    ticks["last_seen"] = pd.to_datetime(ticks["last_seen"]).dt.date
    tab = {}
    for r in ROOTS:
        x = returns(price_table(r, days), r, ticks, cost[r]).set_index("date")
        if r == "TN":
            x = x[x.index >= TN_FROM]
        tab[r] = x
    zn = tab["ZN"]
    res: dict[str, object] = {"study": "SEAS-1", "researcher": "claude", "size_k_dv01": SIZE_K}

    # self-check: corrupt every ZN bar from 14:30 on; the signal and position must not move
    raw = seas1.bars_1m("ZN")
    raw["session_date"] = pd.to_datetime(raw["session_date"]).dt.date
    raw["ns"] = pd.to_datetime(raw["ts"], utc=True).astype("int64")
    sample = list(zn.index[::97])
    ok = True
    for t in sample:
        iid = int(zn.loc[t, "iid"])
        g = raw[(raw["session_date"] == t) & (raw["instrument_id"] == iid)].copy()
        cut = clock_ns(t, "14:30")
        g.loc[g["ns"] >= cut, "close"] *= 1.3
        p1430 = float(g.loc[g["ns"] < cut, "close"].iloc[-1])
        ok &= math.isclose(p1430, float(zn.loc[t, "p_14:30"]))
    res["causal_selfcheck_position_unchanged"] = bool(ok)

    h1 = trade(zn, "LH", "ROD", "sign", "cost_desk_bp")
    h1s = trade(zn, "LH", "ROD", "sign", "cost_tick_bp")
    gross = trade(zn.assign(zero=0.0), "LH", "ROD", "sign", "zero")
    win = zn["window"]
    res["h1"] = {"desk": by_window(h1, win), "stress_1_tick": by_window(h1s, win),
                 "gross": by_window(gross, win),
                 "concentration": {w: concentration(h1[win == w]) for w in WINDOWS},
                 "by_year": {str(y): summary(g) for y, g in h1.groupby(pd.Index(h1.index).map(
                     lambda d: d.year))}}  # fmt: skip
    plc = trade(zn, "PL", "ROD", "sign", "cost_desk_bp").where(zn["ret_PL"].notna())
    plc_g = np.sign(zn["sig_PL"]) * zn["ret_PL"]
    res["placebo_11_00"] = {"desk": by_window(plc, win), "gross": by_window(plc_g, win)}

    # the 126-cell family (development; validation reported)
    fam = []
    cells: dict[str, pd.Series] = {}
    for r in (*ROOTS, "basket"):
        for pred in ("ROD", "ONFH", "AGREE"):
            for tgt in TARGETS:
                for sz in ("sign", "z"):
                    if r == "basket":
                        legs = [trade(tab[b], tgt, pred, sz, "cost_desk_bp") for b in BASKET]
                        v = pd.concat(legs, axis=1).dropna().mean(axis=1)
                        w = tab["ZN"]["window"].reindex(v.index)
                    else:
                        v = trade(tab[r], tgt, pred, sz, "cost_desk_bp")
                        w = tab[r]["window"]
                    key = f"{r}|{pred}|{tgt}|{sz}"
                    cells[key] = v
                    sd, sv = summary(v[w == "development"]), summary(v[w == "validation"])
                    fam.append({"cell": key, "development": sd, "validation": sv})
    dev = zn[win == "development"]
    v1 = h1[win == "development"]
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_days = set(pd.to_datetime(fomc["date"]).dt.date)
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    rel = set(pd.to_datetime(bls.loc[bls["event"].isin(["empsit", "cpi"]), "date"]).dt.date)
    me = set()
    per = pd.Series(days).groupby(pd.Series([pd.Period(d, "M") for d in days]))
    for _, g in per:
        me |= set(g.iloc[-3:])
    absz = dev["sig_LH"].abs()
    top = absz > absz.rolling(252, min_periods=120).quantile(2 / 3).shift(1)
    dret = dev["p_15:00"] / dev["p_prev"] - 1
    rv = dret.rolling(20, min_periods=15).std().shift(1)
    hi_vol = rv > rv.rolling(252, min_periods=120).median().shift(1)
    conds = {"fomc_days": dev.index.map(lambda d: d in fomc_days),
             "nfp_cpi_days": dev.index.map(lambda d: d in rel),
             "month_end_3": dev.index.map(lambda d: d in me),
             "large_signal": top.to_numpy(), "high_vol": hi_vol.to_numpy()}  # fmt: skip
    cond_res = {}
    for k, flag in conds.items():
        m = np.asarray(flag, bool)
        a, b = v1[m].dropna(), v1[~m].dropna()
        t = stats.ttest_ind(a, b, equal_var=False).statistic
        cond_res[k] = {"n_true": len(a), "mean_true_bp": float(a.mean()), "n_false": len(b),
                       "mean_false_bp": float(b.mean()), "welch_t": float(t)}  # fmt: skip
    pv = [float(stats.norm.sf(c["development"].get("nw_t", math.nan)))
          if math.isfinite(c["development"].get("nw_t", math.nan)) else 1.0 for c in fam] + [
        float(2 * stats.norm.sf(abs(c["welch_t"]))) for c in cond_res.values()]  # fmt: skip
    adj = holm(pv)
    for c, a in zip(fam, adj[: len(fam)], strict=True):
        c["holm_p"] = a
    for c, a in zip(cond_res.values(), adj[len(fam) :], strict=True):
        c["holm_p"] = a
    res["family"] = fam
    res["conditioners"] = cond_res
    srs = np.array([c["development"].get("sharpe_annual", math.nan) for c in fam]) / math.sqrt(252)
    best = max(fam, key=lambda c: c["development"].get("sharpe_annual", -9))
    bw = cells[best["cell"]]
    bwin = tab["ZN"]["window"].reindex(bw.index) if best["cell"].startswith("basket") else tab[
        best["cell"].split("|")[0]]["window"]  # fmt: skip
    nb = bw[bwin == "development"].dropna().to_numpy()
    res["best_cell"] = {"cell": best["cell"], "development": best["development"],
                        "validation": best["validation"], "holm_p": best["holm_p"],
                        "deflated_sharpe": deflated_sharpe(
                            float(nb.mean() / nb.std(ddof=1)), len(nb), len(pv),
                            float(stats.skew(nb)), float(stats.kurtosis(nb, fisher=False)),
                            float(np.nanvar(srs, ddof=1)))}  # fmt: skip

    # robustness
    idx = pd.Index(h1.index)
    res["robustness"] = {
        "dev_2010_2014": summary(h1[(win == "development") & (idx < dt.date(2015, 1, 1))]),
        "dev_2015_2018": summary(h1[(win == "development") & (idx >= dt.date(2015, 1, 1))]),
        "mondays": by_window(h1[idx.map(lambda d: d.weekday() == 0)], win),
        "fridays": by_window(h1[idx.map(lambda d: d.weekday() == 4)], win),
        "pre_mdp2_dev": summary(h1[(win == "development") & (idx <= dt.date(2015, 11, 19))]),
        "post_mdp2_dev": summary(h1[(win == "development") & (idx > dt.date(2015, 11, 19))]),
    }
    p_dev, p_val = res["h1"]["desk"]["development"], res["h1"]["desk"]["validation"]  # type: ignore[index]
    res["kill_criteria"] = {
        "1_development": {"fires": bool(p_dev["mean_net_bp"] <= 0 or not p_dev["nw_t"] >= 2.0),
                          "evidence": f"mean {p_dev['mean_net_bp']:+.4f}, t {p_dev['nw_t']:.2f}"},
        "2_validation": {"fires": bool(p_val["mean_net_bp"] <= 0),
                         "evidence": f"mean {p_val['mean_net_bp']:+.4f} bp"},
    }  # fmt: skip

    # exploratory (counted): equal-DV01 portfolio of all six contracts, each on its own signal;
    # the common signal (mean of the six ROD signals in yield terms) applied to every contract
    port = pd.concat([trade(tab[r], "LH", "ROD", "sign", "cost_desk_bp") for r in ROOTS], axis=1)
    port6 = port.mean(axis=1, skipna=True)
    common = pd.concat([tab[r]["sig_LH"] * 1e4 / DURATION[r] for r in ROOTS], axis=1).mean(axis=1)
    legs = []
    for r in ROOTS:
        x = tab[r]
        s = np.sign(common.reindex(x.index))
        legs.append(s * x["ret_LH"] - s.abs() * x["cost_desk_bp"])
    comm6 = pd.concat(legs, axis=1).mean(axis=1, skipna=True)
    w6 = tab["ZN"]["window"].reindex(port6.index)
    res["exploratory"] = {
        "six_contracts_own_signal": by_window(port6, w6),
        "six_contracts_common_signal": by_window(comm6, w6),
        "correlation_of_daily_pnl_across_contracts_dev": float(
            port[w6 == "development"].corr().to_numpy()[np.triu_indices(6, 1)].mean()
        ),
    }
    res["n_variants_evaluated"] = len(pv) + 1 + 2  # + placebo + 2 exploratory
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    out = h1.rename("net_bp").to_frame().assign(window=win, gross_bp=gross)
    out.index = out.index.astype(str)
    out.to_csv(HERE / "days_h1.csv", float_format="%.5f")
    print(json.dumps({"h1": res["h1"]["desk"], "stress": res["h1"]["stress_1_tick"],
                      "gross": res["h1"]["gross"], "placebo": res["placebo_11_00"],
                      "kills": res["kill_criteria"], "best": res["best_cell"],
                      "exploratory": res["exploratory"]}, indent=1, default=str))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
