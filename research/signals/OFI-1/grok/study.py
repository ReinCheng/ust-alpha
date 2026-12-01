"""OFI-1 trade-flow imbalance study. Recomputes every number from the extract.

Run from the repo root:

    .venv/bin/python research/signals/OFI-1/grok/study.py

Desk-cost parameters are used in memory and are not written. Exploratory rules are
ranked on development annual Sharpe only, among rules with at least 250 trades.
"""

from __future__ import annotations

import csv
import json
import math
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from ofi_engine import positions, shift_days, window_packs
from ofi_panel import (
    BASKET,
    CLOCK_I,
    DURATION,
    M0,
    N_CLOCK,
    ROOTS,
    Panel,
    _yield_bp,
    build_panel,
    trading_days,
)
from ofi_stats import (
    annual_sharpe,
    by_year,
    concentration,
    deflated_sharpe,
    holm_adjust,
    one_sided_p,
    sharpe_moments,
    two_sided_p,
)

from ustalpha.eval.desk_cost import DeskCost, load, nw_t
from ustalpha.studies import ofi1

OUT = Path(__file__).resolve().parent
TODAY = "2026-12-01"
MIN_TRADES = 250


def repo_root() -> Path:
    """Directory that holds ``configs/calendars``."""
    for cand in Path(__file__).resolve().parents:
        if (cand / "configs" / "calendars" / "fomc_events.csv").is_file():
            return cand
    msg = "repo root not found"
    raise FileNotFoundError(msg)


def spec(**kwargs: Any) -> dict[str, Any]:
    """One rule. ``thr_key`` identifies the cached causal threshold."""
    row: dict[str, Any] = {
        "structure": "outright",
        "direction": "continuation",
        "scale": "percentile",
        "size": "sign",
        "side": "both",
        "clocks": "all",
        "days": "all",
        "q": 0.8,
        "L": 5,
        "h": 5,
        "trail": 20,
        "min_hist": 10,
    }
    row.update(kwargs)
    if "thr_key" not in row:
        row["thr_key"] = "|".join(
            str(row.get(k)) for k in ("structure", "book", "predictor", "leg_a", "leg_b", "L")
        )
    return row


def clean(value: Any) -> Any:
    """JSON value. Non-finite floats become null. Tuples become lists."""
    if isinstance(value, dict):
        return {str(key): clean(val) for key, val in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        raw = value.tolist() if isinstance(value, np.ndarray) else value
        return [clean(val) for val in raw]
    if isinstance(value, (np.floating, float)):
        out = float(value)
        return None if not math.isfinite(out) else out
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (np.integer, int)) and not isinstance(value, bool):
        return int(value)
    return value


def public_rule(row: dict[str, Any]) -> dict[str, Any]:
    """Spec fields that are not arrays and not the desk cost."""
    skip = {"thr_key"}
    return {
        key: value for key, value in row.items() if key not in skip and not str(key).startswith("_")
    }


def day_selector(row: dict[str, Any], flags: dict[str, np.ndarray], n_days: int) -> np.ndarray:
    """Sessions the rule is allowed to trade. The filter is known before the session."""
    label = str(row.get("days", "all"))
    if label == "all":
        return np.ones(n_days, dtype=bool)
    if label == "not_release":
        return ~flags["release"]
    return flags[label]


def rv_high(panel: Panel) -> np.ndarray:
    """True when the prior 20-session ZN range exceeds its own prior median.

    The session range is the 08:35 open to the 15:00 open, in yield bp. Both the
    20-day standard deviation and the median use earlier sessions only.
    """
    j_open = int(CLOCK_I[0])
    j_close = 15 * 60 - M0
    entry = panel.open["ZN"][:, j_open]
    exit_ = np.array(panel.open["ZN"][:, j_close], copy=True)
    missing = ~np.isfinite(exit_)
    exit_[missing] = panel.close["ZN"][missing, j_close - 1]
    session = _yield_bp(entry, exit_, DURATION["ZN"])
    flag = np.zeros(len(panel.days), dtype=bool)
    for seg in np.unique(panel.segment):
        if int(seg) < 0:
            continue
        idx = np.flatnonzero(panel.segment == seg)
        rv = np.full(idx.size, np.nan)
        for i in range(20, idx.size):
            window = session[idx[i - 20 : i]]
            window = window[np.isfinite(window)]
            if window.size >= 10:
                rv[i] = float(window.std(ddof=1))
        for i in range(80, idx.size):
            hist = rv[max(0, i - 252) : i]
            hist = hist[np.isfinite(hist)]
            if hist.size >= 60 and np.isfinite(rv[i]) and rv[i] > float(np.median(hist)):
                flag[idx[i]] = True
    return flag


def load_flags(panel: Panel) -> tuple[dict[str, np.ndarray], dict[str, int]]:
    """Scheduled 08:30 releases, scheduled FOMC dates, and the causal volatility flag."""
    root = repo_root()
    fomc = pd.read_csv(root / "configs" / "calendars" / "fomc_events.csv")
    scheduled = set(pd.to_datetime(fomc.loc[fomc["scheduled"].astype(int).eq(1), "date"]).dt.date)
    bls = pd.read_csv(root / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    releases = set(pd.to_datetime(bls.loc[bls["time_et"].astype(str).eq("08:30"), "date"]).dt.date)
    days = panel.days
    flags = {
        "release": np.asarray([day in releases for day in days], dtype=bool),
        "fomc": np.asarray([day in scheduled for day in days], dtype=bool),
        "rv_high": rv_high(panel),
    }
    counts = {
        "n_release_dates_in_calendar": len(releases),
        "n_scheduled_fomc_dates": len(scheduled),
    }
    return flags, counts


def assert_causal(panel: Panel) -> dict[str, Any]:
    """Corrupting bars and flow from t on leaves the imbalance at t unchanged.

    A window that wrongly included the entry minute must change. That is the power check.
    """
    level = panel.imbalance("ZN", 5)
    rows = np.flatnonzero(panel.day_mask("development"))
    day = int(rows[120])
    clock = 40
    j0 = int(CLOCK_I[0])
    minute = j0 + clock
    saved = float(level[day, clock])
    buy = np.diff(panel.cs_buy["ZN"], axis=1, prepend=0.0)
    sell = np.diff(panel.cs_sell["ZN"], axis=1, prepend=0.0)
    buy2 = np.array(buy, copy=True)
    sell2 = np.array(sell, copy=True)
    buy2[day, minute:] = 12_345.0
    sell2[day, minute:] = 0.0
    buy2[day + 1 :] = 0.0
    sell2[day + 1 :] = 0.0
    cs_buy = np.cumsum(buy2, axis=1)
    cs_sell = np.cumsum(sell2, axis=1)
    num = (cs_buy[day, minute - 1] - cs_buy[day, minute - 6]) - (
        cs_sell[day, minute - 1] - cs_sell[day, minute - 6]
    )
    den = (cs_buy[day, minute - 1] - cs_buy[day, minute - 6]) + (
        cs_sell[day, minute - 1] - cs_sell[day, minute - 6]
    )
    if (
        den == 0.0
        or not math.isfinite(saved)
        or not math.isclose(saved, num / den, rel_tol=0.0, abs_tol=1e-8)
    ):
        msg = "decision at t changed after corrupting bars and flow from t on"
        raise AssertionError(msg)
    inclusive = float(
        buy[day, minute - 5 : minute + 1].sum() - sell[day, minute - 5 : minute + 1].sum()
    )
    corrupted = float(
        buy2[day, minute - 5 : minute + 1].sum() - sell2[day, minute - 5 : minute + 1].sum()
    )
    if math.isclose(inclusive, corrupted, abs_tol=1e-6):
        msg = "causality check has no power on this clock"
        raise AssertionError(msg)
    return {
        "passed": True,
        "day": panel.days[day].isoformat(),
        "clock_index": clock,
        "root": "ZN",
        "L": 5,
    }


def execute(
    panel: Panel,
    rule: dict[str, Any],
    flags: dict[str, np.ndarray],
    cache: dict[tuple[Any, ...], np.ndarray],
    windows: tuple[str, ...],
    *,
    extra: np.ndarray | None = None,
) -> dict[str, Any]:
    """One position path, then a pack for each named window."""
    day_ok = day_selector(rule, flags, len(panel.days))
    pos, fwd, stress, cost, thr = positions(panel, rule, day_ok, cache)
    out: dict[str, Any] = {"pos": pos, "fwd": fwd, "stress_bp": stress, "cost_bp": cost, "thr": thr}
    for window in windows:
        rows = panel.window == window
        if extra is not None:
            rows = rows & extra
        out[window] = window_packs(pos, fwd, stress, cost, thr, rows=rows)
    return out


def flow_regression(panel: Panel, window: str) -> dict[str, float | int | str]:
    """Next 5-minute yield bp on I_5 and the past 5-minute yield bp. Day-clustered OLS."""
    level = panel.imbalance("ZN", 5)
    past = panel.past_return("ZN", 5)
    fwd = panel.forward("ZN", 5)
    clocks = np.arange(0, N_CLOCK, 5)
    idx = np.flatnonzero(panel.window == window)
    yy = fwd[np.ix_(idx, clocks)].ravel()
    ii = level[np.ix_(idx, clocks)].ravel()
    rr = past[np.ix_(idx, clocks)].ravel()
    groups = np.repeat(idx, clocks.size)
    ok = np.isfinite(yy) & np.isfinite(ii) & np.isfinite(rr)
    design = np.column_stack([np.ones(int(ok.sum())), ii[ok], rr[ok]])
    both = sm.OLS(yy[ok], design).fit(cov_type="cluster", cov_kwds={"groups": groups[ok]})
    only = sm.OLS(yy[ok], design[:, [0, 2]]).fit(
        cov_type="cluster", cov_kwds={"groups": groups[ok]}
    )
    return {
        "n": int(ok.sum()),
        "coef_imbalance": float(both.params[1]),
        "t_imbalance": float(both.tvalues[1]),
        "coef_past_return": float(both.params[2]),
        "t_past_return": float(both.tvalues[2]),
        "r2": float(both.rsquared),
        "r2_return_only": float(only.rsquared),
        "design": "every 5th clock, standard errors clustered by session",
    }


def same_trade_contrast(h1: dict[str, Any], panel: Panel, window: str) -> dict[str, float | int]:
    """On H1 entries, flow sign versus the sign of the past return. Two-sided t of the daily gap."""
    pos = h1["pos"]
    fwd = h1["fwd"]
    past = panel.past_return("ZN", 5)
    flow_pos = pos
    price_pos = np.zeros_like(pos)
    taken = np.abs(pos) > 0.0
    price_pos[taken] = np.sign(past[taken])
    usable = taken & (np.abs(price_pos) == 1.0)
    cost = float(h1["cost_bp"])
    flow_net = np.where(usable, flow_pos * fwd - np.abs(flow_pos) * cost, 0.0)
    price_net = np.where(usable, price_pos * fwd - np.abs(price_pos) * cost, 0.0)
    rows = h1[window]["use"]
    gap = (flow_net - price_net).sum(axis=1)[rows]
    return {
        "n_days": int(rows.sum()),
        "daily_gap_bp": float(np.mean(gap)) if rows.any() else math.nan,
        "nw_t": float(nw_t(gap)),
        "p_two_sided": two_sided_p(float(nw_t(gap))),
        "note": "positive means the flow sign beat the past-return sign on the same H1 entries",
    }


def _legs(rule: dict[str, Any]) -> tuple[str, ...]:
    """Roots whose fitted cost range must contain the order size."""
    structure = str(rule["structure"])
    if structure == "basket":
        return BASKET
    if structure == "curve":
        return (str(rule["leg_a"]), str(rule["leg_b"]))
    return (str(rule["book"]),)


def _in_range(models: dict[str, DeskCost], rule: dict[str, Any], dv01_k: float) -> bool:
    """True when every leg's fitted DV01 interval contains ``dv01_k``."""
    return all(models[root].dv01_min_k <= dv01_k <= models[root].dv01_max_k for root in _legs(rule))


def round_trip(models: dict[str, DeskCost], rule: dict[str, Any], dv01_k: float) -> float:
    """Round-trip yield bp at ``dv01_k``. Curves add the legs. A basket averages them."""
    structure = str(rule["structure"])
    if structure == "basket":
        return float(np.mean([models[root].round_trip_bp(dv01_k) for root in BASKET]))
    if structure == "curve":
        return models[str(rule["leg_a"])].round_trip_bp(dv01_k) + models[
            str(rule["leg_b"])
        ].round_trip_bp(dv01_k)
    if structure == "cross":
        return models[str(rule["book"])].round_trip_bp(dv01_k)
    if structure == "momentum":
        return models[str(rule["book"])].round_trip_bp(dv01_k)
    return models[str(rule["book"])].round_trip_bp(dv01_k)


def size_view(
    models: dict[str, DeskCost], rule: dict[str, Any], pack: dict[str, Any]
) -> dict[str, Any]:
    """Sharpe and USD/day at integer sizes inside the fitted range, plus the closed-form size."""
    curve: list[dict[str, float]] = []
    best_k = 0.0
    best_usd = 0.0
    for k in range(1, 21):
        if not _in_range(models, rule, float(k)):
            continue
        cost = round_trip(models, rule, float(k))
        net = pack["daily_gross"] - pack["daily_abs"] * cost
        usd = float(np.mean(net) * 1000.0 * k) if net.size else math.nan
        curve.append(
            {
                "dv01_k": float(k),
                "annual_sharpe": annual_sharpe(net),
                "nw_t": float(nw_t(net)),
                "usd_per_day": usd,
            }
        )
        if math.isfinite(usd) and usd > best_usd:
            best_k, best_usd = float(k), usd
    closed: dict[str, float] | None = None
    if rule["structure"] == "outright" and math.isfinite(pack["unit_gross_bp"]):
        k_star, pnl = models[str(rule["book"])].max_pnl_size(float(pack["unit_gross_bp"]), orders=2)
        closed = {"dv01_k": k_star, "usd_per_trade": pnl}
    return {
        "grid_best_dv01_k": best_k,
        "grid_best_usd_per_day": best_usd,
        "closed_form": closed,
        "by_size": curve,
    }


def minute_corr(tick: Panel, true: Panel) -> dict[str, float | int]:
    """One-minute ZN imbalance correlation of the tick rule and true flow."""
    common = sorted(set(tick.days) & set(true.days))
    tick_at = {day: i for i, day in enumerate(tick.days)}
    true_at = {day: i for i, day in enumerate(true.days)}
    left = tick.imbalance("ZN", 1)
    right = true.imbalance("ZN", 1)
    paired_l = np.concatenate([left[tick_at[day]] for day in common])
    paired_r = np.concatenate([right[true_at[day]] for day in common])
    ok = np.isfinite(paired_l) & np.isfinite(paired_r)
    corr = float(np.corrcoef(paired_l[ok], paired_r[ok])[0, 1]) if int(ok.sum()) > 10 else math.nan
    return {"n_minutes": int(ok.sum()), "n_days": len(common), "corr_I1": corr}


def is_h1(rule: dict[str, Any]) -> bool:
    """The pre-registered ZN continuation cell."""
    return (
        rule["structure"] == "outright"
        and rule["book"] == "ZN"
        and rule["direction"] == "continuation"
        and rule["scale"] == "percentile"
        and int(rule["L"]) == 5
        and int(rule["h"]) == 5
        and float(rule["q"]) == 0.8
        and rule["size"] == "sign"
        and rule["clocks"] == "all"
        and rule["days"] == "all"
        and rule["side"] == "both"
    )


def slim(pack: dict[str, Any]) -> dict[str, Any]:
    """Desk and stress headlines without daily arrays."""
    return {"desk": pack["desk"], "stress": pack["stress"]}


def verdict(dev: dict[str, Any], val: dict[str, Any]) -> dict[str, str]:
    """Kill rules 1 and 2. The holdout is outside this study."""
    dev_net = float(dev["desk"]["daily_net_bp"])
    dev_t = float(dev["desk"]["nw_t"])
    val_net = float(val["desk"]["daily_net_bp"])
    if not (dev_net > 0.0 and dev_t >= 2.0):
        return {
            "status": "reject",
            "rule": "kill 1",
            "detail": "development daily net <= 0 or NW t < 2",
        }
    if not val_net > 0.0:
        return {"status": "reject", "rule": "kill 2", "detail": "validation daily net <= 0"}
    return {
        "status": "eligible_for_holdout",
        "rule": "kills 1 and 2 passed",
        "detail": "holdout is not run in this study",
    }


def _cell(rule: dict[str, Any], ran: dict[str, Any], sided: str) -> dict[str, Any]:
    """One Holm row. Development t is the tested statistic."""
    t_stat = float(ran["development"]["desk"]["nw_t"])
    p_value = one_sided_p(t_stat) if sided == "one" else two_sided_p(t_stat)
    return {
        "rule": public_rule(rule),
        "development": slim(ran["development"]),
        "validation": slim(ran["validation"]),
        "p": p_value,
        "sided": sided,
    }


def run_preregistered(
    panel: Panel,
    flags: dict[str, np.ndarray],
    cache: dict[tuple[Any, ...], np.ndarray],
    years: np.ndarray,
) -> dict[str, Any]:
    """Family, H1 headline, H2, conditioners, placebo, momentum and the regression."""
    tests: list[dict[str, Any]] = []
    positive: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    h1_run: dict[str, Any] | None = None
    h1_rule: dict[str, Any] | None = None
    for i, rule in enumerate(family_rules()):
        if i % 40 == 0:
            print("family", i, flush=True)
        ran = execute(panel, rule, flags, cache, ("development", "validation"))
        tests.append(_cell(rule, ran, "one"))
        dev_net = float(ran["development"]["desk"]["daily_net_bp"])
        val_net = float(ran["validation"]["desk"]["daily_net_bp"])
        if dev_net > 0.0 and val_net > 0.0:
            positive.append((rule, ran["development"], ran["validation"]))
        if is_h1(rule):
            h1_run, h1_rule = ran, rule
    if h1_run is None or h1_rule is None:
        msg = "H1 cell missing from the family"
        raise RuntimeError(msg)
    conditioners: list[dict[str, Any]] = []
    for clocks, days, name in (
        ("morning", "all", "tod_morning"),
        ("midday", "all", "tod_midday"),
        ("afternoon", "all", "tod_afternoon"),
        ("all", "release", "release_0830"),
        ("fomc_hour", "fomc", "fomc_1400_1455"),
        ("all", "rv_high", "rv_above_median"),
        ("settle", "all", "settle_1450_1455"),
    ):
        rule = spec(book="ZN", L=5, h=5, q=0.8, clocks=clocks, days=days, name=name)
        ran = execute(panel, rule, flags, cache, ("development", "validation"))
        cell = _cell(rule, ran, "two")
        tests.append(cell)
        conditioners.append(cell)
    h2 = spec(book="ZN", L=5, h=5, q=0.90, direction="reversal", name="H2")
    h2_run = execute(panel, h2, flags, cache, ("development", "validation"))
    tests.append(_cell(h2, h2_run, "one"))
    adjusted = holm_adjust(np.asarray([float(row["p"]) for row in tests], dtype=np.float64))
    for row, p_value in zip(tests, adjusted, strict=True):
        row["holm_p"] = float(p_value)
    momentum = spec(structure="momentum", book="ZN", L=5, h=5, q=0.8, name="price_momentum")
    mom_run = execute(panel, momentum, flags, cache, ("development", "validation"))
    placebo_rule = spec(book="ZN", L=5, h=5, q=0.8, name="placebo", thr_key=h1_rule["thr_key"])
    placebo_rule["_level"] = shift_days(
        panel.imbalance("ZN", 5), panel.segment, np.random.default_rng(1)
    )
    placebo_run = execute(panel, placebo_rule, flags, cache, ("development", "validation"))
    return {
        "tests": tests,
        "positive": positive,
        "h1_rule": h1_rule,
        "h1_run": h1_run,
        "h2_rule": h2,
        "h2_run": h2_run,
        "conditioners": conditioners,
        "momentum_rule": momentum,
        "momentum_run": mom_run,
        "placebo_rule": placebo_rule,
        "placebo_run": placebo_run,
        "regression": {
            "development": flow_regression(panel, "development"),
            "validation": flow_regression(panel, "validation"),
        },
        "contrast": {
            "development": same_trade_contrast(h1_run, panel, "development"),
            "validation": same_trade_contrast(h1_run, panel, "validation"),
        },
        "years": years,
    }


def run_exploratory(
    panel: Panel,
    flags: dict[str, np.ndarray],
    cache: dict[tuple[Any, ...], np.ndarray],
) -> dict[str, Any]:
    """Development search. The winner is the highest annual Sharpe with at least 250 trades."""
    rules = exploratory_rules()
    sharpes: list[float] = []
    board: list[tuple[float, dict[str, Any]]] = []
    best: tuple[float, dict[str, Any], dict[str, Any]] | None = None
    fallback: tuple[float, dict[str, Any], dict[str, Any]] | None = None
    for i, rule in enumerate(rules):
        if i % 50 == 0:
            print("explore", i, flush=True)
        ran = execute(panel, rule, flags, cache, ("development",))
        dev = ran["development"]
        sr = float(dev["desk"]["annual_sharpe"])
        sharpes.append(sr)
        board.append(
            (
                sr if math.isfinite(sr) else -1e9,
                {"rule": public_rule(rule), "development": slim(dev)},
            )
        )
        n_trades = int(dev["desk"]["n_trades"])
        if math.isfinite(sr) and (fallback is None or sr > fallback[0]):
            fallback = (sr, rule, ran)
        if n_trades >= MIN_TRADES and math.isfinite(sr) and (best is None or sr > best[0]):
            best = (sr, rule, ran)
    chosen = best if best is not None else fallback
    board.sort(key=lambda item: item[0], reverse=True)
    return {
        "rules": rules,
        "sharpes": sharpes,
        "chosen": chosen,
        "top": [row for _, row in board[:12]],
        "logged": [row for _, row in board],
        "met_trade_floor": best is not None,
    }


def _dsr(daily: np.ndarray, sharpes: list[float], n_trials: int) -> dict[str, Any]:
    """Deflated Sharpe of one daily series against a list of trial annual Sharpes."""
    per_day = [value / math.sqrt(252.0) for value in sharpes if math.isfinite(value)]
    variance = float(np.var(per_day, ddof=1)) if len(per_day) > 2 else math.nan
    sr, skew, kurt = sharpe_moments(daily)
    return deflated_sharpe(
        sr, int(np.isfinite(daily).sum()), n_trials, skew, kurt, sr_variance=variance
    )


def _degraded(panel: Panel) -> np.ndarray:
    """True on sessions the condition file marks degraded."""
    cond = pd.read_parquet(ofi1.study_dir() / "dataset_condition.parquet")
    cond["date"] = pd.to_datetime(cond["date"]).dt.date
    bad = set(cond.loc[cond["condition"].eq("degraded"), "date"].tolist())
    return np.asarray([day in bad for day in panel.days], dtype=bool)


def _paired(
    left: Panel, left_pack: dict[str, Any], right: Panel, right_pack: dict[str, Any]
) -> dict[str, float | int]:
    """Daily desk-net gap, true flow minus tick rule, on sessions scored by both."""

    def mapping(book: Panel, pack: dict[str, Any]) -> dict[date, float]:
        idx = np.flatnonzero(pack["use"])
        return {
            book.days[int(i)]: float(pnl) for i, pnl in zip(idx, pack["daily_desk"], strict=True)
        }

    a = mapping(left, left_pack)
    b = mapping(right, right_pack)
    keys = sorted(set(a) & set(b))
    gap = np.asarray([a[day] - b[day] for day in keys], dtype=np.float64)
    return {
        "n_days": len(keys),
        "daily_gap_true_minus_tick_bp": float(gap.mean()) if keys else math.nan,
        "nw_t": float(nw_t(gap)) if keys else math.nan,
    }


def _payload(
    *,
    panel: Panel,
    day_audit: dict[str, Any],
    flag_counts: dict[str, int],
    check: dict[str, Any],
    pre: dict[str, Any],
    explored: dict[str, Any],
    best_rule: dict[str, Any],
    best_dev_run: dict[str, Any],
    best_val: dict[str, Any],
    true_panel: Panel,
    h1_true: dict[str, Any],
    h1_tick: dict[str, Any],
    best_true: dict[str, Any],
    best_tick: dict[str, Any],
    h1_clean: dict[str, Any],
    models: dict[str, DeskCost],
    bad: np.ndarray,
) -> dict[str, Any]:
    """Assemble the delivered JSON. Desk-cost parameters and raw prices are omitted."""
    years = panel.years()
    h1 = pre["h1_run"]
    family = [row for row in pre["tests"] if row["rule"].get("name") == "family"]
    fam_sharpes = [float(row["development"]["desk"]["annual_sharpe"]) for row in family]

    def _finite_sr(row: dict[str, Any]) -> float:
        value = float(row["development"]["desk"]["annual_sharpe"])
        return value if math.isfinite(value) else -1e9

    best_family = max(family, key=_finite_sr)
    views = []
    for rule, dev, val in pre["positive"]:
        views.append(
            {
                "rule": public_rule(rule),
                "development": size_view(models, rule, dev),
                "validation": size_view(models, rule, val),
            }
        )
    fwd = panel.forward("ZN", 5)
    dev_rows = panel.day_mask("development")
    n_explore = len(explored["rules"])
    n_pre = len(pre["tests"])
    return {
        "signal": "OFI-1",
        "researcher": "grok",
        "as_of": TODAY,
        "self_check": check,
        "data": {
            "trading_days": day_audit,
            "windows": {
                name: int((panel.window == name).sum())
                for name in ("development", "validation", "calibration")
            },
            "contracts": panel.audit,
            "true_flow_contracts": true_panel.audit,
            "flags": flag_counts,
            "degraded_sessions": int(bad.sum()),
            "zn_5m_forward_yield_bp_std_development": float(np.nanstd(fwd[dev_rows])),
            "flow_corr_calibration": minute_corr(panel, true_panel),
        },
        "h1": {
            "rule": public_rule(pre["h1_rule"]),
            "development": published(h1["development"], years, leave_one_out=True),
            "validation": published(h1["validation"], years, leave_one_out=True),
            "excluding_degraded": {
                "development": slim(h1_clean["development"]),
                "validation": slim(h1_clean["validation"]),
            },
            "kill": verdict(h1["development"], h1["validation"]),
            "deflated_sharpe_diagnostic": _dsr(h1["development"]["daily_desk"], fam_sharpes, n_pre),
        },
        "placebo": {
            "method": (
                "seed 1, one donor day from the previous 20 in-segment sessions, real H1 threshold"
            ),
            "rule": public_rule(pre["placebo_rule"]),
            "development": published(pre["placebo_run"]["development"], years, leave_one_out=False),
            "validation": published(pre["placebo_run"]["validation"], years, leave_one_out=False),
        },
        "flow_beyond_price": {
            "price_momentum": {
                "rule": public_rule(pre["momentum_rule"]),
                "development": slim(pre["momentum_run"]["development"]),
                "validation": slim(pre["momentum_run"]["validation"]),
            },
            "regression": pre["regression"],
            "same_entries": pre["contrast"],
        },
        "h2": {
            "rule": public_rule(pre["h2_rule"]),
            "development": published(pre["h2_run"]["development"], years, leave_one_out=False),
            "validation": published(pre["h2_run"]["validation"], years, leave_one_out=False),
            "holm_p": next(
                row["holm_p"] for row in pre["tests"] if row["rule"].get("name") == "H2"
            ),
        },
        "family": family,
        "conditioners": pre["conditioners"],
        "n_holm_tests": n_pre,
        "family_best_development": best_family,
        "desk_view_positive_cells": views,
        "exploratory": {
            "label": "EXPLORATORY",
            "selection": "max development annual Sharpe among rules with at least 250 trades",
            "n_variants": n_explore,
            "met_trade_floor": explored["met_trade_floor"],
            "best_rule": public_rule(best_rule),
            "development": published(best_dev_run["development"], years, leave_one_out=True),
            "validation": published(best_val["validation"], years, leave_one_out=True),
            "top_development": explored["top"],
            "deflated_sharpe": _dsr(
                best_dev_run["development"]["daily_desk"], explored["sharpes"], n_explore
            ),
            "deflated_sharpe_with_family": _dsr(
                best_dev_run["development"]["daily_desk"],
                explored["sharpes"] + fam_sharpes,
                n_explore + 336,
            ),
        },
        "calibration": {
            "use": "design only; the year was seen by the round-3 quick tests; not a holdout",
            "h1_true_flow": published(
                h1_true["calibration"], true_panel.years(), leave_one_out=True
            ),
            "h1_tick_rule": published(h1_tick["calibration"], years, leave_one_out=False),
            "best_true_flow": published(
                best_true["calibration"], true_panel.years(), leave_one_out=False
            ),
            "best_tick_rule": published(best_tick["calibration"], years, leave_one_out=False),
            "h1_true_minus_tick": _paired(
                true_panel, h1_true["calibration"], panel, h1_tick["calibration"]
            ),
            "best_true_minus_tick": _paired(
                true_panel, best_true["calibration"], panel, best_tick["calibration"]
            ),
        },
        "n_variants_evaluated": n_pre + 2 + n_explore,
        "deviations": [
            (
                "Holm covers 336 family cells, 7 conditioners and H2 (344), "
                "not the pre-registration count of 341."
            ),
            "The basket is ZF, ZN, ZB and UB. TN starts on 2016-01-12 and is excluded.",
            (
                "A threshold uses earlier sessions in its segment. "
                "Validation may use late 2018. Calibration does not use 2022."
            ),
            "The first 10 in-segment sessions have no threshold and stay out of the daily mean.",
            (
                "Reversal cells, including H2, use the percentile of the absolute past return "
                "and take minus the flow sign."
            ),
            "A missing exit open uses the last close with start in [t, t+h) on the same contract.",
            "Gross yield bp is not stored. The desk round-trip cost is not a field of this file.",
            "Basket P&L is the mean of four legs, each charged a USD 3k DV01 round trip.",
            "The past return is the open at t-L to the close of the bar that ends at t.",
            "Placebo seed is 1. The donor is one of the previous 20 in-segment sessions.",
            "A new entry is allowed at the exit clock. The hold is flat overnight.",
            "The first trading day in the extract is 2010-06-08.",
            "Yield bp is 10000 times the price change, divided by price and by duration.",
            "This folder's trials.csv logs every evaluated rule. The repo log is Claude's.",
        ],
    }


def _write_trials(payload: dict[str, Any], logged: list[dict[str, Any]]) -> None:
    """One row per evaluated rule, in this folder. Claude owns the repo-level trials log."""
    rows: list[dict[str, Any]] = []

    def add(rule: dict[str, Any], desk: dict[str, Any], decision: str, notes: str) -> None:
        rows.append(
            {
                "date": TODAY,
                "signal": "OFI-1",
                "version": "v1",
                "params": json.dumps(rule, default=str),
                "target": rule.get("book", rule.get("structure")),
                "h": rule.get("h"),
                "ic": "",
                "ic_t": desk.get("nw_t"),
                "net_bp_per_trade": desk.get("mean_net_bp_per_trade"),
                "sharpe": desk.get("annual_sharpe"),
                "n_obs": desk.get("n_days"),
                "gate_reached": decision,
                "decision": decision,
                "notes": notes,
            }
        )

    for row in payload["family"]:
        add(row["rule"], row["development"]["desk"], "family", "development")
    for row in payload["conditioners"]:
        add(row["rule"], row["development"]["desk"], "conditioner", "development")
    add(payload["h2"]["rule"], payload["h2"]["development"]["desk"], "h2", "development")
    momentum = payload["flow_beyond_price"]["price_momentum"]
    add(momentum["rule"], momentum["development"]["desk"], "price_momentum", "development")
    add(
        payload["placebo"]["rule"],
        payload["placebo"]["development"]["desk"],
        "placebo",
        "development",
    )
    for row in logged:
        add(row["rule"], row["development"]["desk"], "exploratory", "development")
    path = OUT / "trials.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Build the panels, run the pre-registered tests and the development search, write results."""
    started = time.perf_counter()
    days, day_audit = trading_days()
    models = load(ofi1.study_dir() / "desk_cost.toml")
    panel = build_panel(days, models, "tick")
    flags, flag_counts = load_flags(panel)
    check = assert_causal(panel)
    print("panel_s", round(time.perf_counter() - started, 1), "causal", check["passed"])
    cache: dict[tuple[Any, ...], np.ndarray] = {}
    pre = run_preregistered(panel, flags, cache, panel.years())
    print("prereg_s", round(time.perf_counter() - started, 1))
    explored = run_exploratory(panel, flags, cache)
    chosen = explored["chosen"]
    if chosen is None:
        msg = "exploratory search produced no finite Sharpe"
        raise RuntimeError(msg)
    _sr, best_rule, best_dev_run = chosen
    best_val = execute(panel, best_rule, flags, cache, ("validation",))
    print("explore_s", round(time.perf_counter() - started, 1), "n", len(explored["rules"]))
    true_panel = build_panel(days, models, "true")
    true_flags, _true_counts = load_flags(true_panel)
    h1_true = execute(true_panel, pre["h1_rule"], true_flags, {}, ("calibration",))
    h1_tick = execute(panel, pre["h1_rule"], flags, cache, ("calibration",))
    best_true = execute(true_panel, best_rule, true_flags, {}, ("calibration",))
    best_tick = execute(panel, best_rule, flags, cache, ("calibration",))
    print("calib_s", round(time.perf_counter() - started, 1))
    bad = _degraded(panel)
    kept = ~bad
    h1_clean = execute(
        panel, pre["h1_rule"], flags, cache, ("development", "validation"), extra=kept
    )
    payload = _payload(
        panel=panel,
        day_audit=day_audit,
        flag_counts=flag_counts,
        check=check,
        pre=pre,
        explored=explored,
        best_rule=best_rule,
        best_dev_run=best_dev_run,
        best_val=best_val,
        true_panel=true_panel,
        h1_true=h1_true,
        h1_tick=h1_tick,
        best_true=best_true,
        best_tick=best_tick,
        h1_clean=h1_clean,
        models=models,
        bad=bad,
    )
    text = json.dumps(clean(payload), indent=1, allow_nan=False)
    (OUT / "results.json").write_text(text + "\n")
    _write_trials(payload, explored["logged"])
    print("wrote", OUT / "results.json", "seconds", round(time.perf_counter() - started, 1))


def published(pack: dict[str, Any], years: np.ndarray, *, leave_one_out: bool) -> dict[str, Any]:
    """JSON headline. Daily arrays and the desk round trip stay out."""
    return {
        "desk": pack["desk"],
        "stress": pack["stress"],
        "concentration_desk": concentration(pack["daily_desk"], leave_one_out=leave_one_out),
        "by_year_desk": by_year(pack["daily_desk"], years[pack["use"]]),
    }


def family_rules() -> list[dict[str, Any]]:
    """336 pre-registered cells. Basket is the equal-DV01 mean of ZF, ZN, ZB and UB."""
    rules: list[dict[str, Any]] = []
    books: list[tuple[str, str]] = [("outright", root) for root in ROOTS]
    books.append(("basket", "basket4"))
    for structure, book in books:
        for length in (1, 5, 15):
            for horizon in (1, 5, 15, 30):
                for quantile in (0.80, 0.95):
                    for direction in ("continuation", "reversal"):
                        rules.append(
                            spec(
                                structure=structure,
                                book=book,
                                L=length,
                                h=horizon,
                                q=quantile,
                                direction=direction,
                                name="family",
                            )
                        )
    if len(rules) != 336:
        msg = f"family has {len(rules)} cells"
        raise RuntimeError(msg)
    return rules


def _outrights(rules: list[dict[str, Any]], **kwargs: Any) -> None:
    """Append one outright continuation spec for each value in ``kwargs`` lists."""
    grids = {key: value for key, value in kwargs.items() if isinstance(value, tuple)}
    fixed = {key: value for key, value in kwargs.items() if not isinstance(value, tuple)}
    keys = list(grids)
    cursors = [0] * len(keys)
    while True:
        chosen = {keys[i]: grids[keys[i]][cursors[i]] for i in range(len(keys))}
        rules.append(
            spec(
                structure="outright",
                direction="continuation",
                name="exploratory",
                **fixed,
                **chosen,
            )
        )
        bump = len(keys) - 1
        while bump >= 0:
            cursors[bump] += 1
            if cursors[bump] < len(grids[keys[bump]]):
                break
            cursors[bump] = 0
            bump -= 1
        if bump < 0:
            return


def _zscore_rules(rules: list[dict[str, Any]]) -> None:
    """Z-score cuts on ZN, ZB and UB. Size is the sign or a clipped z."""
    for book in ("ZN", "ZB", "UB"):
        for length in (1, 5):
            for horizon in (1, 5):
                for cut in (1.0, 1.5, 2.0):
                    for size in ("sign", "zclip"):
                        rules.append(
                            spec(
                                book=book,
                                L=length,
                                h=horizon,
                                scale="z",
                                zcut=cut,
                                size=size,
                                q=0.0,
                                name="exploratory",
                            )
                        )


def exploratory_rules() -> list[dict[str, Any]]:
    """Search outside the 336. Ranked later on development only."""
    rules: list[dict[str, Any]] = []
    roots = ("ZN", "ZB", "UB")
    _outrights(rules, book=roots, L=(2, 3, 10, 30, 60), h=(1, 5, 15), q=(0.80, 0.95))
    _outrights(rules, book=roots, L=(1, 5), h=(2, 3, 10, 60), q=(0.80, 0.95))
    _outrights(rules, book=("ZN", "UB"), L=(1, 5), h=(1, 5, 15), q=(0.90, 0.99))
    _zscore_rules(rules)
    _outrights(rules, book=("ZN", "ZB"), L=(5,), h=(1, 5, 15), q=(0.80, 0.95), scale="trail_volume")
    for agree in ("with", "against"):
        _outrights(rules, book=("ZN", "UB"), L=(1, 5), h=(1, 5), q=(0.80,), agree=agree)
    _outrights(rules, book=("ZN",), L=(5,), h=(5,), q=(0.80, 0.95), side=("long", "short"))
    _outrights(
        rules,
        book=("ZN",),
        L=(1, 5),
        h=(1, 5),
        q=(0.80, 0.95),
        clocks=("morning", "midday", "afternoon", "settle"),
    )
    for label in ("release", "not_release", "rv_high", "fomc"):
        _outrights(rules, book=("ZN",), L=(5,), h=(1, 5), q=(0.80,), days=label)
    for predictor in ROOTS:
        for book in ("ZF", "ZN", "ZB", "UB"):
            if predictor == book:
                continue
            for length, horizon in ((5, 5), (1, 1)):
                rules.append(
                    spec(
                        structure="cross",
                        book=book,
                        predictor=predictor,
                        L=length,
                        h=horizon,
                        q=0.80,
                        name="exploratory",
                    )
                )
    for leg_a, leg_b in (
        ("ZF", "ZN"),
        ("ZN", "ZB"),
        ("ZN", "UB"),
        ("ZF", "ZB"),
        ("ZB", "UB"),
        ("TN", "ZN"),
    ):
        for horizon in (5, 15):
            for quantile in (0.80, 0.95):
                for direction in ("continuation", "reversal"):
                    rules.append(
                        spec(
                            structure="curve",
                            book=f"{leg_a}-{leg_b}",
                            leg_a=leg_a,
                            leg_b=leg_b,
                            L=5,
                            h=horizon,
                            q=quantile,
                            direction=direction,
                            name="exploratory",
                        )
                    )
    _outrights(rules, book=("ZN",), L=(5,), h=(5,), q=(0.80, 0.95), block=(15, 30))
    _outrights(rules, book=("ZN", "UB"), L=(1, 5), h=(1, 5), q=(0.80, 0.95), size="imbalance")
    _outrights(rules, book=("ZN", "UB"), L=(1, 5), h=(1, 5), q=(0.80, 0.95), trail=60, min_hist=20)
    return rules


def run_round2() -> None:
    """C1-C5 on H1, then the declared OFI-1b and OFI-1F grids. Round 1 is not rerun."""
    from round2 import main as round2_main  # noqa: PLC0415

    round2_main()


if __name__ == "__main__":
    main()
