#!/usr/bin/env python3
"""ZQ-1 study (Claude): the risk premium in Fed funds futures, per the pre-registration.

Usage: uv run --locked python research/signals/ZQ-1/claude/study.py

Reads only the study extract (``ustalpha.studies.zq1``; nothing after 2022-12-30). Steps:
1. Month-end entry dates (last date in each month with a ZQ settlement) and contract months.
2. Realized rate of each month: calendar-day average of the official EFFR (previous business
   day's rate on non-business days); checked against the exchange final settlements present.
3. H1: long the contract n = 6 months ahead at each month end, held to final settlement; costs;
   statistics with Newey-West lag max(floor(4(T/100)^(2/9)), n-1); concentration; by year.
4. Secondary family (n = 1..12) and conditioners H-Z1..H-Z5 (development; Holm; deflated Sharpe).
5. H2: long or short by the sign of an expanding OLS forecast (futures rate, payroll growth).
6. SR3 in validation, robustness, kill criteria. Writes results.json, trades_h1.csv (derived only).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.studies import zq1

HERE = Path(__file__).resolve().parent
FEE_BP = 2.50 / 41.67  # USD 2.50 per contract over USD 41.67 per bp
N_PRIMARY = 6
HORIZONS = tuple(range(1, 13))
H2_WARMUP = 36
WINDOWS = {
    "development": (pd.Period("2010-06", "M"), pd.Period("2018-12", "M")),
    "validation": (pd.Period("2019-01", "M"), pd.Period("2022-12", "M")),
}


def nw_lag(n_obs: int, overlap: int) -> int:
    """Newey-West lag: the larger of floor(4 (T/100)^(2/9)) and the overlap n - 1."""
    return max(math.floor(4 * (n_obs / 100) ** (2 / 9)), overlap - 1)


def nw_t(x: np.ndarray | pd.Series, overlap: int = 1) -> float:
    """Newey-West t of the mean with Bartlett weights; NaN under 10 observations."""
    v = np.asarray(x, float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = nw_lag(n, overlap)
    e = v - v.mean()
    s = e @ e / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def nw_slope_t(y: np.ndarray, d: np.ndarray, overlap: int) -> tuple[float, float]:
    """OLS of y on [1, d]: slope and its Newey-West t (contrast of two groups, overlap-aware)."""
    ok = np.isfinite(y) & np.isfinite(d)
    y, d = y[ok], d[ok]
    n = len(y)
    if n < 10 or d.std() == 0:
        return math.nan, math.nan
    x = np.column_stack([np.ones(n), d])
    xtx_inv = np.linalg.inv(x.T @ x)
    beta = xtx_inv @ x.T @ y
    u = y - x @ beta
    g = x * u[:, None]
    s = g.T @ g
    lag = nw_lag(n, overlap)
    for k in range(1, min(lag, n - 1) + 1):
        w = 1 - k / (lag + 1)
        gk = g[k:].T @ g[:-k]
        s += w * (gk + gk.T)
    cov = xtx_inv @ s @ xtx_inv
    return float(beta[1]), float(beta[1] / math.sqrt(cov[1, 1])) if cov[1, 1] > 0 else math.nan


def window_of(m: pd.Period) -> str | None:
    """Development or validation by the contract month, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= m <= b:
            return name
    return None


# ---------------------------------------------------------------- data


def realized_effr() -> pd.Series:
    """Calendar-day average of the EFFR per month (percent), previous business day on holidays."""
    e = zq1.macro("effr").set_index("date")["value"]
    cal = pd.date_range(e.index.min(), "2022-12-31", freq="D")
    daily = e.reindex(cal).ffill()
    out = daily.groupby(daily.index.to_period("M")).mean()
    # a month is complete only if the series reaches its last calendar day
    last_obs = e.index.max().to_period("M")
    return out[out.index <= max(last_obs, pd.Period("2022-12", "M"))]


def payroll_growth_bp() -> pd.Series:
    """12-month log growth of nonfarm payrolls (bp), by reference month (latest vintage)."""
    p = zq1.macro("payems").set_index("date")["value"]
    p.index = p.index.to_period("M")
    return 1e4 * np.log(p / p.shift(12))


def zq_table() -> pd.DataFrame:
    """ZQ daily settlements with the contract month, excluding final-settlement rows."""
    s = zq1.settle("ZQ")
    s = s[~s["is_final"]].copy()
    s["trade_date"] = pd.to_datetime(s["trade_date"])
    s["contract_month"] = pd.to_datetime(s["expiration"]).dt.to_period("M")
    return s


def month_ends(s: pd.DataFrame) -> pd.Series:
    """Last trade date with a settlement in each calendar month."""
    d = s["trade_date"].drop_duplicates().sort_values()
    return d.groupby(d.dt.to_period("M")).max()


def entry_quotes(s: pd.DataFrame, dates: pd.Series) -> pd.DataFrame:
    """Settlement and tick of every contract on each entry date, keyed by (entry month, n)."""
    ent = s[s["trade_date"].isin(set(dates))].copy()
    ent["entry_month"] = ent["trade_date"].dt.to_period("M")
    ent["n"] = (ent["contract_month"] - ent["entry_month"]).apply(lambda x: x.n)
    return ent[["entry_month", "trade_date", "contract_month", "n", "settle_px", "tick", "symbol"]]


def trades(ent: pd.DataFrame, realized: pd.Series, n: int, n_ticks: float = 1.0) -> pd.DataFrame:
    """Hold-to-settlement trades for horizon ``n``: gross, cost and net in bp of rate."""
    x = ent[ent["n"] == n].copy()
    x["realized_pct"] = x["contract_month"].map(realized)
    x = x.dropna(subset=["realized_pct"])
    x["f_pct"] = 100 - x["settle_px"]
    x["gross_bp"] = 100 * (x["f_pct"] - x["realized_pct"])
    x["cost_bp"] = 100 * n_ticks * x["tick"] + FEE_BP
    x["net_bp"] = x["gross_bp"] - x["cost_bp"]
    x["window"] = x["contract_month"].map(window_of)
    return x.sort_values("entry_month").reset_index(drop=True)


# ---------------------------------------------------------------- statistics


def summary(x: pd.DataFrame, n: int, col: str = "net_bp") -> dict[str, float]:
    """Per-trade statistics of a trade frame (bp of rate)."""
    v = x[col].dropna()
    if v.empty:
        return {"n_trades": 0}
    sd = float(v.std(ddof=1)) if len(v) > 1 else math.nan
    return {
        "n_trades": len(v),
        "mean_net_bp": float(v.mean()),
        "median_net_bp": float(v.median()),
        "nw_t": nw_t(v, n),
        "nw_lag": nw_lag(len(v), n),
        "hit_rate": float((v > 0).mean()),
        "mean_gross_bp": float(x["gross_bp"].mean()),
        "mean_cost_bp": float(x["cost_bp"].mean()),
        "annualized_net_bp": float(v.mean() * 12 / n),
        "sharpe_trade": float(v.mean() / sd) if sd > 0 else math.nan,
    }


def concentration(v: pd.Series, n: int) -> dict[str, object]:
    """Median, 5% winsorised mean, the largest trade and the mean without it, leave-one-out t."""
    v = v.dropna()
    if len(v) < 3:
        return {}
    w = v.clip(v.quantile(0.05), v.quantile(0.95))
    top = v.abs().idxmax()
    loo = [t for t in (nw_t(v.drop(k), n) for k in v.index) if math.isfinite(t)] or [math.nan]
    return {"median_net_bp": float(v.median()), "winsorised_5pct_mean_bp": float(w.mean()),
            "winsorised_5pct_nw_t": nw_t(w, n), "largest_abs_trade_bp": float(v[top]),
            "largest_abs_trade_key": str(top), "mean_without_it_bp": float(v.drop(top).mean()),
            "nw_t_without_it": nw_t(v.drop(top), n), "leave_one_out_t_min": min(loo),
            "leave_one_out_t_max": max(loo)}  # fmt: skip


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


def deflated_sharpe(  # noqa: PLR0917  (the published formula's arguments)
    sr: float, n: int, n_trials: int, skew: float, kurt: float, var: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio (per-observation Sharpe)."""
    emc = 0.5772156649
    z1 = stats.norm.ppf(1 - 1 / n_trials)
    z2 = stats.norm.ppf(1 - 1 / (n_trials * math.e))
    sr0 = math.sqrt(var) * ((1 - emc) * z1 + emc * z2)
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def expanding_median_flag(v: pd.Series, min_hist: int = 12) -> pd.Series:
    """True where the value exceeds the median of strictly earlier values (NaN without history)."""
    out = []
    for i in range(len(v)):
        hist = v.iloc[:i].dropna()
        out.append(float(v.iloc[i] > hist.median()) if len(hist) >= min_hist else math.nan)
    return pd.Series(out, index=v.index)


# ---------------------------------------------------------------- H2


def h2_positions(x: pd.DataFrame, nfp: pd.Series, lag_months: int = 1) -> pd.DataFrame:
    """Sign of an expanding OLS forecast of rx on [1, f, payroll growth], fit on settled trades."""
    x = x.copy()
    x["nfp_bp"] = (x["entry_month"] - lag_months).map(nfp)
    pos, fc = [], []
    for _, row in x.iterrows():
        known = x[(x["contract_month"] < row["entry_month"]) & x["nfp_bp"].notna()]
        if len(known) < H2_WARMUP or not math.isfinite(row["nfp_bp"]):
            pos.append(0.0)
            fc.append(math.nan)
            continue
        a = np.column_stack([np.ones(len(known)), known["f_pct"], known["nfp_bp"]])
        beta, *_ = np.linalg.lstsq(a, known["gross_bp"].to_numpy(), rcond=None)
        f = float(beta @ np.array([1.0, row["f_pct"], row["nfp_bp"]]))
        fc.append(f)
        pos.append(float(np.sign(f)))
    x["forecast_bp"] = fc
    x["position"] = pos
    x["h2_gross_bp"] = x["position"] * x["gross_bp"]
    x["h2_net_bp"] = np.where(x["position"] != 0, x["h2_gross_bp"] - x["cost_bp"], np.nan)
    return x


def h2_coefs(x: pd.DataFrame, nfp: pd.Series, until: pd.Period) -> list[float]:
    """The H2 regression fitted on all trades settled by ``until`` (for reporting)."""
    x = x.copy()
    x["nfp_bp"] = (x["entry_month"] - 1).map(nfp)
    k = x[(x["contract_month"] <= until) & x["nfp_bp"].notna()]
    a = np.column_stack([np.ones(len(k)), k["f_pct"], k["nfp_bp"]])
    beta, *_ = np.linalg.lstsq(a, k["gross_bp"].to_numpy(), rcond=None)
    return [float(b) for b in beta]


# ---------------------------------------------------------------- SR3


def imm(year: int, month: int) -> pd.Timestamp:
    """Third Wednesday of the month."""
    d = pd.Timestamp(year, month, 1)
    first_wed = d + pd.Timedelta(days=(2 - d.weekday()) % 7)
    return first_wed + pd.Timedelta(days=14)


def sr3_realized(start: pd.Timestamp, end: pd.Timestamp, sofr: pd.Series) -> float:
    """Compounded SOFR (percent) over [start, end), business-day weights actual/360."""
    s = sofr[(sofr.index >= start) & (sofr.index < end)]
    if s.empty or s.index[0] > start + pd.Timedelta(days=4):
        return math.nan
    nxt = [*list(s.index[1:]), end]
    days = np.array([(b - a).days for a, b in zip(s.index, nxt, strict=True)])
    growth = float(np.prod(1 + s.to_numpy() / 100 * days / 360))
    return (growth - 1) * 360 / (end - start).days * 100


def sr3_validation(dates: pd.Series) -> dict[str, object]:
    """SR3 k = 1..4 quarters ahead, held to final settlement; validation reference quarters."""
    s = zq1.settle("SR3")
    s["trade_date"] = pd.to_datetime(s["trade_date"])
    sofr = zq1.macro("sofr").set_index("date")["value"]
    fin = s[s["is_final"]].copy()
    s = s[~s["is_final"]]
    s["cm"] = pd.to_datetime(s["expiration"]).dt.to_period("M")  # last trading day month
    rows = []
    for _, d in dates.items():
        q = s[s["trade_date"] == d].sort_values("expiration")
        # reference quarter: from the IMM date three months before the last trading day's month
        q = q.assign(ref_end=pd.to_datetime([imm(p.year, p.month) for p in q["cm"]]))
        q = q.assign(ref_start=pd.to_datetime([imm((p - 3).year, (p - 3).month) for p in q["cm"]]))
        q = q[q["ref_start"] > d].head(4).reset_index(drop=True)
        for k, r in q.iterrows():
            real = sr3_realized(r["ref_start"], r["ref_end"], sofr)
            if not math.isfinite(real):
                continue
            g = 100 * ((100 - r["settle_px"]) - real)
            c = 100 * r["tick"] + 2.50 / 25.0
            w = window_of(r["ref_end"].to_period("M"))
            rows.append({"k": k + 1, "window": w, "gross_bp": g, "cost_bp": c, "net_bp": g - c,
                         "symbol": r["symbol"], "ref_end": r["ref_end"]})  # fmt: skip
    t = pd.DataFrame(rows)
    chk = []
    for _, f in fin.iterrows():
        p = pd.Period(pd.Timestamp(f["expiration"]), "M")
        real = sr3_realized(imm((p - 3).year, (p - 3).month), imm(p.year, p.month), sofr)
        if math.isfinite(real):
            chk.append(abs(100 * ((100 - f["settle_px"]) - real)))
    out: dict[str, object] = {
        "check_vs_final_settlements_bp": {
            "n": len(chk),
            "max_abs": float(max(chk)) if chk else None,
        }
    }
    for k in range(1, 5):
        x = t[(t["k"] == k) & (t["window"] == "validation")]
        out[f"k{k}"] = summary(x, 3 * k)
    return out


# ---------------------------------------------------------------- the study


def selfcheck(s: pd.DataFrame, dates: pd.Series, realized: pd.Series, nfp: pd.Series) -> dict:
    """Corrupt every settlement after an entry date: entry prices and H2 positions must not move."""
    ent = entry_quotes(s, dates)
    base = h2_positions(trades(ent, realized, N_PRIMARY), nfp).set_index("entry_month")
    ok_px, ok_pos = True, True
    for m in list(base.index)[60::15]:
        d = dates[m]
        bad = s.copy()
        bad.loc[bad["trade_date"] > d, "settle_px"] = 50.0
        e2 = entry_quotes(bad, dates[dates <= d])
        t2 = h2_positions(trades(e2, realized, N_PRIMARY), nfp).set_index("entry_month")
        ok_px &= bool(math.isclose(t2.loc[m, "settle_px"], base.loc[m, "settle_px"]))
        ok_pos &= bool(t2.loc[m, "position"] == base.loc[m, "position"])
    return {"entry_price_unchanged": ok_px, "h2_position_unchanged": ok_pos}


def main() -> int:  # noqa: PLR0915  (one study script; steps follow the docstring)
    """Run the whole study and write the outputs."""
    s = zq_table()
    dates = month_ends(s)
    realized = realized_effr()
    nfp = payroll_growth_bp()
    ent = entry_quotes(s, dates)
    res: dict[str, object] = {"study": "ZQ-1", "researcher": "claude"}

    fin = zq1.settle("ZQ")
    fin = fin[fin["is_final"]].copy()
    fin["cm"] = pd.to_datetime(fin["expiration"]).dt.to_period("M")
    diff = (100 * (fin["settle_px"] - (100 - fin["cm"].map(realized)))).abs()
    res["realized_check_vs_final_settlements_bp"] = {"n": int(diff.notna().sum()),
                                                     "max_abs": float(diff.max())}  # fmt: skip
    res["causal_selfcheck"] = selfcheck(s, dates, realized, nfp)

    # H1
    x = trades(ent, realized, N_PRIMARY)
    h1: dict[str, object] = {}
    h1["primary"] = {w: summary(x[x["window"] == w], N_PRIMARY) for w in WINDOWS}
    keyed = x.set_index(x["contract_month"].astype(str))
    h1["concentration"] = {
        w: concentration(keyed.loc[keyed["window"] == w, "net_bp"], N_PRIMARY) for w in WINDOWS
    }
    yrs = x["contract_month"].apply(lambda p: p.year)
    h1["by_year"] = {str(y): summary(g, N_PRIMARY) for y, g in x.groupby(yrs)}
    f1 = trades(ent, realized, 1).set_index("entry_month")["f_pct"]
    x["f1_pct"] = x["entry_month"].map(f1)
    x["zlb"] = x["f1_pct"] < 0.25
    h1["zlb_vs_not"] = {w: {"zlb": summary(x[(x["window"] == w) & x["zlb"]], N_PRIMARY),
                            "not_zlb": summary(x[(x["window"] == w) & ~x["zlb"]], N_PRIMARY)}
                        for w in WINDOWS}  # fmt: skip

    # secondary family (development) and conditioners
    fam = []
    for n in HORIZONS:
        t = trades(ent, realized, n)
        st = summary(t[t["window"] == "development"], n) | {"n": n}
        sv = summary(t[t["window"] == "validation"], n)
        st["validation_mean_net_bp"] = sv.get("mean_net_bp", math.nan)
        st["validation_nw_t"] = sv.get("nw_t", math.nan)
        fam.append(st)
    dev = x[x["window"] == "development"].copy()
    xs = x.set_index("entry_month")
    xs["nfp_bp"] = (xs.index - 1).map(nfp)
    conds = {
        "H-Z1_payrolls_below_median": 1 - expanding_median_flag(xs["nfp_bp"]),
        "H-Z2_futures_rate_above_median": expanding_median_flag(xs["f_pct"]),
        "H-Z3_curve_prices_hikes": (xs["f_pct"] - xs["f1_pct"] > 0).astype(float),
        "H-Z4_easing": (xs["f1_pct"] < xs["f1_pct"].shift(6)).astype(float).where(
            xs["f1_pct"].shift(6).notna()),
        "H-Z5_zlb": xs["zlb"].astype(float),
    }  # fmt: skip
    cond_res = {}
    for name, flag in conds.items():
        fl = flag.reindex(dev["entry_month"]).to_numpy()
        y = dev["net_bp"].to_numpy()
        b, t = nw_slope_t(y, fl, N_PRIMARY)
        on, off = y[fl == 1], y[fl == 0]
        cond_res[name] = {"n_true": int((fl == 1).sum()), "mean_true_bp": float(np.mean(on)),
                          "n_false": int((fl == 0).sum()), "mean_false_bp": float(np.mean(off)),
                          "diff_bp": b, "diff_nw_t": t}  # fmt: skip
    pv = [
        float(stats.norm.sf(f["nw_t"])) if math.isfinite(f.get("nw_t", math.nan)) else 1.0
        for f in fam
    ] + [
        float(2 * stats.norm.sf(abs(c["diff_nw_t"]))) if math.isfinite(c["diff_nw_t"]) else 1.0
        for c in cond_res.values()
    ]
    adj = holm(pv)
    for f, a in zip(fam, adj[: len(fam)], strict=True):
        f["holm_p"] = a
    for c, a in zip(cond_res.values(), adj[len(fam) :], strict=True):
        c["holm_p"] = a
    h1["secondary"] = fam
    h1["conditioners"] = cond_res
    best = max(fam, key=lambda f: f.get("sharpe_trade", -math.inf))
    tb = trades(ent, realized, int(best["n"]))
    nb = tb.loc[tb["window"] == "development", "net_bp"].to_numpy()
    srs = np.array([f.get("sharpe_trade", math.nan) for f in fam])
    h1["deflated_sharpe_best"] = {"n": best["n"], "dsr": deflated_sharpe(
        float(nb.mean() / nb.std(ddof=1)), len(nb), len(pv), float(stats.skew(nb)),
        float(stats.kurtosis(nb, fisher=False)), float(np.nanvar(srs, ddof=1)))}  # fmt: skip

    # robustness
    x15 = trades(ent, realized, N_PRIMARY, n_ticks=1.5)
    mid = s["trade_date"].drop_duplicates().sort_values()
    mid = mid[mid.dt.day <= 15].groupby(mid[mid.dt.day <= 15].dt.to_period("M")).max()
    xmid = trades(entry_quotes(s, mid), realized, N_PRIMARY)
    sub = x[x["window"] == "development"]
    h1["robustness"] = {
        "cost_1_5_ticks": {w: summary(x15[x15["window"] == w], N_PRIMARY) for w in WINDOWS},
        "entry_mid_month": {w: summary(xmid[xmid["window"] == w], N_PRIMARY) for w in WINDOWS},
        "dev_2010_2015": summary(sub[sub["contract_month"] <= pd.Period("2015-12", "M")], 6),
        "dev_2016_2018": summary(sub[sub["contract_month"] >= pd.Period("2016-01", "M")], 6),
    }
    p_dev, p_val = h1["primary"]["development"], h1["primary"]["validation"]  # type: ignore[index]
    post = h1["robustness"]["dev_2016_2018"]  # type: ignore[index]
    h1["kill_criteria"] = {
        "1_development": {"fires": bool(p_dev["mean_net_bp"] <= 0 or not p_dev["nw_t"] >= 1.0),
                          "evidence": f"mean {p_dev['mean_net_bp']:+.2f}, t {p_dev['nw_t']:.2f}"},
        "2_validation": {"fires": bool(p_val["mean_net_bp"] <= 0),
                         "evidence": f"mean {p_val['mean_net_bp']:+.2f}"},
        "3_outside_zlb": {"fires": bool(post["mean_net_bp"] <= 0),
                          "evidence": f"2016-2018 mean {post['mean_net_bp']:+.2f} "
                                      f"(n {post['n_trades']})"},
    }  # fmt: skip
    h1["eligible_for_holdout"] = not any(k["fires"] for k in h1["kill_criteria"].values())  # type: ignore[attr-defined]
    res["h1"] = h1

    # H2
    h2x = h2_positions(x, nfp)
    h2x2 = h2_positions(x, nfp, lag_months=2)
    h2: dict[str, object] = {}
    for w in WINDOWS:
        g = h2x[(h2x["window"] == w) & (h2x["position"] != 0)]
        st = summary(g.assign(net_bp=g["h2_net_bp"], gross_bp=g["h2_gross_bp"]), N_PRIMARY)
        st |= {"n_long": int((g["position"] > 0).sum()), "n_short": int((g["position"] < 0).sum())}
        h2[w] = st
        g2 = h2x2[(h2x2["window"] == w) & (h2x2["position"] != 0)]
        h2[f"{w}_payrolls_lag2"] = summary(
            g2.assign(net_bp=g2["h2_net_bp"], gross_bp=g2["h2_gross_bp"]), N_PRIMARY)  # fmt: skip
    h2["coefficients"] = {"through_2018_12": h2_coefs(x, nfp, pd.Period("2018-12", "M")),
                          "through_2022_12": h2_coefs(x, nfp, pd.Period("2022-12", "M")),
                          "order": ["const", "f_pct", "nfp_bp"]}  # fmt: skip
    d2, v2 = h2["development"], h2["validation"]
    kills2 = {}
    for name, w in (("1_development", d2), ("2_validation", v2)):
        m2 = float(w.get("mean_net_bp", math.nan))  # type: ignore[union-attr]
        kills2[name] = {"fires": bool(not m2 > 0),
                        "evidence": f"n {w.get('n_trades')}, mean {m2:+.2f}"}  # type: ignore[union-attr]  # fmt: skip
    h2["kill_criteria"] = kills2
    res["h2"] = h2
    res["sr3_validation"] = sr3_validation(dates)
    res["n_variants_evaluated"] = len(pv) + 1 + 4  # + H2 + 4 SR3 cells
    res["excluded_trades"] = []

    out = x[["entry_month", "contract_month", "window", "gross_bp", "cost_bp", "net_bp", "zlb"]]
    out = out.assign(entry_month=out["entry_month"].astype(str),
                     contract_month=out["contract_month"].astype(str),
                     h2_position=h2x["position"].to_numpy())  # fmt: skip
    out.to_csv(HERE / "trades_h1.csv", index=False, float_format="%.4f")
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({"check": res["realized_check_vs_final_settlements_bp"],
                      "selfcheck": res["causal_selfcheck"], "h1": h1["primary"],
                      "kills": h1["kill_criteria"], "h2": {w: h2[w] for w in WINDOWS},
                      "h2_kills": h2["kill_criteria"]}, indent=1, default=str))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
