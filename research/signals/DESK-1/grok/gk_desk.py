"""GK-112 at the desk cost: the fade family, and 30 ride variants declared below.

The 30 ride variants were written down before any of them was scored. Selection uses
development USD per year per 1k DV01 only.
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from common import (
    DURATION,
    FACE,
    ROOTS,
    apply_holm_and_dsr,
    calendar_years,
    load_study,
    make_row,
    order_k,
    research_cost_pbps,
    select,
    size_trade,
)

from ustalpha.studies import gk112

NY = ZoneInfo("America/New_York")
YEARS = {
    "development": calendar_years("2010-06-07", "2019-12-31"),
    "validation": calendar_years("2020-01-01", "2023-12-31"),
}
# name, kind, root, horizon minutes, delay seconds, form, filter
# kind is outright, basket (each leg rides its own z), mean (one z, all legs), or curve.
RIDE: tuple[tuple[str, str, str, int, int, str, str], ...] = (
    ("ride_ZN_h2_d1_sign", "outright", "ZN", 2, 1, "sign", "none"),
    ("ride_ZN_h3_d1_sign", "outright", "ZN", 3, 1, "sign", "none"),
    ("ride_ZN_h5_d1_sign", "outright", "ZN", 5, 1, "sign", "none"),
    ("ride_ZN_h15_d1_sign", "outright", "ZN", 15, 1, "sign", "none"),
    ("ride_ZN_h30_d1_sign", "outright", "ZN", 30, 1, "sign", "none"),
    ("ride_ZN_h3_d1_k0.5", "outright", "ZN", 3, 1, "k0.5", "none"),
    ("ride_ZN_h3_d1_k1", "outright", "ZN", 3, 1, "k1", "none"),
    ("ride_ZN_h3_d1_k2", "outright", "ZN", 3, 1, "k2", "none"),
    ("ride_ZN_h3_d5_sign", "outright", "ZN", 3, 5, "sign", "none"),
    ("ride_ZN_h3_d60_sign", "outright", "ZN", 3, 60, "sign", "none"),
    ("ride_ZN_h3_d5_k1", "outright", "ZN", 3, 5, "k1", "none"),
    ("ride_ZN_h3_d60_k1", "outright", "ZN", 3, 60, "k1", "none"),
    ("ride_ZF_h3_d1_k1", "outright", "ZF", 3, 1, "k1", "none"),
    ("ride_ZT_h3_d1_k1", "outright", "ZT", 3, 1, "k1", "none"),
    ("ride_ZB_h3_d1_k1", "outright", "ZB", 3, 1, "k1", "none"),
    ("ride_UB_h3_d1_k1", "outright", "UB", 3, 1, "k1", "none"),
    ("ride_TN_h3_d1_k1", "outright", "TN", 3, 1, "k1", "none"),
    ("ride_UB_h3_d1_sign", "outright", "UB", 3, 1, "sign", "none"),
    ("ride_ZF_h3_d1_sign", "outright", "ZF", 3, 1, "sign", "none"),
    ("ride_basket_h3_d1_sign", "basket", "ZF+ZN+ZB+UB", 3, 1, "sign", "none"),
    ("ride_basket_h30_d1_k2mean", "mean", "ZF+ZN+ZB+UB", 30, 1, "k2", "none"),
    ("ride_ZN_h3_d1_cpi_or_nfp", "outright", "ZN", 3, 1, "sign", "empsit_or_cpi"),
    ("ride_ZN_h3_d1_not_nfp", "outright", "ZN", 3, 1, "sign", "not_empsit"),
    ("ride_curve_ZN_ZT_h3_d1_k1", "curve", "ZN-ZT", 3, 1, "k1", "none"),
    ("ride_curve_ZN_ZF_h3_d1_k1", "curve", "ZN-ZF", 3, 1, "k1", "none"),
    ("ride_ZN_h3_d1_zf_confirm", "outright", "ZN", 3, 1, "sign", "same_sign_zf"),
    ("ride_ZN_h3_d1_passive", "outright", "ZN", 3, 1, "sign", "passive"),
    ("ride_ZN_h3_d1_k1_passive", "outright", "ZN", 3, 1, "k1", "passive"),
    ("ride_ZN_h5_d60_k1", "outright", "ZN", 5, 60, "k1", "none"),
    ("ride_ZN_h2_d1_k1", "outright", "ZN", 2, 1, "k1", "none"),
)
BASKET = ("ZF", "ZN", "ZB", "UB")


def _pos(z: np.ndarray, form: str, *, ride: bool) -> np.ndarray:
    """Unit position. Ride takes the first-minute sign; fade takes the other side."""
    sign = np.sign(z)
    raw = sign if form in ("sign", "cont") else sign * (np.abs(z) >= float(form[1:]))
    return raw if ride else -raw


def _windows(dates: pd.Series, table: dict[str, tuple[dt.date, dt.date]]) -> np.ndarray:
    """Window name per session date. The seen window is labelled and then ignored."""
    out = np.empty(len(dates), dtype=object)
    for i, raw in enumerate(dates):
        day = raw if isinstance(raw, dt.date) else pd.Timestamp(raw).date()
        name = ""
        for label, (a, b) in table.items():
            if a <= day <= b:
                name = label
                break
        out[i] = name
    return out


def _fixed(fwd: np.ndarray, pos: np.ndarray, root: str, rt: float) -> tuple[np.ndarray, np.ndarray]:
    """Yield-bp gross and net of a unit position. Flats and missing forwards are NaN."""
    gross = np.where((pos != 0) & np.isfinite(fwd), pos * fwd / DURATION[root], np.nan)
    return gross, np.where(np.isfinite(gross), gross - rt, np.nan)


def quote_depth() -> dict[str, dict[str, float]]:
    """Top-of-book size on release mornings, and a 25% participation cap in k DV01.

    Patient cap uses 08:25-08:30 (before the release). Urgent cap uses 08:30-08:35.
    Prices are not returned.
    """
    q = gk112.spreads()
    q["ts"] = pd.to_datetime(q["ts"], utc=True)
    hm = q["ts"].dt.tz_convert(NY)
    minute = hm.dt.hour * 60 + hm.dt.minute
    q["sz"] = q[["bid_sz_00", "ask_sz_00"]].min(axis=1)
    q["mid"] = (q["bid_px_00"] + q["ask_px_00"]) / 2.0
    out: dict[str, dict[str, float]] = {}
    for root in ROOTS:
        g = q[(q["root"] == root) & (q["sz"] > 0) & (q["ask_px_00"] > q["bid_px_00"])]
        mid = float(g["mid"].median()) if len(g) else math_nan()
        dv01 = DURATION[root] * (mid / 100.0) * FACE[root] * 1e-4 if mid > 0 else math_nan()
        caps: dict[str, float] = {}
        for label, lo, hi in (("patient", 8 * 60 + 25, 8 * 60 + 30),
                              ("urgent", 8 * 60 + 30, 8 * 60 + 35)):  # fmt: skip
            sz = g.loc[(minute.loc[g.index] >= lo) & (minute.loc[g.index] < hi), "sz"]
            med = float(sz.median()) if len(sz) else math_nan()
            p10 = float(sz.quantile(0.1)) if len(sz) else math_nan()
            caps[f"{label}_median_contracts"] = med
            caps[f"{label}_p10_contracts"] = p10
            caps[f"{label}_cap_k"] = (
                0.25 * med * dv01 / 1000.0 if med > 0 and dv01 > 0 else math_nan()
            )
        out[root] = caps
    return out


def math_nan() -> float:
    """NaN without importing math at the call site twice."""
    return float("nan")


def _passive(dates: list[dt.date]) -> pd.DataFrame:
    """Whether a 30-second passive join at the 08:31:01 trade would have been touched.

    A buy fills only if a later trade in the next 30 seconds prints at or below that
    price; a sell fills only if a later trade prints at or above it. No queue model.
    """
    t0 = [
        pd.Timestamp(dt.datetime(d.year, d.month, d.day, 8, 31, 1, tzinfo=NY)).tz_convert("UTC")
        for d in dates
    ]
    win = pd.DataFrame(
        {
            "key": np.arange(len(dates)),
            "start": t0,
            "end": [t + pd.Timedelta(seconds=30) for t in t0],
        }
    )
    bars = gk112.bars_1s_windows("ZN", win)
    buy = np.zeros(len(dates), dtype=bool)
    sell = np.zeros(len(dates), dtype=bool)
    if not bars.empty:
        for key, group in bars.groupby("key", sort=False):
            ordered = group.sort_values("ts")
            if len(ordered) < 2:
                continue
            px = float(ordered["open"].iloc[0])
            rest = ordered.iloc[1:]
            buy[int(key)] = bool((rest["low"] <= px).any())
            sell[int(key)] = bool((rest["high"] >= px).any())
    return pd.DataFrame({"session_date": dates, "fill_buy": buy, "fill_sell": sell})


def _kinds() -> pd.DataFrame:
    """Release labels keyed by session date."""
    ev = gk112.events()
    ev["session_date"] = pd.to_datetime(ev["session_date"]).dt.date
    ev["kinds"] = ev["kinds"].astype(str)
    return ev[["session_date", "kinds"]].drop_duplicates("session_date")


def _filter_pos(pos: np.ndarray, filt: str, frame: pd.DataFrame) -> np.ndarray:
    """Zero out trades the filter, known at 08:31, does not allow."""
    out = pos.copy()
    if filt == "none":
        return out
    if filt == "empsit_or_cpi":
        keep = frame["kinds"].str.contains("empsit|cpi", regex=True).to_numpy()
        return np.where(keep, out, 0.0)
    if filt == "not_empsit":
        keep = ~frame["kinds"].str.contains("empsit", regex=False).to_numpy()
        return np.where(keep, out, 0.0)
    if filt == "same_sign_zf":
        keep = np.sign(frame["z1"].to_numpy(float)) == np.sign(frame["z_zf"].to_numpy(float))
        keep &= frame["z_zf"].to_numpy(float) != 0
        return np.where(keep, out, 0.0)
    if filt == "passive":
        buy = frame["fill_buy"].to_numpy(bool)
        sell = frame["fill_sell"].to_numpy(bool)
        ok = np.where(out > 0, buy, np.where(out < 0, sell, False))
        return np.where(ok, out, 0.0)
    msg = f"unknown filter {filt}"
    raise ValueError(msg)


def _prepare(st: Any) -> dict[str, pd.DataFrame]:
    """Per-root event panels from the study's own builder, plus ZN filters."""
    raw = gk112.events()
    raw["session_date"] = pd.to_datetime(raw["session_date"]).dt.date
    days = raw[["session_date"]].drop_duplicates()
    panels = {root: st.build_events(root, days) for root in ROOTS}
    table = {
        name: (dt.date.fromisoformat(a), dt.date.fromisoformat(b))
        for name, (a, b) in st.WINDOWS.items()
    }
    kinds = _kinds()
    fills = _passive(list(panels["ZN"]["session_date"]))
    zf = panels["ZF"][["session_date", "z1"]].rename(columns={"z1": "z_zf"})
    for root, frame in panels.items():
        out = frame.copy()
        out["window_name"] = _windows(out["session_date"], table)
        if root == "ZN":
            out = out.merge(kinds, on="session_date", how="left")
            out = out.merge(fills, on="session_date", how="left")
            out = out.merge(zf, on="session_date", how="left")
            out["kinds"] = out["kinds"].fillna("")
            out["fill_buy"] = out["fill_buy"].fillna(False)
            out["fill_sell"] = out["fill_sell"].fillna(False)
        panels[root] = out
    return panels


def _outright_arrays(  # noqa: PLR0917
    frame: pd.DataFrame, pos: np.ndarray, h: int, delay: int, root: str, rt: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    fwd = frame[f"fwd_d{delay}_h{h}"].to_numpy(dtype=float)
    gross, net = _fixed(fwd, pos, root, rt)
    return net, gross, frame["window_name"].to_numpy()


def _basket_arrays(
    panels: dict[str, pd.DataFrame],
    form: str,
    h: int,
    delay: int,
    rt: dict[str, float],
    *,
    mean: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Equal-DV01 basket. ``mean`` uses the average z; otherwise each leg uses its own z."""
    base = panels["ZN"][["session_date", "window_name", "z1"]].rename(columns={"z1": "z_ZN"})
    for root in BASKET:
        if root == "ZN":
            continue
        base = base.merge(
            panels[root][["session_date", "z1", f"fwd_d{delay}_h{h}"]].rename(
                columns={"z1": f"z_{root}", f"fwd_d{delay}_h{h}": f"fwd_{root}"}
            ),
            on="session_date",
            how="inner",
        )
    base = base.merge(
        panels["ZN"][["session_date", f"fwd_d{delay}_h{h}"]].rename(
            columns={f"fwd_d{delay}_h{h}": "fwd_ZN"}
        ),
        on="session_date",
        how="inner",
    )
    zmat = np.column_stack([base[f"z_{r}"].to_numpy(float) for r in BASKET])
    if mean:
        zbar = np.nanmean(zmat, axis=1)
        pos = _pos(zbar, form, ride=True)
        positions = dict.fromkeys(BASKET, pos)
    else:
        positions = {r: _pos(base[f"z_{r}"].to_numpy(float), form, ride=True) for r in BASKET}
    nets = []
    grosses = []
    for root in BASKET:
        fwd = base[f"fwd_{root}"].to_numpy(float)
        g, n = _fixed(fwd, positions[root], root, rt[root])
        grosses.append(g)
        nets.append(n)
    # Per 1k DV01 deployed. A day counts only when every leg has a price.
    stack_n = np.vstack(nets)
    stack_g = np.vstack(grosses)
    ok = np.isfinite(stack_n).all(axis=0) & np.isfinite(stack_g).all(axis=0)
    return (
        np.where(ok, stack_n.mean(axis=0), np.nan),
        np.where(ok, stack_g.mean(axis=0), np.nan),
        base["window_name"].to_numpy(),
    )


def _curve_arrays(  # noqa: PLR0917
    panels: dict[str, pd.DataFrame],
    other: str,
    h: int,
    delay: int,
    rt_zn: float,
    rt_o: float,
    form: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Long ZN / short the other root, or the reverse, in the direction of ZN's first minute."""
    a = panels["ZN"][["session_date", "window_name", "z1", f"fwd_d{delay}_h{h}"]].rename(
        columns={f"fwd_d{delay}_h{h}": "fwd_zn"}
    )
    b = panels[other][["session_date", f"fwd_d{delay}_h{h}"]].rename(
        columns={f"fwd_d{delay}_h{h}": "fwd_o"}
    )
    m = a.merge(b, on="session_date", how="inner")
    pos = _pos(m["z1"].to_numpy(float), form, ride=True)
    g_zn, n_zn = _fixed(m["fwd_zn"].to_numpy(float), pos, "ZN", rt_zn)
    g_o, n_o = _fixed(m["fwd_o"].to_numpy(float), -pos, other, rt_o)
    return 0.5 * (n_zn + n_o), 0.5 * (g_zn + g_o), m["window_name"].to_numpy()


def _scaled(frame: pd.DataFrame, model: Any, k_base: float) -> dict[str, Any]:
    """Literal continuous fade: order DV01 is |z| times ``k_base``, clipped to the fit."""
    z = frame["z1"].to_numpy(dtype=float)
    fwd = frame["fwd_d1_h30"].to_numpy(dtype=float)
    raw = np.abs(z) * k_base
    ok = (z != 0) & np.isfinite(fwd) & (raw >= model.dv01_min_k)
    k = np.minimum(raw, model.dv01_max_k)
    gross = np.where(ok, -np.sign(z) * fwd / DURATION["ZN"], np.nan)
    net = np.full(len(z), np.nan)
    for i in np.flatnonzero(ok):
        net[i] = gross[i] - model.round_trip_bp(float(k[i]))
    window = frame["window_name"].to_numpy()
    return make_row(
        "fade_ZN_h30_d1_scaled",
        "primary",
        {"k_base": k_base},
        net,
        gross,
        window,
        YEARS,
    )


def _stress_bp(frame: pd.DataFrame, pos: np.ndarray, h: int, delay: int) -> np.ndarray:
    """Net yield bp if the round trip pays one tick plus USD 2.50 (the public research cost)."""
    fwd = frame[f"fwd_d{delay}_h{h}"].to_numpy(dtype=float)
    price = frame["p_first"].to_numpy(dtype=float)
    tick = frame["tick"].to_numpy(dtype=float)
    c = np.array(
        [
            research_cost_pbps(p, t, FACE["ZN"]) if p > 0 and t > 0 else np.nan
            for p, t in zip(price, tick, strict=True)
        ]
    )
    gross_pbps = np.where((pos != 0) & np.isfinite(fwd), pos * fwd, np.nan)
    net_pbps = gross_pbps - c
    return net_pbps / DURATION["ZN"]


def run(costs: dict[str, Any], depth: dict[str, dict[str, float]]) -> dict[str, Any]:  # noqa: PLR0912, PLR0915
    """Score the fade grid and the 30 ride variants. Returns JSON-ready fields."""
    if len(RIDE) != 30:
        msg = f"expected 30 ride variants, got {len(RIDE)}"
        raise RuntimeError(msg)
    st = load_study("gk112_claude_desk", "research/signals/GK-112/claude/study.py")
    panels = _prepare(st)
    rt = {root: costs[root].round_trip_bp(order_k(costs[root], 1.0)) for root in ROOTS}
    rows: list[dict[str, Any]] = []
    series: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for root in ROOTS:
        frame = panels[root]
        z = frame["z1"].to_numpy(dtype=float)
        window = frame["window_name"].to_numpy()
        for h in (5, 15, 30):
            for delay in (1, 5, 60):
                fwd = frame[f"fwd_d{delay}_h{h}"].to_numpy(dtype=float)
                for form in ("cont", "k0.5", "k1", "k2"):
                    pos = _pos(z, form, ride=False)
                    gross, net = _fixed(fwd, pos, root, rt[root])
                    name = f"fade_{root}_h{h}_d{delay}_{form}"
                    rows.append(make_row(name, "preregistered", {
                        "side": "fade", "root": root, "h_min": h, "delay_s": delay, "form": form,
                    }, net, gross, window, YEARS))  # fmt: skip
                    series[name] = (net, window)
    zn = panels["ZN"]
    for name, kind, root, h, delay, form, filt in RIDE:
        if kind == "outright":
            frame = zn if root == "ZN" else panels[root]
            if filt != "none":
                frame = zn
            pos = _filter_pos(_pos(frame["z1"].to_numpy(float), form, ride=True), filt, frame)
            net, gross, window = _outright_arrays(
                frame,
                pos,
                h,
                delay,
                root if filt == "none" else "ZN",
                rt[root if filt == "none" else "ZN"],
            )
        elif kind == "basket":
            net, gross, window = _basket_arrays(panels, form, h, delay, rt, mean=False)
        elif kind == "mean":
            net, gross, window = _basket_arrays(panels, form, h, delay, rt, mean=True)
        elif kind == "curve":
            other = root.split("-")[1]
            net, gross, window = _curve_arrays(panels, other, h, delay, rt["ZN"], rt[other], form)
        else:
            msg = kind
            raise RuntimeError(msg)
        rows.append(make_row(name, "new", {
            "side": "ride", "kind": kind, "root": root, "h_min": h, "delay_s": delay,
            "form": form, "filter": filt,
        }, net, gross, window, YEARS))  # fmt: skip
        series[name] = (net, window)
    best = select(rows)
    winner_net, winner_w = series[best["name"]]
    multi = apply_holm_and_dsr(rows, winner_net[winner_w == "development"])
    # Primary fade checks and the two order sizes, plus the z-weighted gross.
    z = zn["z1"].to_numpy(dtype=float)
    fwd30 = zn["fwd_d1_h30"].to_numpy(dtype=float)
    w = zn["window_name"].to_numpy()
    dev = w == "development"
    weighted = (-z) * fwd30
    check = float(np.nanmean(weighted[dev]))
    primary: dict[str, Any] = {
        "spec": "ZN fade, sign of -z1, 30 minutes, 1 second delay, fixed DV01",
        "check_development_zweighted_gross_pbps": check,
        "check_development_n": int(np.isfinite(weighted[dev]).sum()),
    }
    for k_req in (1.0, 10.0):
        k = order_k(costs["ZN"], k_req)
        pos = _pos(z, "sign", ride=False)
        gross, net = _fixed(fwd30, pos, "ZN", costs["ZN"].round_trip_bp(k))
        block = make_row(
            f"primary_fade_{k:g}k", "primary", {"order_dv01_k": k}, net, gross, w, YEARS
        )
        primary[f"{k_req:g}k"] = {"development": block["development"], "validation": block["validation"],  # noqa: E501
                                  "order_dv01_k": k}  # fmt: skip
    primary["scaled_by_abs_z"] = {
        "1k": _scaled(zn, costs["ZN"], 1.0),
        "10k": _scaled(zn, costs["ZN"], 10.0),
    }
    ride = next(r for r in rows if r["name"] == "ride_ZN_h3_d1_sign")
    pos_ride = _pos(z, "sign", ride=True)
    stress = _stress_bp(zn, pos_ride, 3, 1)
    stress_row = make_row("ride_ZN_h3_research_cost", "stress", {}, stress, stress, w, YEARS)
    dev_g = float(best["development"]["mean_gross_bp"])
    dev_sd = float(best["development"]["sd_gross_bp"])
    n_dev = int(best["development"]["n"])
    per_year = n_dev / YEARS["development"]
    root_best = str(best["params"].get("root", "ZN"))
    sizing_root = root_best if root_best in costs else "ZN"
    # Curve and basket P&L is already per 1k DV01, so the size is one leg and the order count is one
    # round trip. A multi-root root string falls back to ZN.
    cap = depth.get(sizing_root, {}).get("urgent_cap_k")
    sizing = size_trade(
        costs[sizing_root], dev_g, dev_sd, orders=2, trades_per_year=per_year,
        depth_cap_k=cap if cap and cap > 0 else None,
    )  # fmt: skip
    k_star = float(sizing["order_dv01_k"] or 0)
    if k_star > 0:
        val_g = float(best["validation"].get("mean_gross_bp") or math_nan())
        sizing["validation_usd_per_trade_at_development_size"] = costs[sizing_root].trade_pnl_usd(
            val_g, k_star, 2
        )
        n_val = int(best["validation"]["n"])
        sizing["validation_usd_per_year_at_development_size"] = (
            float(sizing["validation_usd_per_trade_at_development_size"])
            * n_val
            / YEARS["validation"]
        )
    return {
        "signal": "GK-112",
        "n_preregistered": 216,
        "n_new": 30,
        "n_variants": len(rows),
        "declared_new": [r[0] for r in RIDE],
        "primary_fade": primary,
        "primary_ride": ride,
        "ride_stress_one_tick_plus_2_50": {
            "development": stress_row["development"],
            "validation": stress_row["validation"],
            "note": "Public research cost, not the desk table. Used only as an urgent-fill stress.",
        },
        "best": best,
        "multiple_testing": multi,
        "sizing": sizing,
        "variants": rows,
        "execution": "urgent",
        "passive_fill_rate_development": _fill_rate(zn, dev),
    }


def _fill_rate(zn: pd.DataFrame, dev: np.ndarray) -> dict[str, float]:
    """Share of development mornings on which the 30-second passive proxy would fill."""
    z = zn["z1"].to_numpy(dtype=float)
    buy = zn["fill_buy"].to_numpy(dtype=bool)
    sell = zn["fill_sell"].to_numpy(dtype=bool)
    pos = np.sign(z)
    want = np.where(pos > 0, buy, np.where(pos < 0, sell, False))
    m = dev & (pos != 0)
    return {"n": float(m.sum()), "fill_rate": float(want[m].mean()) if m.any() else math_nan()}
