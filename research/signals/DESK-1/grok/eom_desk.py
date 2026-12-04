"""EOM-1 at the desk cost. NEW is the declared list of 30 variants."""

from __future__ import annotations

import datetime as dt
from typing import Any

import numpy as np
import pandas as pd
from common import (
    DURATION,
    ROOTS,
    apply_holm_and_dsr,
    calendar_years,
    load_study,
    make_row,
    order_k,
    rt_bp,
    select,
    size_trade,
)

from ustalpha.config import CONFIG_DIR

YEARS = {
    "development": calendar_years("2010-06-07", "2018-12-31"),
    "validation": calendar_years("2019-01-01", "2022-06-30"),
}
NEW = (
    "ZN_3d_quarter",
    "ZN_3d_nonquarter",
    "ZN_3d_ex_fomc",
    "ZN_3d_fomc_only",
    "ZN_3d_trend_up",
    "ZN_3d_trend_down",
    "ZN_3d_prior_month_up",
    "ZN_3d_prior_month_down",
    "ZN_3d_ex_notice_months",
    "curve_ZN_short_ZT_3d",
    "curve_UB_short_ZF_3d",
    "curve_ZN_short_ZB_3d",
    "basket_all6_3d",
    "basket_ZF_ZN_3d",
    "ZN_3d_enter_12_exit_15",
    "ZN_3d_enter_15_exit_12",
    "ZN_3d_enter_15_exit_16",
    "ZN_3d_high_supply",
    "ZN_3d_low_supply",
    "ZF_3d_trend_up",
    "ZT_3d_ex_fomc",
    "UB_3d_trend_up",
    "ZN_5d_nonquarter",
    "ZN_3d_ex_payroll",
    "basket_ZF_ZN_ZB_3d",
    "ZN_ZF_both_prior_up",
    "curve_ZN_short_ZT_5d",
    "ZN_close_window_E",
    "ZN_3d_high_rv",
    "ZN_3d_low_rv",
)


def _score_pbps(  # noqa: PLR0917
    name: str,
    family: str,
    params: dict[str, Any],
    frame: pd.DataFrame,
    root: str,
    costs: dict[str, Any],
    k: float,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    """Long ``root``. ``frame`` has gross_pbps and window."""
    g = frame["gross_pbps"].to_numpy(dtype=float)
    gross_bp = g / DURATION[root]
    kk = order_k(costs[root], k)
    net = np.where(np.isfinite(g), gross_bp - rt_bp(costs[root], kk, 1), np.nan)
    window = frame["window"].to_numpy()
    return make_row(name, family, params, net, gross_bp, window, YEARS), net, window


def _score_ready(  # noqa: PLR0917
    name: str,
    family: str,
    params: dict[str, Any],
    gross_bp: np.ndarray,
    cost_bp: np.ndarray,
    window: np.ndarray,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    net = np.where(np.isfinite(gross_bp), gross_bp - cost_bp, np.nan)
    return make_row(name, family, params, net, gross_bp, window, YEARS), net, window


def _link(st: Any, px: Any, d_in: dt.date, d_out: dt.date, hm_in: str, hm_out: str) -> float:  # noqa: PLR0917
    iid = st.contract_for(px, d_in, d_out)
    if iid is None:
        return np.nan
    p0, _sym = px.at(d_in, int(iid), hm_in)
    p1, _ = px.at(d_out, int(iid), hm_out)
    if not (p0 > 0 and p1 > 0):
        return np.nan
    return float(1e4 * (p1 - p0) / p0)


def _supply(days: list[dt.date]) -> pd.DataFrame:
    """H-E1 supply flag: DV01-weighted issuance settling at month-end, known before entry."""
    auc = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auc = auc[(auc["inflation_index_security"] != "Yes") & (auc["floating_rate"] != "Yes")]
    auc["issue_date"] = pd.to_datetime(auc["issue_date"]).dt.date
    auc["auction_date"] = pd.to_datetime(auc["auction_date"]).dt.date
    term = auc["original_security_term"].fillna(auc["security_term"])
    years = term.str.extract(r"(\d+)-Year")[0].astype(float)
    amt = pd.to_numeric(auc["offering_amt"], errors="coerce")
    auc = auc[amt >= 1e9].copy()
    auc["weight"] = amt[amt >= 1e9].to_numpy() * years[amt >= 1e9].to_numpy()
    bdays = list(pd.bdate_range("2009-01-01", "2022-07-31").date)
    rows = []
    per = pd.Series([pd.Period(d, "M") for d in bdays])
    for month, grp in pd.Series(range(len(bdays))).groupby(per.to_numpy()):
        i_e = int(grp.max())
        if i_e + 1 >= len(bdays) or i_e < 5:
            continue
        lo, hi = bdays[i_e - 5], bdays[i_e + 1]
        known = (auc["auction_date"] <= hi) & (auc["issue_date"] >= lo) & (auc["issue_date"] <= hi)
        rows.append({"month": str(month), "supply": float(auc.loc[known, "weight"].sum())})
    sup = pd.DataFrame(rows)
    sup["above"] = sup["supply"] > sup["supply"].shift(1).rolling(12, min_periods=12).median()
    return sup


def _trend(links: np.ndarray, i_entry: int) -> float:
    """Sum of the 20 daily price-bps links ending at the entry index. All 20 must exist."""
    if i_entry < 20:
        return np.nan
    w = links[i_entry - 19 : i_entry + 1]
    if len(w) < 20 or not np.isfinite(w).all():
        return np.nan
    return float(w.sum())


def run(costs: dict[str, Any], depth: dict[str, dict[str, float]]) -> dict[str, Any]:  # noqa: PLR0912, PLR0915
    """Price the 70-cell family and the 30 declared variants."""
    if len(NEW) != 30:
        msg = "EOM new variants must be 30"
        raise RuntimeError(msg)
    st = load_study("eom1_claude_desk", "research/signals/EOM-1/claude/study.py")
    days = st.trading_days()
    months = st.month_table(days)
    ticks = st.tick_table()
    px = {r: st.Prices(r) for r in st.ROOTS}
    cache: dict[tuple[str, int, str], pd.DataFrame] = {}
    for root in st.ROOTS:
        for hold in st.HOLDS:
            for hm in st.CLOCKS:
                frame = st.month_rows(days, months, px[root], ticks, hold, hm)
                if root == "TN":
                    frame = frame[pd.to_datetime(frame["month_end"]).dt.date >= st.TN_FROM]
                cache[(root, hold, hm)] = frame.reset_index(drop=True)
    rows: list[dict[str, Any]] = []
    series: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for hold in st.HOLDS:
        for hm in st.CLOCKS:
            for root in (*st.ROOTS, "basket"):
                if root == "basket":
                    parts = [cache[(r, hold, hm)].set_index("month") for r in st.BASKET]
                    gross = sum(
                        p["gross_pbps"] / DURATION[r] for r, p in zip(st.BASKET, parts, strict=True)
                    ) / len(st.BASKET)
                    base = cache[("ZN", hold, hm)].set_index("month")[["window"]]
                    joined = base.join(gross.rename("gross_bp"), how="inner").dropna().reset_index()
                    cost = np.mean([rt_bp(costs[r], order_k(costs[r], 1.0), 1) for r in st.BASKET])
                    built, net, window = _score_ready(
                        f"basket_h{hold}_{hm}",
                        "preregistered",
                        {"contract": "basket", "hold_days": hold, "clock": hm},
                        joined["gross_bp"].to_numpy(float),
                        np.full(len(joined), cost),
                        joined["window"].to_numpy(),
                    )
                else:
                    built, net, window = _score_pbps(
                        f"{root}_h{hold}_{hm}",
                        "preregistered",
                        {"contract": root, "hold_days": hold, "clock": hm},
                        cache[(root, hold, hm)],
                        root,
                        costs,
                        1.0,
                    )
                rows.append(built)
                series[built["name"]] = (net, window)
    zn = cache[("ZN", 3, "15:00")].copy()
    zn["month_end_date"] = pd.to_datetime(zn["month_end"]).dt.date
    idx = {d: i for i, d in enumerate(days)}
    links = np.full(len(days), np.nan)
    for i in range(1, len(days)):
        links[i] = _link(st, px["ZT"], days[i - 1], days[i], "15:00", "15:00")
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv", dtype=str)
    fomc_days = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == "1", "date"]).dt.date)
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv", dtype=str)
    bls = set(pd.to_datetime(bls.loc[bls["event"].isin(["empsit", "cpi"]), "date"]).dt.date)
    sup = _supply(days)

    def flags(frame: pd.DataFrame, hold: int) -> pd.DataFrame:
        out = frame.copy()
        out["month_end_date"] = pd.to_datetime(out["month_end"]).dt.date
        i_end = out["month_end_date"].map(idx)
        i_in = i_end - hold
        trend = [_trend(links, int(i)) if pd.notna(i) else np.nan for i in i_in]
        out["trend"] = trend
        fomc_hit = []
        pay_hit = []
        for a, b in zip(i_in, i_end, strict=True):
            if pd.isna(a) or pd.isna(b):
                fomc_hit.append(False)
                pay_hit.append(False)
                continue
            span = days[int(a) + 1 : int(b) + 1]
            fomc_hit.append(any(d in fomc_days for d in span))
            pay_hit.append(any(d in bls for d in span))
        out["fomc"] = fomc_hit
        out["payroll"] = pay_hit
        out["quarter"] = pd.to_datetime(out["month_end"]).dt.month.isin([2, 5, 8, 11])
        out["notice"] = pd.to_datetime(out["month_end"]).dt.month.isin([2, 5, 8, 11])
        out["quarter_end"] = pd.to_datetime(out["month_end"]).dt.month.isin([3, 6, 9, 12])
        return out

    zf3 = flags(zn, 3)
    zf3 = zf3.merge(sup, on="month", how="left")
    zf3["prior"] = zf3["gross_pbps"].shift(1)
    # Realised vol of the 20 daily ZN links ending at entry, causal median.
    zn_links = np.full(len(days), np.nan)
    for i in range(1, len(days)):
        zn_links[i] = _link(st, px["ZN"], days[i - 1], days[i], "15:00", "15:00")
    rv = []
    for d in zf3["month_end_date"]:
        i_in = idx[d] - 3
        w = zn_links[i_in - 19 : i_in + 1]
        rv.append(float(np.nanstd(w, ddof=1)) if np.isfinite(w).sum() >= 20 else np.nan)
    zf3["rv"] = rv
    zf3["rv_med"] = pd.Series(rv).shift(1).expanding(min_periods=12).median().to_numpy()
    zf = flags(cache[("ZF", 3, "15:00")], 3)
    ub = flags(cache[("UB", 3, "15:00")], 3)
    zt = flags(cache[("ZT", 3, "15:00")], 3)
    zn5 = flags(cache[("ZN", 5, "15:00")], 5)

    def add_mask(name: str, frame: pd.DataFrame, mask: pd.Series, root: str) -> None:
        built, net, window = _score_pbps(
            name, "new", {"filter": name}, frame.loc[mask], root, costs, 1.0
        )
        rows.append(built)
        series[name] = (net, window)

    add_mask("ZN_3d_quarter", zf3, zf3["quarter_end"], "ZN")
    add_mask("ZN_3d_nonquarter", zf3, ~zf3["quarter_end"], "ZN")
    add_mask("ZN_3d_ex_fomc", zf3, ~zf3["fomc"], "ZN")
    add_mask("ZN_3d_fomc_only", zf3, zf3["fomc"], "ZN")
    add_mask("ZN_3d_trend_up", zf3, zf3["trend"] > 0, "ZN")
    add_mask("ZN_3d_trend_down", zf3, zf3["trend"] <= 0, "ZN")
    add_mask("ZN_3d_prior_month_up", zf3, zf3["prior"] > 0, "ZN")
    add_mask("ZN_3d_prior_month_down", zf3, zf3["prior"] <= 0, "ZN")
    add_mask("ZN_3d_ex_notice_months", zf3, ~zf3["notice"], "ZN")
    add_mask("ZN_3d_high_supply", zf3, zf3["above"].fillna(False), "ZN")
    add_mask("ZN_3d_low_supply", zf3, ~zf3["above"].fillna(False) & zf3["above"].notna(), "ZN")
    add_mask("ZF_3d_trend_up", zf, zf["trend"] > 0, "ZF")
    add_mask("ZT_3d_ex_fomc", zt, ~zt["fomc"], "ZT")
    add_mask("UB_3d_trend_up", ub, ub["trend"] > 0, "UB")
    add_mask("ZN_5d_nonquarter", zn5, ~zn5["quarter_end"], "ZN")
    add_mask("ZN_3d_ex_payroll", zf3, ~zf3["payroll"], "ZN")
    add_mask("ZN_3d_high_rv", zf3, zf3["rv"] > zf3["rv_med"], "ZN")
    add_mask("ZN_3d_low_rv", zf3, zf3["rv"] <= zf3["rv_med"], "ZN")
    _curves_and_clocks(st, px, days, months, cache, zf3, costs, rows, series)
    best = select(rows)
    wnet, wwin = series[best["name"]]
    multi = apply_holm_and_dsr(rows, wnet[wwin == "development"])
    primary = {}
    for k_req in (1.0, 10.0):
        built, _, _ = _score_pbps(f"primary_{k_req:g}", "primary", {}, zn, "ZN", costs, k_req)
        primary[f"{k_req:g}k"] = {
            "development": built["development"],
            "validation": built["validation"],
        }
    dev = zn["window"] == "development"
    root = str(best["params"].get("contract") or "ZN")
    if root not in costs:
        root = "ZN"
    cap = depth.get(root, {}).get("patient_cap_k")
    sizing = size_trade(
        costs[root],
        float(best["development"]["mean_gross_bp"]),
        float(best["development"]["sd_gross_bp"]),
        orders=2,
        trades_per_year=int(best["development"]["n"]) / YEARS["development"],
        depth_cap_k=float(cap) if cap and cap > 0 else None,
    )
    k_star = float(sizing["order_dv01_k"] or 0)
    if k_star > 0 and np.isfinite(best["validation"].get("mean_gross_bp", np.nan)):
        sizing["validation_usd_per_trade_at_development_size"] = costs[root].trade_pnl_usd(
            float(best["validation"]["mean_gross_bp"]), k_star, 2
        )
        n_val = int(best["validation"]["n"])
        per_trade = float(sizing["validation_usd_per_trade_at_development_size"])
        sizing["validation_usd_per_year_at_development_size"] = (
            per_trade * n_val / YEARS["validation"]
        )
    return {
        "signal": "EOM-1",
        "n_preregistered": sum(1 for r in rows if r["family"] == "preregistered"),
        "n_new": sum(1 for r in rows if r["family"] == "new"),
        "n_variants": len(rows),
        "declared_new": list(NEW),
        "reproduction_check_development_gross_pbps": float(zn.loc[dev, "gross_pbps"].mean()),
        "reproduction_check_development_n": int(dev.sum()),
        "primary": primary,
        "best": best,
        "multiple_testing": multi,
        "sizing": sizing,
        "variants": rows,
        "execution": "patient",
    }


def _curves_and_clocks(  # noqa: PLR0917
    st: Any,
    px: dict[str, Any],
    days: list[dt.date],
    months: pd.DataFrame,
    cache: dict[tuple[str, int, str], pd.DataFrame],
    zn: pd.DataFrame,
    costs: dict[str, Any],
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
) -> None:
    """Curve, basket and mixed-clock variants. Costs are the mean of the legs' round trips."""

    def curve(name: str, long: str, short: str, hold: int) -> None:
        a = cache[(long, hold, "15:00")].set_index("month")
        b = cache[(short, hold, "15:00")].set_index("month")
        j = a[["gross_pbps", "window"]].join(b["gross_pbps"].rename("g2"), how="inner").dropna()
        gross = 0.5 * (j["gross_pbps"] / DURATION[long] - j["g2"] / DURATION[short])
        cost = 0.5 * (rt_bp(costs[long], 1.0, 1) + rt_bp(costs[short], 1.0, 1))
        built, net, window = _score_ready(name, "new", {"filter": name}, gross.to_numpy(float),
                                          np.full(len(j), cost), j["window"].to_numpy())  # fmt: skip  # noqa: E501
        rows.append(built)
        series[name] = (net, window)

    curve("curve_ZN_short_ZT_3d", "ZN", "ZT", 3)
    curve("curve_UB_short_ZF_3d", "UB", "ZF", 3)
    curve("curve_ZN_short_ZB_3d", "ZN", "ZB", 3)
    curve("curve_ZN_short_ZT_5d", "ZN", "ZT", 5)

    def basket(name: str, roots: tuple[str, ...]) -> None:
        parts = [cache[(r, 3, "15:00")].set_index("month") for r in roots]
        gross = sum(p["gross_pbps"] / DURATION[r] for r, p in zip(roots, parts, strict=True)) / len(
            roots
        )
        base = parts[0][["window"]].join(gross.rename("gross_bp"), how="inner").dropna()
        cost = float(np.mean([rt_bp(costs[r], 1.0, 1) for r in roots]))
        built, net, window = _score_ready(name, "new", {"filter": name}, base["gross_bp"].to_numpy(float),  # noqa: E501
                                          np.full(len(base), cost), base["window"].to_numpy())  # fmt: skip  # noqa: E501
        rows.append(built)
        series[name] = (net, window)

    basket("basket_all6_3d", ROOTS)
    basket("basket_ZF_ZN_3d", ("ZF", "ZN"))
    basket("basket_ZF_ZN_ZB_3d", ("ZF", "ZN", "ZB"))
    both = cache[("ZN", 3, "15:00")].merge(
        cache[("ZF", 3, "15:00")][["month", "gross_pbps"]], on="month", suffixes=("", "_zf")
    )
    both["prior_zn"] = both["gross_pbps"].shift(1)
    both["prior_zf"] = both["gross_pbps_zf"].shift(1)
    keep = both[(both["prior_zn"] > 0) & (both["prior_zf"] > 0)]
    built, net, window = _score_pbps(
        "ZN_ZF_both_prior_up", "new", {"filter": "both_prior"}, keep, "ZN", costs, 1.0
    )
    rows.append(built)
    series["ZN_ZF_both_prior_up"] = (net, window)
    _clock_rows(st, px, days, months, costs, rows, series)


def _clock_rows(  # noqa: PLR0917
    st: Any,
    px: dict[str, Any],
    days: list[dt.date],
    months: pd.DataFrame,
    costs: dict[str, Any],
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
) -> None:
    """Mixed clocks and the month-end 15:00-16:00 window. All known before entry."""
    specs = {
        "ZN_3d_enter_12_exit_15": (3, "12:00", "15:00"),
        "ZN_3d_enter_15_exit_12": (3, "15:00", "12:00"),
        "ZN_3d_enter_15_exit_16": (3, "15:00", "16:00"),
    }
    pxzn = px["ZN"]
    for name, (hold, hm_in, hm_out) in specs.items():
        recs = []
        for _, m in months.iterrows():
            e = days[int(m["i_end"])]
            w = st.window_of(e)
            if w is None or int(m["i_end"]) - hold < 0:
                continue
            g = _link(st, pxzn, days[int(m["i_end"]) - hold], e, hm_in, hm_out)
            recs.append({"gross_pbps": g, "window": w})
        frame = pd.DataFrame(recs)
        built, net, window = _score_pbps(name, "new", {"filter": name}, frame, "ZN", costs, 1.0)
        rows.append(built)
        series[name] = (net, window)
    recs = []
    for _, m in months.iterrows():
        e = days[int(m["i_end"])]
        w = st.window_of(e)
        if w is None:
            continue
        g = _link(st, pxzn, e, e, "15:00", "16:00")
        recs.append({"gross_pbps": g, "window": w})
    frame = pd.DataFrame(recs)
    built, net, window = _score_pbps(
        "ZN_close_window_E", "new", {"filter": "close"}, frame, "ZN", costs, 1.0
    )
    rows.append(built)
    series["ZN_close_window_E"] = (net, window)
