#!/usr/bin/env python3
"""Unconditional power numbers for L0 batch 6 (calendar spreads CSR-1, CSM-1, CSX-1).

Usage: USTALPHA_DATA_DIR=<data> uv run --locked python scripts/l0_power_b6.py [--out DIR]

Reads the development-only extract ``data/studies/l0b6`` (``scripts/l0_extract_spreads.py``) and
writes ``power_b6.json`` and ``power_b6.md`` to ``--out`` (default ``research/signals/L0``).

Sizing only: every statistic is a count, a coverage share or a standard deviation (a dispersion,
direction-free). No conditional mean, sign or direction-dependent statistic is computed, and no
price level or cost parameter is written.

Units: a listed-spread change is converted to bp of yield of the front leg per USD DV01 of the
front leg, ``bp = 1e4 * points / (front_price * D_root)`` with the fixed duration proxies in
``DURATION`` (the contract's own DV01 approximation, as ROLL-2). ``spread-v1`` round trip = one
spread tick plus USD 2.50 per contract per leg (PROCESS.md section 3). MDE = 2 * sd / sqrt(N),
N = 4 * events per development year (the size of a four-year validation window).
"""

import argparse
import datetime as dt
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.studies.roll2 import add_business_days

ROOTS = ("ZF", "ZN", "TN", "ZB", "UB")
#: Duration proxies (years) for the front leg, set in the batch 6 brief (2026-12-06).
DURATION = {"ZF": 4.4, "ZN": 6.3, "TN": 8.0, "ZB": 15.0, "UB": 22.0}
#: Curve neighbour of each root (front-minus-neighbour yield change in CSR-1). TN exists only from
#: 2016, so ZB uses ZN; ZF has no shorter root in the extract and uses ZN.
NEIGHBOUR = {"ZF": "ZN", "ZN": "ZF", "TN": "ZN", "ZB": "ZN", "UB": "ZB"}
USD_PER_POINT = 1000.0  # every root here: USD 100,000 face
FEE_USD_PER_CONTRACT_RT = 2.50
ROLL_WINDOW = range(1, 11)  # FND-10..FND-1 (business days)
VALIDATION_YEARS = 4.0
NY = "America/New_York"
FOMC_CLOSE = "14:55"


# --- pure helpers ---------------------------------------------------------------------------


def to_bp(points: object, front_price: object, duration: float) -> np.ndarray:
    """Points of a spread (or the front leg) to bp of front-leg yield per USD DV01 of the front leg."""
    p = np.asarray(points, dtype=float)
    return np.asarray(1e4 * p / (np.asarray(front_price, dtype=float) * duration))


def spread_v1_points(tick: object) -> np.ndarray:
    """``spread-v1`` round trip in points: one spread tick plus USD 2.50 per contract per leg."""
    return np.asarray(tick, dtype=float) + 2 * FEE_USD_PER_CONTRACT_RT / USD_PER_POINT


def mde(sd: float, events_per_year: float, years: float = VALIDATION_YEARS) -> float:
    """Minimum detectable effect ``2 sd / sqrt(years * events_per_year)``; NaN without events."""
    n = years * events_per_year
    return float(2.0 * sd / np.sqrt(n)) if n > 0 else float("nan")


def roll_window_sessions(fnds: list[dt.date]) -> set[dt.date]:
    """Every session FND-10..FND-1 (CBOT business days) of the given first notice days."""
    return {add_business_days(f, -k) for f in fnds for k in ROLL_WINDOW}


def asof_marks(bars: pd.DataFrame, clock: str) -> pd.Series:
    """Per session, the close of the last bar starting strictly before ``clock`` (New York).

    That is the last traded price known at ``clock``; a session without such a bar has no mark.
    ``bars`` has ``session_date``, ``hm`` (bar start ``HH:MM`` New York) and ``close``.
    """
    b = bars[bars["hm"] < clock]
    return b.sort_values("hm").groupby("session_date")["close"].last()


def traded_between(bars: pd.DataFrame, a: str, b: str) -> pd.Series:
    """Per session, whether any bar starts in ``[a, b)`` New York (the price was not stale)."""
    x = bars[(bars["hm"] >= a) & (bars["hm"] < b)]
    return x.groupby("session_date").size() > 0


def trailing_residuals(
    y: np.ndarray, x: np.ndarray, window: int = 20, min_obs: int = 15
) -> np.ndarray:
    """Out-of-sample OLS residual at each t, with intercept, fitted on rows t-window..t-1 only.

    Rows with a NaN are skipped in the fit; the residual is NaN when fewer than ``min_obs`` rows
    are usable or row t itself has a NaN. The value at t uses only rows <= t (no look-ahead).
    """
    n = len(y)
    out = np.full(n, np.nan)
    design = np.column_stack([np.ones(n), x])
    ok = np.isfinite(y) & np.isfinite(design).all(axis=1)
    for t in range(window, n):
        if not ok[t]:
            continue
        rows = np.arange(t - window, t)[ok[t - window : t]]
        if len(rows) < min_obs:
            continue
        beta, *_ = np.linalg.lstsq(design[rows], y[rows], rcond=None)
        out[t] = y[t] - design[t] @ beta
    return out


def trailing_z(e: np.ndarray, window: int = 60, min_obs: int = 40) -> np.ndarray:
    """``e[t]`` divided by the sd of ``e[t-window..t-1]`` (NaNs skipped); NaN when too few rows."""
    s = pd.Series(e)
    sd = s.shift(1).rolling(window, min_periods=min_obs).std()
    return np.asarray(s / sd)


def robust_sd(x: object) -> float:
    """1.4826 x the median absolute deviation from the median (NaNs skipped)."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    return float(1.4826 * np.median(np.abs(v - np.median(v)))) if len(v) else float("nan")


def top_share(x: object, q: float = 0.01) -> float:
    """Share of the sum of squares carried by the largest ``q`` fraction of ``abs(x)``."""
    v = np.asarray(x, dtype=float)
    v = np.sort(np.abs(v[np.isfinite(v)]))[::-1]
    k = max(int(len(v) * q), 1)
    return float(np.sum(v[:k] ** 2) / np.sum(v**2)) if len(v) else float("nan")


def change_within_pair(values: pd.Series, pair: pd.Series, lag: int) -> pd.Series:
    """``values[t] - values[t-lag]`` on a session-ordered frame, NaN when the roll pair differs."""
    same = pair.eq(pair.shift(lag))
    return (values - values.shift(lag)).where(same)


# --- I/O ------------------------------------------------------------------------------------


def load_bars(study: Path, root: str) -> pd.DataFrame:
    """Bars of ``root`` with a New York ``hm`` column."""
    b = pd.read_parquet(study / "bars_1m" / f"root={root}" / "part.parquet")
    return b.assign(hm=b["ts"].dt.tz_convert(NY).dt.strftime("%H:%M"))


def load_settlements(study: Path) -> pd.DataFrame:
    """One settlement row per (root, leg, trade date), preferring a non-null final settlement."""
    s = pd.read_parquet(study / "settlements.parquet")
    s = s[s["settle_px"].notna()]
    s = s.sort_values(["root", "leg", "trade_date", "settle_final"])
    return s.groupby(["root", "leg", "trade_date"], as_index=False).tail(1)


def daily_panel(settle: pd.DataFrame, root: str) -> pd.DataFrame:
    """Session-ordered front, spread and neighbour-front settlements of ``root`` with the pair."""
    s = settle[settle["root"] == root]
    wide = s.pivot_table(index="trade_date", columns="leg", values="settle_px", aggfunc="last")
    fnd = s[s["leg"] == "front"].set_index("trade_date")["fnd"]
    nb = settle[(settle["root"] == NEIGHBOUR[root]) & (settle["leg"] == "front")]
    nb = nb.set_index("trade_date")
    out = pd.DataFrame(
        {
            "front": wide["front"],
            "spread": wide["spread"],
            "fnd": fnd,
            "nb_front": nb["settle_px"],
            "nb_fnd": nb["fnd"],
        }
    ).dropna(subset=["front", "spread", "fnd"])
    return out.sort_index()


def csr_stats(panel: pd.DataFrame, root: str, years: float, live: pd.Series) -> dict[str, float]:
    """CSR-1 sizing: daily changes, the trailing-beta residual and the |z| > 2 count.

    ``live`` flags sessions in which the listed spread traded 14:00-14:59 New York (the hits that
    could have been traded near the settlement).
    """
    d, dn = DURATION[root], DURATION[NEIGHBOUR[root]]
    p0 = panel["front"].shift(1)
    ds = to_bp(change_within_pair(panel["spread"], panel["fnd"], 1), p0, d)
    ds3 = to_bp(change_within_pair(panel["spread"], panel["fnd"], 3), panel["front"].shift(3), d)
    dy = -to_bp(change_within_pair(panel["front"], panel["fnd"], 1), p0, d)
    nb_same = panel["nb_fnd"].eq(panel["fnd"])
    dyn = -to_bp(
        change_within_pair(panel["nb_front"], panel["nb_fnd"], 1).where(nb_same),
        panel["nb_front"].shift(1),
        dn,
    )
    e = trailing_residuals(ds, np.column_stack([dy, dy - dyn]))
    pair = panel["fnd"]
    e3 = pd.Series(e).rolling(3).sum().where(pair.eq(pair.shift(2)).to_numpy())
    z = trailing_z(e)
    hit = np.abs(z) > 2.0
    hits = int(hit.sum())
    live_hits = int(live.reindex(panel.index, fill_value=False).to_numpy()[hit].sum())
    out = {
        "sessions": len(panel),
        "n_1d": int(np.isfinite(ds).sum()),
        "sd_1d_bp": float(np.nanstd(ds, ddof=1)),
        "sd_3d_bp": float(np.nanstd(ds3, ddof=1)),
        "robust_sd_1d_bp": robust_sd(ds),
        "top1pct_var_share_1d": top_share(ds),
        "share_unchanged_1d": float(np.mean(ds[np.isfinite(ds)] == 0.0)),
        "n_resid": int(np.isfinite(e).sum()),
        "sd_resid_1d_bp": float(np.nanstd(e, ddof=1)),
        "sd_resid_3d_bp": float(np.nanstd(e3, ddof=1)),
        "z_gt2_days": hits,
        "z_gt2_per_year": hits / years,
        "z_gt2_days_spread_traded_1400_1459": live_hits,
    }
    out["mde_1d_bp"] = mde(out["sd_1d_bp"], out["z_gt2_per_year"])
    out["mde_3d_bp"] = mde(out["sd_3d_bp"], out["z_gt2_per_year"])
    out["mde_1d_live_bp"] = mde(out["sd_1d_bp"], live_hits / years)
    out["mde_3d_live_bp"] = mde(out["sd_3d_bp"], live_hits / years)
    return out


def window_change(
    spread: pd.DataFrame, front: pd.DataFrame, sessions: pd.Index, *, a: str, b: str, d: float
) -> tuple[pd.Series, pd.Series]:
    """Listed-spread change from the price known at ``a`` to that at ``b`` (bp), and traded flag."""
    diff = (asof_marks(spread, b) - asof_marks(spread, a)).reindex(sessions)
    pf = asof_marks(front, a).reindex(sessions)
    chg = pd.Series(to_bp(diff, pf, d), index=sessions)
    traded = traded_between(spread, a, b).reindex(sessions, fill_value=False)
    return chg, traded


def _plus(clock: str, minutes: int) -> str:
    t = dt.datetime.combine(dt.date(2000, 1, 1), dt.time.fromisoformat(clock))
    return (t + dt.timedelta(minutes=minutes)).strftime("%H:%M")


def event_calendar(study: Path, first: dt.date, last: dt.date) -> pd.DataFrame:
    """CPI and NFP (08:30) and scheduled FOMC statement days (their own time) in ``first..last``."""
    bls = pd.read_csv(study / "calendars" / "us_bls_0830.csv")
    names = {"Consumer Price Index": "CPI", "Employment Situation (NFP)": "NFP"}
    bls = bls[bls["name"].isin(names)]
    ev = [pd.DataFrame({"kind": bls["name"].map(names), "date": bls["date"], "t": bls["time_et"]})]
    fomc = pd.read_csv(study / "calendars" / "fomc_events.csv")
    fomc = fomc[fomc["scheduled"] == 1]
    ev.append(pd.DataFrame({"kind": "FOMC", "date": fomc["date"], "t": fomc["statement_et"]}))
    out = pd.concat(ev, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"]).dt.date
    return out[(out["date"] >= first) & (out["date"] <= last)].reset_index(drop=True)


def csm_stats(
    ev: pd.DataFrame, spread: pd.DataFrame, front: pd.DataFrame, root: str, years: float
) -> dict[str, Any]:
    """CSM-1 sizing: release-day counts and unconditional spread changes around the release."""
    csm: dict[str, Any] = {
        "events": {k: int((ev["kind"] == k).sum()) for k in ("CPI", "NFP", "FOMC")}
    }
    shock, fade, traded_shock, traded_fade = [], [], [], []
    for key, g in ev.groupby("t"):
        t = str(key)
        days = pd.Index(sorted(set(g["date"])), name="session_date")
        sp = spread[spread["session_date"].isin(days)]
        fr = front[front["session_date"].isin(days)]
        c1, f1 = window_change(sp, fr, days, a=_plus(t, -1), b=_plus(t, 15), d=DURATION[root])
        c2, f2 = window_change(sp, fr, days, a=_plus(t, 16), b=FOMC_CLOSE, d=DURATION[root])
        shock.append(c1)
        fade.append(c2)
        traded_shock.append(f1)
        traded_fade.append(f2)
    s1, s2 = pd.concat(shock), pd.concat(fade)
    t1, t2 = pd.concat(traded_shock), pd.concat(traded_fade)
    days_total = int(ev["date"].nunique())
    csm |= {
        "event_days": days_total,
        "event_days_per_year": days_total / years,
        "n_shock": int(s1.notna().sum()),
        "sd_shock_bp": float(s1.std()),
        "share_traded_shock": float(t1.mean()),
        "n_fade": int(s2.notna().sum()),
        "sd_fade_bp": float(s2.std()),
        "share_traded_fade": float(t2.mean()),
        "sd_fade_traded_only_bp": float(s2[t2.to_numpy()].std()),
    }
    csm["mde_fade_bp"] = mde(csm["sd_fade_bp"], int(s2.notna().sum()) / years)
    return csm


def root_stats(study: Path, root: str, settle: pd.DataFrame) -> dict[str, Any]:
    """Every sizing number of one root (development only)."""
    rolls = pd.read_parquet(study / "rolls.parquet")
    r = rolls[rolls["root"] == root]
    first, last = min(r["start_session"]), max(r["end_session"])
    years = (last - first).days / 365.25
    bars = load_bars(study, root)
    front, spread = bars[bars["leg"] == "front"], bars[bars["leg"] == "spread"]
    sessions = pd.Index(sorted(front["session_date"].unique()), name="session_date")
    rw = roll_window_sessions(list(r["fnd"]))
    in_rw = pd.Series([s in rw for s in sessions], index=sessions)
    nbars = spread.groupby("session_date").size().reindex(sessions, fill_value=0)

    # cost scale: front C1-style mark (last price before 15:00) per session
    pf = asof_marks(front, "15:00").reindex(sessions)
    tick = r["spread_tick"].iloc[0]
    if (r["spread_tick"] != tick).any():
        raise ValueError(f"{root}: spread tick changes inside development")
    tick_bp = to_bp(tick, pf, DURATION[root])
    cost_bp = to_bp(spread_v1_points(tick), pf, DURATION[root])
    out: dict[str, Any] = {
        "first_session": first.isoformat(),
        "last_session": last.isoformat(),
        "dev_years": round(years, 2),
        "coverage": {
            "sessions": len(sessions),
            "sessions_with_spread_bars": int((nbars > 0).sum()),
            "median_spread_bars_roll_window": float(nbars[in_rw].median()),
            "median_spread_bars_outside": float(nbars[~in_rw].median()),
            "roll_window_sessions": int(in_rw.sum()),
            "sessions_with_spread_settlement": int(
                ((settle["root"] == root) & (settle["leg"] == "spread")).sum()
            ),
        },
        "spread_tick_bp_median": float(np.nanmedian(tick_bp)),
        "spread_v1_rt_bp_median": float(np.nanmedian(cost_bp)),
    }

    live = traded_between(spread, "14:00", "14:59").reindex(sessions, fill_value=False)
    cov = out["coverage"]
    cov["share_outside_rw_spread_traded_1400_1459"] = float(live[~in_rw].mean())
    cov["share_rw_spread_traded_1400_1459"] = float(live[in_rw].mean())
    out["csr1"] = csr_stats(daily_panel(settle, root), root, years, live)

    # CSM-1: macro release days, unconditional spread changes
    ev = event_calendar(study, first, last)
    out["csm1"] = csm_stats(ev[ev["date"].isin(set(sessions))], spread, front, root, years)

    # CSX-1: roll-window sessions, two afternoon windows
    days = sessions[in_rw.to_numpy()]
    sp, fr = spread[spread["session_date"].isin(days)], front[front["session_date"].isin(days)]
    a1, g1 = window_change(sp, fr, days, a="14:05", b="14:59", d=DURATION[root])
    a2, g2 = window_change(sp, fr, days, a="15:01", b="16:50", d=DURATION[root])
    csx = {
        "roll_window_sessions": len(days),
        "per_year": len(days) / years,
        "n_1405_1459": int(a1.notna().sum()),
        "sd_1405_1459_bp": float(a1.std()),
        "share_traded_1405_1459": float(g1.mean()),
        "n_1501_1650": int(a2.notna().sum()),
        "sd_1501_1650_bp": float(a2.std()),
        "share_traded_1501_1650": float(g2.mean()),
    }
    csx["mde_1405_1459_bp"] = mde(csx["sd_1405_1459_bp"], csx["n_1405_1459"] / years)
    csx["mde_1501_1650_bp"] = mde(csx["sd_1501_1650_bp"], csx["n_1501_1650"] / years)
    out["csx1"] = csx
    return out


def _f(x: float, nd: int = 3) -> str:
    return f"{x:.{nd}f}"


def summary_rows(res: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One row per (design, root): sd of the hold, events per year, MDE and the cost scale.

    ``need_sd`` = 3 x spread-v1 round trip / sd: the gross per trade the L0 gate asks for, in sd
    units of the hold (a plausibility scale, not a test result).
    """
    rows = []
    for root, r in res.items():
        rt = r["spread_v1_rt_bp_median"]
        c, m, x = r["csr1"], r["csm1"], r["csx1"]
        live = c["z_gt2_days_spread_traded_1400_1459"] / r["dev_years"]
        for design, hold, sd, per_year, mde_bp in (
            ("CSR-1", "1 day", c["sd_1d_bp"], c["z_gt2_per_year"], c["mde_1d_bp"]),
            ("CSR-1", "3 days", c["sd_3d_bp"], c["z_gt2_per_year"], c["mde_3d_bp"]),
            ("CSR-1", "1 day, live hits", c["sd_1d_bp"], live, c["mde_1d_live_bp"]),
            ("CSR-1", "3 days, live hits", c["sd_3d_bp"], live, c["mde_3d_live_bp"]),
            ("CSM-1", "T+16 to 14:55", m["sd_fade_bp"], m["n_fade"] / r["dev_years"],
             m["mde_fade_bp"]),
            ("CSX-1", "14:05 to 14:59", x["sd_1405_1459_bp"], x["n_1405_1459"] / r["dev_years"],
             x["mde_1405_1459_bp"]),
            ("CSX-1", "15:01 to 16:50", x["sd_1501_1650_bp"], x["n_1501_1650"] / r["dev_years"],
             x["mde_1501_1650_bp"]),
        ):  # fmt: skip
            rows.append(
                {
                    "design": design,
                    "root": root,
                    "hold": hold,
                    "events_per_year": per_year,
                    "sd_bp": sd,
                    "mde_bp": mde_bp,
                    "rt_bp": rt,
                    "three_rt_bp": 3 * rt,
                    "mde_over_3rt": mde_bp / (3 * rt),
                    "need_sd": 3 * rt / sd,
                }
            )
    return rows


def markdown(res: Mapping[str, Mapping[str, Any]]) -> str:
    """Short tables of the aggregates."""
    out = [
        "# L0 batch 6 power (calendar spreads): unconditional sizing, development only",
        "",
        "Generated by `scripts/l0_power_b6.py` from `data/studies/l0b6` (sessions 2010-06-07..",
        "2018-12-31; TN from 2016-01-12). Counts, shares and standard deviations only: no mean, sign",
        "or direction-dependent statistic was computed. Units: bp of front-leg yield per USD DV01 of",
        "the front leg (duration proxies ZF 4.4, ZN 6.3, TN 8.0, ZB 15, UB 22). MDE = 2 sd /",
        "sqrt(4 x events per year). RT = `spread-v1` round trip (one spread tick + USD 2.50 per",
        "contract per leg; median over sessions). need_sd = 3 RT / sd: the L0 gross gate in sd units",
        "of one hold. A price known at a clock = close of the last listed-spread bar starting before",
        "it (stale when the spread did not trade; the share that traded is shown).",
        "",
        "## Summary",
        "",
        "| design | root | hold | events/yr | sd | MDE | RT | 3 RT | MDE / 3 RT | need_sd |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    out += [
        f"| {s['design']} | {s['root']} | {s['hold']} | {s['events_per_year']:.1f} | "
        f"{_f(s['sd_bp'])} | {_f(s['mde_bp'])} | {_f(s['rt_bp'])} | {_f(s['three_rt_bp'])} | "
        f"{s['mde_over_3rt']:.2f} | {s['need_sd']:.2f} |"
        for s in summary_rows(res)
    ]
    out += [
        "",
        "## Coverage and cost scale",
        "",
        "Roll window = FND-10..FND-1. Traded 14:00-14:59 = share of sessions with a listed-spread bar",
        "then.",
        "",
        "| root | sessions | with spread bars | median bars roll window | median bars outside |"
        " traded 14:00-14:59 roll window | outside | 1 spread tick | RT |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for root, r in res.items():
        c = r["coverage"]
        out.append(
            f"| {root} | {c['sessions']} | {c['sessions_with_spread_bars']} | "
            f"{c['median_spread_bars_roll_window']:.0f} | {c['median_spread_bars_outside']:.0f} | "
            f"{c['share_rw_spread_traded_1400_1459']:.0%} | "
            f"{c['share_outside_rw_spread_traded_1400_1459']:.0%} | "
            f"{_f(r['spread_tick_bp_median'])} | {_f(r['spread_v1_rt_bp_median'])} |"
        )
    out += [
        "",
        "## CSR-1 (residual mean reversion, daily settlements)",
        "",
        "Listed-spread settlement changes (equal to front minus next settlement on every session).",
        "Residual: the spread change minus a trailing 20-session OLS fit (sessions t-20..t-1) on the",
        "front yield change and the front-minus-neighbour yield change (neighbours ZF:ZN, ZN:ZF,",
        "TN:ZN, ZB:ZN, UB:ZB); z on the trailing 60-session sd of the residual. Changes never cross a",
        "roll. Robust sd = 1.4826 MAD; unchanged = share of days with no settlement change; top 1% =",
        "share of the sum of squares in the largest 1% of days (mostly 40-60 business days before",
        "FND, when the deferred contract barely trades). Live = abs(z)>2 days on which the listed",
        "spread traded 14:00-14:59.",
        "",
        "| root | sessions | sd 1d | robust sd 1d | unchanged | top 1% | sd 3d | sd resid 1d |"
        " sd resid 3d | abs(z)>2 days | live | per year |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for root, r in res.items():
        c = r["csr1"]
        out.append(
            f"| {root} | {c['sessions']} | {_f(c['sd_1d_bp'])} | {_f(c['robust_sd_1d_bp'])} | "
            f"{c['share_unchanged_1d']:.0%} | {c['top1pct_var_share_1d']:.0%} | {_f(c['sd_3d_bp'])} | "
            f"{_f(c['sd_resid_1d_bp'])} | {_f(c['sd_resid_3d_bp'])} | {c['z_gt2_days']} | "
            f"{c['z_gt2_days_spread_traded_1400_1459']} | {c['z_gt2_per_year']:.1f} |"
        )
    out += [
        "",
        "## CSM-1 (post-release spread fade)",
        "",
        "Shock = T-1 min to T+15; fade = T+16 to 14:55 New York. T = 08:30 (CPI, NFP) or the",
        "scheduled FOMC statement time (14:15 to 2012, 12:30 on 2011-12 press-conference days,",
        "14:00 from 2013).",
        "",
        "| root | CPI | NFP | FOMC | event days/yr | sd shock | traded shock | sd fade |"
        " traded fade | sd fade, traded only |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for root, r in res.items():
        c = r["csm1"]
        e = c["events"]
        out.append(
            f"| {root} | {e['CPI']} | {e['NFP']} | {e['FOMC']} | "
            f"{c['event_days_per_year']:.1f} | {_f(c['sd_shock_bp'])} | "
            f"{c['share_traded_shock']:.0%} | {_f(c['sd_fade_bp'])} | "
            f"{c['share_traded_fade']:.0%} | {_f(c['sd_fade_traded_only_bp'])} |"
        )
    out += [
        "",
        "## CSX-1 (roll-day execution window, FND-10..FND-1)",
        "",
        "| root | roll-window sessions | per year | sd 14:05-14:59 | traded | sd 15:01-16:50 |"
        " traded |",
        "|---|---|---|---|---|---|---|",
    ]
    for root, r in res.items():
        c = r["csx1"]
        out.append(
            f"| {root} | {c['roll_window_sessions']} | {c['per_year']:.1f} | "
            f"{_f(c['sd_1405_1459_bp'])} | {c['share_traded_1405_1459']:.0%} | "
            f"{_f(c['sd_1501_1650_bp'])} | {c['share_traded_1501_1650']:.0%} |"
        )
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Compute the numbers and write JSON and Markdown."""
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--study", type=Path, default=DATA_DIR / "studies" / "l0b6")
    p.add_argument("--out", type=Path, default=REPO_ROOT / "research" / "signals" / "L0")
    a = p.parse_args(argv)
    settle = load_settlements(a.study)
    res = {root: root_stats(a.study, root, settle) for root in ROOTS}
    a.out.mkdir(parents=True, exist_ok=True)
    payload = {"roots": res, "summary": summary_rows(res)}
    (a.out / "power_b6.json").write_text(json.dumps(payload, indent=1) + "\n")
    (a.out / "power_b6.md").write_text(markdown(res))
    print(f"wrote {a.out / 'power_b6.json'} and power_b6.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
