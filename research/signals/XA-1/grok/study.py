# ruff: noqa: PLR0912, PLR0917
"""XA-1 study: equity, oil, gold and FX futures leading Treasury futures.

Recomputes the pre-registered H1 rule, the 324-cell family, the placebo, the
beta = 0 contrast and a labelled exploratory search from the study extract.

Run from the repo root:

    .venv/bin/python research/signals/XA-1/grok/study.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parent / "_mplconfig"))

import matplotlib

matplotlib.use("Agg")
import core
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import stats as metrics
from scipy import stats as scipy_stats

from ustalpha.eval.desk_cost import load, nw_t

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
DEV = (dt.date(2010, 6, 7), dt.date(2018, 12, 31))
VAL = (dt.date(2019, 1, 1), dt.date(2022, 12, 31))
MDP2_END = dt.date(2015, 11, 19)
LEADERS = ("ES", "NQ", "CL", "GC", "6E", "6J")
TARGETS = ("ZF", "ZN", "UB")
BASKET = ("ZF", "ZN", "ZB", "UB")
RATE_ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
SIZE_K = 3.0

# Eligible exploratory rules are chosen on development only, before validation is read.
MIN_TRADES = 150
MIN_PER_DAY = 0.25


def masks(days: list[dt.date]) -> tuple[np.ndarray, np.ndarray]:
    """Development and validation row masks. The two windows are never pooled."""
    dev = np.array([(DEV[0] <= d <= DEV[1]) for d in days])
    val = np.array([(VAL[0] <= d <= VAL[1]) for d in days])
    return dev, val


def fit(
    x_bps: np.ndarray, y_bp: np.ndarray, fomc: np.ndarray, lag: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Beta, z and trailing sd from returns that are already in the right units."""
    cols = core.beta_columns(lag)
    xb, yb = x_bps[:, cols].copy(), y_bp[:, cols].copy()
    skip = (cols >= core.FOMC_LO) & (cols <= core.FOMC_HI)
    if np.any(skip):
        block = fomc[:, None] & skip[None, :]
        xb[block] = np.nan
        yb[block] = np.nan
    beta = core.rolling_beta(xb, yb)
    _g, z, sd = core.gap_z(beta, x_bps, y_bp, core.decision_use(len(fomc), fomc))
    return beta, z, sd


def evaluate(
    desired: np.ndarray,
    h: int,
    fwd: np.ndarray,
    cost: float | np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    open_: np.ndarray,
    keep: bool = False,
) -> dict[str, object]:
    """One position at a time. A missing open drops the signal before it can block a later one."""
    pos0 = np.where(np.isfinite(open_) & np.isfinite(desired), desired, 0.0)
    pos = core.simulate(pos0, h)
    day, panel = core.day_pnl(pos, fwd, cost)
    out: dict[str, object] = {
        "development": metrics.summarize(day, panel, dev),
        "validation": metrics.summarize(day, panel, val),
        "sr": metrics.daily_sr(day, dev),
    }
    if keep:
        out["day"], out["panel"], out["pos"] = day, panel, pos
    return out


def self_check(es_close: np.ndarray, zn_close: np.ndarray, fomc: np.ndarray) -> bool:
    """Corrupting bars from the decision on leaves beta, sd and z at that clock unchanged.

    Corrupting the bar that ends at the decision must change z, or the check is vacuous.
    """

    def z_of(es: np.ndarray, zn: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        es_ff = np.asarray(core.pd.DataFrame(es).ffill(axis=1))
        zn_ff = np.asarray(core.pd.DataFrame(zn).ffill(axis=1))
        return core.features(es_ff, zn_ff, core.DURATION["ZN"], fomc, 5)[:3]

    beta, z, sd = z_of(es_close, zn_close)
    finite = np.argwhere(np.isfinite(z))
    if len(finite) < 10:
        return False
    d, k = (int(finite[len(finite) // 2, 0]), int(finite[len(finite) // 2, 1]))
    if k < 2:
        return False
    es2, zn2 = es_close.copy(), zn_close.copy()
    es2[d, k:] = 250.0
    zn2[d, k:] = 150.0
    beta2, z2, sd2 = z_of(es2, zn2)
    intact = np.isclose(z[d, k], z2[d, k], equal_nan=True)
    intact = intact and np.isclose(beta[d], beta2[d], equal_nan=True)
    intact = intact and np.isclose(sd[d], sd2[d], equal_nan=True)
    es3, zn3 = es_close.copy(), zn_close.copy()
    es3[d, :] = 250.0
    zn3[d, :] = 150.0
    beta3, _z3, sd3 = z_of(es3, zn3)
    intact = intact and np.isclose(beta[d], beta3[d], equal_nan=True)
    intact = intact and np.isclose(sd[d], sd3[d], equal_nan=True)
    es4 = es_close.copy()
    es4[d, k - 1] = 250.0
    _b4, z4, _s4 = z_of(es4, zn_close)
    return bool(intact and not np.isclose(z[d, k], z4[d, k], equal_nan=True))


def load_world(days: list[dt.date]) -> tuple[dict[str, core.Panel], dict[str, core.Panel]]:
    """Rates panels and leader panels on the same day index."""
    rates = {r: core.build_rate(r, days) for r in RATE_ROOTS}
    leaders = {r: core.build_leader(r, days) for r in LEADERS}
    return rates, leaders


def desk_costs() -> dict[str, float]:
    """Round-trip yield bp at USD 3k DV01. The number stays in memory and is not written out."""
    table = load(core.xa1.study_dir() / "desk_cost.toml")
    out = {r: table[r].round_trip_bp(SIZE_K) for r in RATE_ROOTS}
    out["basket"] = float(np.mean([table[r].round_trip_bp(SIZE_K / 4) for r in BASKET]))
    return out


def fwd_of(panel: core.Panel, h: int) -> np.ndarray:
    """Forward yield bp of one rates contract."""
    return core.forward_bp(panel.open, panel.ffclose, h, core.DURATION[panel.root])


def catchup(z: np.ndarray, zcut: float) -> np.ndarray:
    """Position sign(z) when |z| is at least the cut. sign(z) is sign of the gap."""
    return np.where(np.isfinite(z) & (np.abs(z) >= zcut), np.sign(z), 0.0)


def primary(
    zn: core.Panel, es: core.Panel, fomc: np.ndarray, dev: np.ndarray, val: np.ndarray, cost: float
) -> dict[str, object]:
    """H1, the beta = 0 contrast, the placebo and the gross and stress paths."""
    beta, z, sd, x, y = core.features(es.ffclose, zn.ffclose, core.DURATION["ZN"], fomc, 5)
    fwd = fwd_of(zn, 5)
    h1 = evaluate(catchup(z, 2.0), 5, fwd, cost, dev, val, zn.open, keep=True)
    gross = evaluate(catchup(z, 2.0), 5, fwd, 0.0, dev, val, zn.open, keep=True)
    stress = core.stress_bp(zn.open, zn.tick, core.FACE["ZN"], core.DURATION["ZN"])
    stress_run = evaluate(catchup(z, 2.0), 5, fwd, stress, dev, val, zn.open)
    use = core.decision_use(len(fomc), fomc)
    g0 = np.where(use, -y, np.nan)
    z0 = g0 / core.rolling_sd(g0)[:, None]
    beta0 = evaluate(catchup(z0, 2.0), 5, fwd, cost, dev, val, zn.open, keep=True)
    rng = np.random.default_rng(7)
    back = rng.integers(1, 21, size=len(fomc))
    src = np.arange(len(fomc)) - back
    x_p = np.full_like(x, np.nan)
    ok = src >= 0
    x_p[ok] = x[src[ok]]
    g_p = np.where(use & np.isfinite(sd)[:, None], beta[:, None] * x_p - y, np.nan)
    z_p = g_p / sd[:, None]
    placebo = evaluate(catchup(z_p, 2.0), 5, fwd, cost, dev, val, zn.open)
    fires = np.isfinite(z) & (np.abs(z) >= 2)
    fade = fires & np.isfinite(y) & (y != 0) & (np.sign(z) == -np.sign(y))
    return {
        "beta": beta,
        "z": z,
        "h1": h1,
        "gross": gross,
        "stress": stress_run,
        "beta0": beta0,
        "placebo": placebo,
        "fwd": fwd,
        "fade_share": float(fade.sum() / max(fires.sum(), 1)),
    }


def conditioners(
    h1: dict[str, object],
    beta: np.ndarray,
    days: list[dt.date],
    dev: np.ndarray,
    fomc: np.ndarray,
    release: np.ndarray,
    high_vol: np.ndarray,
) -> list[dict[str, object]]:
    """Seven two-sided Welch contrasts of H1 development trades. Each is one family test."""
    pos, panel = h1["pos"], h1["panel"]
    rows, cols = np.nonzero((pos != 0) & np.isfinite(panel) & dev[:, None])  # type: ignore[operator]
    v = panel[rows, cols]  # type: ignore[index]
    b = beta[rows]
    morning = cols < 210
    midday = (cols >= 210) & (cols < 390)
    afternoon = cols >= 390
    rel = release[rows]
    fomc_day = fomc[rows]
    vol = high_vol[rows]
    together = b > 0
    apart = b < 0
    groups = {
        "beta_together_vs_apart": (together, apart),
        "release_0830": (rel, ~rel),
        "fomc_day": (fomc_day, ~fomc_day),
        "tod_0835_1030": (morning, ~morning),
        "tod_1030_1330": (midday, ~midday),
        "tod_1330_1455": (afternoon, ~afternoon),
        "leader_vol_above_median": (vol, ~vol),
    }
    out = []
    for name, (inn, out_m) in groups.items():
        t, p = metrics.welch(v[inn], v[out_m])
        out.append(
            {
                "name": name,
                "n_in": int(inn.sum()),
                "n_out": int(out_m.sum()),
                "mean_in_bp": float(v[inn].mean()) if inn.any() else math.nan,
                "mean_out_bp": float(v[out_m].mean()) if out_m.any() else math.nan,
                "t": t,
                "p_two_sided": p,
            }
        )
    return out


def dev_score(ev: dict[str, object]) -> tuple[bool, float, float]:
    """Selection key. Uses development only: eligible, then Sharpe, then Newey-West t."""
    d = ev["development"]
    elig = bool(
        d["n_trades"] >= MIN_TRADES
        and d["trades_per_day"] >= MIN_PER_DAY  # type: ignore[index]
        and d["daily_net_bp"] > 0
    )  # type: ignore[index]
    return elig, _finite(d["sharpe_annual"]), _finite(d["nw_t"])  # type: ignore[index]


def _finite(v: object) -> float:
    """A finite float, or a sentinel that sorts last."""
    try:
        x = float(v)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return -1e9
    return x if math.isfinite(x) else -1e9


def run_family(
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    costs: dict[str, float],
) -> tuple[list[dict[str, object]], list[float]]:
    """The 324 pre-registered catch-up cells. |z| cuts are 1.5 and 2.5."""
    cells: list[dict[str, object]] = []
    srs: list[float] = []
    for leader in LEADERS:
        xff = leaders[leader].ffclose
        for target in TARGETS:
            panel = rates[target]
            for lag in (1, 5, 15):
                _b, z, _sd, _x, _y = core.features(
                    xff, panel.ffclose, core.DURATION[target], fomc, lag
                )
                for h in (1, 5, 15):
                    fwd = fwd_of(panel, h)
                    for zcut in (1.5, 2.5):
                        ev = evaluate(catchup(z, zcut), h, fwd, costs[target], dev, val, panel.open)
                        cells.append(
                            {
                                "leader": leader,
                                "target": target,
                                "L": lag,
                                "h": h,
                                "z": zcut,
                                "kind": "catchup",
                                "development": ev["development"],
                                "validation": ev["validation"],
                            }
                        )
                        srs.append(float(ev["sr"]))
        print("family", leader, flush=True)
    return cells, srs


def _keep(
    search: dict[str, object],
    spec: dict[str, object],
    ev: dict[str, object],
    desired: np.ndarray,
    h: int,
    fwd: np.ndarray,
    open_: np.ndarray,
    cost_key: str,
) -> None:
    """Record one exploratory variant. The running best is chosen on development only."""
    rows = search["rows"]
    rows.append({**spec, "development": ev["development"], "validation": ev["validation"]})  # type: ignore[union-attr]
    search["srs"].append(float(ev["sr"]))  # type: ignore[union-attr]
    key = dev_score(ev)
    if search["key"] is None or key > search["key"]:  # type: ignore[operator]
        search["key"] = key
        search["pack"] = (desired, h, fwd, open_, cost_key)


def _expl_price(
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    costs: dict[str, float],
    search: dict[str, object],
) -> None:
    """Continuation, |z|=2 catch-up, the leader's move alone, and the leader-dominates filter."""
    for leader in ("ES", "NQ", "CL"):
        for target in ("ZN", "ZF", "UB"):
            panel = rates[target]
            for lag in (1, 5, 15):
                _b, z, _s, _x, _y = core.features(
                    leaders[leader].ffclose, panel.ffclose, core.DURATION[target], fomc, lag
                )
                for h in (1, 5, 15, 30):
                    fwd = fwd_of(panel, h)
                    for zcut in (2.0, 2.5):
                        spec = {
                            "kind": "continuation",
                            "leader": leader,
                            "target": target,
                            "L": lag,
                            "h": h,
                            "z": zcut,
                        }
                        ev = evaluate(
                            -catchup(z, zcut), h, fwd, costs[target], dev, val, panel.open
                        )
                        _keep(search, spec, ev, -catchup(z, zcut), h, fwd, panel.open, target)
    for leader in LEADERS:
        for target in TARGETS:
            panel = rates[target]
            for lag in (1, 5, 15):
                _b, z, _s, _x, _y = core.features(
                    leaders[leader].ffclose, panel.ffclose, core.DURATION[target], fomc, lag
                )
                for h in (1, 5, 15):
                    if (leader, target, lag, h) == ("ES", "ZN", 5, 5):
                        continue
                    fwd = fwd_of(panel, h)
                    spec = {
                        "kind": "catchup_z2",
                        "leader": leader,
                        "target": target,
                        "L": lag,
                        "h": h,
                        "z": 2.0,
                    }
                    des = catchup(z, 2.0)
                    _keep(
                        search,
                        spec,
                        evaluate(des, h, fwd, costs[target], dev, val, panel.open),
                        des,
                        h,
                        fwd,
                        panel.open,
                        target,
                    )
    use = core.decision_use(len(fomc), fomc)
    for leader in ("ES", "NQ"):
        for target in ("ZN", "UB"):
            panel = rates[target]
            for lag in (1, 5):
                beta, _z, _s, x, _y = core.features(
                    leaders[leader].ffclose, panel.ffclose, core.DURATION[target], fomc, lag
                )
                imp = np.where(use, beta[:, None] * x, np.nan)
                z_imp = imp / core.rolling_sd(imp)[:, None]
                for h in (1, 5, 15, 30):
                    fwd = fwd_of(panel, h)
                    for zcut in (1.5, 2.0, 2.5):
                        des = np.where(
                            np.isfinite(z_imp) & (np.abs(z_imp) >= zcut), np.sign(imp), 0.0
                        )
                        spec = {
                            "kind": "leader_only",
                            "leader": leader,
                            "target": target,
                            "L": lag,
                            "h": h,
                            "z": zcut,
                        }
                        _keep(
                            search,
                            spec,
                            evaluate(des, h, fwd, costs[target], dev, val, panel.open),
                            des,
                            h,
                            fwd,
                            panel.open,
                            target,
                        )
    for target in ("ZN", "UB"):
        panel = rates[target]
        for lag in (1, 5, 15):
            beta, z, _s, x, y = core.features(
                leaders["ES"].ffclose, panel.ffclose, core.DURATION[target], fomc, lag
            )
            bigger = np.abs(beta[:, None] * x) > np.abs(y)
            for h in (5, 15, 30):
                fwd = fwd_of(panel, h)
                for zcut in (2.0, 2.5):
                    des = np.where(bigger, catchup(z, zcut), 0.0)
                    spec = {
                        "kind": "leader_dominates",
                        "leader": "ES",
                        "target": target,
                        "L": lag,
                        "h": h,
                        "z": zcut,
                    }
                    _keep(
                        search,
                        spec,
                        evaluate(des, h, fwd, costs[target], dev, val, panel.open),
                        des,
                        h,
                        fwd,
                        panel.open,
                        target,
                    )
    print("exploratory price rules", len(search["rows"]), flush=True)  # type: ignore[arg-type]


def _expl_rest(
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    costs: dict[str, float],
    search: dict[str, object],
    h1z: np.ndarray,
    beta: np.ndarray,
    release: np.ndarray,
    high: np.ndarray,
    known: np.ndarray,
) -> None:
    """Longer horizons, other targets, the basket, leader combinations, filters and sizing."""
    zn = rates["ZN"]
    for lag in (1, 5, 15):
        _b, z, _s, _x, _y = core.features(
            leaders["ES"].ffclose, zn.ffclose, core.DURATION["ZN"], fomc, lag
        )
        for h in (30, 60):
            fwd = fwd_of(zn, h)
            for zcut in (1.5, 2.0, 2.5):
                des = catchup(z, zcut)
                spec = {
                    "kind": "long_h",
                    "leader": "ES",
                    "target": "ZN",
                    "L": lag,
                    "h": h,
                    "z": zcut,
                }
                _keep(
                    search,
                    spec,
                    evaluate(des, h, fwd, costs["ZN"], dev, val, zn.open),
                    des,
                    h,
                    fwd,
                    zn.open,
                    "ZN",
                )
    for target in ("ZT", "TN", "ZB"):
        panel = rates[target]
        _b, z, _s, _x, _y = core.features(
            leaders["ES"].ffclose, panel.ffclose, core.DURATION[target], fomc, 5
        )
        for h in (5, 15, 30):
            fwd = fwd_of(panel, h)
            des = catchup(z, 2.0)
            spec = {
                "kind": "other_target",
                "leader": "ES",
                "target": target,
                "L": 5,
                "h": h,
                "z": 2.0,
            }
            _keep(
                search,
                spec,
                evaluate(des, h, fwd, costs[target], dev, val, panel.open),
                des,
                h,
                fwd,
                panel.open,
                target,
            )
    basket_open = np.where(
        np.all(np.stack([np.isfinite(rates[r].open) for r in BASKET]), 0), 1.0, np.nan
    )
    for leader in ("ES", "NQ"):
        x_all = {lag: core.price_return_bps(leaders[leader].ffclose, lag) for lag in (1, 5, 15)}
        for lag in (1, 5, 15):
            y = np.mean(
                np.stack(
                    [
                        core.price_return_bps(rates[r].ffclose, lag) / core.DURATION[r]
                        for r in BASKET
                    ]
                ),
                0,
            )
            _b, z, _s = fit(x_all[lag], y, fomc, lag)
            for h in (5, 15, 30):
                fwd = np.mean(np.stack([fwd_of(rates[r], h) for r in BASKET]), 0)
                for zcut in (2.0, 2.5):
                    des = catchup(z, zcut)
                    spec = {
                        "kind": "basket",
                        "leader": leader,
                        "target": "ZF+ZN+ZB+UB",
                        "L": lag,
                        "h": h,
                        "z": zcut,
                    }
                    _keep(
                        search,
                        spec,
                        evaluate(des, h, fwd, costs["basket"], dev, val, basket_open),
                        des,
                        h,
                        fwd,
                        basket_open,
                        "basket",
                    )
    packs = {
        name: core.features(leaders[name].ffclose, zn.ffclose, core.DURATION["ZN"], fomc, 5)[1]
        for name in ("ES", "NQ", "CL")
    }
    for h in (5, 15, 30):
        fwd = fwd_of(zn, h)
        for zcut in (2.0, 2.5):
            for names, kind in (
                (("ES", "NQ"), "mean_es_nq"),
                (("ES", "NQ", "CL"), "mean_es_nq_cl"),
            ):
                stack = np.stack([packs[n] for n in names])
                zbar = np.where(np.all(np.isfinite(stack), 0), np.mean(stack, 0), np.nan)
                des = catchup(zbar, zcut)
                spec = {
                    "kind": kind,
                    "leader": "+".join(names),
                    "target": "ZN",
                    "L": 5,
                    "h": h,
                    "z": zcut,
                }
                _keep(
                    search,
                    spec,
                    evaluate(des, h, fwd, costs["ZN"], dev, val, zn.open),
                    des,
                    h,
                    fwd,
                    zn.open,
                    "ZN",
                )
        z1, z2 = packs["ES"], packs["NQ"]
        agree = (np.sign(z1) == np.sign(z2)) & (np.abs(z1) >= 1.5) & (np.abs(z2) >= 1.5)
        des = np.where(agree, np.sign(z1), 0.0)
        spec = {"kind": "agree_es_nq", "leader": "ES+NQ", "target": "ZN", "L": 5, "h": h, "z": 1.5}
        _keep(
            search,
            spec,
            evaluate(des, h, fwd, costs["ZN"], dev, val, zn.open),
            des,
            h,
            fwd,
            zn.open,
            "ZN",
        )
    base = catchup(h1z, 2.0)
    fwd = fwd_of(zn, 5)
    day_filters = {
        "beta_neg": beta < 0,
        "beta_pos": beta > 0,
        "skip_release": ~release,
        "only_release": release,
        "skip_fomc": ~fomc,
        "high_vol": high & known,
        "low_vol": ~high & known,
    }
    for name, day_ok in day_filters.items():
        des = np.where(day_ok[:, None], base, 0.0)
        spec = {
            "kind": "h1_filter",
            "leader": "ES",
            "target": "ZN",
            "L": 5,
            "h": 5,
            "z": 2.0,
            "filter": name,
        }
        _keep(
            search,
            spec,
            evaluate(des, 5, fwd, costs["ZN"], dev, val, zn.open),
            des,
            5,
            fwd,
            zn.open,
            "ZN",
        )
    for zcut, cap in ((2.0, 2.0), (1.5, 2.0)):
        weight = np.minimum(np.abs(h1z) / 2.0, cap)
        des = np.where(np.isfinite(h1z) & (np.abs(h1z) >= zcut), np.sign(h1z) * weight, 0.0)
        spec = {"kind": "sized", "leader": "ES", "target": "ZN", "L": 5, "h": 5, "z": zcut}
        _keep(
            search,
            spec,
            evaluate(des, 5, fwd, costs["ZN"], dev, val, zn.open),
            des,
            5,
            fwd,
            zn.open,
            "ZN",
        )
    print("exploratory all", len(search["rows"]), flush=True)  # type: ignore[arg-type]


def leader_vol(ffclose: np.ndarray, fomc: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Trailing 20-day leader volatility above its expanding median, known before the day."""
    r1 = core.price_return_bps(ffclose, 1)
    use = core.decision_use(len(fomc), fomc)
    sd = core.rolling_sd(np.where(use, r1, np.nan))
    med = pd.Series(sd).expanding(min_periods=60).median().shift(1)
    known = med.notna().to_numpy()
    high = (pd.Series(sd).to_numpy() > med.to_numpy()) & known
    return high, known


def stress_of(key: str, rates: dict[str, core.Panel]) -> np.ndarray:
    """One tick plus USD 2.50 at each leg's own open. A basket averages the four legs."""
    roots = BASKET if key == "basket" else (key,)
    parts = [
        core.stress_bp(rates[r].open, rates[r].tick, core.FACE[r], core.DURATION[r]) for r in roots
    ]
    return np.mean(np.stack(parts), axis=0)


def paired(day_a: np.ndarray, day_b: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    """Newey-West t of H1's daily net minus the beta = 0 rule, on the same days."""
    diff = day_a[mask] - day_b[mask]
    t = float(nw_t(diff))
    return {"daily_diff_bp": float(diff.mean()), "nw_t": t, "p_two_sided": metrics.two_sided_p(t)}


def dsr(day: np.ndarray, mask: np.ndarray, sr: float, trials: int, var: float) -> float:
    """Deflated Sharpe of one daily path. ``sr`` is the per-day Sharpe, not the annualised one."""
    d = day[mask]
    skew = float(scipy_stats.skew(d))
    kurt = float(scipy_stats.kurtosis(d, fisher=False))
    return metrics.deflated_sharpe(sr, int(mask.sum()), trials, skew, kurt, var)


def _windows(ev: dict[str, object]) -> dict[str, object]:
    """The two windows, and nothing else, so arrays never reach the JSON."""
    return {"development": ev["development"], "validation": ev["validation"]}


def plot_h1(net: np.ndarray, gross: np.ndarray, dev: np.ndarray) -> None:
    """Cumulative USD of H1. The vertical line is the first validation day."""
    x = np.arange(len(net))
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.plot(x, np.cumsum(gross * 1000 * SIZE_K), label="gross", color="#4c78a8")
    ax.plot(x, np.cumsum(net * 1000 * SIZE_K), label="net of desk cost", color="#e45756")
    ax.axvline(int(dev.sum()) - 0.5, color="0.35", lw=0.8)
    ax.set_xlabel("trading day (development, then validation)")
    ax.set_ylabel("cumulative USD at USD 3k DV01")
    ax.set_title("XA-1 H1: ES leading ZN, |z| >= 2, held 5 minutes")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(HERE / "h1_cumulative_usd.png", dpi=120)
    plt.close(fig)


def main() -> None:
    """Load the extract, run every pre-registered test and the exploratory search, write results."""
    core.assert_algebra()
    days = core.trading_days()
    dev, val = masks(days)
    fomc_set, rel_set = core.calendar_sets(str(REPO))
    fomc = np.array([d in fomc_set for d in days])
    release = np.array([d in rel_set for d in days])
    print("loading", len(days), flush=True)
    rates, leaders = load_world(days)
    causal = self_check(leaders["ES"].ffclose, rates["ZN"].ffclose, fomc)
    print("selfcheck", causal, flush=True)
    if not causal:
        raise RuntimeError("causal self-check failed")
    costs = desk_costs()
    bundle = primary(rates["ZN"], leaders["ES"], fomc, dev, val, costs["ZN"])
    high, known = leader_vol(leaders["ES"].ffclose, fomc)
    cond = conditioners(bundle["h1"], bundle["beta"], days, dev, fomc, release, high)  # type: ignore[arg-type]
    cells, fam_sr = run_family(rates, leaders, fomc, dev, val, costs)
    search: dict[str, object] = {"rows": [], "srs": [], "key": None, "pack": None}
    _expl_price(rates, leaders, fomc, dev, val, costs, search)
    _expl_rest(
        rates,
        leaders,
        fomc,
        dev,
        val,
        costs,
        search,
        bundle["z"],
        bundle["beta"],  # type: ignore[arg-type]
        release,
        high,
        known,
    )
    write(days, dev, val, fomc, release, rates, leaders, bundle, cond, cells, fam_sr, search, costs)
    for name in ("_probe.py", "_probe2.py", "_h1.py"):
        p = HERE / name
        if p.is_file():
            p.unlink()
    print("wrote", HERE / "results.json", flush=True)


def _rank_row(row: dict[str, object]) -> tuple[bool, float, float]:
    """Same development key as ``dev_score``, for a stored exploratory row."""
    d = row["development"]
    elig = bool(
        d["n_trades"] >= MIN_TRADES
        and d["trades_per_day"] >= MIN_PER_DAY  # type: ignore[index]
        and d["daily_net_bp"] > 0
    )  # type: ignore[index]
    return elig, _finite(d["sharpe_annual"]), _finite(d["nw_t"])  # type: ignore[index]


def _family_best(
    cells: list[dict[str, object]],
    fam_sr: list[float],
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    costs: dict[str, float],
) -> tuple[dict[str, object], float]:
    """Recompute the tradable cell with the highest development Sharpe and its deflated Sharpe."""

    def key(i: int) -> tuple[bool, float]:
        d = cells[i]["development"]
        tradable = bool(d["trades_per_day"] >= MIN_PER_DAY and d["n_trades"] >= MIN_TRADES)  # type: ignore[index]
        return tradable, _finite(d["sharpe_annual"])  # type: ignore[index]

    i = max(range(len(cells)), key=key)
    spec = cells[i]
    panel = rates[str(spec["target"])]
    _b, z, _s, _x, _y = core.features(
        leaders[str(spec["leader"])].ffclose,
        panel.ffclose,
        core.DURATION[str(spec["target"])],
        fomc,
        int(spec["L"]),
    )  # type: ignore[arg-type]
    ev = evaluate(
        catchup(z, float(spec["z"])),
        int(spec["h"]),
        fwd_of(panel, int(spec["h"])),  # type: ignore[arg-type]
        costs[str(spec["target"])],
        dev,
        val,
        panel.open,
        keep=True,
    )
    var = float(np.var(fam_sr, ddof=1))
    return spec, dsr(ev["day"], dev, metrics.daily_sr(ev["day"], dev), len(cells), var)  # type: ignore[arg-type]


def _headline(cells: list[dict[str, object]], cond: list[dict[str, object]]) -> None:
    """Attach one-sided p and Holm p. Conditioners use their two-sided p in the same Holm."""
    raw = [metrics.one_sided_p(float(c["development"]["nw_t"])) for c in cells]  # type: ignore[index]
    raw += [float(c["p_two_sided"]) for c in cond]
    adj = metrics.holm(raw)
    n = len(cells)
    for c, p, one in zip(cells, adj[:n], raw[:n], strict=True):
        c["p_one_sided"] = one
        c["holm_p"] = p
    for c, p in zip(cond, adj[n:], strict=True):
        c["holm_p"] = p


def _money(stats_d: dict[str, object]) -> dict[str, float]:
    """P&L, t and Sharpe only."""
    keys = ("daily_net_bp", "nw_t", "sharpe_annual", "usd_per_day_3k", "trades_per_day", "n_trades")
    return {k: float(stats_d[k]) for k in keys}  # type: ignore[arg-type]


def _kill(desk: dict[str, object]) -> dict[str, object]:
    """Pre-registered kill rules. Holdout is not in this extract."""
    dev_s, val_s = desk["development"], desk["validation"]
    dev_ok = bool(dev_s["daily_net_bp"] > 0 and dev_s["nw_t"] >= 2)  # type: ignore[index]
    val_ok = bool(val_s["daily_net_bp"] > 0)  # type: ignore[index]
    reasons = []
    if not dev_s["daily_net_bp"] > 0:  # type: ignore[index]
        reasons.append("development daily net <= 0")
    if not dev_s["nw_t"] >= 2:  # type: ignore[index]
        reasons.append("development Newey-West t < 2")
    if not val_ok:
        reasons.append("validation daily net <= 0")
    return {
        "development": "pass" if dev_ok else "reject",
        "validation": "pass" if val_ok else "reject",
        "verdict": "eligible_for_holdout" if dev_ok and val_ok else "reject",
        "reasons": reasons,
    }


def write(
    days: list[dt.date],
    dev: np.ndarray,
    val: np.ndarray,
    fomc: np.ndarray,
    release: np.ndarray,
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    bundle: dict[str, object],
    cond: list[dict[str, object]],
    cells: list[dict[str, object]],
    fam_sr: list[float],
    search: dict[str, object],
    costs: dict[str, float],
) -> None:
    """Holm, deflated Sharpe, the figure and results.json. No cost parameters are written."""
    _headline(cells, cond)
    h1, gross = bundle["h1"], bundle["gross"]
    day, panel = h1["day"], h1["panel"]  # type: ignore[index]
    plot_h1(day, gross["day"], dev)  # type: ignore[index]
    best_cell, fam_dsr = _family_best(cells, fam_sr, rates, leaders, fomc, dev, val, costs)
    rows = search["rows"]
    desired, h, fwd, open_, key = search["pack"]  # type: ignore[misc]
    evb = evaluate(desired, h, fwd, costs[key], dev, val, open_, keep=True)
    winner = max(rows, key=_rank_row)  # type: ignore[arg-type]
    got = float(evb["development"]["daily_net_bp"])  # type: ignore[index]
    if abs(float(winner["development"]["daily_net_bp"]) - got) > 1e-6:  # type: ignore[index]
        raise RuntimeError("exploratory best pack does not match the selected row")
    evs = evaluate(desired, h, fwd, stress_of(key, rates), dev, val, open_)
    evg = evaluate(desired, h, fwd, 0.0, dev, val, open_)
    trials = len(cells) + len(rows)  # type: ignore[arg-type]
    var_all = float(np.var(list(fam_sr) + list(search["srs"]), ddof=1))  # type: ignore[arg-type]
    expl_dsr = dsr(evb["day"], dev, metrics.daily_sr(evb["day"], dev), trials, var_all)  # type: ignore[arg-type]
    beta = bundle["beta"]

    def share(mask: np.ndarray) -> dict[str, float]:
        v = beta[mask & np.isfinite(beta)]  # type: ignore[index]
        return {
            "n_days": float(len(v)),
            "share_negative": float((v < 0).mean()),
            "median": float(np.median(v)),
        }

    early = dev & np.array([d <= MDP2_END for d in days])
    pos = {
        f"{c['leader']}|{c['target']}|L{c['L']}|h{c['h']}|z{c['z']}": {
            "development": _money(c["development"]),
            "validation": _money(c["validation"]),  # type: ignore[arg-type]
            "holm_p": c["holm_p"],
        }
        for c in cells
        if c["development"]["daily_net_bp"] > 0 and c["validation"]["daily_net_bp"] > 0
    }  # type: ignore[index]
    slim = sorted(rows, key=_rank_row, reverse=True)  # type: ignore[arg-type]
    payload = _payload(
        days,
        dev,
        val,
        fomc,
        release,
        rates,
        leaders,
        bundle,
        cond,
        cells,
        best_cell,
        fam_dsr,
        winner,
        evb,
        evs,
        evg,
        expl_dsr,
        trials,
        share,
        early,
        panel,
        day,
        pos,
        slim,
    )
    payload = _preserve_round2(payload)
    text = json.dumps(metrics.clean(payload), indent=1)
    for bad in ("c1_bp", "c2_bp", "cost1", "cost2", "round_trip", "dv01_min", "dv01_max"):
        if bad in text:
            raise RuntimeError(f"refusing to write {bad}")
    (HERE / "results.json").write_text(text + "\n")


def _preserve_round2(payload: dict[str, object]) -> dict[str, object]:
    """Keep round-2 keys when this round-1 writer replaces results.json."""
    path = HERE / "results.json"
    if not path.is_file():
        return payload
    old = json.loads(path.read_text())
    for key in ("round2_declared", "round2_development_locked", "round2_followup"):
        if key in old and key not in payload:
            payload[key] = old[key]
    return payload


def _payload(
    days: list[dt.date],
    dev: np.ndarray,
    val: np.ndarray,
    fomc: np.ndarray,
    release: np.ndarray,
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    bundle: dict[str, object],
    cond: list[dict[str, object]],
    cells: list[dict[str, object]],
    best_cell: dict[str, object],
    fam_dsr: float,
    winner: dict[str, object],
    evb: dict[str, object],
    evs: dict[str, object],
    evg: dict[str, object],
    expl_dsr: float,
    trials: int,
    share: object,
    early: np.ndarray,
    panel: np.ndarray,
    day: np.ndarray,
    pos: dict[str, object],
    slim: list[dict[str, object]],
) -> dict[str, object]:
    """The JSON document. ``share`` is the beta-sign closure."""
    h1 = bundle["h1"]
    spec = {
        k: winner[k] for k in ("kind", "leader", "target", "L", "h", "z", "filter") if k in winner
    }
    keys = ("kind", "leader", "target", "L", "h", "z", "filter")
    top = []
    searched = []
    keep_d = ("daily_net_bp", "nw_t", "sharpe_annual", "trades_per_day", "n_trades")
    keep_v = ("daily_net_bp", "nw_t", "sharpe_annual", "trades_per_day")
    for row in slim:
        spec_row = {k: row[k] for k in keys if k in row}
        top.append(spec_row | {"development": row["development"], "validation": row["validation"]})
        searched.append(
            spec_row
            | {"development": {k: row["development"][k] for k in keep_d}}
            | {"validation": {k: row["validation"][k] for k in keep_v}}
        )
    top = top[:5]
    return {
        "study": "XA-1",
        "researcher": "grok",
        "size_k_dv01": SIZE_K,
        "causal_selfcheck": True,
        "n_tests": len(cells) + len(cond),
        "h1": {
            "desk": _windows(h1),
            "gross": _windows(bundle["gross"]),  # type: ignore[arg-type]
            "stress": _windows(bundle["stress"]),  # type: ignore[arg-type]
            "concentration": {
                "development": metrics.concentration(day, days, dev),
                "validation": metrics.concentration(day, days, val),
            },
            "by_year": metrics.by_year(day, days),
            "mdp2_development": {
                "through_2015_11_19": metrics.summarize(day, panel, early),
                "after": metrics.summarize(day, panel, dev & ~early),
            },
            "fade_share_of_fires": bundle["fade_share"],
            "beta_sign": {"development": share(dev), "validation": share(val)},  # type: ignore[operator]
            "kill": _kill(h1),
        },  # type: ignore[arg-type]
        "beta0": _windows(bundle["beta0"]),  # type: ignore[arg-type]
        "beta0_contrast": {
            "development": paired(day, bundle["beta0"]["day"], dev),  # type: ignore[index]
            "validation": paired(day, bundle["beta0"]["day"], val),
        },  # type: ignore[index]
        "placebo": _windows(bundle["placebo"]),  # type: ignore[arg-type]
        "family": {
            "n_cells": len(cells),
            "n_conditioners": len(cond),
            "best": best_cell,
            "best_deflated_sharpe": fam_dsr,
            "n_positive_dev_and_val": len(pos),
            "cells": cells,
        },
        "conditioners": cond,
        "desk_view": pos,
        "exploratory": {
            "label": "EXPLORATORY",
            "n_exploratory": len(slim),
            "n_family": len(cells),
            "n_variants_evaluated": trials,
            "best_spec": spec,
            "eligible": bool(
                evb["development"]["daily_net_bp"] > 0  # type: ignore[index]
                and evb["development"]["n_trades"] >= MIN_TRADES
                and evb["development"]["trades_per_day"] >= MIN_PER_DAY
            ),  # type: ignore[index]
            "desk": _windows(evb),
            "stress": _windows(evs),
            "gross": _windows(evg),
            "concentration": {
                "development": metrics.concentration(evb["day"], days, dev),  # type: ignore[arg-type]
                "validation": metrics.concentration(evb["day"], days, val),
            },  # type: ignore[arg-type]
            "deflated_sharpe": expl_dsr,
            "top5": top,
            "searched": searched,
            "n_positive_dev_and_val": sum(
                1
                for r in slim
                if r["development"]["daily_net_bp"] > 0  # type: ignore[index]
                and r["validation"]["daily_net_bp"] > 0
            ),
        },  # type: ignore[index]
        "data": {
            "trading_days": len(days),
            "development_days": int(dev.sum()),
            "validation_days": int(val.sum()),
            "first": str(days[0]),
            "last": str(days[-1]),
            "fomc_scheduled_days": int(fomc.sum()),
            "release_0830_days": int(release.sum()),
            "ticks": {r: sorted({round(float(t), 8) for t in rates[r].tick}) for r in RATE_ROOTS},
            "tick_fallbacks": {r: rates[r].n_fallback_tick for r in RATE_ROOTS},
            "duplicate_minutes": {
                **{r: rates[r].n_dup for r in RATE_ROOTS},
                **{("x" + r): leaders[r].n_dup for r in LEADERS},
            },
        },
    }


if __name__ == "__main__":
    main()
