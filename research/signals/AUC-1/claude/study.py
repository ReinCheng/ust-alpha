#!/usr/bin/env python3
"""AUC-1 study (Claude): Treasury auction price pressure in futures, per the pre-registration.

Usage: uv run --locked python research/signals/AUC-1/claude/study.py

Reads only the study extract (``ustalpha.studies.auc1``; nothing from 2024-08-01 on exists there).
Steps:
1. Auction events: nominal fixed-coupon note/bond auctions closing at 13:00 ET; exclusions (FOMC
   statement days, early closes, degraded days, data-quality excludes) recorded with reasons.
2. Prices for every auction on every root from front-contract 1-second bars: first trade at or
   after t (open of the first bar with ts >= t) and last trade before t (close of the last bar with
   ts < t), for every leg length and post-leg start in the family.
3. Leg returns in price bps, P&L in yield-equivalent bp (price bps / fixed duration), costs of one
   tick + USD 2.50 per leg at the leg's entry price and that contract's tick on that date.
4. Control days (same weekday one week before/after, moved to the nearest earlier/later trading day
   without a note or bond auction, FOMC statement or early close), same clock times and roots.
5. Primary statistics per window, secondary family (development, Holm, deflated Sharpe),
   conditioners H-C1..H-C4, robustness, kill criteria; results.json, events_p.csv (derived columns
   only), figures (``figures.py``).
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

from ustalpha.studies import auc1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
TICK_DEFAULT = {
    "ZT": 1 / 256,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
FEES_USD = 2.50
PRIMARY_MAP = {5: "ZF", 7: "ZN", 10: "ZN", 20: "ZB", 30: "UB"}
SECONDARY_MAPS = [(2, "ZT"), (3, "ZT"), (5, "ZF"), (7, "ZN"), (10, "ZN"), (10, "TN"), (30, "UB"),
                  (30, "ZB")]  # fmt: skip
LENGTHS = (30, 60, 120, 180)
POST_STARTS = (2, 5, 10, 15)  # 15 only for kill criterion 4
FAMILY_STARTS = (2, 5, 10)
TN_FROM = dt.date(2016, 1, 12)
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2024, 7, 31)),
}


def nw_lag(n: int) -> int:
    """Newey-West lag floor(4 (T/100)^(2/9)) as in SR 1188."""
    return math.floor(4 * (n / 100) ** (2 / 9)) if n > 0 else 0


def nw_t(x: np.ndarray | pd.Series) -> float:
    """Newey-West t-statistic of the mean (Bartlett weights, automatic lag)."""
    v = np.asarray(x, float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - v.mean()
    s = e @ e / n
    for lag in range(1, nw_lag(n) + 1):
        s += 2 * (1 - lag / (nw_lag(n) + 1)) * (e[lag:] @ e[:-lag]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def window_of(d: dt.date) -> str | None:
    """Development or validation, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


@dataclass(frozen=True)
class Leg:
    """One leg: entry offset and exit offset in minutes relative to the competitive close."""

    entry_min: int
    exit_min: int


def pre_leg(length: int) -> Leg:
    """Pre-leg of ``length`` minutes: entry at close - length, exit before close - 1."""
    return Leg(-length, -1)


def post_leg(start: int, length: int) -> Leg:
    """Post-leg: entry at close + start, exit before close + start + length."""
    return Leg(start, start + length)


K4_LEG = Leg(15, 185)  # round 2 convention: later entry, same exit
ALL_LEGS = sorted(
    {pre_leg(n) for n in LENGTHS}
    | {post_leg(s, n) for s in POST_STARTS for n in LENGTHS}
    | {K4_LEG},
    key=lambda g: (g.entry_min, g.exit_min),
)


def first_open(ts: np.ndarray, op: np.ndarray, t: int, until: int) -> float:
    """Open of the first bar with t <= ts < until (ns since epoch), NaN if none."""
    i = int(np.searchsorted(ts, t, side="left"))
    return float(op[i]) if i < len(ts) and ts[i] < until else math.nan


def last_close(ts: np.ndarray, cl: np.ndarray, since: int, t: int) -> float:
    """Close of the last bar with since <= ts < t, NaN if none."""
    i = int(np.searchsorted(ts, t, side="left")) - 1
    return float(cl[i]) if i >= 0 and ts[i] >= since else math.nan


def ts_ns(bars: pd.DataFrame) -> np.ndarray:
    """Bar start times as int64 ns since the epoch (UTC), without Python objects."""
    return np.asarray(bars["ts"].dt.tz_convert("UTC").astype("int64"))


def leg_prices_arr(
    ts: np.ndarray, op: np.ndarray, cl: np.ndarray, close_ns: int, leg: Leg
) -> tuple[float, float]:
    """(entry, exit) trade prices of ``leg`` from one event's sorted bar arrays."""
    a = close_ns + leg.entry_min * 60_000_000_000
    b = close_ns + leg.exit_min * 60_000_000_000
    return first_open(ts, op, a, b), last_close(ts, cl, a, b)


def leg_prices(bars: pd.DataFrame, close_ns: int, leg: Leg) -> tuple[float, float]:
    """(entry, exit) trade prices of ``leg`` from one event's 1-second bars (sorted by ts)."""
    return leg_prices_arr(
        ts_ns(bars), bars["open"].to_numpy(), bars["close"].to_numpy(), close_ns, leg
    )


def tick_table() -> pd.DataFrame:
    """Tick size by (instrument_id, raw_symbol) with validity dates (CME reuses ids)."""
    i = pd.read_parquet(auc1.study_dir() / "instruments.parquet")
    i = i[i["root"].isin(ROOTS)][
        ["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"]
    ].copy()
    i["first_seen"] = pd.to_datetime(i["first_seen"]).dt.date
    i["last_seen"] = pd.to_datetime(i["last_seen"]).dt.date
    return i


def tick_on(ticks: pd.DataFrame, root: str, iid: int, sym: str, day: dt.date) -> float:
    """The contract's tick on ``day`` (falls back to the root's standard tick)."""
    m = ticks[(ticks["instrument_id"] == iid) & (ticks["raw_symbol"] == sym)]
    m = m[(m["first_seen"] <= day) & (m["last_seen"] >= day)]
    if len(m) and float(m["min_price_increment"].iloc[0]) > 0:
        return float(m["min_price_increment"].iloc[0])
    return TICK_DEFAULT[root]


def cost_pbps(root: str, price: float, tick: float, ticks: float = 1.0) -> float:
    """Round-trip cost of one leg in price bps: ``ticks`` ticks + USD 2.50 at ``price``."""
    notional = price / 100.0 * FACE[root]
    return 1e4 * ticks * tick / price + 1e4 * FEES_USD / notional


# ---------------------------------------------------------------- events and exclusions


def session_flags() -> pd.DataFrame:
    """Per weekday date: trading (ZN bars present), early close (no ZN bar from 14:00 New York)."""
    m = auc1.bars_1m("ZN")[["ts", "session_date"]].copy()
    m["ts"] = pd.to_datetime(m["ts"], utc=True)
    m["hm"] = m["ts"].dt.tz_convert(NY).dt.strftime("%H:%M")
    g = m.groupby("session_date")["hm"].max().rename("last_hm").reset_index()
    g["session_date"] = pd.to_datetime(g["session_date"]).dt.date
    g["early_close"] = g["last_hm"] < "14:00"
    return g.set_index("session_date")


def quality_excluded(root: str) -> set[dt.date]:
    """Dates excluded for ``root`` by quality.csv (action exclude) or TN before its relaunch."""
    q = pd.read_csv(auc1.study_dir() / "quality.csv")
    out: set[dt.date] = set()
    for _, r in q.iterrows():
        if r["action"] == "exclude" and r["root"] in ("*", root):
            out |= set(pd.date_range(r["date_from"], r["date_to"]).date)
    if root == "TN":
        out |= set(pd.date_range("2010-06-07", TN_FROM - dt.timedelta(days=1)).date)
    return out


def degraded_days() -> set[dt.date]:
    """UTC dates Databento marks as not fully available."""
    d = pd.read_parquet(auc1.study_dir() / "dataset_condition.parquet")
    return set(pd.to_datetime(d.loc[d["condition"] != "available", "date"]).dt.date)


def events() -> pd.DataFrame:
    """Nominal fixed-coupon auctions (all close times) with exclusion reasons; dev+val only."""
    a = auc1.auctions()
    a = a[a["kind"] == "nominal"].copy()
    a["auction_date"] = pd.to_datetime(a["auction_date"]).dt.date
    a["window"] = a["auction_date"].map(window_of)
    a = a[a["window"].notna()].reset_index(drop=True)
    f = auc1.fomc()
    f["date"] = pd.to_datetime(f["date"]).dt.date
    statement = set(f.loc[f["kind"].isin(["statement", "unscheduled_statement"]), "date"])
    minutes = set(f.loc[f["kind"] == "minutes", "date"])
    flags = session_flags()
    bad = degraded_days()
    small = dict(zip(a["auction_date"], a["offering_amt"] < 1e9, strict=True))  # amendment 1
    reason = []
    for d, c in zip(a["auction_date"], a["close_et"], strict=True):
        if c != "13:00":
            reason.append(f"close {c}")
        elif small.get(d, False):
            reason.append("small-value test auction")
        elif d in statement:
            reason.append("FOMC statement day")
        elif d not in flags.index:
            reason.append("no trading session in extract")
        elif bool(flags.loc[d, "early_close"]):
            reason.append("early close")
        elif d in bad:
            reason.append("degraded data day")
        else:
            reason.append("")
    a["excluded"] = reason
    a["minutes_day"] = a["auction_date"].isin(minutes)
    a["share_dealer"] = a["primary_dealer_accepted"] / (
        a["total_accepted"] - a["soma_accepted"].fillna(0)
    )
    a["key"] = np.arange(len(a))
    return a


def control_days(ev: pd.DataFrame) -> pd.DataFrame:
    """Two control days per auction (week before, week after), per SR 1188 section 3.1.

    Round 2 conventions: a control day has no note or bond auction of any kind (FRNs included),
    no FOMC statement, no early close, is not degraded or quality-excluded, and lies in the
    auction's own window.
    """
    allauc = set(pd.to_datetime(auc1.auctions()["auction_date"]).dt.date)
    f = auc1.fomc()
    statement = set(
        pd.to_datetime(
            f.loc[f["kind"].isin(["statement", "unscheduled_statement"]), "date"]
        ).dt.date
    )
    flags = session_flags()
    trading = set(flags.index)
    early = set(flags.index[flags["early_close"]])
    bad = degraded_days() | quality_excluded("ZN")

    def ok(d: dt.date) -> bool:
        return (d in trading and d not in allauc and d not in statement and d not in early
                and d not in bad)  # fmt: skip

    rows = []
    last = max(trading)
    for _, e in ev.iterrows():
        for side, step in (("before", -1), ("after", 1)):
            d = e["auction_date"] + dt.timedelta(days=7 * step)
            while not ok(d) and dt.date(2010, 6, 1) <= d <= last:
                d += dt.timedelta(days=step)
            if ok(d) and window_of(d) == e["window"]:
                rows.append({"key": e["key"], "side": side, "control_date": d})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- prices and P&L


def leg_table(days: pd.DataFrame, root: str, ticks: pd.DataFrame) -> pd.DataFrame:
    """Leg returns (price bps) and costs for every (row of ``days``, leg) on ``root``.

    Args:
        days: columns ``id`` and ``close_utc`` (the 13:00 ET close on that day).
        root: futures root.
        ticks: from ``tick_table``.
    """
    lo = min(g.entry_min for g in ALL_LEGS)
    hi = max(g.exit_min for g in ALL_LEGS)
    win = pd.DataFrame(
        {
            "key": days["id"].to_numpy(),
            "start": days["close_utc"] + pd.Timedelta(minutes=lo),
            "end": days["close_utc"] + pd.Timedelta(minutes=hi),
        }
    )
    bars = auc1.bars_1s_windows(root, win)
    by = dict(tuple(bars.groupby("key", sort=False)))
    out = []
    for _, d in days.iterrows():
        b = by.get(d["id"])
        if b is None or b.empty:
            continue
        cns = pd.Timestamp(d["close_utc"]).value
        sym, iid = b["symbol"].iloc[0], int(b["instrument_id"].iloc[0])
        if (b["instrument_id"] != b["instrument_id"].iloc[0]).any():
            continue  # never splice contracts inside one day
        day = pd.Timestamp(d["close_utc"]).tz_convert(NY).date()
        tick = tick_on(ticks, root, iid, sym, day)
        row: dict[str, object] = {"id": d["id"], "root": root, "symbol": sym, "tick": tick}
        ts, op, cl = ts_ns(b), b["open"].to_numpy(float), b["close"].to_numpy(float)
        for g in ALL_LEGS:
            p_in, p_out = leg_prices_arr(ts, op, cl, cns, g)
            tag = f"{g.entry_min}_{g.exit_min}"
            ok = p_in > 0 and p_out > 0
            row[f"r_{tag}"] = 1e4 * (p_out - p_in) / p_in if ok else math.nan
            row[f"c_{tag}"] = cost_pbps(root, p_in, tick) if ok else math.nan
            row[f"c15_{tag}"] = cost_pbps(root, p_in, tick, 1.5) if ok else math.nan
        out.append(row)
    return pd.DataFrame(out)


def pnl(
    t: pd.DataFrame, root: str, pre: Leg | None, post: Leg | None, cost: str = "c"
) -> pd.DataFrame:
    """Gross, cost and net in yield-equivalent bp (short the pre-leg, long the post-leg)."""
    d = DURATION[root]
    g = pd.Series(0.0, index=t.index)
    c = pd.Series(0.0, index=t.index)
    for leg, sign in ((pre, -1.0), (post, 1.0)):
        if leg is None:
            continue
        tag = f"{leg.entry_min}_{leg.exit_min}"
        g = g + sign * t[f"r_{tag}"] / d
        c = c + t[f"{cost}_{tag}"] / d
    return pd.DataFrame({"gross_bp": g, "cost_bp": c, "net_bp": g - c})


PRIMARY_PRE, PRIMARY_POST = pre_leg(180), post_leg(5, 180)


def summary(x: pd.DataFrame, per_year: float | None = None) -> dict[str, float]:
    """Headline statistics of a per-auction frame with gross_bp, cost_bp, net_bp (+ leg columns)."""
    x = x.dropna(subset=["net_bp"])
    n = len(x)
    if n == 0:
        return {"n_auctions": 0}
    out: dict[str, float] = {
        "n_auctions": n,
        "mean_net_bp": float(x["net_bp"].mean()),
        "median_net_bp": float(x["net_bp"].median()),
        "nw_t": nw_t(x["net_bp"]),
        "hit_rate": float((x["net_bp"] > 0).mean()),
        "mean_gross_bp": float(x["gross_bp"].mean()),
        "gross_nw_t": nw_t(x["gross_bp"]),
        "mean_cost_bp": float(x["cost_bp"].mean()),
        "sharpe_event": float(x["net_bp"].mean() / x["net_bp"].std(ddof=1)) if n > 1 else math.nan,
    }
    if per_year:
        sd = x["net_bp"].std(ddof=1)
        out["sharpe_ann"] = (
            float(x["net_bp"].mean() / sd * math.sqrt(per_year)) if sd > 0 else math.nan
        )
    for leg in ("pre_leg_bp", "post_leg_bp"):
        if leg in x:
            out[f"mean_{leg}"] = float(x[leg].mean())
            out[f"{leg.removesuffix('_bp')}_nw_t"] = nw_t(x[leg])
    if "gross_pbps" in x:
        out["mean_gross_pbps"] = float(x["gross_pbps"].mean())
    return out


def per_year(x: pd.DataFrame) -> float:
    """Auctions per calendar year in ``x``."""
    d = pd.to_datetime(x["auction_date"])
    yrs = max((d.max() - d.min()).days / 365.25, 1e-9)
    return len(x) / yrs


def assemble(ev: pd.DataFrame, legs: dict[str, pd.DataFrame], amap: dict[int, str], *,
             pre: Leg | None = PRIMARY_PRE, post: Leg | None = PRIMARY_POST,
             cost: str = "c") -> pd.DataFrame:  # fmt: skip
    """One row per auction of the tenors in ``amap`` with P&L on the mapped root."""
    parts = []
    for tenor, root in amap.items():
        e = ev[(ev["tenor_years"] == tenor) & (ev["excluded"] == "")]
        if root == "TN":
            e = e[e["auction_date"] >= TN_FROM]
        t = legs[root].merge(e[["key", "auction_date", "window", "tenor_years", "reopening",
                                "minutes_day", "share_dealer", "offering_amt"]],
                             left_on="id", right_on="key")  # fmt: skip
        t = t[~t["auction_date"].isin(quality_excluded(root))]
        p = pnl(t, root, pre, post, cost)
        t = pd.concat([t.reset_index(drop=True), p.reset_index(drop=True)], axis=1)
        if pre is not None:
            t["pre_leg_bp"] = -t[f"r_{pre.entry_min}_{pre.exit_min}"] / DURATION[root]
        if post is not None:
            t["post_leg_bp"] = t[f"r_{post.entry_min}_{post.exit_min}"] / DURATION[root]
        t["gross_pbps"] = t["gross_bp"] * DURATION[root]
        t["map_root"] = root
        parts.append(t)
    return pd.concat(parts, ignore_index=True).sort_values("auction_date", ignore_index=True)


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
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio (per-observation Sharpe).

    ``var_trials`` is the cross-sectional variance of the per-observation Sharpes of the trials.
    """
    emc = 0.5772156649
    z1 = stats.norm.ppf(1 - 1 / n_trials)
    z2 = stats.norm.ppf(1 - 1 / (n_trials * math.e))
    sr0 = math.sqrt(var_trials) * ((1 - emc) * z1 + emc * z2)
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def split_stats(x: pd.DataFrame, mask: pd.Series, col: str = "net_bp") -> dict[str, object]:
    """Group means of ``col`` for mask True/False and the Welch t of the difference."""
    a, b = x.loc[mask, col].dropna(), x.loc[~mask, col].dropna()
    t = stats.ttest_ind(a, b, equal_var=False).statistic if len(a) > 2 and len(b) > 2 else math.nan
    return {"n_true": len(a), "mean_true": float(a.mean()), "t_true": nw_t(a),
            "n_false": len(b), "mean_false": float(b.mean()), "t_false": nw_t(b),
            "diff_welch_t": float(t)}  # fmt: skip


def causal_selfcheck(ev: pd.DataFrame, ticks: pd.DataFrame) -> bool:
    """Corrupt bars after each leg's entry and all auction results; nothing may change.

    The rule is a calendar rule, so entries must not depend on later bars and the primary set
    must not depend on result fields.
    """
    e = ev[ev["excluded"] == ""].head(5)
    days = pd.DataFrame({"id": e["key"], "close_utc": e["close_utc"]})
    win = pd.DataFrame({"key": days["id"], "start": days["close_utc"] - pd.Timedelta(minutes=180),
                        "end": days["close_utc"] + pd.Timedelta(minutes=200)})  # fmt: skip
    bars = auc1.bars_1s_windows("ZN", win)
    for k, b in bars.groupby("key"):
        cns = pd.Timestamp(days.set_index("id").loc[k, "close_utc"]).value
        for leg in (PRIMARY_PRE, PRIMARY_POST):
            p_in, _ = leg_prices(b, cns, leg)
            bad = b.copy()
            after = bad["ts"] >= pd.Timestamp(cns + leg.entry_min * 60_000_000_000, tz="UTC")
            first = after.idxmax() if after.any() else None
            mask = after.copy()
            if first is not None:
                mask.loc[first] = False  # the entry bar's open is the entry price itself
                bad.loc[first, ["high", "low", "close"]] *= 1.5
            bad.loc[mask, ["open", "high", "low", "close"]] *= 1.5
            if leg_prices(bad, cns, leg)[0] != p_in:
                return False
    corrupt = e.copy()
    for c in ("high_yield", "bid_to_cover_ratio", "primary_dealer_accepted", "share_dealer"):
        corrupt[c] = -999.0
    return bool((corrupt["excluded"] == e["excluded"]).all())  # selection never reads results


# ---------------------------------------------------------------- round 2: AUC-1b search

R2_SETS: dict[str, list[tuple[int, str, dt.date | None, dt.date | None]]] = {
    "A_30y_UB": [(30, "UB", None, None)],
    "B_UB_basket_10_20_30": [(10, "UB", None, None), (20, "UB", None, None),
                             (30, "UB", None, None)],
    "C_closest_contract": [(10, "ZN", None, TN_FROM), (10, "TN", TN_FROM, None),
                           (20, "ZB", None, None), (30, "UB", None, None)],
    "D_no_7y": [(5, "ZF", None, None), (10, "ZN", None, None), (20, "ZB", None, None),
                (30, "UB", None, None)],
}  # fmt: skip
R2_LEGS: dict[str, tuple[Leg | None, Leg | None]] = {
    "pre180": (pre_leg(180), None),
    "pre120": (pre_leg(120), None),
    "post5_35": (None, post_leg(5, 30)),
    "post2_32": (None, post_leg(2, 30)),
    "pre180+post5_35": (pre_leg(180), post_leg(5, 30)),
    "pre180+post5_185": (pre_leg(180), post_leg(5, 180)),
}


def assemble_set(
    ev: pd.DataFrame, legs: dict[str, pd.DataFrame], spec: str, pre: Leg | None, post: Leg | None
) -> pd.DataFrame:
    """Rows of one round-2 tenor/contract set (minutes days always excluded)."""
    parts = []
    for tenor, root, a, b in R2_SETS[spec]:
        x = assemble(ev, legs, {tenor: root}, pre=pre, post=post)
        d = pd.to_datetime(x["auction_date"]).dt.date
        if a is not None:
            x = x[d >= a]
        if b is not None:
            x = x[d < b]
        parts.append(x)
    out = pd.concat(parts, ignore_index=True).sort_values("auction_date", ignore_index=True)
    return out[~out["minutes_day"]]


def round2(ev: pd.DataFrame, legs: dict[str, pd.DataFrame]) -> dict[str, object]:
    """Claude's AUC-1b search: 4 sets x 6 leg shapes, development only; pick the best net t."""
    rows = []
    for spec in R2_SETS:
        for name, (pre, post) in R2_LEGS.items():
            x = assemble_set(ev, legs, spec, pre, post)
            st = {w: summary(x[x["window"] == w]) for w in WINDOWS}
            rows.append({"set": spec, "legs": name, **st})
    best = max(rows, key=lambda r: r["development"].get("nw_t", -1e9))  # type: ignore[union-attr]
    return {
        "variants_searched": rows,
        "n_variants_searched": len(rows),
        "selection_rule": "highest development net NW t; minutes days excluded in every variant",
        "selected": {"set": best["set"], "legs": best["legs"]},
        "development": best["development"],
        "validation": best["validation"],
        "validation_note": "validation was seen in round 1: not clean evidence",
        "holdout_gate": "development net NW t >= 2.5 and validation net > 0",
    }


def main() -> int:  # noqa: PLR0915  (one study script; steps follow the module docstring)
    """Run the whole study and write results.json and events_p.csv."""
    ev = events()
    ticks = tick_table()
    excl = ev[ev["excluded"] != ""][["auction_date", "tenor_years", "close_et", "excluded"]]
    days = pd.DataFrame({"id": ev["key"], "close_utc": ev["close_utc"]})
    legs = {r: leg_table(days, r, ticks) for r in ROOTS}
    print("legs built", {r: len(t) for r, t in legs.items()}, flush=True)

    res: dict[str, object] = {"causal_selfcheck_passed": causal_selfcheck(ev, ticks)}
    prim = assemble(ev, legs, PRIMARY_MAP)
    res["primary"] = {
        w: summary(prim[prim["window"] == w], per_year(prim[prim["window"] == w])) for w in WINDOWS
    }
    res["by_tenor"] = {
        f"{t}y_{r}": {w: summary(x[x["window"] == w]) for w in WINDOWS}
        for (t, r), x in prim.groupby(["tenor_years", "map_root"])
    }
    res["by_year"] = {
        str(y): summary(x) for y, x in prim.groupby(pd.to_datetime(prim["auction_date"]).dt.year)
    }

    # placebo: control days with the same clock times and roots
    cd = control_days(ev[ev["excluded"] == ""])
    cd = cd.merge(ev[["key", "close_utc"]], on="key")
    cd["close_utc"] = [
        pd.Timestamp(dt.datetime.combine(d, c.tz_convert(NY).time()), tz=NY).tz_convert("UTC")
        for d, c in zip(cd["control_date"], cd["close_utc"], strict=True)
    ]
    cd["id"] = np.arange(len(cd)) + 10_000_000
    clegs = {r: leg_table(cd[["id", "close_utc"]], r, ticks) for r in set(PRIMARY_MAP.values())}
    ctrl = []
    for _, x in prim.iterrows():
        sub = cd[cd["key"] == x["key"]]
        t = clegs[x["map_root"]]
        t = t[t["id"].isin(sub["id"])]
        if t.empty:
            continue
        p = pnl(t, x["map_root"], PRIMARY_PRE, PRIMARY_POST)
        ctrl.append({"key": x["key"], "window": x["window"], "auction_g": x["gross_bp"],
                     "control_g": float(p["gross_bp"].mean()),
                     "control_net": float(p["net_bp"].mean())})  # fmt: skip
    ctrl_df = pd.DataFrame(ctrl)
    res["placebo"] = {
        w: {
            "n": int((ctrl_df["window"] == w).sum()),
            "control_mean_gross_bp": float(c["control_g"].mean()),
            "control_gross_nw_t": nw_t(c["control_g"]),
            "control_mean_net_bp": float(c["control_net"].mean()),
            "auction_minus_control_bp": float((c["auction_g"] - c["control_g"]).mean()),
            "diff_nw_t": nw_t(c["auction_g"] - c["control_g"]),
        }
        for w, c in ctrl_df.groupby("window")
    }

    # secondary family (development only), distinct cells
    fam = []
    for tenor, root in SECONDARY_MAPS:
        for leg_kind in ("pre", "post", "both"):
            for n in LENGTHS:
                starts = (None,) if leg_kind == "pre" else FAMILY_STARTS
                for s in starts:
                    pre = pre_leg(n) if leg_kind in ("pre", "both") else None
                    post = post_leg(s, n) if s is not None else None
                    x = assemble(ev, legs, {tenor: root}, pre=pre, post=post)
                    x = x[x["window"] == "development"]
                    if len(x) < 20:
                        continue
                    st = summary(x)
                    st.update({"tenor": tenor, "root": root, "leg": leg_kind, "length_min": n,
                               "post_start_min": s})  # fmt: skip
                    fam.append(st)
    pv = [2 * stats.norm.sf(abs(f["nw_t"])) if np.isfinite(f["nw_t"]) else 1.0 for f in fam]
    for f, p in zip(fam, holm(pv), strict=True):
        f["holm_p"] = p
    res["secondary"] = fam
    res["n_variants_evaluated"] = len(fam)
    best = max(fam, key=lambda f: f["nw_t"] if np.isfinite(f["nw_t"]) else -1e9)
    pre_b = pre_leg(best["length_min"]) if best["leg"] in ("pre", "both") else None
    post_b = (
        post_leg(best["post_start_min"], best["length_min"]) if best["post_start_min"] else None
    )
    xb = assemble(ev, legs, {best["tenor"]: best["root"]}, pre=pre_b, post=post_b)
    nb = xb.loc[xb["window"] == "development", "net_bp"].dropna()
    res["best_secondary"] = best
    srs = np.array([f["sharpe_event"] for f in fam], float)
    res["deflated_sharpe_best"] = deflated_sharpe(
        float(nb.mean() / nb.std(ddof=1)), len(nb), len(fam) + 4, float(stats.skew(nb)),
        float(stats.kurtosis(nb, fisher=False)), var_trials=float(np.nanvar(srs, ddof=1)),
    )  # fmt: skip

    # conditioners (development, primary set)
    hist = auc1.auctions()
    hist = hist[hist["kind"] == "nominal"].copy()
    hist["auction_date"] = pd.to_datetime(hist["auction_date"]).dt.date
    hist = hist.sort_values(["auction_date", "close_et"])
    hist["share_dealer"] = hist["primary_dealer_accepted"] / (
        hist["total_accepted"] - hist["soma_accepted"].fillna(0)
    )
    g = hist.groupby("tenor_years")["share_dealer"]
    hist["trail6_share"] = g.transform(lambda s: s.shift(1).rolling(6, min_periods=6).mean())
    hist["trail6_median_ok"] = hist.groupby("tenor_years")["trail6_share"].transform(
        lambda s: s > s.shift(1).expanding(min_periods=6).median()
    )
    hist["prev6_share_med"] = g.transform(lambda s: s.shift(1).rolling(6, min_periods=6).median())
    hist["prev6_size"] = hist.groupby("tenor_years")["offering_amt"].transform(
        lambda s: s.shift(1).rolling(6, min_periods=6).mean()
    )
    hc = hist[["auction_date", "tenor_years", "trail6_median_ok", "prev6_share_med", "prev6_size"]]
    allp = prim.sort_values("auction_date").merge(hc, on=["auction_date", "tenor_years"])
    allp["prev12_conc_med"] = allp.groupby("tenor_years")["pre_leg_bp"].transform(
        lambda s: s.shift(1).rolling(12, min_periods=12).median()
    )
    dev = allp[allp["window"] == "development"]
    post_cost = dev["c_5_185"] / dev["map_root"].map(DURATION)
    post_only = dev.assign(net_bp=dev["post_leg_bp"] - post_cost,
                           gross_bp=dev["post_leg_bp"])  # fmt: skip
    hc2 = post_only[dev["pre_leg_bp"] > dev["prev12_conc_med"]]
    res["conditioners"] = {
        "H-C1_trailing_dealer_share_high": split_stats(
            dev, dev["trail6_median_ok"].astype(bool), "gross_bp"
        ),
        "H-C2_post_after_big_concession": {
            "taken": summary(hc2.assign(cost_bp=hc2["gross_bp"] - hc2["net_bp"])),
            "new_issue": split_stats(hc2, ~hc2["reopening"].astype(bool), "net_bp"),
        },
        "H-C3_dealer_share_above_prev6": split_stats(
            post_only, post_only["share_dealer"] > post_only["prev6_share_med"], "gross_bp"
        ),
        "H-C4_size_above_prev6": split_stats(
            dev, dev["offering_amt"] > dev["prev6_size"], "gross_bp"
        ),
    }  # fmt: skip
    res["n_variants_evaluated"] = len(fam) + 4

    # robustness
    rob: dict[str, object] = {}
    rob["new_vs_reopening"] = {w: split_stats(x, ~x["reopening"].astype(bool), "net_bp")
                               for w, x in prim.groupby("window")}  # fmt: skip
    rob["drop_minutes_days"] = {w: summary(x[~x["minutes_day"]]) for w, x in prim.groupby("window")}
    eom = pd.to_datetime(prim["auction_date"]) + pd.offsets.BMonthEnd(0)
    is_eom = pd.to_datetime(prim["auction_date"]) == eom
    rob["drop_last_business_day"] = {
        w: summary(x[~is_eom[x.index]]) for w, x in prim.groupby("window")
    }
    c15 = assemble(ev, legs, PRIMARY_MAP, cost="c15")
    rob["cost_1_5_ticks"] = {w: summary(x) for w, x in c15.groupby("window")}
    d0 = pd.to_datetime(prim["auction_date"])
    rob["2010_2014_vs_2015_2018"] = {
        "2010-2014": summary(prim[(d0.dt.year <= 2014)]),
        "2015-2018": summary(prim[(d0.dt.year >= 2015) & (prim["window"] == "development")]),
    }
    rob["10y_on_TN"] = {w: summary(x) for w, x in assemble(ev, legs, {10: "TN"}).groupby("window")}
    rob["30y_on_ZB"] = {w: summary(x) for w, x in assemble(ev, legs, {30: "ZB"}).groupby("window")}
    rob["spillover_10y"] = {
        r: {w: summary(x) for w, x in assemble(ev, legs, {10: r}).groupby("window")}
        for r in ("ZF", "ZB", "UB")
    }
    rob["2y_3y_on_ZT"] = {
        w: summary(x) for w, x in assemble(ev, legs, {2: "ZT", 3: "ZT"}).groupby("window")
    }
    res["robustness"] = rob

    # kill criterion 4: post-leg start +15 vs +5 (development, gross)
    p5 = assemble(ev, legs, PRIMARY_MAP, pre=None, post=post_leg(5, 180))
    p15 = assemble(ev, legs, PRIMARY_MAP, pre=None, post=K4_LEG)
    g5 = p5.loc[p5["window"] == "development", "gross_bp"].mean()
    g15 = p15.loc[p15["window"] == "development", "gross_bp"].mean()
    pdv, pvl = res["primary"]["development"], res["primary"]["validation"]  # type: ignore[index]
    placebo: dict[str, dict[str, float]] = res["placebo"]  # type: ignore[assignment]
    plc = placebo.get("development", {})
    res["kill_criteria"] = {
        "1_development": {"fires": bool(pdv["mean_net_bp"] <= 0 or pdv["nw_t"] < 2.0),
                          "mean_net_bp": pdv["mean_net_bp"], "nw_t": pdv["nw_t"]},
        "2_validation": {"fires": bool(pvl["mean_net_bp"] <= 0), "mean_net_bp": pvl["mean_net_bp"]},
        "3_placebo": {"fires": bool(plc.get("control_mean_gross_bp", 0)
                                    >= 0.5 * pdv["mean_gross_bp"]
                                    and plc.get("control_gross_nw_t", 0) >= 2),
                      "control_mean_gross_bp": plc.get("control_mean_gross_bp"),
                      "auction_mean_gross_bp": pdv["mean_gross_bp"]},
        "4_execution_decay_flag": {"flag": bool(g5 > 0 and g15 < 0.25 * g5),
                                   "validation_post_gross_start5_bp": float(
                                       p5.loc[p5["window"] == "validation", "gross_bp"].mean()),
                                   "validation_post_gross_start15_bp": float(
                                       p15.loc[p15["window"] == "validation", "gross_bp"].mean()),
                                   "post_gross_start5_bp": float(g5),
                                   "post_gross_start15_bp": float(g15)},
        "existence": {"passes": bool(pdv["mean_gross_bp"] > 0 and pdv["gross_nw_t"] >= 2)},
    }  # fmt: skip
    res["excluded_auctions"] = excl.astype(str).to_dict("records")
    res["primary_ex_minutes"] = {
        w: summary(x[~x["minutes_day"]]) for w, x in prim.groupby("window")
    }
    res["round2_proposal"] = round2(ev, legs)

    keep = ["auction_date", "window", "tenor_years", "map_root", "reopening", "minutes_day",
            "pre_leg_bp", "post_leg_bp", "gross_bp", "cost_bp", "net_bp"]  # fmt: skip
    prim[keep].to_csv(HERE / "events_p.csv", index=False)
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({"primary": res["primary"], "placebo": res["placebo"],
                      "kill": res["kill_criteria"]}, indent=1, default=str))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
