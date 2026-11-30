#!/usr/bin/env python3
"""EOM-1 study (Claude): the month-end duration bid in Treasury futures, per the pre-registration.

Usage: uv run --locked python research/signals/EOM-1/claude/study.py

Reads only the study extract (``ustalpha.studies.eom1``; nothing from 2022-07-01 on exists there)
and the public calendars in ``configs/``. Steps:
1. Trading calendar (regular CME sessions) and month ends E.
2. For each month and each root: the front contract of the entry session, its price at the clock
   (last 1-minute bar starting before 15:00 or 16:00 New York) on entry and exit days.
3. Primary trade (ZN, last 3 trading days, 15:00), costs (one tick + USD 2.50), statistics.
4. Placebo (other-days 3-day holds; first 3 days of the next month), daily profile.
5. Secondary family (70 cells), conditioners H-E1..H-E4, robustness, kill criteria.
Writes results.json, events_zn.csv (derived columns only) and figures (``figures.py``).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.studies import eom1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET = ("ZF", "ZN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
FEES_USD = 2.50
TN_FROM = dt.date(2016, 1, 12)
CLOCKS = ("15:00", "16:00")
HOLDS = (1, 2, 3, 4, 5)
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 6, 30)),
}


def nw_t(x: np.ndarray | pd.Series) -> float:
    """Newey-West t of the mean, Bartlett weights, lag floor(4 (T/100)^(2/9))."""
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
    """Development or validation by the month-end date, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


# ---------------------------------------------------------------- calendar and prices


def trading_days() -> list[dt.date]:
    """Regular CME sessions that trade to at least 13:00 New York on their own date, sorted.

    Deviation (clarifies the pre-registration): Globex trades a half session on US holidays
    (Memorial Day, Good Friday) that ends before 13:00 with no settlement; those are not bond
    market days, so they cannot be the month end. Early closes at 13:15 (Christmas Eve, the
    day after Thanksgiving) stay in.
    """
    s = eom1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "13:00")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def month_table(days: list[dt.date]) -> pd.DataFrame:
    """One row per calendar month: the index of its last trading day in ``days``."""
    idx = pd.Series(range(len(days)), index=pd.Index(days))
    per = pd.Series([pd.Period(d, "M") for d in days], index=idx.index)
    last = idx.groupby(per.to_numpy()).max()
    first = idx.groupby(per.to_numpy()).min()
    return pd.DataFrame(
        {"month": last.index, "i_end": last.to_numpy(), "i_first": first.to_numpy()}
    )


def clock_utc(d: dt.date, hm: str) -> pd.Timestamp:
    """``hm`` New York on ``d`` in UTC."""
    h, m = (int(x) for x in hm.split(":"))
    return pd.Timestamp(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY)).tz_convert("UTC")


class Prices:
    """Price at a clock for (session, contract) from one root's 1-minute bars."""

    def __init__(self, root: str) -> None:
        b = eom1.bars_1m(root).sort_values("ts")
        b["ts"] = pd.to_datetime(b["ts"], utc=True)
        b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
        self.root = root
        self.groups = {k: g for k, g in b.groupby(["session_date", "instrument_id"], sort=False)}
        r = pd.read_parquet(eom1.study_dir() / "rolls.parquet")
        r = r[r["root"] == root].copy()
        r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
        self.front = dict(zip(r["session_date"], r["front_id"], strict=True))
        self.second = dict(zip(r["session_date"], r["second_id"], strict=True))
        self.front_sym = {k[0]: str(g["symbol"].iloc[0]) for k, g in self.groups.items()
                          if self.front.get(k[0]) == k[1]}  # fmt: skip

    def at(self, d: dt.date, iid: int, hm: str) -> tuple[float, str | None]:
        """Close of the last bar starting before the clock (the day's last trade if earlier)."""
        g = self.groups.get((d, iid))
        if g is None or g.empty:
            return math.nan, None
        w = g[g["ts"] < clock_utc(d, hm)]
        if w.empty:
            return math.nan, None
        return float(w["close"].iloc[-1]), str(w["symbol"].iloc[-1])


def tick_table() -> pd.DataFrame:
    """Tick by (instrument_id, raw_symbol) with validity dates (CME reuses ids)."""
    i = pd.read_parquet(eom1.study_dir() / "instruments.parquet")
    i = i[i["root"].isin(ROOTS)][
        ["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"]
    ].copy()
    i["first_seen"] = pd.to_datetime(i["first_seen"]).dt.date
    i["last_seen"] = pd.to_datetime(i["last_seen"]).dt.date
    return i


def tick_on(ticks: pd.DataFrame, iid: int, sym: str, day: dt.date, root: str) -> float:
    """The contract's tick on ``day``."""
    m = ticks[(ticks["instrument_id"] == iid) & (ticks["raw_symbol"] == sym)]
    m = m[(m["first_seen"] <= day) & (m["last_seen"] >= day)]
    if len(m) and float(m["min_price_increment"].iloc[0]) > 0:
        return float(m["min_price_increment"].iloc[0])
    return {"ZT": 1 / 128, "ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}[
        root
    ]


MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}


def contract_for(px: Prices, d_in: dt.date, d_out: dt.date) -> int | None:
    """Front contract of the entry session, or the next one if its first notice day is in the hold.

    The first notice day is the last business day of the month before expiry.

    Deviation (clarifies the pre-registration): in February, May, August and November the
    month end is the expiring contract's first notice day; a long held there faces delivery.
    """
    iid = px.front.get(d_in)
    if iid is None or (isinstance(iid, float) and math.isnan(iid)):
        return None
    sym = px.front_sym.get(d_in, "")
    code = MONTH_CODE.get(sym[len(px.root) : len(px.root) + 1], 0)
    last_month_before_expiry = 12 if code == 1 else code - 1
    if code and d_out.month == last_month_before_expiry:
        nxt = px.second.get(d_in)
        if nxt is None or (isinstance(nxt, float) and math.isnan(nxt)):
            return None
        return int(nxt)
    return int(iid)


def hold(  # noqa: PLR0917  (a trade is read best positionally: book, ticks, in, out, clock)
    px: Prices, ticks: pd.DataFrame, d_in: dt.date, d_out: dt.date, hm: str, n_ticks: float = 1.0
) -> dict[str, float] | None:
    """Long from the clock on d_in to the clock on d_out (contract per ``contract_for``)."""
    iid = contract_for(px, d_in, d_out)
    if iid is None:
        return None
    p0, sym = px.at(d_in, iid, hm)
    p1, _ = px.at(d_out, iid, hm)
    if not (p0 > 0 and p1 > 0) or sym is None:
        return None
    tick = tick_on(ticks, iid, sym, d_in, px.root)
    cost = 1e4 * n_ticks * tick / p0 + 1e4 * FEES_USD / (p0 / 100 * FACE[px.root])
    r = 1e4 * (p1 - p0) / p0
    return {"gross_pbps": r, "cost_pbps": cost, "net_pbps": r - cost, "contract": sym}


# ---------------------------------------------------------------- statistics


def summary(x: pd.DataFrame, root: str | None = None) -> dict[str, float]:
    """Headline statistics of a per-month frame with gross_pbps, cost_pbps, net_pbps."""
    x = x.dropna(subset=["net_pbps"])
    n = len(x)
    if n == 0:
        return {"n_months": 0}
    d = DURATION.get(root or "", 1.0)
    net_bp = x["net_bp"] if "net_bp" in x else x["net_pbps"] / d
    sd = x["net_pbps"].std(ddof=1)
    return {
        "n_months": n,
        "mean_net_pbps": float(x["net_pbps"].mean()),
        "mean_net_bp": float(net_bp.mean()),
        "median_net_bp": float(net_bp.median()),
        "nw_t": nw_t(x["net_pbps"]),
        "hit_rate": float((x["net_pbps"] > 0).mean()),
        "sharpe_ann": float(x["net_pbps"].mean() / sd * math.sqrt(12)) if sd > 0 else math.nan,
        "sharpe_event": float(x["net_pbps"].mean() / sd) if sd > 0 else math.nan,
        "mean_gross_pbps": float(x["gross_pbps"].mean()),
        "gross_nw_t": nw_t(x["gross_pbps"]),
        "mean_cost_pbps": float(x["cost_pbps"].mean()),
    }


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


def deflated_sharpe(
    sr: float, n: int, n_trials: int, skew: float, kurt: float, *, var_trials: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio (per-observation Sharpe)."""
    emc = 0.5772156649
    z1 = stats.norm.ppf(1 - 1 / n_trials)
    z2 = stats.norm.ppf(1 - 1 / (n_trials * math.e))
    sr0 = math.sqrt(var_trials) * ((1 - emc) * z1 + emc * z2)
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def split(x: pd.DataFrame, mask: pd.Series, col: str = "net_pbps") -> dict[str, float]:
    """Means for mask True/False and the Welch t of the difference."""
    a, b = x.loc[mask, col].dropna(), x.loc[~mask, col].dropna()
    t = stats.ttest_ind(a, b, equal_var=False).statistic if len(a) > 2 and len(b) > 2 else math.nan
    return {"n_true": len(a), "mean_true": float(a.mean()), "t_true": nw_t(a),
            "n_false": len(b), "mean_false": float(b.mean()), "t_false": nw_t(b),
            "diff_welch_t": float(t)}  # fmt: skip


# ---------------------------------------------------------------- the study


def years_of(term: str) -> int:
    """'10-Year' -> 10; terms without whole years -> 0."""
    m = re.search(r"(\d+)-Year", term)
    return int(m.group(1)) if m else 0


def month_rows(  # noqa: PLR0917
    days: list[dt.date], months: pd.DataFrame, px: Prices, ticks: pd.DataFrame, t: int, hm: str,
    n_ticks: float = 1.0,
) -> pd.DataFrame:  # fmt: skip
    """Per month: long from the clock on E-t to the clock on E."""
    rows = []
    for _, m in months.iterrows():
        e = days[m["i_end"]]
        if m["i_end"] - t < 0 or window_of(e) is None:
            continue
        if m["month"] == pd.Period(days[-1], "M") and days[-1] != e:
            continue
        h = hold(px, ticks, days[m["i_end"] - t], e, hm, n_ticks)
        row = {"month": str(m["month"]), "month_end": e, "window": window_of(e)}
        rows.append({**row, **(h or {"net_pbps": math.nan, "gross_pbps": math.nan,
                                     "cost_pbps": math.nan, "contract": None})})  # fmt: skip
    return pd.DataFrame(rows)


def basket_rows(rows: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Equal-DV01 basket of ZF ZN ZB UB: mean of yield-equivalent gross, cost and net."""
    parts = []
    for r in BASKET:
        x = rows[r].set_index("month")[
            ["month_end", "window", "gross_pbps", "cost_pbps", "net_pbps"]
        ]
        y = x[["gross_pbps", "cost_pbps", "net_pbps"]] / DURATION[r]
        parts.append(y.add_suffix(f"_{r}"))
    j = pd.concat(parts, axis=1).dropna()
    base = rows["ZN"].set_index("month")[["month_end", "window"]]
    out = base.join(j, how="inner")
    for c in ("gross", "cost", "net"):
        out[f"{c}_pbps"] = out[[f"{c}_pbps_{r}" for r in BASKET]].mean(axis=1)
    out["net_bp"] = out["net_pbps"]  # already yield-equivalent
    return out.reset_index()


def main() -> int:  # noqa: PLR0912, PLR0915  (one study script; steps follow the docstring)
    """Run the whole study and write the outputs."""
    days = trading_days()
    months = month_table(days)
    ticks = tick_table()
    px = {r: Prices(r) for r in ROOTS}
    res: dict[str, object] = {}

    # causal self-check: corrupt bars after the entry minute; the entry price must not change
    m0 = months.iloc[20]
    d_in = days[m0["i_end"] - 3]
    iid = int(px["ZN"].front[d_in])
    p_in, _ = px["ZN"].at(d_in, iid, "15:00")
    g = px["ZN"].groups[(d_in, iid)].copy()
    g.loc[g["ts"] >= clock_utc(d_in, "15:00"), ["open", "high", "low", "close"]] *= 1.5
    saved = px["ZN"].groups[(d_in, iid)]
    px["ZN"].groups[(d_in, iid)] = g
    res["causal_selfcheck_passed"] = px["ZN"].at(d_in, iid, "15:00")[0] == p_in
    px["ZN"].groups[(d_in, iid)] = saved

    zn = month_rows(days, months, px["ZN"], ticks, 3, "15:00")
    zn["net_bp"] = zn["net_pbps"] / DURATION["ZN"]
    res["primary"] = {w: summary(zn[zn["window"] == w], "ZN") for w in WINDOWS}
    res["excluded_months"] = zn.loc[zn["net_pbps"].isna(), ["month", "window"]].to_dict("records")
    res["by_year"] = {
        str(y): summary(x, "ZN") for y, x in zn.groupby(pd.to_datetime(zn["month_end"]).dt.year)
    }

    # daily profile E-9 .. E+3 (15:00 to 15:00, front of the previous day)
    prof: dict[str, dict[str, float]] = {}
    for j in range(-9, 4):
        vals: dict[str, list[float]] = {w: [] for w in WINDOWS}
        for _, m in months.iterrows():
            e = days[m["i_end"]]
            w = window_of(e)
            k = m["i_end"] + j
            if w is None or k - 1 < 0 or k >= len(days) or window_of(days[k]) != w:
                continue  # round 2: never cross a window boundary
            h = hold(px["ZN"], ticks, days[k - 1], days[k], "15:00")
            if h is not None:
                vals[w].append(h["gross_pbps"])
        prof[f"E{j:+d}"] = {f"{w}_mean_pbps": float(np.mean(v)) for w, v in vals.items() if v} | {
            f"{w}_nw_t": nw_t(np.array(v)) for w, v in vals.items() if v
        }
    res["daily_profile"] = prof

    # placebo 1: 3-day holds ending on other days (6th trading day .. E-6), mean per month
    plc = []
    for _, m in months.iterrows():
        e = days[m["i_end"]]
        w = window_of(e)
        if w is None:
            continue
        ends = range(m["i_first"] + 5, m["i_end"] - 5)
        vals = [hold(px["ZN"], ticks, days[k - 3], days[k], "15:00") for k in ends if k - 3 >= 0]
        vals = [v["gross_pbps"] for v in vals if v is not None]
        if vals:
            plc.append({"month": str(m["month"]), "window": w, "gross_pbps": float(np.mean(vals))})
    plc_df = pd.DataFrame(plc)
    # placebo 2: first 3 trading days of the next month (E -> F3)
    nxt = []
    for _, m in months.iterrows():
        e = days[m["i_end"]]
        w = window_of(e)
        if w is None or m["i_end"] + 3 >= len(days) or window_of(days[m["i_end"] + 3]) != w:
            continue  # round 2: never cross a window boundary
        h = hold(px["ZN"], ticks, e, days[m["i_end"] + 3], "15:00")
        if h is not None:
            nxt.append({"window": w, **h})
    nxt_df = pd.DataFrame(nxt)
    res["placebo"] = {
        w: {
            "other_days_3d_mean_gross_pbps": float(
                plc_df.loc[plc_df["window"] == w, "gross_pbps"].mean()),
            "other_days_3d_nw_t": nw_t(plc_df.loc[plc_df["window"] == w, "gross_pbps"]),
            "first_3_days_next_month_mean_gross_pbps": float(
                nxt_df.loc[nxt_df["window"] == w, "gross_pbps"].mean()),
            "first_3_days_next_month_nw_t": nw_t(nxt_df.loc[nxt_df["window"] == w, "gross_pbps"]),
        }
        for w in WINDOWS
    }  # fmt: skip

    # secondary family: 7 contracts x 5 holds x 2 clocks (development)
    cache: dict[tuple[str, int, str], pd.DataFrame] = {}
    for r in ROOTS:
        for t in HOLDS:
            for hm in CLOCKS:
                x = month_rows(days, months, px[r], ticks, t, hm)
                if r == "TN":
                    x = x[pd.to_datetime(x["month_end"]).dt.date >= TN_FROM]
                cache[(r, t, hm)] = x
    fam = []
    for t in HOLDS:
        for hm in CLOCKS:
            for r in (*ROOTS, "basket"):
                if r == "basket":
                    x = basket_rows({b: cache[(b, t, hm)] for b in BASKET})
                    st = summary(x[x["window"] == "development"])
                else:
                    x = cache[(r, t, hm)]
                    st = summary(x[x["window"] == "development"], r)
                st.update({"contract": r, "hold_days": t, "clock": hm})
                fam.append(st)

    # conditioners (development, primary ZN)
    dev = zn[zn["window"] == "development"].copy()
    auc = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auc = auc[(auc["inflation_index_security"] != "Yes") & (auc["floating_rate"] != "Yes")]
    auc["issue_date"] = pd.to_datetime(auc["issue_date"]).dt.date
    term = auc["original_security_term"].fillna(auc["security_term"])
    auc["years"] = term.map(years_of)
    auc["dv01_weight"] = pd.to_numeric(auc["offering_amt"], errors="coerce") * auc["years"]
    idx = {d: i for i, d in enumerate(days)}
    auc["auction_date"] = pd.to_datetime(auc["auction_date"]).dt.date
    auc = auc[pd.to_numeric(auc["offering_amt"], errors="coerce") >= 1e9]
    bdays = list(pd.bdate_range("2009-01-01", "2022-07-31").date)  # warm-up calendar (H-E1 only)
    bper = pd.Series([pd.Period(d, "M") for d in bdays])
    supply = []
    for per, grp in pd.Series(range(len(bdays))).groupby(bper.to_numpy()):
        i_e = int(grp.max())
        if i_e + 1 >= len(bdays):
            continue
        lo, e_b, hi = bdays[i_e - 5], bdays[i_e], bdays[i_e + 1]
        known = auc["auction_date"] <= hi  # announced >= 4 business days before: public at E-3
        sel = known & (auc["issue_date"] >= lo) & (auc["issue_date"] <= hi)
        supply.append({"month": str(per), "supply": auc.loc[sel, "dv01_weight"].sum(), "e_b": e_b})
    sup = pd.DataFrame(supply)
    sup["above"] = sup["supply"] > sup["supply"].shift(1).rolling(12, min_periods=12).median()
    dev = dev.merge(sup, on="month", how="left")
    # realised volatility: 20 daily 15:00 returns ending at the entry day
    rv = []
    for _, row in dev.iterrows():
        i_e = idx[row["month_end"]]
        rets = []
        for k in range(i_e - 3 - 19, i_e - 3 + 1):
            if k - 1 < 0:
                continue
            h = hold(px["ZN"], ticks, days[k - 1], days[k], "15:00")
            if h is not None:
                rets.append(h["gross_pbps"])
        rv.append(float(np.std(rets, ddof=1)) if len(rets) > 5 else math.nan)
    dev["rv20"] = rv
    dev["rv_high"] = dev["rv20"] > dev["rv20"].shift(1).expanding(min_periods=12).median()
    dev["quarter_end"] = pd.to_datetime(dev["month_end"]).dt.month.isin([3, 6, 9, 12])
    # H-E4: 15:00 -> 16:00 on E versus the same window on other days of the month
    close_e, close_other = [], []
    for _, m in months.iterrows():
        e = days[m["i_end"]]
        if window_of(e) != "development":
            continue
        for k in range(m["i_first"], m["i_end"] + 1):
            d = days[k]
            iid = px["ZN"].front.get(d)
            if iid is None:
                continue
            a, _ = px["ZN"].at(d, int(iid), "15:00")
            b, _ = px["ZN"].at(d, int(iid), "16:00")
            if a > 0 and b > 0:
                (close_e if k == m["i_end"] else close_other).append(1e4 * (b - a) / a)
    ce, co = np.array(close_e), np.array(close_other)
    res["conditioners"] = {
        "H-E1_supply_above_trailing_median": split(dev, dev["above"].fillna(False).astype(bool)),
        "H-E2_quarter_end": split(dev, dev["quarter_end"]),
        "H-E3_high_realised_vol": split(dev, dev["rv_high"].fillna(False).astype(bool)),
        "H-E4_close_window_on_E_vs_other_days": {
            "E_mean_pbps": float(ce.mean()), "E_nw_t": nw_t(ce), "n_E": len(ce),
            "other_mean_pbps": float(co.mean()), "n_other": len(co),
            "diff_welch_t": float(stats.ttest_ind(ce, co, equal_var=False).statistic),
        },
    }  # fmt: skip

    tests = [(f["nw_t"], f) for f in fam]
    cond_t = [res["conditioners"][k]["diff_welch_t"] for k in res["conditioners"]]  # type: ignore[index]
    pv = [2 * stats.norm.sf(abs(t)) if np.isfinite(t) else 1.0 for t, _ in tests]
    pv += [2 * stats.norm.sf(abs(t)) if np.isfinite(t) else 1.0 for t in cond_t]
    adj = holm(pv)
    for (_, f), p in zip(tests, adj[: len(tests)], strict=True):
        f["holm_p"] = p
    res["conditioner_holm_p"] = adj[len(tests) :]
    res["secondary"] = fam
    res["n_variants_evaluated"] = len(fam) + 4
    best = max(fam, key=lambda f: f["nw_t"] if np.isfinite(f["nw_t"]) else -1e9)
    if best["contract"] == "basket":
        xb = basket_rows({b: cache[(b, best["hold_days"], best["clock"])] for b in BASKET})
    else:
        xb = cache[(best["contract"], best["hold_days"], best["clock"])]
    nb = xb.loc[xb["window"] == "development", "net_pbps"].dropna()
    srs = np.array([f["sharpe_event"] for f in fam], float)
    res["best_secondary"] = best
    res["deflated_sharpe_best"] = deflated_sharpe(
        float(nb.mean() / nb.std(ddof=1)), len(nb), len(fam) + 4, float(stats.skew(nb)),
        float(stats.kurtosis(nb, fisher=False)), var_trials=float(np.nanvar(srs, ddof=1)),
    )  # fmt: skip

    # robustness
    rob: dict[str, object] = {}
    zn15 = month_rows(days, months, px["ZN"], ticks, 3, "15:00", n_ticks=1.5)
    rob["cost_1_5_ticks"] = {w: summary(zn15[zn15["window"] == w], "ZN") for w in WINDOWS}
    y = pd.to_datetime(zn["month_end"]).dt.year
    rob["2010_2014_vs_2015_2018"] = {
        "2010-2014": summary(zn[y <= 2014], "ZN"),
        "2015-2018": summary(zn[(y >= 2015) & (y <= 2018)], "ZN"),
    }
    fnd = pd.to_datetime(zn["month_end"]).dt.month.isin([2, 5, 8, 11])
    rob["first_notice_months_vs_other"] = {
        w: split(x, fnd[x.index]) for w, x in zn.groupby("window")
    }
    f = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    stmt = set(pd.to_datetime(f.loc[f["kind"] != "minutes", "date"]).dt.date)
    ev = pd.concat([pd.read_csv(p) for p in sorted((CONFIG_DIR / "events").glob("*.csv"))])
    nfp = set(pd.to_datetime(ev.loc[ev["event"] == "empsit", "date"]).dt.date)
    hit = []
    for _, row in zn.iterrows():
        i_e = idx[row["month_end"]]
        inside = {days[k] for k in range(i_e - 2, i_e + 1)}
        hit.append(bool(inside & (stmt | nfp)))
    zn["macro_inside"] = hit
    rob["drop_fomc_or_payrolls_inside"] = {
        w: summary(x[~x["macro_inside"]], "ZN") for w, x in zn.groupby("window")
    }
    rob["primary_16_00_clock"] = {
        w: summary(cache[("ZN", 3, "16:00")].query("window == @w"), "ZN") for w in WINDOWS
    }
    rob["basket_3d_15_00"] = {
        w: summary(x)
        for w, x in basket_rows({b: cache[(b, 3, "15:00")] for b in BASKET}).groupby("window")
    }  # fmt: skip
    res["robustness"] = rob

    # round 2, part B: Claude's refinement (9 variants, development only, highest net t)
    variants = []
    for r in ("ZN", "ZF", "basket"):
        for t in (3, 4, 5):
            if r == "basket":
                x = basket_rows({b: cache[(b, t, "15:00")] for b in BASKET})
                st = {w: summary(x[x["window"] == w]) for w in WINDOWS}
            else:
                x = cache[(r, t, "15:00")]
                st = {w: summary(x[x["window"] == w], r) for w in WINDOWS}
            variants.append({"contract": r, "hold_days": t, "clock": "15:00", **st})
    pick = max(variants, key=lambda v: v["development"]["nw_t"])
    res["round2_refinement"] = {
        "spec": f"long {pick['contract']} from 15:00 New York on E-{pick['hold_days']} "
        "to 15:00 on E",
        "variants_searched": [
            {k: v[k] for k in ("contract", "hold_days", "clock")} for v in variants
        ],
        "n_variants_searched": len(variants),
        "selection_rule": "highest development net NW t",
        "development": pick["development"],
        "validation": pick["validation"],
        "all_variants": variants,
    }

    pdv, pvl = res["primary"]["development"], res["primary"]["validation"]  # type: ignore[index]
    pl = res["placebo"]["development"]  # type: ignore[index]
    res["kill_criteria"] = {
        "1_development": {"fires": bool(pdv["mean_net_pbps"] <= 0 or pdv["nw_t"] < 2),
                          "mean_net_pbps": pdv["mean_net_pbps"], "nw_t": pdv["nw_t"]},
        "2_validation": {"fires": bool(pvl["mean_net_pbps"] <= 0),
                         "mean_net_pbps": pvl["mean_net_pbps"]},
        "3_placebo": {"fires": bool(pl["other_days_3d_mean_gross_pbps"]
                                    >= 0.5 * pdv["mean_gross_pbps"]
                                    and pl["other_days_3d_nw_t"] >= 2),
                      "other_days_mean_gross_pbps": pl["other_days_3d_mean_gross_pbps"],
                      "other_days_t": pl["other_days_3d_nw_t"]},
    }  # fmt: skip

    keep = [
        "month",
        "month_end",
        "window",
        "contract",
        "gross_pbps",
        "cost_pbps",
        "net_pbps",
        "net_bp",
    ]
    zn[keep].to_csv(HERE / "events_zn.csv", index=False)
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    show = ("causal_selfcheck_passed", "primary", "placebo", "kill_criteria")
    print(json.dumps({k: res[k] for k in show}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
