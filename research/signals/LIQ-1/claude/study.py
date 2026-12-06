#!/usr/bin/env python3
"""LIQ-1 study (Claude, round 1): the ONI-1 and OFI-1b fades sized by the lagged VIX state.

Usage (from the worktree root):
    USTALPHA_DATA_DIR=<liq1 extract> .venv/bin/python research/signals/LIQ-1/claude/study.py

Implements ``research/signals/LIQ-1/README.md`` exactly; reads data only through
``ustalpha.studies.liq1`` (its top level is the ONI-1 extract, so the published ONI-1 study code,
imported unchanged from ``research/signals/ONI-1/claude/study.py``, reads it as is). Steps:

1. Reproduction gate (before any VIX value is joined): ONI-1 H1 and OFI-1b ``v01`` unscaled, per
   window, against the pre-registration's numbers. OFI-1b runs in a child process of this file
   (``--ofi1b``) with ``USTALPHA_DATA_DIR`` set to the ``ofi1/`` sub-extract and the published
   ``research/signals/OFI-1/claude/round2.py`` imported unchanged; the FOMC block uses the
   extract's scheduled FOMC dates (before 2023).
2. VIX state per decision date d: V = the last close dated strictly before d, M = the median of
   the 252 last closes dated strictly before d, k = V / M, w = clip(k, 0.5, 2).
3. Each ONI-1 H1 trade takes w units (cost and stress scale with w). Daily series U (equal size),
   S (scaled), Delta = S / w_bar - U; Sharpe of S and U with a joint stationary block bootstrap.
4. Benchmarks (b) own ZN volatility and (c) inverse VIX, the state table, slopes, diagnostics,
   the six secondary tests (development, Holm), the deflated Sharpe, H2 on OFI-1b (reported),
   kill criteria 1-6, causality self-checks. Writes ``results.json`` and ``trials.jsonl`` here.

No raw price, volume or VIX value is written; the desk cost per order is never written.
"""

import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.studies import liq1

HERE = Path(__file__).resolve().parent
SIGNALS = HERE.parents[1]
RUN_ID = "claude-r1-20261205"
COST_ID = "desk-v1"
SIZE_K = 3.0  # USD k DV01 per order and per unit: the decision size
SEED = 20261205
N_BOOT = 2000
BLOCK = 20  # mean block length of the stationary bootstrap, sessions
ANNUAL = 252.0
MED_N = 252  # trailing closes in the VIX median
W_LO, W_HI = 0.5, 2.0
K_LOW, K_HIGH = 0.90, 1.10
VIX_LEVEL_REF = 20.0  # S3
VIX_STRESS = 30.0  # diagnostic: V(d) >= 30
RV_N, RV_MIN = 20, 10  # benchmark (b): 20 sessions of C1-mark changes (at least 10 finite)
RV_MED_N, RV_MED_MIN = 252, 60
MARK = (840, 899)  # C1: last front bar starting 14:00-14:59 on the session's own date
D_ZN = 6.3
WINDOWS = ("development", "validation")
H1_ID = "LIQ-1/H1/vix-ratio"
SECONDARY = (
    "LIQ-1/S1/same-day",
    "LIQ-1/S2/gate",
    "LIQ-1/S3/vix-level",
    "LIQ-1/S4/long-only",
    "LIQ-1/S5/price-fade",
    "LIQ-1/S6/continuous",
)
BENCH = ("LIQ-1/B/unscaled", "LIQ-1/B/rv-scaled", "LIQ-1/B/inverse-vix")
H2_ID = "LIQ-1/H2/ofi1b"
# Pre-registration, definition 1: (trades, mean, NW t); ONI-1 mean per trade, OFI-1b per day.
REPRO_ONI = {"development": (387, 0.164, 2.18), "validation": (173, 0.209, 1.78)}
REPRO_OFI = {"development": (1438, 0.0556, 4.01), "validation": (588, 0.0128, 0.54)}
REPRO_TOL_BP = 0.002
# Pre-registration section 2 (counted on the roll table's ZN sessions): low, mid, high, mean w.
PREREG_STATES = {"development": (650, 703, 591, 1.075), "validation": (358, 277, 399, 1.112)}


def load_module(name: str, path: Path) -> ModuleType:
    """Import a published study file unchanged (by path; it is not a package)."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- small statistics


def nw_lag(n: int) -> int:
    """max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: pd.Series | np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean, lag ``nw_lag``; NaN under 10 values or zero variance."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    lag = nw_lag(n)
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def fnum(x: float | None) -> float | None:
    """JSON-safe float (None for NaN), rounded to 6 decimals."""
    return None if x is None or not math.isfinite(x) else round(float(x), 6)


def sharpe(x: pd.Series | np.ndarray) -> float:
    """Annualised (sqrt 252) mean / sd of a daily series."""
    v = np.asarray(x, dtype=float)
    sd = float(v.std(ddof=1))
    return float(v.mean() / sd * math.sqrt(ANNUAL)) if sd > 0 else math.nan


def one_sided_p(t: float) -> float:
    """P(N(0, 1) >= t); 1 for NaN."""
    return float(sps.norm.sf(t)) if math.isfinite(t) else 1.0


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    order = sorted(p, key=p.__getitem__)
    run, out = 0.0, {}
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(p) - i) * p[k]))
        out[k] = run
    return out


def ols_nw(y: np.ndarray, x: np.ndarray) -> dict[str, list[float | None]]:
    """OLS of y on [1, x] with Newey-West (Bartlett, ``nw_lag``) t; rows in time order."""
    xm = np.column_stack([np.ones(len(y)), x])
    b, *_ = np.linalg.lstsq(xm, y, rcond=None)
    e = y - xm @ b
    u = xm * e[:, None]
    s = u.T @ u
    lag = nw_lag(len(y))
    for k in range(1, lag + 1):
        g = u[k:].T @ u[:-k]
        s += (1 - k / (lag + 1)) * (g + g.T)
    inv = np.linalg.inv(xm.T @ xm)
    se = np.sqrt(np.diag(inv @ s @ inv))
    return {"coef": [fnum(v) for v in b], "nw_t": [fnum(v) for v in b / se]}


def stationary_index(n: int, rng: np.random.Generator) -> np.ndarray:
    """Politis-Romano stationary bootstrap indices, shape (N_BOOT, n), mean block ``BLOCK``."""
    start = rng.random((N_BOOT, n)) < 1.0 / BLOCK
    start[:, 0] = True
    first = rng.integers(0, n, size=(N_BOOT, n))
    t = np.arange(n)
    last = np.maximum.accumulate(np.where(start, t, 0), axis=1)
    return (np.take_along_axis(first, last, axis=1) + t - last) % n


def sharpe_compare(u: pd.Series, s: pd.Series) -> dict[str, Any]:
    """SR(S), SR(U), Delta-SR and its 90% bootstrap interval (sessions resampled jointly)."""
    uv, sv = u.to_numpy(float), s.to_numpy(float)
    idx = stationary_index(len(uv), np.random.default_rng(SEED))
    bu, bs = uv[idx], sv[idx]
    with np.errstate(invalid="ignore", divide="ignore"):
        d = (bs.mean(1) / bs.std(1, ddof=1) - bu.mean(1) / bu.std(1, ddof=1)) * math.sqrt(ANNUAL)
    d = d[np.isfinite(d)]
    return {
        "sharpe_scaled": fnum(sharpe(sv)),
        "sharpe_unscaled": fnum(sharpe(uv)),
        "delta_sr": fnum(sharpe(sv) - sharpe(uv)),
        "delta_sr_ci90": [fnum(float(np.quantile(d, 0.05))), fnum(float(np.quantile(d, 0.95)))],
        "bootstrap_share_delta_sr_le_0": fnum(float((d <= 0).mean())),
        "bootstrap": f"stationary, mean block {BLOCK} sessions, {N_BOOT} draws, seed {SEED}",
    }


# ---------------------------------------------------------------- VIX state (definitions 3-4)


@dataclass(frozen=True, slots=True, kw_only=True)
class Vix:
    """VIX closes by observation date (ascending, unique); values are never written."""

    dates: np.ndarray  # datetime64[D]
    close: np.ndarray


def load_vix() -> Vix:
    """The extract's VIX closes (rows exist only for dates with a value)."""
    v = liq1.vix().dropna(subset=["vix"]).sort_values("date")
    if v["date"].duplicated().any():
        msg = "duplicate VIX dates"
        raise ValueError(msg)
    return Vix(dates=v["date"].to_numpy().astype("datetime64[D]"), close=v["vix"].to_numpy(float))


def clip_w(x: np.ndarray | pd.Series) -> np.ndarray:
    """clip(x, 0.5, 2)."""
    return np.clip(np.asarray(x, dtype=float), W_LO, W_HI)


def vix_state(vx: Vix, decision: Sequence[dt.date], *, same_day: bool = False) -> pd.DataFrame:
    """k, w, state and the S3 / benchmark (c) weights per decision date d.

    H1 (``same_day=False``): V = the last close dated strictly before d; M = the median of the 252
    last closes dated strictly before d (V the most recent). S1 (``same_day=True``): closes dated
    on or before d. Raises if any date lacks a full 252-close history.
    """
    med = pd.Series(vx.close).rolling(MED_N, min_periods=MED_N).median().to_numpy()
    d = np.array(decision, dtype="datetime64[D]")
    pos = np.searchsorted(vx.dates, d, side="right" if same_day else "left") - 1
    if (pos < 0).any() or not np.isfinite(med[pos]).all():
        msg = "a decision date lacks 252 earlier VIX closes"
        raise ValueError(msg)
    v, m = vx.close[pos], med[pos]
    k = v / m
    out = pd.DataFrame(index=pd.Index(list(decision), name="session_date"))
    out["k"] = k
    out["w"] = clip_w(k)
    out["state"] = np.select([k <= K_LOW, k <= K_HIGH], ["low", "mid"], "high")
    out["w_level"] = clip_w(v / VIX_LEVEL_REF)
    out["w_inv"] = clip_w(m / v)
    out["v_ge_30"] = v >= VIX_STRESS
    out["latest_close_age_days"] = (d - vx.dates[pos]).astype(int)
    return out


def vix_causality(vx: Vix, dates: Sequence[dt.date], checks: Sequence[dt.date]) -> dict[str, Any]:
    """Corrupt the VIX closes dated on or after (S1: after) each check date d; re-derive weights.

    Every value for decision dates <= d must be unchanged (H1 k, w, S3 and (c) weights; S1
    separately).
    """
    rng = np.random.default_rng(SEED)
    base_h1 = vix_state(vx, dates)
    base_s1 = vix_state(vx, dates, same_day=True)
    cols = ["k", "w", "w_level", "w_inv"]
    bad: list[str] = []
    for d in checks:
        upto = [x for x in dates if x <= d]
        for same_day, base in ((False, base_h1), (True, base_s1)):
            cut = np.datetime64(d, "D")
            late = vx.dates > cut if same_day else vx.dates >= cut
            noisy = vx.close.copy()
            noisy[late] = noisy[late] * rng.uniform(0.3, 3.0, size=int(late.sum())) + 50.0
            alt = vix_state(Vix(dates=vx.dates, close=noisy), upto, same_day=same_day)
            if not alt[cols].equals(base.loc[upto, cols]):
                bad.append(f"{d} same_day={same_day}")
    return {
        "decision_dates_checked": len(checks),
        "rule": "VIX closes dated >= d (S1: > d) multiplied by U(0.3, 3) and shifted by +50",
        "all_weights_unchanged": not bad,
        "failures": bad,
    }


# ---------------------------------------------------------------- benchmark (b): ZN own volatility


def rv_state(oni: ModuleType, zn: pd.DataFrame, decision: Sequence[dt.date]) -> pd.DataFrame:
    """RV(d), k_RV and w_RV per decision date d (benchmark b), from ZN C1 marks before d.

    Mark = close of the last front bar starting 14:00-14:59 New York on the session's own date
    (PROCESS 2b). A change between consecutive marked sessions counts only within one contract.
    RVc(s) = RMS of the changes of the 20 marked sessions ending s (at least 10 finite);
    RV(d) = RVc(the last marked session before d); k_RV = RV(d) / the median of RVc over the 252
    marked sessions ending there (at least 60; expanding before 252); w_RV = clip(k_RV, 0.5, 2).
    """
    front = zn[zn["is_front"]]
    mk = oni.leg(front, *MARK, first=False, field="close").sort_index()
    same = mk["instrument_id"].eq(mk["instrument_id"].shift())
    chg = (1e4 * (mk["close"] / mk["close"].shift() - 1) / D_ZN).where(same)
    rvc = np.sqrt((chg**2).rolling(RV_N, min_periods=RV_MIN).mean())
    med = rvc.rolling(RV_MED_N, min_periods=RV_MED_MIN).median()
    md = np.array(list(mk.index), dtype="datetime64[D]")
    pos = np.searchsorted(md, np.array(decision, dtype="datetime64[D]"), side="left") - 1
    ok = pos >= 0
    rv = np.where(ok, rvc.to_numpy()[np.clip(pos, 0, None)], np.nan)
    mm = np.where(ok, med.to_numpy()[np.clip(pos, 0, None)], np.nan)
    out = pd.DataFrame(index=pd.Index(list(decision), name="session_date"))
    out["rv_bp"] = rv
    out["k_rv"] = rv / mm
    out["w_rv"] = clip_w(out["k_rv"])
    out["roll_changes_skipped"] = int((~same).sum() - 1)
    return out


# ---------------------------------------------------------------- the scaled rule


def daily(t: pd.DataFrame, col: str, mult: pd.Series, ix: pd.Index) -> pd.Series:
    """Per-session sum of mult x t[col] over the window's sessions (zero without a trade)."""
    return (mult * t[col]).groupby(t["date"]).sum().reindex(ix, fill_value=0.0)


def leg_stats(t: pd.DataFrame, mult: pd.Series, ix: pd.Index) -> dict[str, Any]:
    """Statistics of one sized rule: trades are rows with mult > 0, P&L = mult x unit P&L.

    Units: yield bp; USD at USD 3k DV01 per unit. The desk cost is implicit (gross minus net)
    and is not written separately (its per-order value is private).
    """
    keep = mult > 0
    tn, tg, ts = ((mult * t[c])[keep] for c in ("n", "g", "s"))
    dn, dg, ds = (daily(t, c, mult, ix) for c in ("n", "g", "s"))
    n = int(keep.sum())
    return {
        "sessions": len(ix),
        "trades": n,
        "units_traded": fnum(float(mult[keep].sum())),
        "mean_gross_per_trade_bp": fnum(float(tg.mean())) if n else None,
        "mean_net_per_trade_bp": fnum(float(tn.mean())) if n else None,
        "net_per_session_bp": fnum(float(dn.mean())),
        "gross_per_session_bp": fnum(float(dg.mean())),
        "nw_t_daily": fnum(nw_t(dn)),
        "sharpe_annual": fnum(sharpe(dn)),
        "hit_rate": fnum(float((tn > 0).mean())) if n else None,
        "usd_per_trade_3k_unit": fnum(float(tn.mean()) * 1000 * SIZE_K) if n else None,
        "usd_per_session_3k_unit": fnum(float(dn.mean()) * 1000 * SIZE_K),
        "stress_tick_v1": {
            "mean_net_per_trade_bp": fnum(float(ts.mean())) if n else None,
            "net_per_session_bp": fnum(float(ds.mean())),
            "nw_t_daily": fnum(nw_t(ds)),
        },
    }


def by_year(d: pd.Series) -> dict[str, dict[str, Any]]:
    """Delta by calendar year: sum, share of the window's total, mean per session."""
    yrs = np.array([x.year for x in d.index])
    tot = float(d.sum())
    return {
        str(y): {
            "sessions": int((yrs == y).sum()),
            "sum_bp": fnum(float(d[yrs == y].sum())),
            "share_of_total": fnum(float(d[yrs == y].sum()) / tot) if tot else None,
            "mean_per_session_bp": fnum(float(d[yrs == y].mean())),
        }
        for y in sorted(set(yrs))
    }


def loyo(d: pd.Series) -> dict[str, Any]:
    """Leave-one-year-out mean and NW t of a daily series."""
    yrs = np.array([x.year for x in d.index])
    res = {int(y): (float(d[yrs != y].mean()), nw_t(d[yrs != y])) for y in sorted(set(yrs))}
    ms = [m for m, _ in res.values()]
    ts = [t for _, t in res.values() if math.isfinite(t)]
    return {
        "mean_min_bp": fnum(min(ms)),
        "mean_max_bp": fnum(max(ms)),
        "nw_t_min": fnum(min(ts)) if ts else None,
        "nw_t_max": fnum(max(ts)) if ts else None,
        "year_of_min_mean": int(min(res, key=lambda y: res[y][0])),
        "by_year_left_out": {
            str(y): {"mean_bp": fnum(m), "nw_t": fnum(t)} for y, (m, t) in res.items()
        },
    }


def delta_stats(t: pd.DataFrame, w: pd.Series, ix: pd.Index) -> dict[str, Any]:
    """Delta_s = sum over the session's trades of (w / w_bar - 1) x unit net (definition 6)."""
    wbar = float(w.mean())
    rel = w / wbar - 1.0
    d = daily(t, "n", rel, ix)
    dg = daily(t, "g", rel, ix)
    top = d.abs().idxmax()
    return {
        "w_bar": fnum(wbar),
        "w_sd": fnum(float(w.std(ddof=1))),
        "mean_per_session_bp": fnum(float(d.mean())),
        "mean_per_trade_bp": fnum(float(d.sum()) / len(t)),
        "usd_per_session_3k": fnum(float(d.mean()) * 1000 * SIZE_K),
        "nw_t_daily": fnum(nw_t(d)),
        "nw_lag": nw_lag(len(d)),
        "gross_mean_per_session_bp": fnum(float(dg.mean())),
        "gross_nw_t_daily": fnum(nw_t(dg)),
        "by_year": by_year(d),
        "leave_one_year_out": loyo(d),
        "largest_abs_session": str(top),
        "largest_abs_session_share_of_total": fnum(float(d[top]) / float(d.sum()))
        if float(d.sum())
        else None,
        "mean_without_largest_abs_session_bp": fnum(float(d.drop(top).mean())),
        "nw_t_without_largest_abs_session": fnum(nw_t(d.drop(top))),
    }


def per_unit(t: pd.DataFrame, w: pd.Series) -> dict[str, Any]:
    """Net and tick-v1 stress per unit traded: sum w x / sum w against the unit mean."""
    sw = float(w.sum())
    return {
        "net_per_unit_scaled_bp": fnum(float((w * t["n"]).sum()) / sw) if sw else None,
        "net_per_unit_unscaled_bp": fnum(float(t["n"].mean())),
        "stress_per_unit_scaled_bp": fnum(float((w * t["s"]).sum()) / sw) if sw else None,
        "stress_per_unit_unscaled_bp": fnum(float(t["s"].mean())),
    }


def evaluate(t: pd.DataFrame, w: pd.Series, ix: pd.Index) -> dict[str, Any]:
    """U, S and S / w_bar, Delta, Sharpe comparison and per-unit lines for weights w."""
    wbar = float(w.mean())
    one = pd.Series(1.0, index=t.index)
    u = daily(t, "n", one, ix)
    s = daily(t, "n", w, ix)
    return {
        "U_equal_size": leg_stats(t, one, ix),
        "S_scaled": leg_stats(t, w, ix),
        "S_over_w_bar": leg_stats(t, w / wbar, ix),
        "delta": delta_stats(t, w, ix),
        "sharpe": sharpe_compare(u, s),
        "per_unit": per_unit(t, w),
    }


def state_table(t: pd.DataFrame) -> dict[str, Any]:
    """Unit trades by VIX state: n, mean net, sd, hit rate, mean g / RV; high - low (Welch)."""
    out: dict[str, Any] = {}
    for s in ("low", "mid", "high"):
        x = t[t["state"] == s]
        out[s] = {
            "trades": len(x),
            "mean_net_bp": fnum(float(x["n"].mean())) if len(x) else None,
            "sd_net_bp": fnum(float(x["n"].std(ddof=1))) if len(x) > 1 else None,
            "hit_rate": fnum(float((x["n"] > 0).mean())) if len(x) else None,
            "mean_gross_over_rv": fnum(float((x["g"] / x["rv_bp"]).mean())) if len(x) else None,
            "sharpe_per_trade": fnum(float(x["n"].mean() / x["n"].std(ddof=1)))
            if len(x) > 1
            else None,
            "long": int((x["pos"] > 0).sum()),
            "short": int((x["pos"] < 0).sum()),
            "mean_net_long_bp": fnum(float(x.loc[x["pos"] > 0, "n"].mean()))
            if (x["pos"] > 0).any()
            else None,
            "mean_net_short_bp": fnum(float(x.loc[x["pos"] < 0, "n"].mean()))
            if (x["pos"] < 0).any()
            else None,
        }
    hi, lo = t.loc[t["state"] == "high", "n"], t.loc[t["state"] == "low", "n"]
    if len(hi) > 1 and len(lo) > 1:
        w = sps.ttest_ind(hi, lo, equal_var=False)
        out["high_minus_low"] = {
            "mean_bp": fnum(float(hi.mean() - lo.mean())),
            "welch_t": fnum(float(w.statistic)),
        }
    return out


def slopes(t: pd.DataFrame) -> dict[str, Any]:
    """Unit net on k (OLS, NW t on trades in date order), and on k and k_RV together."""
    x = t.sort_values("date").dropna(subset=["k_rv"])
    y = x["n"].to_numpy(float)
    return {
        "n_on_k": ols_nw(
            t.sort_values("date")["n"].to_numpy(float), t.sort_values("date")["k"].to_numpy(float)
        ),
        "n_on_k_and_k_rv": ols_nw(y, x[["k", "k_rv"]].to_numpy(float)),
        "trades": len(t),
        "trades_with_k_rv": len(x),
        "note": "coef = [intercept, slope(s)], bp per unit of k; NW lag rule with T = trades",
    }


# ---------------------------------------------------------------- ONI-1 base trades


def trades_of(
    bk: pd.DataFrame, st: pd.DataFrame, rv: pd.DataFrame, sig: pd.DataFrame
) -> pd.DataFrame:
    """Unit trades of a published ONI-1 book, with the decision date's states joined."""
    tr = bk[bk["traded"]]
    t = pd.DataFrame(
        {
            "date": list(tr.index),
            "pos": tr["w"].to_numpy(float),
            "n": tr["net"].to_numpy(float),
            "g": tr["gross"].to_numpy(float),
            "s": tr["stress"].to_numpy(float),
        }
    )
    j = st.loc[t["date"]].reset_index(drop=True)
    r = rv.loc[t["date"]].reset_index(drop=True)
    z = sig.loc[t["date"], "z_h1"].abs().reset_index(drop=True)
    return pd.concat([t, j, r[["rv_bp", "k_rv", "w_rv"]], z.rename("abs_z")], axis=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Oni:
    """Everything built from the published ONI-1 code."""

    mod: ModuleType
    sessions: list[dt.date]
    zn: pd.DataFrame
    flows: dict[str, pd.DataFrame]
    sig: pd.DataFrame
    idx: dict[str, pd.Index]
    excl: dict[str, Any]
    books: dict[str, dict[str, pd.DataFrame]]
    describe: dict[str, Any]


def build_oni() -> Oni:
    """ONI-1's H1 and the base books of S4-S6, exactly as the published Claude study builds them."""
    mod = load_module("oni1_claude_study", SIGNALS / "ONI-1" / "claude" / "study.py")
    sessions, weekend = mod.session_dates()
    flows = mod.load_flows()
    zn = mod.load_bars("ZN")
    sig = mod.build_signals(flows, zn, sessions)
    night = mod.build_night(zn, sessions)
    ticks = mod.tick_lookup(zn[zn["is_front"]])
    cost = desk_cost.load(liq1.study_dir() / "desk_cost.toml")
    c = mod.Costs(desk_rt_bp=2.0 * cost["ZN"].order_cost_bp(SIZE_K))
    r = mod.overnight_returns(mod.Inputs(sig=sig, night=night), ticks)
    idx, excl = mod.scored_index(sig, night, sessions, weekend)
    books = {w: mod.all_books(sig, r, c, ix) for w, ix in idx.items()}
    describe = {w: excl[w] | mod.describe_scored(sig, r, night, idx[w]) for w in idx}
    return Oni(
        mod=mod,
        sessions=sessions,
        zn=zn,
        flows=flows,
        sig=sig,
        idx=idx,
        excl=excl,
        books=books,
        describe=describe,
    )


def reproduction_oni(o: Oni) -> dict[str, Any]:
    """Unscaled ONI-1 H1 per window against definition 1 (before any VIX value is joined)."""
    out: dict[str, Any] = {}
    for w in WINDOWS:
        s = o.mod.window_stats(o.books[w]["ONI-1/H1/base"], detail=False)
        n0, m0, t0 = REPRO_ONI[w]
        ok = abs(s["trades"] - n0) <= 1 and abs(s["mean_net_per_trade_bp"] - m0) <= REPRO_TOL_BP
        out[w] = {
            "trades": s["trades"],
            "expected_trades": n0,
            "mean_net_per_trade_bp": s["mean_net_per_trade_bp"],
            "expected_mean_bp": m0,
            "nw_t_daily": s["nw_t_daily"],
            "expected_nw_t": t0,
            "sessions": s["sessions"],
            "net_per_session_bp": s["net_per_session_bp"],
            "stress_mean_net_per_trade_bp": s["stress"]["mean_net_per_trade_bp"],
            "match": bool(ok and abs(s["nw_t_daily"] - t0) < 0.006),
        }
    return out


# ---------------------------------------------------------------- OFI-1b (child process)


def ofi1b_child() -> int:
    """Run OFI-1b v01 on the ofi1/ sub-extract (``USTALPHA_DATA_DIR`` set to it); JSON to stdout.

    Uses ``research/signals/OFI-1/claude/round2.py`` unchanged (Panel, positions, rt_cost,
    stats). The FOMC block's scheduled dates arrive on stdin (the extract's calendar, before
    2023). Per trade: day, side, unit desk net, gross and tick-v1 stress net (not written to disk).
    """
    fomc = {dt.date.fromisoformat(x) for x in json.loads(sys.stdin.read())["fomc"]}
    r2 = load_module("ofi1_claude_round2", SIGNALS / "OFI-1" / "claude" / "round2.py")
    st, ofi1 = r2.st, r2.ofi1
    cost = r2.desk_cost.load(ofi1.study_dir() / "desk_cost.toml")
    v01 = next(v for v in r2.VARIANTS if v[0] == "v01")
    days = [d for d in st.trading_days() if st.window_of(d) in WINDOWS]
    p = r2.Panel(days, "tick")
    taken = r2.positions(p, v01, fomc)
    f = p.fwd("ZF", v01[4])
    c = r2.rt_cost("ZF", SIZE_K, cost)
    net = taken * f - np.abs(taken) * c
    stress = taken * f - np.abs(taken) * p.stress("ZF")
    day = r2.score_days(taken, f, c)[0]
    repro = {w: r2.stats(p, day, taken, net, w, SIZE_K) for w in WINDOWS}
    ok = (taken != 0) & np.isfinite(net)
    ri, ci = np.nonzero(ok)
    out = {
        "days": [str(d) for d in p.days],
        "window": [str(x) for x in p.window],
        "reproduction": {
            w: {
                k: float(v)
                for k, v in repro[w].items()
                if k
                in (
                    "n_days",
                    "n_trades",
                    "daily_net_bp",
                    "nw_t",
                    "mean_net_per_trade_bp",
                    "sharpe_annual",
                )
            }
            for w in WINDOWS
        },
        "trades": {
            "day": ri.tolist(),
            "pos": taken[ri, ci].tolist(),
            "n": net[ri, ci].tolist(),
            "g": (taken * f)[ri, ci].tolist(),
            "s": stress[ri, ci].tolist(),
        },
        "fomc_days_blocked": int(sum(d in fomc for d in p.days)),
    }
    sys.stdout.write(json.dumps(out))
    return 0


def run_ofi1b() -> dict[str, Any]:
    """Start the OFI-1b child with the ofi1/ sub-extract and the extract's scheduled FOMC dates."""
    fc = liq1.fomc_events()
    fomc = sorted(fc.loc[fc["scheduled"] == "1", "date"])
    env = os.environ | {"USTALPHA_DATA_DIR": str(liq1.ofi1_dir())}
    res = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--ofi1b"],
        input=json.dumps({"fomc": fomc}),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    out: dict[str, Any] = json.loads(res.stdout)
    out["fomc_scheduled_dates"] = len(fomc)
    return out


def reproduction_ofi(h2: dict[str, Any]) -> dict[str, Any]:
    """Unscaled OFI-1b per window against definition 1."""
    out: dict[str, Any] = {}
    for w in WINDOWS:
        s = h2["reproduction"][w]
        n0, m0, t0 = REPRO_OFI[w]
        ok = abs(s["n_trades"] - n0) <= 1 and abs(s["daily_net_bp"] - m0) <= REPRO_TOL_BP
        out[w] = {
            "days": int(s["n_days"]),
            "trades": int(s["n_trades"]),
            "expected_trades": n0,
            "daily_net_bp": fnum(s["daily_net_bp"]),
            "expected_daily_net_bp": m0,
            "nw_t": fnum(s["nw_t"]),
            "expected_nw_t": t0,
            "mean_net_per_trade_bp": fnum(s["mean_net_per_trade_bp"]),
            "match": bool(ok and abs(s["nw_t"] - t0) < 0.006),
        }
    return out


def h2_block(h2: dict[str, Any], vx: Vix, rv_all: pd.DataFrame) -> dict[str, Any]:
    """OFI-1b trades sized by w(d), d = the trading day; per window, 'exposed, reported'."""
    days = [dt.date.fromisoformat(x) for x in h2["days"]]
    win = np.array(h2["window"])
    tr = h2["trades"]
    t = pd.DataFrame({k: tr[k] for k in ("pos", "n", "g", "s")})
    t["date"] = [days[i] for i in tr["day"]]
    st = vix_state(vx, days)
    t = pd.concat([t, st.loc[t["date"]].reset_index(drop=True)], axis=1)
    t["rv_bp"] = rv_all.loc[t["date"], "rv_bp"].to_numpy()
    out: dict[str, Any] = {"label": "exposed, reported (decides nothing before the forward window)"}
    for w in WINDOWS:
        ix = pd.Index([d for d, x in zip(days, win, strict=True) if x == w], name="session_date")
        tw = t[t["date"].isin(set(ix))].reset_index(drop=True)
        e = evaluate(tw, tw["w"], ix)
        e["state_table"] = state_table(tw)
        e["state_table_note"] = "mean_gross_over_rv uses ZN's RV (benchmark b), not ZF's"
        e["session_states"] = st.loc[ix, "state"].value_counts().to_dict()
        out[w] = e
    return out


# ---------------------------------------------------------------- causality (prices and flow)


def price_causality(
    o: Oni, rv_base: pd.DataFrame, trade_dates: Sequence[dt.date]
) -> dict[str, Any]:
    """ONI-1's own causality check, plus the same for benchmark (b)'s w_RV.

    ONI-1's check corrupts flow after 16:00 and prices after 15:00 of t (positions and z of
    sessions <= t unchanged). For w_RV, ZN prices from 15:00 New York of t are multiplied by
    noise and w_RV of every decision date <= t must be unchanged.
    """
    oni_check = o.mod.causality_check(o.flows, o.zn, o.sessions, o.sig)
    rng = np.random.default_rng(SEED)
    picks = sorted(rng.choice(len(trade_dates), size=12, replace=False))
    dates = list(rv_base.index)
    bad = []
    for p in picks:
        t = trade_dates[p]
        cut = pd.Timestamp(dt.datetime.combine(t, dt.time(15, 0)), tz=o.mod.NY).tz_convert("UTC")
        z = o.zn.copy()
        late = (z["ts"] >= cut).to_numpy()
        z.loc[late, ["open", "close"]] = z.loc[late, ["open", "close"]] * rng.uniform(
            0.9, 1.1, size=(int(late.sum()), 1)
        )
        upto = [d for d in dates if d <= t]
        alt = rv_state(o.mod, z, upto)
        if not alt["w_rv"].equals(rv_base.loc[upto, "w_rv"]):
            bad.append(str(t))
    return {
        "oni1_check": oni_check,
        "w_rv_check": {"decisions": len(picks), "all_unchanged": not bad, "failures": bad},
        "weights_note": "H1, S1-S3 and (c) weights read only VIX closes and dates (checked above)",
    }


# ---------------------------------------------------------------- assembly


def deflated(series: dict[str, pd.Series], target: str, oni: ModuleType) -> dict[str, Any]:
    """Bailey and Lopez de Prado DSR (published ONI-1 function) of ``target`` over the family."""
    out: dict[str, Any] = oni.deflated_sharpe(series, target)
    return out


def kill_criteria(h1: dict[str, Any], bench_b: dict[str, Any]) -> dict[str, Any]:
    """Kill criteria 1-6 (README section 7), desk-v1 at USD 3k DV01 per unit, on H1."""
    dev, val = h1["development"], h1["validation"]
    dm, dt_ = dev["delta"]["mean_per_session_bp"], dev["delta"]["nw_t_daily"]
    k1 = bool(dm is not None and dm > 0 and dt_ is not None and dt_ >= 1.5)
    srs, sru = dev["sharpe"]["sharpe_scaled"], dev["sharpe"]["sharpe_unscaled"]
    k2 = bool(srs > sru)
    vm = val["delta"]["mean_per_session_bp"]
    k3 = bool(vm > 0)
    srb = bench_b["development"]["sharpe"]["sharpe_scaled"]
    k4 = bool(srs > srb)
    lo = dev["delta"]["leave_one_year_out"]["mean_min_bp"]
    k5 = bool(lo > 0)
    sp = dev["per_unit"]["stress_per_unit_scaled_bp"]
    k6 = bool(sp > 0)
    core = k1 and k2 and k3
    if not core:
        verdict = "rejected"
    elif k4 and k5 and k6:
        verdict = "L1 passes (holdout inside ONI-1's run decides)"
    else:
        verdict = "at most watch"
    return {
        "1_development_delta": {
            "pass": k1,
            "mean_per_session_bp": dm,
            "nw_t": dt_,
            "rule": "mean Delta <= 0 or NW t < 1.5 -> reject",
        },
        "2_development_sharpe": {
            "pass": k2,
            "sr_scaled": srs,
            "sr_unscaled": sru,
            "rule": "SR(S) <= SR(U) -> reject",
        },
        "3_validation_delta": {
            "pass": k3,
            "mean_per_session_bp": vm,
            "rule": "mean Delta <= 0 -> reject",
        },
        "4_own_volatility_cap": {
            "pass": k4,
            "binding": core,
            "sr_scaled": srs,
            "sr_rv_scaled": srb,
            "rule": "if 1-3 pass and SR(S) <= SR(b) -> at most watch",
        },
        "5_concentration_cap": {
            "pass": k5,
            "binding": core,
            "loyo_mean_min_bp": lo,
            "rule": "if 1-3 pass and any LOYO mean Delta <= 0 -> at most watch",
        },
        "6_stress_cap": {
            "pass": k6,
            "binding": core,
            "stress_per_unit_scaled_bp": sp,
            "rule": "if 1-3 pass and sum w s / sum w <= 0 (tick-v1) -> at most watch",
        },
        "7_to_10": "not reached in this study (base-rule dependency, holdout, forward, H2 forward)",
        "verdict": verdict,
    }


def state_counts(st: pd.DataFrame, ix: pd.Index) -> dict[str, Any]:
    """Session counts by state and the weight's spread (to compare with the README's table)."""
    s = st.loc[ix]
    return {
        "sessions": len(s),
        "low": int((s["state"] == "low").sum()),
        "mid": int((s["state"] == "mid").sum()),
        "high": int((s["state"] == "high").sum()),
        "k_gt_1": int((s["k"] > 1).sum()),
        "k_gt_2_clipped": int((s["k"] > W_HI).sum()),
        "k_lt_0.5_clipped": int((s["k"] < W_LO).sum()),
        "mean_w": fnum(float(s["w"].mean())),
        "sd_w": fnum(float(s["w"].std(ddof=1))),
        "sessions_v_ge_30": int(s["v_ge_30"].sum()),
        "max_days_since_latest_close": int(s["latest_close_age_days"].max()),
    }


def diagnostics(
    t: pd.DataFrame, st: pd.DataFrame, rv: pd.DataFrame, ix: pd.Index
) -> dict[str, Any]:
    """Correlations, the V >= 30 subset, trades by state and side (reported, not tests)."""
    s = st.loc[ix].join(rv.loc[ix, ["w_rv", "k_rv"]])
    v30 = t[t["v_ge_30"]]
    rel = t["w"] / t["w"].mean() - 1
    return {
        "corr_k_w_rv_sessions": fnum(float(s[["k", "w_rv"]].dropna().corr().iloc[0, 1])),
        "corr_k_k_rv_sessions": fnum(float(s[["k", "k_rv"]].dropna().corr().iloc[0, 1])),
        "corr_k_w_rv_trades": fnum(float(t[["k", "w_rv"]].dropna().corr().iloc[0, 1])),
        "corr_k_abs_z_trades": fnum(float(t[["k", "abs_z"]].corr().iloc[0, 1])),
        "v_ge_30": {
            "sessions": int(s["v_ge_30"].sum()),
            "trades": len(v30),
            "mean_net_bp": fnum(float(v30["n"].mean())) if len(v30) else None,
            "mean_w": fnum(float(v30["w"].mean())) if len(v30) else None,
            "delta_sum_bp": fnum(float((rel * t["n"])[t["v_ge_30"]].sum())),
        },
        "delta_gross_equals_delta_net": "yes by construction: the unit cost is constant and "
        "sum(w / w_bar - 1) = 0 over a window's trades",
    }


def oni_block(o: Oni, vx: Vix) -> tuple[dict[str, Any], dict[str, Any]]:
    """H1, benchmarks, secondaries, diagnostics; returns (results, daily series for the DSR)."""
    all_ix = o.idx["development"].append(o.idx["validation"])
    st = vix_state(vx, list(all_ix))
    st1 = vix_state(vx, list(all_ix), same_day=True)
    rv = rv_state(o.mod, o.zn, list(all_ix))
    res: dict[str, Any] = {"H1": {}, "benchmarks": {"b_rv_scaled": {}, "c_inverse_vix": {}}}
    res["state_counts"] = {w: state_counts(st, o.idx[w]) for w in WINDOWS}
    res["diagnostics"] = {}
    tables: dict[str, Any] = {}
    for w in WINDOWS:
        ix = o.idx[w]
        b = o.books[w]
        t = trades_of(b["ONI-1/H1/base"], st, rv, o.sig)
        if t["w_rv"].isna().any():
            msg = f"{w}: w_RV missing on a trade date"
            raise ValueError(msg)
        h = evaluate(t, t["w"], ix)
        h["state_table"] = state_table(t)
        h["slopes"] = slopes(t)
        h["sessions_accounting"] = o.describe[w]
        res["H1"][w] = h
        res["benchmarks"]["b_rv_scaled"][w] = evaluate(t, t["w_rv"], ix)
        res["benchmarks"]["c_inverse_vix"][w] = evaluate(t, t["w_inv"], ix)
        res["diagnostics"][w] = diagnostics(t, st, rv, ix)
        res["diagnostics"][w]["state_table_by_k_rv_terciles_note"] = "not computed (not registered)"
        tables[w] = t
    dev, ix = o.books["development"], o.idx["development"]
    t = tables["development"]
    t_s1 = t.copy()
    t_s1["w"] = st1.loc[t["date"], "w"].to_numpy()
    sec_trades = {
        "LIQ-1/S1/same-day": (t_s1, t_s1["w"]),
        "LIQ-1/S2/gate": (t, (t["k"] > 1).astype(float)),
        "LIQ-1/S3/vix-level": (t, t["w_level"]),
    }
    for cid, key in (
        ("LIQ-1/S4/long-only", "ONI-1/S1/long-only"),
        ("LIQ-1/S5/price-fade", "ONI-1/B/price-fade"),
        ("LIQ-1/S6/continuous", "ONI-1/S6/continuous"),
    ):
        tt = trades_of(dev[key], st, rv, o.sig)
        sec_trades[cid] = (tt, tt["w"])
    sec = {cid: evaluate(tt, ww, ix) for cid, (tt, ww) in sec_trades.items()}
    p = {cid: one_sided_p(v["delta"]["nw_t_daily"] or math.nan) for cid, v in sec.items()}
    hp = holm(p)
    res["secondary"] = {
        cid: {"development": sec[cid], "p_one_sided": fnum(p[cid]), "p_holm": fnum(hp[cid])}
        for cid in sec
    }
    series_s = {H1_ID: daily(t, "n", t["w"], ix)}
    series_d = {H1_ID: daily(t, "n", t["w"] / t["w"].mean() - 1, ix)}
    for cid, (tt, ww) in sec_trades.items():
        series_s[cid] = daily(tt, "n", ww, ix)
        series_d[cid] = daily(tt, "n", ww / ww.mean() - 1, ix)
    res["deflated_sharpe"] = {
        "scaled_series": deflated(series_s, H1_ID, o.mod),
        "delta_series": deflated(series_d, H1_ID, o.mod),
        "family": [H1_ID, *SECONDARY],
    }
    res["trade_table_H1"] = [
        {
            "session": str(r.date),
            "window": "development" if r.date <= dt.date(2018, 12, 31) else "validation",
            "side": int(r.pos),
            "k": fnum(r.k),
            "w": fnum(r.w),
            "state": r.state,
            "w_rv": fnum(r.w_rv),
            "w_inv": fnum(r.w_inv),
            "unit_net_bp": fnum(r.n),
        }
        for w in WINDOWS
        for r in tables[w].itertuples()
    ]
    return res, {"rv": rv, "st": st, "tables": tables}


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(res: dict[str, Any]) -> list[dict[str, Any]]:
    """One record per candidate, window and metric (README trials convention)."""
    h = code_hash()
    blocks: list[tuple[str, str, dict[str, Any]]] = []
    for w in WINDOWS:
        blocks.extend(
            [
                (H1_ID, w, res["H1"][w]),
                ("LIQ-1/B/rv-scaled", w, res["benchmarks"]["b_rv_scaled"][w]),
                ("LIQ-1/B/inverse-vix", w, res["benchmarks"]["c_inverse_vix"][w]),
                (H2_ID, w, res["H2"][w]),
            ]
        )
    blocks.extend((cid, "development", v["development"]) for cid, v in res["secondary"].items())
    rows: list[tuple[str, str, str, float | None, str, int, str]] = []
    for cid, w, e in blocks:
        ns, nt = e["U_equal_size"]["sessions"], e["U_equal_size"]["trades"]
        lbl = "H2 exposed, reported; " if cid == H2_ID else ""
        d, s = e["delta"], e["sharpe"]
        net = e["per_unit"]["net_per_unit_scaled_bp"]
        rows += [
            (
                cid,
                w,
                "delta_bp_per_session",
                d["mean_per_session_bp"],
                "bp",
                ns,
                f"{lbl}Delta = S / w_bar - U, daily series",
            ),
            (cid, w, "delta_nw_t", d["nw_t_daily"], "t", ns, f"{lbl}NW t of daily Delta"),
            (cid, w, "sharpe_scaled", s["sharpe_scaled"], "annualised", ns, f"{lbl}SR(S)"),
            (cid, w, "sharpe_unscaled", s["sharpe_unscaled"], "annualised", ns, f"{lbl}SR(U)"),
            (
                cid,
                w,
                "net_bp_per_trade",
                net,
                "bp",
                nt,
                f"{lbl}scaled rule, net per unit traded (sum w n / sum w), USD 3k DV01 per unit",
            ),
        ]
        if cid == H1_ID:
            u = e["U_equal_size"]["mean_net_per_trade_bp"]
            rows += [
                (BENCH[0], w, "net_bp_per_trade", u, "bp", nt, "ONI-1 H1 at unit size"),
                (
                    BENCH[0],
                    w,
                    "sharpe_unscaled",
                    s["sharpe_unscaled"],
                    "annualised",
                    ns,
                    "ONI-1 H1 at unit size",
                ),
            ]
    keys = ("candidate_id", "sample", "metric", "value", "unit", "n_obs", "note")
    recs = []
    for row in rows:
        rec = dict(zip(keys, row, strict=True))
        rec |= {
            "run_id": RUN_ID,
            "cost_id": COST_ID,
            "code": h,
            "status": "ok" if rec["value"] is not None else "failed",
        }
        recs.append(rec)
    return recs


def run() -> dict[str, Any]:
    """The whole study; returns the results dictionary (and writes trials.jsonl)."""
    o = build_oni()
    h2raw = run_ofi1b()
    out: dict[str, Any] = {
        "study": "LIQ-1",
        "researcher": "claude",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "decision_size_dv01_usd": 3000,
        "code_sha256": code_hash(),
        "reproduction_gate": {"oni1_h1": reproduction_oni(o), "ofi1b_v01": reproduction_ofi(h2raw)},
    }
    gate = out["reproduction_gate"]
    if not all(v["match"] for g in gate.values() for v in g.values()):
        out["stopped"] = "reproduction gate failed; nothing else computed"
        return out
    vx = load_vix()
    res, aux = oni_block(o, vx)
    out |= res
    rv_all = rv_state(o.mod, o.zn, [dt.date.fromisoformat(x) for x in h2raw["days"]])
    out["H2"] = h2_block(h2raw, vx, rv_all)
    out["H2"]["fomc_days_blocked"] = h2raw["fomc_days_blocked"]
    out["kill_criteria"] = kill_criteria(out["H1"], out["benchmarks"]["b_rv_scaled"])
    out["candidates"] = [H1_ID, *SECONDARY, *BENCH, H2_ID]
    out["n_variants_evaluated"] = len(out["candidates"])
    all_ix = list(o.idx["development"].append(o.idx["validation"]))
    tdates = sorted(pd.concat(aux["tables"].values())["date"])
    rng = np.random.default_rng(SEED)
    extra = [all_ix[i] for i in rng.choice(len(all_ix), size=60, replace=False)]
    out["causality"] = {
        "vix": vix_causality(vx, all_ix, sorted(set(tdates) | set(extra))),
        "prices_and_flow": price_causality(o, aux["rv"], tdates),
    }
    out["prereg_state_table_check"] = {
        w: {"prereg_low_mid_high_meanw": PREREG_STATES[w], "this_study": out["state_counts"][w]}
        for w in WINDOWS
    }
    (HERE / "trials.jsonl").write_text("".join(json.dumps(x) + "\n" for x in trial_rows(out)))
    return out


def summary_lines(out: dict[str, Any]) -> list[str]:
    """Console summary."""
    lines = []
    for name, g in out["reproduction_gate"].items():
        for w, v in g.items():
            lines.append(f"gate {name} {w}: {json.dumps(v)}")
    if "stopped" in out:
        return [*lines, out["stopped"]]
    for w in WINDOWS:
        d, s = out["H1"][w]["delta"], out["H1"][w]["sharpe"]
        lines.append(
            f"H1 {w}: Delta {d['mean_per_session_bp']} bp/session (t {d['nw_t_daily']}), "
            f"SR(S) {s['sharpe_scaled']} SR(U) {s['sharpe_unscaled']} dSR {s['delta_sr']} "
            f"CI {s['delta_sr_ci90']}"
        )
    lines.append(f"verdict: {out['kill_criteria']['verdict']}")
    c = out["causality"]
    lines.append(
        f"causality: vix {c['vix']['all_weights_unchanged']}, "
        f"oni {c['prices_and_flow']['oni1_check']['passed']}, "
        f"w_rv {c['prices_and_flow']['w_rv_check']['all_unchanged']}"
    )
    return lines


def main() -> int:
    """Run and write results.json (or act as the OFI-1b child)."""
    if "--ofi1b" in sys.argv[1:]:
        return ofi1b_child()
    out = run()
    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    print("\n".join(summary_lines(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
