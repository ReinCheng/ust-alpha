"""FOMC-1 at the desk cost.

The 30 names in ``NEW`` were fixed before any P&L was computed. H1 is 7 contracts times 5
windows (35). H2 is 5 roots times 3 rules times 3 exits (45) plus two ZN lookbacks (47).
The four H-F conditioners are contrasts and are not extra trades.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any

import numpy as np
import pandas as pd
from common import (
    DURATION,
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
    "validation": calendar_years("2019-01-01", "2022-12-31"),
}
NEW = (
    "ZN_trend_up",
    "ZN_trend_down",
    "ZN_ex_payroll_cpi",
    "ZN_ex_month_end",
    "ZN_month_end_only",
    "ZN_sep_only",
    "ZN_no_sep",
    "ZN_press_conference",
    "ZN_day_Tm1",
    "ZN_day_Tp1",
    "basket_trend_up",
    "ZN_trend_up_ex_month_end",
    "ZN_trend_up_ex_payroll",
    "curve_ZN_long_ZT_short",
    "curve_ZN_long_ZT_short_trend_up",
    "ZN_clock_16",
    "ZN_enter_12_exit_15",
    "ZN_fade_primary",
    "basket_all6",
    "ZF_trend_up",
    "UB_trend_up",
    "ZN_trend_up_window_Tm1_T",
    "ZN_trend_up_window_T_Tp1",
    "ZN_prev_meeting_up",
    "ZN_prev_meeting_down",
    "curve_ZT_long_ZN_short",
    "ZN_exit_before_statement",
    "ZN_post_statement",
    "ZN_flat_across_statement",
    "ZN_trend_up_clock_16",
)
BASKET = ("ZF", "ZN", "ZB", "UB")
PRIMARY = "T-1..T+1"


def _as_date(value: object) -> dt.date | None:
    """A calendar date, or None."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    try:
        return pd.Timestamp(value).date()  # type: ignore[arg-type]
    except ValueError, TypeError:
        return None


def _trend(links: np.ndarray, i_entry: int | None) -> float:
    """Sum of the 20 one-day ZT price-bps links ending at the entry index."""
    if i_entry is None or i_entry < 20:
        return math.nan
    window = links[i_entry - 19 : i_entry + 1]
    if len(window) < 20 or not np.isfinite(window).all():
        return math.nan
    return float(window.sum())


def _zt_links(st: Any, px: Any, ticks: pd.DataFrame, days: list[dt.date]) -> np.ndarray:
    """One-day 15:00 ZT price bps. ``links[i]`` is the return that ends on ``days[i]``."""
    out = np.full(len(days), np.nan)
    for i in range(len(days) - 1):
        held = st.hold(px, ticks, days, days[i], days[i + 1])
        if held is not None:
            out[i + 1] = float(held["gross_pbps"])
    return out


def _hm_ok(hm: str | None) -> bool:
    """True for a same-day HH:MM clock."""
    if not isinstance(hm, str) or ":" not in hm:
        return False
    hour, minute = hm.split(":", 1)
    if not (hour.isdigit() and minute.isdigit()):
        return False
    return int(hour) < 24 and int(minute) < 60


def _mins(hm: str) -> int:
    """Minutes since midnight."""
    hour, minute = hm.split(":")
    return int(hour) * 60 + int(minute)


def _attach(
    frame: pd.DataFrame, links: np.ndarray, idx: dict[dt.date, int], bls: set[int]
) -> pd.DataFrame:
    """Trend at the entry day, and whether payroll or CPI falls inside the hold."""
    out = frame.copy()
    trend: list[float] = []
    payroll: list[bool] = []
    for entry, exit_ in zip(out["entry_day"], out["exit_day"], strict=True):
        i_in = idx.get(d) if (d := _as_date(entry)) is not None else None
        i_out = idx.get(d2) if (d2 := _as_date(exit_)) is not None else None
        trend.append(_trend(links, i_in))
        if i_in is None or i_out is None:
            payroll.append(False)
        else:
            payroll.append(bool(set(range(i_in + 1, i_out + 1)) & bls))
    out["trend"] = trend
    out["payroll"] = payroll
    return out


def _add_px(  # noqa: PLR0917
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
    name: str,
    family: str,
    params: dict[str, Any],
    gross_pbps: np.ndarray,
    window: np.ndarray,
    root: str,
    costs: dict[str, Any],
    *,
    trips: int = 1,
    k_req: float = 1.0,
) -> np.ndarray:
    """Score a long outright. ``gross_pbps`` is signed price bps; flats are already NaN."""
    gross = np.asarray(gross_pbps, dtype=float) / DURATION[root]
    k = order_k(costs[root], k_req)
    net = np.where(np.isfinite(gross), gross - rt_bp(costs[root], k, trips), np.nan)
    win = np.asarray(window)
    rows.append(
        make_row(
            name, family, params | {"root": root, "round_trips": trips}, net, gross, win, YEARS
        )
    )
    series[name] = (net, win)
    return net


def _add_bp(  # noqa: PLR0917
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
    name: str,
    family: str,
    params: dict[str, Any],
    gross_bp: np.ndarray,
    cost_bp: np.ndarray,
    window: np.ndarray,
) -> None:
    """Score a package whose yield-bp gross and cost are already per 1k DV01."""
    gross = np.asarray(gross_bp, dtype=float)
    cost = np.asarray(cost_bp, dtype=float)
    net = np.where(np.isfinite(gross) & np.isfinite(cost), gross - cost, np.nan)
    win = np.asarray(window)
    rows.append(make_row(name, family, params, net, gross, win, YEARS))
    series[name] = (net, win)


def _package(
    cache: dict[tuple[str, str], pd.DataFrame], window_name: str, roots: tuple[str, ...]
) -> tuple[np.ndarray, np.ndarray]:
    """Equal-DV01 yield-bp gross. A meeting counts only when every leg is priced."""
    base = cache[("ZN", window_name)][["date", "window"]]
    merged = base
    for root in roots:
        leg = cache[(root, window_name)][["date", "gross_pbps"]].rename(
            columns={"gross_pbps": root}
        )
        merged = merged.merge(leg, on="date", how="inner")
    merged = merged.dropna()
    gross = sum(merged[root] / DURATION[root] for root in roots) / len(roots)
    return gross.to_numpy(dtype=float), merged["window"].to_numpy()


def _curve(
    cache: dict[tuple[str, str], pd.DataFrame],
    long: str,
    short: str,
    window_name: str,
    costs: dict[str, Any],
) -> pd.DataFrame:
    """Long one root and short the other, per 1k DV01 deployed, one round trip each."""
    left = cache[(long, window_name)][["date", "gross_pbps", "window"]]
    right = cache[(short, window_name)][["date", "gross_pbps"]].rename(columns={"gross_pbps": "g2"})
    merged = left.merge(right, on="date", how="inner").dropna()
    merged["gross_bp"] = 0.5 * (
        merged["gross_pbps"] / DURATION[long] - merged["g2"] / DURATION[short]
    )
    cost = 0.5 * (
        rt_bp(costs[long], order_k(costs[long], 1.0), 1)
        + rt_bp(costs[short], order_k(costs[short], 1.0), 1)
    )
    merged["cost_bp"] = cost
    return merged


def _hold_frame(  # noqa: PLR0917
    st: Any,
    px: Any,
    ticks: pd.DataFrame,
    days: list[dt.date],
    sched: pd.DataFrame,
    entry: int,
    exit_: int,
    hm_in: str,
    hm_out_of: Any,
) -> pd.DataFrame:
    """Long ZN between two clocks. ``hm_out_of(row)`` is None when the clock is not usable."""
    recs: list[dict[str, object]] = []
    for rec in sched.itertuples(index=False):
        if pd.isna(rec.i) or rec.window is None:
            continue
        i = int(rec.i)
        if i + entry < 0 or i + exit_ >= len(days):
            continue
        d_in, d_out = days[i + entry], days[i + exit_]
        if st.window_of(d_in) != rec.window or st.window_of(d_out) != rec.window:
            continue
        hm_out = hm_out_of(rec)
        gross, cost = math.nan, math.nan
        same_day_backwards = (
            d_in == d_out and _hm_ok(hm_in) and _hm_ok(hm_out) and _mins(hm_in) >= _mins(hm_out)
        )
        if _hm_ok(hm_in) and _hm_ok(hm_out) and not same_day_backwards:
            held = st.hold(px, ticks, days, d_in, d_out, hm_in, hm_out)
            if held is not None:
                gross = float(held["gross_pbps"])
                cost = float(held["cost_pbps"])
        recs.append(
            {
                "date": rec.date,
                "window": rec.window,
                "gross_pbps": gross,
                "cost_pbps": cost,
                "entry_day": d_in,
                "exit_day": d_out,
            }
        )
    return pd.DataFrame(recs)


def _flat_frame(
    st: Any, px: Any, ticks: pd.DataFrame, days: list[dt.date], sched: pd.DataFrame
) -> pd.DataFrame:
    """Out from 15:00 on T-2 until 10 minutes before the statement, back in 30 minutes after.

    Two round trips. Both clocks are on the calendar before the entry.
    """
    recs: list[dict[str, object]] = []
    for rec in sched.itertuples(index=False):
        if pd.isna(rec.i) or rec.window is None or not isinstance(rec.statement_et, str):
            continue
        i = int(rec.i)
        if i < 2 or i + 1 >= len(days) or not _hm_ok(rec.statement_et):
            continue
        d_in, d_t, d_out = days[i - 2], days[i], days[i + 1]
        if st.window_of(d_in) != rec.window or st.window_of(d_out) != rec.window:
            continue
        pre = st.shift_hm(rec.statement_et, -10)
        post = st.shift_hm(rec.statement_et, 30)
        gross = math.nan
        if _hm_ok(pre) and _hm_ok(post):
            first = st.hold(px, ticks, days, d_in, d_t, "15:00", pre)
            second = st.hold(px, ticks, days, d_t, d_out, post, "15:00")
            if first is not None and second is not None:
                gross = float(first["gross_pbps"]) + float(second["gross_pbps"])
        recs.append(
            {
                "date": rec.date,
                "window": rec.window,
                "gross_pbps": gross,
                "entry_day": d_in,
                "exit_day": d_out,
            }
        )
    return pd.DataFrame(recs)


def _stmt(rec: Any) -> str | None:
    """Statement clock, or None when the row has no usable time."""
    raw = rec.statement_et
    return raw if _hm_ok(raw) else None


def _h2_frame(
    st: Any, moves: pd.DataFrame, rule: str, lookback: int, src: pd.DataFrame
) -> pd.DataFrame:
    """H2 trades. An empty result still has the columns the scorer reads."""
    out = st.h2_trades(moves, rule, lookback=lookback, regime_src=src)
    if out.empty:
        return pd.DataFrame(columns=["gross_pbps", "cost_pbps", "window"])
    return out


def run(costs: dict[str, Any], depth: dict[str, dict[str, float]]) -> dict[str, Any]:  # noqa: PLR0915, PLR0912
    """Price H1, H2 and the 30 declared variants. Holdout meetings are not in the extract."""
    if len(NEW) != 30:
        msg = "FOMC new variants must be 30"
        raise RuntimeError(msg)
    print("FOMC: load", flush=True)
    st = load_study("fomc1_claude_desk", "research/signals/FOMC-1/claude/study.py")
    days = st.trading_days()
    idx = {d: i for i, d in enumerate(days)}
    ev = st.fomc_events()
    sched = st.scheduled_index(ev, idx)
    ticks = st.tick_table()
    px = {r: st.Prices(r) for r in st.ROOTS}
    me_days = st.month_end_days(days)
    cache: dict[tuple[str, str], pd.DataFrame] = {}
    for root in st.ROOTS:
        for name, win in st.H1_WINDOWS.items():
            frame = st.h1_rows(sched, days, px[root], ticks, win, me_days=me_days)
            if root == "TN":
                frame = frame[pd.to_datetime(frame["date"]).dt.date >= st.TN_FROM]
            cache[(root, name)] = frame.reset_index(drop=True)
    rows: list[dict[str, Any]] = []
    series: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    stress: dict[str, np.ndarray] = {}
    for name in st.H1_WINDOWS:
        for root in (*st.ROOTS, "basket"):
            label = f"h1_{root}_{name}"
            if root == "basket":
                gross, window = _package(cache, name, BASKET)
                cost = float(np.mean([rt_bp(costs[r], order_k(costs[r], 1.0), 1) for r in BASKET]))
                _add_bp(
                    rows,
                    series,
                    label,
                    "preregistered",
                    {
                        "contract": "basket",
                        "window_name": name,
                        "execution": "patient",
                        "package": True,
                        "root": "ZN",
                    },
                    gross,
                    np.full(len(gross), cost),
                    window,
                )
            else:
                frame = cache[(root, name)]
                _add_px(
                    rows,
                    series,
                    label,
                    "preregistered",
                    {
                        "contract": root,
                        "window_name": name,
                        "execution": "patient",
                    },
                    frame["gross_pbps"].to_numpy(float),
                    frame["window"].to_numpy(),
                    root,
                    costs,
                )
    pcs = sched[(sched["press_conference_et"] != "") & sched["window"].notna()]
    moves = {
        (r, m): st.h2_moves(pcs, days, px[r], ticks, m) for r in st.H2_ROOTS for m in st.H2_EXITS
    }
    for root in st.H2_ROOTS:
        for rule in ("regime", "follow", "fade"):
            for minutes in st.H2_EXITS:
                lookback = st.H2_LOOKBACK
                label = f"h2_{root}_{rule}_p{minutes}_lb{lookback}"
                trades = _h2_frame(st, moves[(root, minutes)], rule, lookback, moves[(root, 60)])
                _add_px(
                    rows,
                    series,
                    label,
                    "preregistered",
                    {
                        "contract": root,
                        "rule": rule,
                        "exit_min": minutes,
                        "lookback": lookback,
                        "execution": "urgent",
                    },
                    trades["gross_pbps"].to_numpy(float),
                    trades["window"].to_numpy(),
                    root,
                    costs,
                )
                g = trades["gross_pbps"].to_numpy(float) / DURATION[root]
                c = trades["cost_pbps"].to_numpy(float) / DURATION[root]
                stress[label] = np.where(np.isfinite(g) & np.isfinite(c), g - c, np.nan)
    for lookback in (4, 12):
        label = f"h2_ZN_regime_p60_lb{lookback}"
        trades = _h2_frame(st, moves[("ZN", 60)], "regime", lookback, moves[("ZN", 60)])
        _add_px(
            rows,
            series,
            label,
            "preregistered",
            {
                "contract": "ZN",
                "rule": "regime",
                "exit_min": 60,
                "lookback": lookback,
                "execution": "urgent",
            },
            trades["gross_pbps"].to_numpy(float),
            trades["window"].to_numpy(),
            "ZN",
            costs,
        )
        g = trades["gross_pbps"].to_numpy(float) / DURATION["ZN"]
        c = trades["cost_pbps"].to_numpy(float) / DURATION["ZN"]
        stress[label] = np.where(np.isfinite(g) & np.isfinite(c), g - c, np.nan)
    print("FOMC: variants", flush=True)
    links = _zt_links(st, px["ZT"], ticks, days)
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv", dtype=str)
    bls_idx = {
        idx[d]
        for d in pd.to_datetime(bls.loc[bls["event"].isin(["empsit", "cpi"]), "date"]).dt.date
        if d in idx
    }
    _declared(
        st,
        px,
        ticks,
        days,
        sched,
        cache,
        links,
        idx,
        bls_idx,
        costs,
        rows,
        series,
        stress,
    )
    n_pre = sum(1 for r in rows if r["family"] == "preregistered")
    n_new = sum(1 for r in rows if r["family"] == "new")
    if n_pre != 82 or n_new != 30:
        msg = f"FOMC family count {n_pre}+{n_new}, expected 82+30"
        raise RuntimeError(msg)
    best = select(rows)
    wnet, wwin = series[best["name"]]
    multi = apply_holm_and_dsr(rows, wnet[wwin == "development"])
    zn = cache[("ZN", PRIMARY)]
    dev = zn["window"] == "development"
    primary_h1: dict[str, Any] = {}
    for k_req in (1.0, 10.0):
        block_rows: list[dict[str, Any]] = []
        block_series: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        _add_px(
            block_rows,
            block_series,
            f"h1_{k_req:g}",
            "primary",
            {},
            zn["gross_pbps"].to_numpy(float),
            zn["window"].to_numpy(),
            "ZN",
            costs,
            k_req=k_req,
        )
        primary_h1[f"{k_req:g}k"] = {
            "development": block_rows[0]["development"],
            "validation": block_rows[0]["validation"],
            "order_dv01_k": order_k(costs["ZN"], k_req),
        }
    h2_name = f"h2_ZN_regime_p60_lb{st.H2_LOOKBACK}"
    h2_row = next(r for r in rows if r["name"] == h2_name)
    h2_stress = make_row(
        "h2_primary_research_cost",
        "stress",
        {},
        stress[h2_name],
        np.full(len(stress[h2_name]), np.nan),
        series[h2_name][1],
        YEARS,
    )
    root = str(best["params"].get("root") or "ZN")
    package = bool(best["params"].get("package")) or root not in costs
    if root not in costs:
        root = "ZN"
    urgent = best["params"].get("execution") == "urgent"
    cap_key = "urgent_cap_k" if urgent else "patient_cap_k"
    cap = depth.get(root, {}).get(cap_key)
    trips = int(best["params"].get("round_trips") or 1)
    sizing = size_trade(
        costs[root],
        float(best["development"]["mean_gross_bp"]),
        float(best["development"]["sd_gross_bp"]),
        orders=2 * trips,
        trades_per_year=int(best["development"]["n"]) / YEARS["development"],
        depth_cap_k=float(cap) if cap and cap > 0 else None,
    )
    k_star = float(sizing["order_dv01_k"] or 0)
    if k_star > 0 and np.isfinite(best["validation"].get("mean_gross_bp", np.nan)):
        sizing["validation_usd_per_trade_at_development_size"] = costs[root].trade_pnl_usd(
            float(best["validation"]["mean_gross_bp"]), k_star, 2 * trips
        )
        n_val = int(best["validation"]["n"])
        per_trade = float(sizing["validation_usd_per_trade_at_development_size"])
        sizing["validation_usd_per_year_at_development_size"] = (
            per_trade * n_val / YEARS["validation"]
        )
    if package:
        sizing["note"] = "The design trades more than one root. This size is one leg."
    best_stress = None
    if best["name"] in stress:
        srow = make_row(
            "best_research_cost",
            "stress",
            {},
            stress[best["name"]],
            np.full(len(stress[best["name"]]), np.nan),
            series[best["name"]][1],
            YEARS,
        )
        best_stress = {"development": srow["development"], "validation": srow["validation"]}
    return {
        "signal": "FOMC-1",
        "n_preregistered": n_pre,
        "n_new": n_new,
        "n_variants": len(rows),
        "declared_new": list(NEW),
        "reproduction_check_development_gross_pbps": float(zn.loc[dev, "gross_pbps"].mean()),
        "reproduction_check_development_n": int(np.isfinite(zn.loc[dev, "gross_pbps"]).sum()),
        "primary_h1": primary_h1,
        "primary_h2": {"development": h2_row["development"], "validation": h2_row["validation"]},
        "h2_research_cost": {
            "development": h2_stress["development"],
            "validation": h2_stress["validation"],
        },
        "best": best,
        "best_research_cost": best_stress,
        "multiple_testing": multi,
        "sizing": sizing,
        "variants": rows,
        "execution": "patient" if not urgent else "urgent",
    }


def _declared(  # noqa: PLR0915, PLR0917
    st: Any,
    px: dict[str, Any],
    ticks: pd.DataFrame,
    days: list[dt.date],
    sched: pd.DataFrame,
    cache: dict[tuple[str, str], pd.DataFrame],
    links: np.ndarray,
    idx: dict[dt.date, int],
    bls_idx: set[int],
    costs: dict[str, Any],
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
    stress: dict[str, np.ndarray],
) -> None:
    """The 30 variants. Every filter uses the calendar or prices known at entry."""
    zn = _attach(cache[("ZN", PRIMARY)], links, idx, bls_idx).sort_values("date")
    zn["prev_g"] = zn["gross_pbps"].shift(1)
    zf = _attach(cache[("ZF", PRIMARY)], links, idx, bls_idx)
    ub = _attach(cache[("UB", PRIMARY)], links, idx, bls_idx)
    early = _attach(cache[("ZN", "T-1..T")], links, idx, bls_idx)
    later = _attach(cache[("ZN", "T..T+1")], links, idx, bls_idx)
    day_m1 = st.h1_rows(sched, days, px["ZN"], ticks, (-2, -1))
    day_p1 = st.h1_rows(sched, days, px["ZN"], ticks, (0, 1))
    clock16 = _attach(
        st.h1_rows(sched, days, px["ZN"], ticks, st.H1_WINDOWS[PRIMARY], hm="16:00"),
        links,
        idx,
        bls_idx,
    )

    def outright(
        name: str,
        frame: pd.DataFrame,
        mask: pd.Series,
        *,
        root: str = "ZN",
        trips: int = 1,
        execution: str = "patient",
    ) -> None:
        """One outright variant. ``mask`` is aligned to ``frame``."""
        kept = frame.loc[mask]
        _add_px(
            rows,
            series,
            name,
            "new",
            {"filter": name, "execution": execution},
            kept["gross_pbps"].to_numpy(float),
            kept["window"].to_numpy(),
            root,
            costs,
            trips=trips,
        )

    def everyone(frame: pd.DataFrame) -> pd.Series:
        """A mask that keeps every row."""
        return pd.Series(True, index=frame.index)

    me = zn["month_end_overlap"].astype(bool)
    outright("ZN_trend_up", zn, zn["trend"] > 0)
    outright("ZN_trend_down", zn, zn["trend"].notna() & (zn["trend"] <= 0))
    outright("ZN_ex_payroll_cpi", zn, ~zn["payroll"])
    outright("ZN_ex_month_end", zn, ~me)
    outright("ZN_month_end_only", zn, me)
    outright("ZN_sep_only", zn, zn["sep"].astype(bool))
    outright("ZN_no_sep", zn, ~zn["sep"].astype(bool))
    outright("ZN_press_conference", zn, zn["press_conference"].astype(bool))
    outright("ZN_day_Tm1", day_m1, everyone(day_m1))
    outright("ZN_day_Tp1", day_p1, everyone(day_p1))
    trend = zn.set_index("date")["trend"]
    base = cache[("ZN", PRIMARY)][["date"]].copy()
    base["trend"] = base["date"].map(trend)
    keep_dates = set(base.loc[base["trend"] > 0, "date"])
    _basket_filtered(cache, PRIMARY, BASKET, keep_dates, costs, rows, series, "basket_trend_up")
    outright("ZN_trend_up_ex_month_end", zn, (zn["trend"] > 0) & ~me)
    outright("ZN_trend_up_ex_payroll", zn, (zn["trend"] > 0) & ~zn["payroll"])
    _curve_add(cache, "ZN", "ZT", costs, rows, series, "curve_ZN_long_ZT_short", None)
    _curve_add(
        cache, "ZN", "ZT", costs, rows, series, "curve_ZN_long_ZT_short_trend_up", keep_dates
    )
    outright("ZN_clock_16", clock16, everyone(clock16))
    entered = _hold_frame(st, px["ZN"], ticks, days, sched, -2, 1, "12:00", lambda _r: "15:00")
    outright("ZN_enter_12_exit_15", entered, everyone(entered))
    faded = zn.copy()
    faded["gross_pbps"] = -faded["gross_pbps"]
    outright("ZN_fade_primary", faded, everyone(faded))
    six = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
    _basket_filtered(cache, PRIMARY, six, None, costs, rows, series, "basket_all6")
    outright("ZF_trend_up", zf, zf["trend"] > 0, root="ZF")
    outright("UB_trend_up", ub, ub["trend"] > 0, root="UB")
    outright("ZN_trend_up_window_Tm1_T", early, early["trend"] > 0)
    outright("ZN_trend_up_window_T_Tp1", later, later["trend"] > 0)
    outright("ZN_prev_meeting_up", zn, zn["prev_g"].notna() & (zn["prev_g"] > 0))
    outright("ZN_prev_meeting_down", zn, zn["prev_g"].notna() & (zn["prev_g"] <= 0))
    _curve_add(cache, "ZT", "ZN", costs, rows, series, "curve_ZT_long_ZN_short", None)

    def before_clock(rec: Any) -> str | None:
        """Ten minutes before the statement, when that clock is on the calendar."""
        stmt = _stmt(rec)
        return st.shift_hm(stmt, -10) if stmt else None

    before = _hold_frame(st, px["ZN"], ticks, days, sched, -2, 0, "15:00", before_clock)
    outright("ZN_exit_before_statement", before, everyone(before))
    after = _post_statement(st, px["ZN"], ticks, days, sched)
    outright("ZN_post_statement", after, everyone(after), execution="urgent")
    g = after["gross_pbps"].to_numpy(float) / DURATION["ZN"]
    c = after["cost_pbps"].to_numpy(float) / DURATION["ZN"]
    stress["ZN_post_statement"] = np.where(np.isfinite(g) & np.isfinite(c), g - c, np.nan)
    flat = _flat_frame(st, px["ZN"], ticks, days, sched)
    outright("ZN_flat_across_statement", flat, everyone(flat), trips=2)
    outright("ZN_trend_up_clock_16", clock16, clock16["trend"] > 0)


def _curve_add(  # noqa: PLR0917
    cache: dict[tuple[str, str], pd.DataFrame],
    long: str,
    short: str,
    costs: dict[str, Any],
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
    name: str,
    keep_dates: set[object] | None,
) -> None:
    """One curve variant, optionally restricted to dates whose ZT trend was positive."""
    merged = _curve(cache, long, short, PRIMARY, costs)
    if keep_dates is not None:
        merged = merged[merged["date"].isin(keep_dates)]
    _add_bp(
        rows,
        series,
        name,
        "new",
        {
            "filter": name,
            "execution": "patient",
            "package": True,
            "root": long,
        },
        merged["gross_bp"].to_numpy(float),
        merged["cost_bp"].to_numpy(float),
        merged["window"].to_numpy(),
    )


def _basket_filtered(  # noqa: PLR0917
    cache: dict[tuple[str, str], pd.DataFrame],
    window_name: str,
    roots: tuple[str, ...],
    keep_dates: set[object] | None,
    costs: dict[str, Any],
    rows: list[dict[str, Any]],
    series: dict[str, tuple[np.ndarray, np.ndarray]],
    name: str,
) -> None:
    """Equal-DV01 basket. ``keep_dates`` None keeps every meeting with a full set of legs."""
    base = cache[("ZN", window_name)][["date", "window"]]
    if keep_dates is not None:
        base = base[base["date"].isin(keep_dates)]
    merged = base
    for root in roots:
        leg = cache[(root, window_name)][["date", "gross_pbps"]].rename(
            columns={"gross_pbps": root}
        )
        merged = merged.merge(leg, on="date", how="inner")
    merged = merged.dropna()
    gross = sum(merged[root] / DURATION[root] for root in roots) / len(roots)
    cost = float(np.mean([rt_bp(costs[r], order_k(costs[r], 1.0), 1) for r in roots]))
    _add_bp(
        rows,
        series,
        name,
        "new",
        {
            "filter": name,
            "execution": "patient",
            "package": True,
            "root": "ZN",
        },
        gross.to_numpy(float),
        np.full(len(merged), cost),
        merged["window"].to_numpy(),
    )


def _post_statement(
    st: Any, px: Any, ticks: pd.DataFrame, days: list[dt.date], sched: pd.DataFrame
) -> pd.DataFrame:
    """Long from one minute after the statement to 15:00 the same day. This entry is urgent."""
    recs: list[dict[str, object]] = []
    for rec in sched.itertuples(index=False):
        if pd.isna(rec.i) or rec.window is None:
            continue
        i = int(rec.i)
        if i < 0 or i >= len(days):
            continue
        stmt = _stmt(rec)
        gross, cost = math.nan, math.nan
        if stmt is not None:
            hm_in = st.shift_hm(stmt, 1)
            if _hm_ok(hm_in) and _mins(hm_in) < _mins("15:00"):
                held = st.hold(px, ticks, days, days[i], days[i], hm_in, "15:00")
                if held is not None:
                    gross = float(held["gross_pbps"])
                    cost = float(held["cost_pbps"])
        recs.append(
            {
                "date": rec.date,
                "window": rec.window,
                "gross_pbps": gross,
                "cost_pbps": cost,
                "entry_day": days[i],
                "exit_day": days[i],
            }
        )
    return pd.DataFrame(recs)
