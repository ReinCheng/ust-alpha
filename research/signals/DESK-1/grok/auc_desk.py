"""AUC-1 at the desk cost. The 30 new variants are the NEW tuple; it is not edited after a run."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from common import (
    DURATION,
    FACE,
    apply_holm_and_dsr,
    calendar_years,
    load_study,
    make_row,
    order_k,
    research_cost_pbps,
    rt_bp,
    select,
    size_trade,
)

from ustalpha.studies import auc1

YEARS = {
    "development": calendar_years("2010-06-07", "2018-12-31"),
    "validation": calendar_years("2019-01-01", "2024-07-31"),
}
# name, kind. Kinds are implemented in _variant and were listed before the run.
NEW: tuple[tuple[str, str], ...] = (
    ("ex_minutes", "ex_minutes"),
    ("ex_7y", "ex_7y"),
    ("y10_zn_both", "y10_zn_both"),
    ("y5_zf_both", "y5_zf_both"),
    ("y10_30_ub_both", "y10_30_ub_both"),
    ("ub_post_50", "ub_post_50"),
    ("post_60", "post_60"),
    ("post_30", "post_30"),
    ("pre_60", "pre_60"),
    ("y10_reopen_post30_zn", "y10_reopen_post30"),
    ("y10_new_post30_zn", "y10_new_post30"),
    ("post60_high_btc", "post60_high_btc"),
    ("post60_high_dealer", "post60_high_dealer"),
    ("post60_low_dealer", "post60_low_dealer"),
    ("curve_pre_zn_short_zf_long", "curve_pre"),
    ("ub_post60_on_10_or_30", "ub_post60_10_30"),
    ("include_2y3y_both", "include_2y3y"),
    ("basket_zn_ub_10y_both", "basket_10y"),
    ("post_start2_len30", "post_start2"),
    ("post_start15_len60", "post_start15"),
    ("reopen_only_both", "reopen_only"),
    ("new_only_both", "new_only"),
    ("quarter_only_both", "quarter"),
    ("nonquarter_both", "nonquarter"),
    ("y5_zf_post180", "y5_post180"),
    ("y10_zn_post180", "y10_post180"),
    ("long_end_20_30_both", "long_end"),
    ("post30_ex_minutes", "post30_ex_minutes"),
    ("fly_10y_post60", "fly"),
    ("y5_zf_post60_ex_minutes", "y5_post60_ex_min"),
)


def _leg_table(
    st: Any, root: str, days: pd.DataFrame, bars: pd.DataFrame, ticks: pd.DataFrame
) -> pd.DataFrame:
    """1-minute leg returns for every auction day. Same clocks as the 1-second study."""
    bars = bars.copy()
    bars["ts"] = pd.to_datetime(bars["ts"], utc=True)
    bars["session_date"] = pd.to_datetime(bars["session_date"]).dt.date
    grouped = {d: g.sort_values("ts") for d, g in bars.groupby("session_date", sort=False)}
    extra = [st.Leg(5, 55)]
    legs = list(st.ALL_LEGS) + extra
    rows = []
    for rec in days.itertuples(index=False):
        g = grouped.get(rec.auction_date)
        if g is None or g.empty or g["instrument_id"].nunique() != 1:  # noqa: PD101
            continue
        ts = st.ts_ns(g)
        op = g["open"].to_numpy(dtype=float)
        cl = g["close"].to_numpy(dtype=float)
        close_ns = int(pd.Timestamp(rec.close_utc).value)
        iid = int(g["instrument_id"].iloc[0])
        sym = str(g["symbol"].iloc[0])
        tick = st.tick_on(ticks, root, iid, sym, rec.auction_date)
        row: dict[str, object] = {"id": rec.key}
        for leg in legs:
            p_in, p_out = st.leg_prices_arr(ts, op, cl, close_ns, leg)
            tag = f"{leg.entry_min}_{leg.exit_min}"
            ok = p_in > 0 and p_out > 0
            row[f"r_{tag}"] = 1e4 * (p_out - p_in) / p_in if ok else np.nan
            row[f"c_{tag}"] = 0.0
            row[f"cres_{tag}"] = (
                research_cost_pbps(p_in, tick, FACE[root]) / DURATION[root] if ok else np.nan
            )
        rows.append(row)
    return pd.DataFrame(rows)


def _net_series(frame: pd.DataFrame, costs: dict[str, Any], k_req: float, trips: int) -> np.ndarray:
    """Desk-cost net yield bp. Each auction pays ``trips`` round trips on its own root.

    A package that already stored ``desk_cost_bp`` (per 1k DV01 at the 1k book) uses that
    at the 1k size. Larger books are single-root only.
    """
    gross = frame["gross_bp"].to_numpy(dtype=float)
    if "desk_cost_bp" in frame.columns and abs(k_req - 1.0) < 1e-9:
        cost = frame["desk_cost_bp"].to_numpy(dtype=float)
        return np.where(np.isfinite(gross) & np.isfinite(cost), gross - cost, np.nan)
    roots = frame["map_root"].to_numpy()
    out = np.full(len(frame), np.nan)
    for i, root in enumerate(roots):
        if not np.isfinite(gross[i]):
            continue
        k = order_k(costs[str(root)], k_req)
        out[i] = gross[i] - rt_bp(costs[str(root)], k, trips)
    return out


def _reopen(series: pd.Series) -> pd.Series:
    """True when the auction row is a reopening. Accepts bools and the calendar's text."""
    if series.dtype == bool:
        return series.fillna(False)
    return series.astype(str).str.lower().isin(["1", "1.0", "true", "yes"])


def _row_from(  # noqa: PLR0917
    name: str,
    family: str,
    params: dict[str, Any],
    frame: pd.DataFrame,
    costs: dict[str, Any],
    k_req: float,
    trips: int,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    net = _net_series(frame, costs, k_req, trips)
    gross = frame["gross_bp"].to_numpy(dtype=float)
    window = frame["window"].to_numpy()
    return make_row(name, family, params, net, gross, window, YEARS), net, window


def _with_btc(frame: pd.DataFrame) -> pd.DataFrame:
    """Bid-to-cover and its trailing 12-auction median, same tenor, earlier auctions only."""
    out = frame.sort_values("auction_date").copy()
    out["btc_med"] = out.groupby("tenor_years")["btc"].transform(
        lambda s: s.shift(1).rolling(12, min_periods=12).median()
    )
    out["dealer_med"] = out.groupby("tenor_years")["share_dealer"].transform(
        lambda s: s.shift(1).rolling(12, min_periods=12).median()
    )
    return out


def _variant(  # noqa: PLR0911, PLR0912, PLR0917
    kind: str,
    ev: pd.DataFrame,
    legs: dict[str, pd.DataFrame],
    st: Any,
    prim: pd.DataFrame,
    costs: dict[str, Any],
) -> pd.DataFrame:
    """The auction set for one declared variant. Gross is in yield bp before costs."""
    both = (st.PRIMARY_PRE, st.PRIMARY_POST)
    if kind == "ex_minutes":
        return prim[~prim["minutes_day"]].copy()
    if kind == "ex_7y":
        return prim[prim["tenor_years"] != 7].copy()
    if kind == "y10_zn_both":
        return st.assemble(ev, legs, {10: "ZN"}, pre=both[0], post=both[1])
    if kind == "y5_zf_both":
        return st.assemble(ev, legs, {5: "ZF"}, pre=both[0], post=both[1])
    if kind == "y10_30_ub_both":
        return st.assemble(ev, legs, {10: "UB", 30: "UB"}, pre=both[0], post=both[1])
    if kind == "ub_post_50":
        return st.assemble(ev, legs, {5: "UB", 10: "UB", 20: "UB", 30: "UB"},
                           pre=None, post=st.Leg(5, 55))  # fmt: skip
    if kind == "post_60":
        return st.assemble(ev, legs, st.PRIMARY_MAP, pre=None, post=st.post_leg(5, 60))
    if kind == "post_30":
        return st.assemble(ev, legs, st.PRIMARY_MAP, pre=None, post=st.post_leg(5, 30))
    if kind == "pre_60":
        return st.assemble(ev, legs, st.PRIMARY_MAP, pre=st.pre_leg(60), post=None)
    if kind == "y10_reopen_post30":
        x = st.assemble(ev, legs, {10: "ZN"}, pre=None, post=st.post_leg(5, 30))
        return x[_reopen(x["reopening"])]
    if kind == "y10_new_post30":
        x = st.assemble(ev, legs, {10: "ZN"}, pre=None, post=st.post_leg(5, 30))
        return x[~_reopen(x["reopening"])]
    if kind in ("post60_high_btc", "post60_high_dealer", "post60_low_dealer"):
        x = st.assemble(ev, legs, st.PRIMARY_MAP, pre=None, post=st.post_leg(5, 60))
        x = x.merge(ev[["key", "btc"]], on="key", how="left")
        x = _with_btc(x)
        if kind == "post60_high_btc":
            return x[x["btc"] >= x["btc_med"]]
        if kind == "post60_high_dealer":
            return x[x["share_dealer"] >= x["dealer_med"]]
        return x[x["share_dealer"] < x["dealer_med"]]
    if kind == "curve_pre":
        return _curve(ev, legs, st, costs)
    if kind == "ub_post60_10_30":
        return st.assemble(ev, legs, {10: "UB", 30: "UB"}, pre=None, post=st.post_leg(5, 60))
    if kind == "include_2y3y":
        amap = {2: "ZT", 3: "ZT", **st.PRIMARY_MAP}
        return st.assemble(ev, legs, amap, pre=both[0], post=both[1])
    if kind == "basket_10y":
        return _basket(ev, legs, st, costs)
    if kind == "post_start2":
        return st.assemble(ev, legs, st.PRIMARY_MAP, pre=None, post=st.post_leg(2, 30))
    if kind == "post_start15":
        return st.assemble(ev, legs, st.PRIMARY_MAP, pre=None, post=st.post_leg(15, 60))
    if kind == "reopen_only":
        return prim[_reopen(prim["reopening"])].copy()
    if kind == "new_only":
        return prim[~_reopen(prim["reopening"])].copy()
    if kind == "quarter":
        return prim[pd.to_datetime(prim["auction_date"]).dt.month.isin([3, 6, 9, 12])].copy()
    if kind == "nonquarter":
        return prim[~pd.to_datetime(prim["auction_date"]).dt.month.isin([3, 6, 9, 12])].copy()
    if kind == "y5_post180":
        return st.assemble(ev, legs, {5: "ZF"}, pre=None, post=st.post_leg(5, 180))
    if kind == "y10_post180":
        return st.assemble(ev, legs, {10: "ZN"}, pre=None, post=st.post_leg(5, 180))
    if kind == "long_end":
        return st.assemble(ev, legs, {20: "ZB", 30: "UB"}, pre=both[0], post=both[1])
    if kind == "post30_ex_minutes":
        x = st.assemble(ev, legs, st.PRIMARY_MAP, pre=None, post=st.post_leg(5, 30))
        return x[~x["minutes_day"]]
    if kind == "fly":
        return _fly(ev, legs, st, costs)
    if kind == "y5_post60_ex_min":
        x = st.assemble(ev, legs, {5: "ZF"}, pre=None, post=st.post_leg(5, 60))
        return x[~x["minutes_day"]]
    msg = kind
    raise ValueError(msg)


def _trips(kind: str) -> int:
    """Round trips. A both-leg auction is two; a single leg is one; a fly is one each."""
    one = {
        "ub_post_50",
        "post_60",
        "post_30",
        "pre_60",
        "y10_reopen_post30",
        "y10_new_post30",
        "post60_high_btc",
        "post60_high_dealer",
        "post60_low_dealer",
        "ub_post60_10_30",
        "post_start2",
        "post_start15",
        "y5_post180",
        "y10_post180",
        "post30_ex_minutes",
        "y5_post60_ex_min",
        "curve_pre",
        "fly",
    }
    return 1 if kind in one else 2


def _one_k(costs: dict[str, Any], root: str, trips: int) -> float:
    """Yield-bp cost of ``trips`` round trips at the 1k book, clipped to the fitted range."""
    return rt_bp(costs[root], order_k(costs[root], 1.0), trips)


def _curve(
    ev: pd.DataFrame, legs: dict[str, pd.DataFrame], st: Any, costs: dict[str, Any]
) -> pd.DataFrame:
    """10y days: short ZN, long ZF, over the 180-minute pre-leg. Per 1k DV01 deployed."""
    zn = st.assemble(ev, legs, {10: "ZN"}, pre=st.pre_leg(180), post=None)
    zf = st.assemble(ev, legs, {10: "ZF"}, pre=st.pre_leg(180), post=None)
    m = zn.merge(zf, on="auction_date", suffixes=("_zn", "_zf"))
    # Pre-leg assemble shorts the root. Short ZN is that gross; long ZF flips ZF's short.
    m["gross_bp"] = 0.5 * (m["gross_bp_zn"] - m["gross_bp_zf"])
    m["desk_cost_bp"] = 0.5 * (_one_k(costs, "ZN", 1) + _one_k(costs, "ZF", 1))
    m["map_root"] = "ZN"
    m["window"] = m["window_zn"]
    return m


def _basket(
    ev: pd.DataFrame, legs: dict[str, pd.DataFrame], st: Any, costs: dict[str, Any]
) -> pd.DataFrame:
    """10y auctions, both legs, equal DV01 on ZN and UB. Per 1k DV01 deployed."""
    zn = st.assemble(ev, legs, {10: "ZN"})
    ub = st.assemble(ev, legs, {10: "UB"})
    m = zn.merge(ub, on="auction_date", suffixes=("_zn", "_ub"))
    m["gross_bp"] = 0.5 * (m["gross_bp_zn"] + m["gross_bp_ub"])
    # Each leg is two round trips. Deployed DV01 is 2k, so the per-1k cost is the average.
    m["desk_cost_bp"] = 0.5 * (_one_k(costs, "ZN", 2) + _one_k(costs, "UB", 2))
    m["map_root"] = "ZN"
    m["window"] = m["window_zn"]
    return m


def _fly(
    ev: pd.DataFrame, legs: dict[str, pd.DataFrame], st: Any, costs: dict[str, Any]
) -> pd.DataFrame:
    """10y post 60 minutes: long ZN, short half ZF, short half UB.

    Reported per 1k of gross DV01 (the long 1k plus the two 0.5k shorts).
    """
    post = st.post_leg(5, 60)
    zn = st.assemble(ev, legs, {10: "ZN"}, pre=None, post=post)
    zf = st.assemble(ev, legs, {10: "ZF"}, pre=None, post=post)
    ub = st.assemble(ev, legs, {10: "UB"}, pre=None, post=post)[
        ["auction_date", "gross_bp"]
    ].rename(columns={"gross_bp": "gross_bp_ub"})
    m = zn.merge(zf, on="auction_date", suffixes=("_zn", "_zf")).merge(ub, on="auction_date")
    m["gross_bp"] = (m["gross_bp_zn"] - 0.5 * m["gross_bp_zf"] - 0.5 * m["gross_bp_ub"]) / 2.0
    m["desk_cost_bp"] = (
        _one_k(costs, "ZN", 1) + 0.5 * _one_k(costs, "ZF", 1) + 0.5 * _one_k(costs, "UB", 1)
    ) / 2.0
    m["map_root"] = "ZN"
    m["window"] = m["window_zn"]
    return m


def _hybrid(prim: pd.DataFrame, costs: dict[str, Any]) -> np.ndarray:
    """Pre-leg at the desk cost, post-leg at one tick plus USD 2.50."""
    gross = prim["gross_bp"].to_numpy(dtype=float)
    post_cost = (
        prim["cres_5_185"].to_numpy(dtype=float)
        if "cres_5_185" in prim
        else np.full(len(prim), np.nan)
    )
    out = np.full(len(prim), np.nan)
    for i, root in enumerate(prim["map_root"].to_numpy()):
        if not np.isfinite(gross[i]) or not np.isfinite(post_cost[i]):
            continue
        k = order_k(costs[str(root)], 1.0)
        out[i] = gross[i] - costs[str(root)].round_trip_bp(k) - float(post_cost[i])
    return out


def run(costs: dict[str, Any], depth: dict[str, dict[str, float]]) -> dict[str, Any]:  # noqa: PLR0912, PLR0915
    """Price the primary, the 224-cell family and the 30 new variants."""
    if len(NEW) != 30:
        msg = "AUC new variants must be 30"
        raise RuntimeError(msg)
    st = load_study("auc1_claude_desk", "research/signals/AUC-1/claude/study.py")
    ev = st.events()
    ev["btc"] = pd.to_numeric(ev["bid_to_cover_ratio"], errors="coerce")
    use = ev[ev["excluded"] == ""].copy()
    days = use[["key", "auction_date", "close_utc"]]
    ticks = st.tick_table()
    legs = {r: _leg_table(st, r, days, auc1.bars_1m(r), ticks) for r in st.ROOTS}
    prim = st.assemble(ev, legs, st.PRIMARY_MAP)
    dev = prim["window"] == "development"
    check = float(prim.loc[dev, "gross_bp"].mean())
    rows: list[dict[str, Any]] = []
    series: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    row, net, window = _row_from(
        "primary_both", "preregistered", {"map": "primary"}, prim, costs, 1.0, 2
    )
    rows.append(row)
    series[row["name"]] = (net, window)
    for tenor, root in st.SECONDARY_MAPS:
        for kind in ("pre", "post", "both"):
            for n in st.LENGTHS:
                starts: tuple[int | None, ...] = (None,) if kind == "pre" else st.FAMILY_STARTS
                for s in starts:
                    pre = st.pre_leg(n) if kind in ("pre", "both") else None
                    post = st.post_leg(s, n) if s is not None else None
                    x = st.assemble(ev, legs, {tenor: root}, pre=pre, post=post)
                    if (x["window"] == "development").sum() < 1:
                        x = x.iloc[0:0]
                    trips = 2 if kind == "both" else 1
                    name = f"cell_{tenor}y_{root}_{kind}_n{n}_s{s}"
                    built, net_c, win_c = _row_from(name, "preregistered", {
                        "tenor": tenor, "root": root, "leg": kind, "length_min": n, "post_start_min": s,  # noqa: E501
                    }, x, costs, 1.0, trips)  # fmt: skip
                    rows.append(built)
                    series[name] = (net_c, win_c)
    for uname, kind in NEW:
        frame = _variant(kind, ev, legs, st, prim, costs)
        built, net_c, win_c = _row_from(
            uname, "new", {"kind": kind}, frame, costs, 1.0, _trips(kind)
        )
        if len(frame) and frame["map_root"].nunique(dropna=True) == 1:  # noqa: PD101
            built["params"]["root"] = str(frame["map_root"].iloc[0])
        else:
            built["params"]["root"] = "ZN"
            built["params"]["package"] = True
        rows.append(built)
        series[uname] = (net_c, win_c)
    best = select(rows)
    wnet, wwin = series[best["name"]]
    multi = apply_holm_and_dsr(rows, wnet[wwin == "development"])
    primary = {}
    for k_req in (1.0, 10.0):
        built, _, _ = _row_from(f"primary_{k_req:g}", "primary", {}, prim, costs, k_req, 2)
        primary[f"{k_req:g}k"] = {
            "development": built["development"],
            "validation": built["validation"],
        }
    hybrid = _hybrid(prim, costs)
    hybrid_row = make_row("primary_hybrid", "stress", {}, hybrid, prim["gross_bp"].to_numpy(float),
                          prim["window"].to_numpy(), YEARS)  # fmt: skip
    dev_g = float(best["development"]["mean_gross_bp"])
    dev_sd = float(best["development"]["sd_gross_bp"])
    root = str(best["params"].get("root") or best["params"].get("map_root") or "ZN")
    if root not in costs:
        root = "ZN"
    kind = str(best["params"].get("kind") or best["params"].get("leg") or "")
    trips = _trips(kind) if kind in {k for _, k in NEW} else (1 if kind in ("pre", "post") else 2)
    cap = depth.get(root, {}).get("urgent_cap_k")
    sizing = size_trade(
        costs[root],
        dev_g,
        dev_sd,
        orders=2 * trips,
        trades_per_year=int(best["development"]["n"]) / YEARS["development"],
        depth_cap_k=float(cap) if cap and cap > 0 else None,
    )
    k_star = float(sizing["order_dv01_k"] or 0)
    if k_star > 0 and root in costs:
        val_g = best["validation"].get("mean_gross_bp")
        if val_g is not None and np.isfinite(val_g):
            sizing["validation_usd_per_trade_at_development_size"] = costs[root].trade_pnl_usd(
                float(val_g), k_star, 2 * trips
            )
            n_val = int(best["validation"]["n"])
            per_trade = float(sizing["validation_usd_per_trade_at_development_size"])
            sizing["validation_usd_per_year_at_development_size"] = (
                per_trade * n_val / YEARS["validation"]
            )
    return {
        "signal": "AUC-1",
        "n_preregistered": sum(1 for r in rows if r["family"] == "preregistered"),
        "n_new": 30,
        "n_variants": len(rows),
        "declared_new": [n for n, _ in NEW],
        "reproduction_check_development_gross_bp": check,
        "reproduction_check_development_n": int(dev.sum()),
        "primary": primary,
        "hybrid_pre_desk_post_tick": {
            "development": hybrid_row["development"],
            "validation": hybrid_row["validation"],
        },
        "best": best,
        "multiple_testing": multi,
        "sizing": sizing,
        "variants": rows,
        "execution": "mixed",
        "bar": "1-minute front-contract bars, same clocks as the pre-registration",
    }
