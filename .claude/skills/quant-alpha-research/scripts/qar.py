#!/usr/bin/env python3
"""quant-alpha-research toolkit: the deterministic calculations of a signal study.

Library functions (import qar) and a CLI with subcommands:

  validate   data-quality report for a long table (duplicates, ordering, gaps, stale runs, outliers,
             point-in-time violations, universe churn)
  stats      signal statistics for one window (IC / predictive regression, quantile spread,
             Newey-West t, Sharpe, turnover)
  sharpe     PSR, deflated Sharpe (DSR) and minimum track record length for a return series
  mtest      multiple-testing adjusted p-values (Bonferroni, Holm, BH, BY) and Sharpe haircuts
  pbo        probability of backtest overfitting by CSCV from a T x N matrix of config returns
  pipeline   the whole study on one table: validate -> windows -> stats -> costs -> robustness ->
             gates -> report.md (+ JSON), with a holdout ledger that allows one holdout run
  causality  check that a feature function does not look ahead (perturb the future, compare)

Input table (CSV or Parquet), one row per (date, asset) or per date:
  date      decision time (the signal is known at this time)
  asset     optional; omit for a single time series
  signal    the signal value at `date`
  fwd_ret   the return that starts AFTER the decision (entry at or after `date` + latency) and ends
            `horizon` periods later, in decimal units (0.001 = 10 bp)
Optional columns: available_at (when the signal's inputs were really available), price, volume.

Only numpy, pandas and scipy. Every function is deterministic for a given seed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

EULER_GAMMA = 0.5772156649015329

# --------------------------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------------------------


def read_table(path: str | Path) -> pd.DataFrame:
    """Read CSV or Parquet."""
    p = Path(path)
    if p.suffix in (".parquet", ".pq"):
        return pd.read_parquet(p)
    return pd.read_csv(p)


def _jsonable(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return None if not math.isfinite(v) else round(v, 10)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (pd.Timestamp, datetime)):
        return o.isoformat()
    return o


def write_json(obj: Any, path: str | Path) -> None:
    """Write JSON with NaN -> null and stable key order."""
    Path(path).write_text(json.dumps(_jsonable(obj), indent=1, sort_keys=False) + "\n")


# --------------------------------------------------------------------------------------------
# 1. Data validation
# --------------------------------------------------------------------------------------------


@dataclass
class Issue:
    """One data-quality finding."""

    check: str
    severity: str  # "block" (fix before any result) | "warn" | "info"
    detail: str
    count: int = 0


def validate(
    df: pd.DataFrame,
    date_col: str = "date",
    asset_col: str | None = "asset",
    value_cols: Sequence[str] = ("signal", "fwd_ret"),
    available_col: str | None = "available_at",
    outlier_z: float = 10.0,
    stale_run: int = 10,
) -> dict[str, Any]:
    """Data-quality report. Severity 'block' means no result should be computed until fixed."""
    issues: list[Issue] = []
    d = df.copy()
    has_asset = asset_col is not None and asset_col in d.columns
    keys = [date_col, asset_col] if has_asset else [date_col]
    d[date_col] = pd.to_datetime(d[date_col], utc=False, errors="coerce")
    bad_dates = int(d[date_col].isna().sum())
    if bad_dates:
        issues.append(Issue("unparseable_dates", "block", "dates that do not parse", bad_dates))
    dup = int(d.duplicated(keys).sum())
    if dup:
        issues.append(Issue("duplicate_keys", "block", f"duplicate rows on {keys}", dup))
    groups = list(d.groupby(asset_col, sort=False)) if has_asset else [(None, d)]
    unordered = 0
    for _, g in groups:
        unordered += int((g[date_col].diff().dt.total_seconds() < 0).sum())
    if unordered:
        issues.append(Issue("unordered_time", "warn", "timestamps go backwards within a series",
                            unordered))  # fmt: skip
    for c in value_cols:
        if c not in d.columns:
            issues.append(Issue("missing_column", "block", f"column {c!r} absent", 1))
            continue
        x = pd.to_numeric(d[c], errors="coerce")
        n_nan = int(x.isna().sum())
        n_inf = int(np.isinf(x.to_numpy(dtype=float, na_value=np.nan)).sum())
        if n_inf:
            issues.append(Issue("infinite_values", "block", f"{c}: inf values", n_inf))
        if n_nan:
            share = n_nan / max(len(x), 1)
            sev = "warn" if share > 0.05 else "info"
            issues.append(Issue("missing_values", sev, f"{c}: {share:.1%} missing", n_nan))
        xf = x[np.isfinite(x)]
        if len(xf) > 20:
            med = float(xf.median())
            mad = float((xf - med).abs().median()) * 1.4826
            if mad > 0:
                n_out = int(((xf - med).abs() / mad > outlier_z).sum())
                if n_out:
                    issues.append(Issue("extreme_values", "warn",
                                        f"{c}: |robust z| > {outlier_z:g}", n_out))  # fmt: skip
        runs = 0
        for _, g in groups:
            v = pd.to_numeric(g[c], errors="coerce")
            same = v.eq(v.shift()) & v.notna() & v.ne(0)
            run_id = (~same).cumsum()
            lengths = same.groupby(run_id).sum()
            runs += int((lengths >= stale_run - 1).sum())
        if runs:
            issues.append(Issue("stale_runs", "warn",
                                f"{c}: runs of >= {stale_run} identical non-zero values", runs))  # fmt: skip
    if "price" in d.columns:
        nonpos = int((pd.to_numeric(d["price"], errors="coerce") <= 0).sum())
        if nonpos:
            issues.append(Issue("nonpositive_price", "block", "price <= 0", nonpos))
    if available_col and available_col in d.columns:
        av = pd.to_datetime(d[available_col], errors="coerce")
        late = int((av > d[date_col]).sum())
        if late:
            issues.append(Issue("point_in_time_violation", "block",
                                f"{available_col} later than {date_col}: inputs not known at "
                                "decision time (look-ahead)", late))  # fmt: skip
    # calendar gaps per series: spacing far above the series' median spacing
    gaps = 0
    for _, g in groups:
        s = g[date_col].sort_values().diff().dt.total_seconds().dropna()
        if len(s) > 10 and s.median() > 0:
            gaps += int((s > 5 * s.median()).sum())
    if gaps:
        issues.append(Issue("time_gaps", "info", "spacing > 5x the median spacing", gaps))
    churn: dict[str, Any] = {}
    if has_asset:
        first = d.groupby(asset_col)[date_col].min()
        last = d.groupby(asset_col)[date_col].max()
        t0, t1 = d[date_col].min(), d[date_col].max()
        late_entry = int((first > t0).sum())
        early_exit = int((last < t1).sum())
        per_date = d.groupby(date_col)[asset_col].nunique()
        churn = {"assets": int(d[asset_col].nunique()), "enter_after_start": late_entry,
                 "exit_before_end": early_exit, "assets_per_date_min": int(per_date.min()),
                 "assets_per_date_max": int(per_date.max())}  # fmt: skip
        if early_exit == 0 and late_entry > 0:
            issues.append(Issue("survivorship_risk", "warn",
                                "no asset ever leaves the universe: check that delisted or "
                                "expired names are included", late_entry))  # fmt: skip
    blocking = [i for i in issues if i.severity == "block"]
    return {
        "rows": len(d),
        "start": d[date_col].min(),
        "end": d[date_col].max(),
        "universe": churn,
        "issues": [asdict(i) for i in issues],
        "blocking": len(blocking),
        "ok": not blocking,
    }


# --------------------------------------------------------------------------------------------
# 2. Causality (look-ahead) check for feature functions
# --------------------------------------------------------------------------------------------


def causality_check(
    feature_fn: Callable[[pd.DataFrame], pd.DataFrame | pd.Series],
    df: pd.DataFrame,
    cut_positions: Sequence[int] | None = None,
    seed: int = 0,
    atol: float = 1e-12,
) -> dict[str, Any]:
    """Perturb every row after a cut; features at or before the cut must not change.

    `df` must be sorted by time (one series, or a panel sorted by date then asset); the cut is a
    row position. A causal feature at row t uses rows <= t only.
    """
    rng = np.random.default_rng(seed)
    n = len(df)
    cuts = list(cut_positions) if cut_positions else [n // 3, n // 2, (2 * n) // 3]
    base = feature_fn(df.copy())
    base_v = np.asarray(pd.DataFrame(base).to_numpy(dtype=float))
    failures = []
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    for cut in cuts:
        pert = df.copy()
        rows = slice(cut + 1, n)
        for c in num_cols:
            vals = pert[c].to_numpy(dtype=float).copy()
            vals[rows] = vals[rows] * (1 + rng.normal(0, 0.5, n - cut - 1)) + rng.normal(
                0, 1, n - cut - 1
            )
            pert[c] = vals
        out_v = np.asarray(pd.DataFrame(feature_fn(pert)).to_numpy(dtype=float))
        a, b = base_v[: cut + 1], out_v[: cut + 1]
        same = np.isclose(a, b, atol=atol, equal_nan=True)
        if not same.all():
            bad_rows = np.where(~same.all(axis=1))[0]
            failures.append({"cut": cut, "changed_rows": len(bad_rows),
                             "first_changed_row": int(bad_rows[0])})  # fmt: skip
    return {"causal": not failures, "cuts": cuts, "failures": failures}


def load_function(spec: str) -> Callable[[pd.DataFrame], Any]:
    """Load `path/to/file.py:function_name`."""
    path, _, name = spec.partition(":")
    mod_spec = importlib.util.spec_from_file_location("qar_user_features", path)
    if mod_spec is None or mod_spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(mod)
    fn: Callable[[pd.DataFrame], Any] = getattr(mod, name)
    return fn


# --------------------------------------------------------------------------------------------
# 3. Statistics
# --------------------------------------------------------------------------------------------


def nw_lags(n: int, horizon: int = 1) -> int:
    """Newey-West lag count: the larger of the Andrews rule of thumb and horizon - 1."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), horizon - 1, 0)


def long_run_var(x: np.ndarray, lags: int) -> float:
    """Bartlett-kernel long-run variance of a demeaned series."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)] - np.nanmean(x)
    n = len(x)
    if n < 2:
        return float("nan")
    v = float(x @ x) / n
    for lag in range(1, min(lags, n - 1) + 1):
        w = 1 - lag / (lags + 1)
        v += 2 * w * float(x[lag:] @ x[:-lag]) / n
    return v


def nw_t_mean(x: Sequence[float] | np.ndarray, lags: int | None = None) -> float:
    """Newey-West t-statistic of the mean."""
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    n = len(a)
    if n < 3:
        return float("nan")
    lr = long_run_var(a, nw_lags(n) if lags is None else lags)
    return float(a.mean() / math.sqrt(lr / n)) if lr > 0 else float("nan")


def nw_slope(y: np.ndarray, x: np.ndarray, lags: int) -> tuple[float, float]:
    """OLS slope of y on x (with intercept) and its Newey-West t."""
    m = np.isfinite(y) & np.isfinite(x)
    y, x = y[m], x[m]
    n = len(y)
    if n < 5:
        return float("nan"), float("nan")
    xd = x - x.mean()
    sxx = float(xd @ xd)
    if sxx == 0:
        return float("nan"), float("nan")
    beta = float(xd @ (y - y.mean())) / sxx
    u = (y - y.mean()) - beta * xd
    s = xd * u
    lr = long_run_var(s, lags)  # OLS scores have mean zero
    var_b = n * lr / sxx**2
    return beta, float(beta / math.sqrt(var_b)) if var_b > 0 else float("nan")


def sharpe(r: np.ndarray, periods_per_year: float) -> dict[str, float]:
    """Per-period and annualised Sharpe ratio, skew and (non-excess) kurtosis."""
    a = np.asarray(r, dtype=float)
    a = a[np.isfinite(a)]
    if len(a) < 3 or a.std(ddof=1) == 0:
        return {"n": len(a), "sr": float("nan"), "sr_annual": float("nan"),
                "skew": float("nan"), "kurt": float("nan")}  # fmt: skip
    sr = float(a.mean() / a.std(ddof=1))
    return {"n": len(a), "sr": sr, "sr_annual": sr * math.sqrt(periods_per_year),
            "skew": float(sps.skew(a)), "kurt": float(sps.kurtosis(a, fisher=False))}  # fmt: skip


def psr(sr: float, n: int, skew: float, kurt: float, sr_star: float = 0.0) -> float:
    """Probabilistic Sharpe ratio (Bailey and Lopez de Prado 2012); per-period Sharpe inputs."""
    den = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if n < 2 or den <= 0:
        return float("nan")
    return float(sps.norm.cdf((sr - sr_star) * math.sqrt(n - 1) / math.sqrt(den)))


def expected_max_sr(n_trials: int, sr_std: float) -> float:
    """Expected maximum Sharpe of `n_trials` unskilled trials (the DSR benchmark SR0)."""
    if n_trials <= 1:
        return 0.0
    q1 = sps.norm.ppf(1 - 1 / n_trials)
    q2 = sps.norm.ppf(1 - 1 / (n_trials * math.e))
    return float(sr_std * ((1 - EULER_GAMMA) * q1 + EULER_GAMMA * q2))


def dsr(r: np.ndarray, n_trials: int, sr_trials_std: float | None = None) -> dict[str, float]:
    """Deflated Sharpe ratio (Bailey and Lopez de Prado 2014).

    `sr_trials_std` is the cross-trial standard deviation of per-period Sharpe ratios; when it is
    unknown, 1/sqrt(n-1) (the sampling s.d. of an unskilled Sharpe) is used and the result says so.
    """
    s = sharpe(r, 1.0)
    n = int(s["n"])
    assumed = sr_trials_std is None
    sd = (1 / math.sqrt(max(n - 1, 1))) if assumed else float(sr_trials_std)  # type: ignore[arg-type]
    sr0 = expected_max_sr(n_trials, sd)
    out = {"n": n, "sr": s["sr"], "n_trials": n_trials, "sr0": sr0,
           "psr0": psr(s["sr"], n, s["skew"], s["kurt"], 0.0),
           "dsr": psr(s["sr"], n, s["skew"], s["kurt"], sr0),
           "sr_trials_std": sd, "sr_trials_std_assumed": assumed}  # fmt: skip
    return out


def min_track_record(sr: float, skew: float, kurt: float, sr_star: float = 0.0,
                     alpha: float = 0.05) -> float:  # fmt: skip
    """Minimum track record length (periods) for PSR(sr_star) >= 1 - alpha."""
    if sr <= sr_star:
        return float("inf")
    z = sps.norm.ppf(1 - alpha)
    return float(1 + (1 - skew * sr + (kurt - 1) / 4 * sr**2) * (z / (sr - sr_star)) ** 2)


def adjust_pvalues(p: Sequence[float], method: str = "holm") -> list[float]:
    """Multiple-testing adjusted p-values: bonferroni, holm, bh (FDR), by (FDR, any dependence)."""
    pv = np.asarray(p, dtype=float)
    m = len(pv)
    order = np.argsort(pv)
    ps = pv[order]
    if method == "bonferroni":
        adj = np.minimum(1, ps * m)
    elif method == "holm":
        adj = np.maximum.accumulate(np.minimum(1, (m - np.arange(m)) * ps))
    elif method in ("bh", "by"):
        c = float(np.sum(1 / np.arange(1, m + 1))) if method == "by" else 1.0
        raw = ps * m * c / np.arange(1, m + 1)
        adj = np.minimum(1, np.minimum.accumulate(raw[::-1])[::-1])
    else:
        raise ValueError(method)
    out = np.empty(m)
    out[order] = adj
    return [float(v) for v in out]


def haircut_sharpe(sr_annual: float, t_stat: float, n_tests: int, method: str = "holm",
                   other_t: Sequence[float] = ()) -> dict[str, float]:  # fmt: skip
    """Harvey-Liu-Zhu style haircut: adjust the p-value for n_tests, map back to t and Sharpe.

    `other_t` are the t-stats of the other tests when known; otherwise the other n_tests - 1 tests
    are treated as null (p = 1), which for Holm/Bonferroni equals multiplying p by n_tests.
    """
    p = 2 * (1 - sps.norm.cdf(abs(t_stat)))
    others = [2 * (1 - sps.norm.cdf(abs(t))) for t in other_t]
    others += [1.0] * max(n_tests - 1 - len(others), 0)
    p_adj = adjust_pvalues([p, *others], method)[0]
    t_adj = float(sps.norm.ppf(1 - p_adj / 2)) if p_adj < 1 else 0.0
    ratio = max(t_adj, 0.0) / abs(t_stat) if t_stat else 0.0
    return {"p": float(p), "p_adj": p_adj, "t_adj": t_adj, "haircut": 1 - ratio,
            "sr_annual_adj": sr_annual * ratio}  # fmt: skip


# --------------------------------------------------------------------------------------------
# Signal -> positions -> returns
# --------------------------------------------------------------------------------------------


def _ranks_by_date(d: pd.DataFrame, col: str) -> pd.Series:
    return d.groupby("date")[col].rank(pct=True)


def ic_series(d: pd.DataFrame, method: str = "spearman") -> pd.Series:
    """Per-date cross-sectional correlation of signal and fwd_ret."""
    x = _ranks_by_date(d, "signal") if method == "spearman" else d["signal"]
    y = _ranks_by_date(d, "fwd_ret") if method == "spearman" else d["fwd_ret"]
    t = pd.DataFrame({"date": d["date"], "x": x, "y": y}).dropna()
    g = t.groupby("date")
    xd = t["x"] - g["x"].transform("mean")
    yd = t["y"] - g["y"].transform("mean")
    num = (xd * yd).groupby(t["date"]).sum()
    den = np.sqrt((xd**2).groupby(t["date"]).sum() * (yd**2).groupby(t["date"]).sum())
    cnt = g.size()
    ic = (num / den).where(cnt >= 5)
    return ic.dropna()


def panel_weights(d: pd.DataFrame, quantiles: int = 5) -> pd.DataFrame:
    """Dollar-neutral top-minus-bottom quantile weights per date (long +1, short -1 in total)."""
    r = _ranks_by_date(d, "signal")
    q = np.ceil(r * quantiles).clip(1, quantiles)
    w = pd.Series(0.0, index=d.index)
    top, bot = q == quantiles, q == 1
    n_top = top.groupby(d["date"]).transform("sum").replace(0, np.nan)
    n_bot = bot.groupby(d["date"]).transform("sum").replace(0, np.nan)
    w[top] = (1 / n_top)[top]
    w[bot] = (-1 / n_bot)[bot]
    return pd.DataFrame({"date": d["date"], "asset": d["asset"], "w": w.fillna(0.0),
                         "q": q, "fwd_ret": d["fwd_ret"]})  # fmt: skip


def quantile_returns(d: pd.DataFrame, quantiles: int = 5) -> pd.Series:
    """Mean forward return per signal quantile (pooled over dates)."""
    pw = panel_weights(d, quantiles)
    return pw.groupby("q")["fwd_ret"].mean()


def strategy_returns(d: pd.DataFrame, mode: str, horizon: int = 1, quantiles: int = 5,
                     position: str = "zscore", zwin: int = 60) -> pd.DataFrame:  # fmt: skip
    """Per-rebalance gross return and turnover, sampled every `horizon` dates (no overlap).

    panel: top-minus-bottom quantile portfolio.  ts: position = sign(signal) or the signal's
    trailing z-score clipped to [-1, 1] (trailing window uses past values only), averaged over
    assets with equal weight.
    """
    dates = np.sort(d["date"].unique())
    keep = set(dates[::horizon])
    d = d[d["date"].isin(keep)]
    if mode == "panel":
        pw = panel_weights(d, quantiles)
        w_mat = pw.pivot_table(index="date", columns="asset", values="w", fill_value=0.0)
        r_mat = pw.pivot_table(index="date", columns="asset", values="fwd_ret", fill_value=0.0)
    else:
        a = d.copy()
        if "asset" not in a.columns:
            a["asset"] = "x"
        a = a.sort_values(["asset", "date"])
        if position == "sign":
            a["w"] = np.sign(a["signal"])
        else:
            sd = a.groupby("asset")["signal"].transform(
                lambda s: s.shift(1).rolling(zwin, min_periods=max(10, zwin // 3)).std()
            )
            a["w"] = (a["signal"] / sd).clip(-1, 1)
        w_mat = a.pivot_table(index="date", columns="asset", values="w").fillna(0.0)
        w_mat = w_mat / max(w_mat.shape[1], 1)
        r_mat = a.pivot_table(index="date", columns="asset", values="fwd_ret").fillna(0.0)
    w_mat, r_mat = w_mat.align(r_mat, join="inner", fill_value=0.0)
    gross = (w_mat * r_mat).sum(axis=1)
    turnover = w_mat.diff().abs().sum(axis=1)
    turnover.iloc[0] = w_mat.iloc[0].abs().sum()
    return pd.DataFrame({"gross": gross, "turnover": turnover})


def apply_costs(sr: pd.DataFrame, cost_bps: float, impact_coef: float = 0.0) -> pd.DataFrame:
    """Net returns: one-way cost in bps per unit of turnover, plus optional convex impact.

    impact_coef * turnover**1.5 approximates a square-root impact law (cost per unit grows with
    sqrt(trade size)); set it from your own fills or literature, never leave it implicit.
    """
    out = sr.copy()
    out["cost"] = out["turnover"] * cost_bps / 1e4 + impact_coef * out["turnover"] ** 1.5
    out["net"] = out["gross"] - out["cost"]
    return out


def window_stats(d: pd.DataFrame, mode: str, horizon: int, periods_per_year: float,
                 cost_bps: float, impact_coef: float = 0.0, quantiles: int = 5,
                 position: str = "zscore") -> dict[str, Any]:  # fmt: skip
    """All signal statistics for one window."""
    out: dict[str, Any] = {"rows": len(d), "dates": int(d["date"].nunique())}
    if mode == "panel":
        ic = ic_series(d)
        out["ic"] = {"mean": float(ic.mean()), "std": float(ic.std()),
                     "icir": float(ic.mean() / ic.std()) if ic.std() > 0 else float("nan"),
                     "nw_t": nw_t_mean(ic.to_numpy(), nw_lags(len(ic), horizon)),
                     "hit": float((ic > 0).mean()), "n": len(ic)}  # fmt: skip
        qr = quantile_returns(d, quantiles)
        out["quantile_mean_ret"] = {int(k): float(v) for k, v in qr.items()}
        out["monotonicity"] = (
            float(sps.spearmanr(qr.index, qr.to_numpy())[0]) if len(qr) > 2 else float("nan")
        )
    else:
        lags = nw_lags(len(d), horizon)
        beta, t = nw_slope(d["fwd_ret"].to_numpy(float), d["signal"].to_numpy(float), lags)
        out["predictive_regression"] = {"beta": beta, "nw_t": t, "lags": lags,
                                        "corr": float(d[["signal", "fwd_ret"]].corr().iloc[0, 1])}  # fmt: skip
    sr = apply_costs(strategy_returns(d, mode, horizon, quantiles, position), cost_bps, impact_coef)
    ppy = periods_per_year / horizon
    for col in ("gross", "net"):
        s = sharpe(sr[col].to_numpy(), ppy)
        out[col] = {"mean": float(sr[col].mean()), "nw_t": nw_t_mean(sr[col].to_numpy()),
                    "sr_annual": s["sr_annual"], "hit": float((sr[col] > 0).mean()),
                    "n": int(s["n"])}  # fmt: skip
    mt = float(sr["turnover"].mean())
    out["turnover_mean"] = mt
    out["breakeven_cost_bps"] = float(sr["gross"].mean() / mt * 1e4) if mt > 0 else float("nan")
    out["_series"] = sr
    return out


# --------------------------------------------------------------------------------------------
# 4. Out-of-sample designs
# --------------------------------------------------------------------------------------------


def walk_forward(n: int, train: int, test: int, step: int | None = None, embargo: int = 0,
                 expanding: bool = True) -> list[tuple[np.ndarray, np.ndarray]]:  # fmt: skip
    """Walk-forward splits over positions 0..n-1 (train before test, embargo gap between)."""
    step = step or test
    out = []
    start = train
    while start + embargo + test <= n:
        tr = np.arange(0 if expanding else start - train, start)
        te = np.arange(start + embargo, start + embargo + test)
        out.append((tr, te))
        start += step
    return out


def purged_kfold(t1: Sequence[int], k: int = 5, embargo: int = 0
                 ) -> list[tuple[np.ndarray, np.ndarray]]:  # fmt: skip
    """Purged k-fold with embargo (Lopez de Prado 2018) for observations sorted by start time.

    Observation i's label spans positions [i, t1[i]]. Training excludes any observation whose
    label overlaps the test fold's span, and the `embargo` observations after the fold.
    """
    t1a = np.asarray(t1, dtype=int)
    n = len(t1a)
    idx = np.arange(n)
    out = []
    for f in np.array_split(idx, k):
        a, b = int(f[0]), int(f[-1])
        test_end = int(t1a[f].max())
        overlap = (idx <= test_end) & (t1a >= a)
        emb = (idx > test_end) & (idx <= test_end + embargo)
        train = idx[~overlap & ~emb & ~((idx >= a) & (idx <= b))]
        out.append((train, f))
    return out


def pbo_cscv(mat: np.ndarray, n_blocks: int = 16) -> dict[str, Any]:
    """Probability of backtest overfitting by CSCV (Bailey, Borwein, Lopez de Prado, Zhu 2017).

    mat: t_len x n_cfg per-period returns of n_cfg configurations tried. Returns PBO, the logit distribution
    summary and the performance-degradation slope (OOS Sharpe on IS Sharpe of the chosen config).
    """
    mat = np.asarray(mat, dtype=float)
    t_len, n_cfg = mat.shape
    if n_blocks % 2 or n_blocks < 2:
        raise ValueError("S must be even")
    blk = t_len // n_blocks
    if blk < 2 or n_cfg < 2:
        raise ValueError("need t_len >= 2*n_blocks and n_cfg >= 2")
    blocks = mat[: blk * n_blocks].reshape(n_blocks, blk, n_cfg)
    bs, bq = blocks.sum(axis=1), (blocks**2).sum(axis=1)
    lam, is_best, oos_best = [], [], []
    for comb in itertools.combinations(range(n_blocks), n_blocks // 2):
        m_is = np.zeros(n_blocks, dtype=bool)
        m_is[list(comb)] = True
        n_is = blk * (n_blocks // 2)

        def _sr(mask: np.ndarray, n_is: int = n_is) -> np.ndarray:
            s, q = bs[mask].sum(axis=0), bq[mask].sum(axis=0)
            mu = s / n_is
            var = np.maximum(q / n_is - mu**2, 1e-300)
            return np.asarray(mu / np.sqrt(var))

        sr_is, sr_oos = _sr(m_is), _sr(~m_is)
        j = int(np.argmax(sr_is))
        rank = float(sps.rankdata(sr_oos)[j])
        w = rank / (n_cfg + 1)
        lam.append(math.log(w / (1 - w)))
        is_best.append(float(sr_is[j]))
        oos_best.append(float(sr_oos[j]))
    la = np.asarray(lam)
    slope = float(np.polyfit(is_best, oos_best, 1)[0]) if len(set(is_best)) > 1 else float("nan")
    return {"pbo": float((la <= 0).mean()), "n_combinations": len(la), "N": n_cfg, "T": t_len, "S": n_blocks,
            "logit_median": float(np.median(la)), "degradation_slope": slope,
            "prob_oos_loss": float((np.asarray(oos_best) < 0).mean())}  # fmt: skip


# --------------------------------------------------------------------------------------------
# 5. Robustness
# --------------------------------------------------------------------------------------------


def block_bootstrap_ci(x: np.ndarray, stat: Callable[[np.ndarray], float], n_boot: int = 2000,
                       block: int | None = None, alpha: float = 0.05,
                       seed: int = 0) -> dict[str, float]:  # fmt: skip
    """Circular block bootstrap percentile CI (keeps serial dependence)."""
    a = np.asarray(x, dtype=float)
    a = a[np.isfinite(a)]
    n = len(a)
    if n < 10:
        return {"lo": float("nan"), "hi": float("nan"), "block": 0}
    b = block or max(1, round(n ** (1 / 3)))
    rng = np.random.default_rng(seed)
    k = math.ceil(n / b)
    vals = np.empty(n_boot)
    for i in range(n_boot):
        starts = rng.integers(0, n, k)
        idx = (starts[:, None] + np.arange(b)[None, :]).ravel()[:n] % n
        vals[i] = stat(a[idx])
    return {"lo": float(np.quantile(vals, alpha / 2)), "hi": float(np.quantile(vals, 1 - alpha / 2)),
            "block": b}  # fmt: skip


def permutation_test(d: pd.DataFrame, mode: str, horizon: int, n_perm: int = 200,
                     seed: int = 0) -> dict[str, float]:  # fmt: skip
    """Null distribution of the headline statistic with the signal-return link broken.

    panel: shuffle the signal across assets within each date (keeps the date structure).
    ts: circularly shift the signal by a random offset (keeps its autocorrelation).
    """
    rng = np.random.default_rng(seed)

    def headline(x: pd.DataFrame) -> float:
        if mode == "panel":
            return float(ic_series(x).mean())
        return float(np.corrcoef(x["signal"], x["fwd_ret"])[0, 1])

    obs = headline(d)
    null = np.empty(n_perm)
    for i in range(n_perm):
        p = d.copy()
        if mode == "panel":
            p["signal"] = p.groupby("date")["signal"].transform(
                lambda s: s.sample(frac=1, random_state=int(rng.integers(1 << 31))).to_numpy()
            )
        else:
            off = int(rng.integers(max(horizon, 1) * 5, max(len(p) - 1, 6)))
            p["signal"] = np.roll(p["signal"].to_numpy(), off)
        null[i] = headline(p)
    p_val = (1 + np.sum(np.abs(null) >= abs(obs))) / (n_perm + 1)
    return {"observed": obs, "null_mean": float(null.mean()), "null_sd": float(null.std()),
            "p_value": float(p_val), "n_perm": n_perm}  # fmt: skip


def subperiod_stability(series: pd.Series, freq: str = "YE") -> dict[str, Any]:
    """Mean of a dated series per calendar period and the share of periods with a positive mean."""
    s = series.dropna()
    s.index = pd.to_datetime(s.index)
    by = s.groupby(pd.Grouper(freq=freq)).mean().dropna()
    return {"by_period": {str(k.date()): float(v) for k, v in by.items()},
            "share_positive": float((by > 0).mean()) if len(by) else float("nan"),
            "n_periods": len(by)}  # fmt: skip


def concentration(series: pd.Series) -> dict[str, float]:
    """How much of the total comes from the best periods."""
    s = series.dropna().sort_values(ascending=False)
    tot = float(s.sum())
    n = len(s)
    k = max(1, n // 100)
    return {"total": tot, "top1pct_share": float(s.iloc[:k].sum() / tot) if tot else float("nan"),
            "mean_without_best": float(s.iloc[1:].mean()) if n > 1 else float("nan")}  # fmt: skip


def neighbourhood(grid: pd.DataFrame, params: Sequence[str], metric: str,
                  chosen: dict[str, Any]) -> dict[str, float]:  # fmt: skip
    """Stability of a chosen grid cell: its immediate neighbours' metric (one step per param)."""
    g = grid.copy()
    pos = {p: sorted(g[p].unique()) for p in params}
    ci = {p: pos[p].index(chosen[p]) for p in params}
    near = np.ones(len(g), dtype=bool)
    for p in params:
        idx = g[p].map(lambda v, p=p: pos[p].index(v))
        near &= (idx - ci[p]).abs() <= 1
    is_chosen = np.all([g[p] == chosen[p] for p in params], axis=0)
    nb = g.loc[near & ~is_chosen, metric]
    val = float(g.loc[is_chosen, metric].iloc[0])
    return {"chosen": val, "neighbours": len(nb), "neighbour_median": float(nb.median()),
            "neighbour_share_positive": float((nb > 0).mean()) if len(nb) else float("nan"),
            "ratio_median_to_chosen": float(nb.median() / val) if val else float("nan")}  # fmt: skip


# --------------------------------------------------------------------------------------------
# 6. Holdout ledger, gates, report
# --------------------------------------------------------------------------------------------


def spec_hash(spec: dict[str, Any]) -> str:
    """Stable hash of a rule specification."""
    return hashlib.sha256(json.dumps(spec, sort_keys=True, default=str).encode()).hexdigest()[:16]


def holdout_ledger(path: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Allow exactly one holdout run per ledger. Raises if the holdout was already used."""
    if path.exists():
        prev = json.loads(path.read_text())
        raise RuntimeError(
            f"holdout already used on {prev['when']} for spec {prev['spec_hash']}; a second look "
            "turns the holdout into a validation set. Declare a new holdout instead."
        )
    rec = {"when": datetime.now(UTC).isoformat(timespec="seconds"), "spec_hash": spec_hash(spec),
           "spec": spec}  # fmt: skip
    path.write_text(json.dumps(rec, indent=1, default=str) + "\n")
    return rec


@dataclass
class Gates:
    """Decision thresholds (defaults follow the references; change them before seeing results)."""

    dev_t_min: float = 2.0
    val_mean_min: float = 0.0
    dsr_min: float = 0.95
    pbo_max: float = 0.5
    perm_p_max: float = 0.05
    breakeven_multiple_min: float = 2.0
    subperiod_share_min: float = 0.6
    holdout_t_min: float = 1.5
    suspicious_ic: float = 0.10
    suspicious_sharpe: float = 3.0
    notes: list[str] = field(default_factory=list)


def decide(res: dict[str, Any], g: Gates, cost_bps: float) -> dict[str, Any]:
    """Apply the gates in order; return verdict and the table of checks."""
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool | None, value: Any, rule: str) -> None:
        checks.append({"gate": name, "pass": ok, "value": value, "rule": rule})

    if not res["validation"]["ok"]:
        add("data", False, res["validation"]["blocking"], "no blocking data issues")
        return {"verdict": "FIX_DATA", "checks": checks}
    add("data", True, 0, "no blocking data issues")
    dev, val = res["windows"]["development"], res["windows"].get("validation")
    add("dev_net_t", dev["net"]["nw_t"] >= g.dev_t_min, dev["net"]["nw_t"], f">= {g.dev_t_min}")
    if val:
        add("val_net_mean", val["net"]["mean"] > g.val_mean_min, val["net"]["mean"],
            f"> {g.val_mean_min}")  # fmt: skip
    hard_fail = any(c["pass"] is False for c in checks)
    be = dev["breakeven_cost_bps"]
    add("breakeven_cost", be >= g.breakeven_multiple_min * cost_bps if cost_bps > 0 else None, be,
        f">= {g.breakeven_multiple_min}x assumed cost ({cost_bps} bps)")  # fmt: skip
    rb = res.get("robustness", {})
    if "dsr" in rb:
        add("deflated_sharpe", rb["dsr"]["dsr"] >= g.dsr_min, rb["dsr"]["dsr"], f">= {g.dsr_min}")
    if "permutation" in rb:
        add("permutation_p", rb["permutation"]["p_value"] <= g.perm_p_max,
            rb["permutation"]["p_value"], f"<= {g.perm_p_max}")  # fmt: skip
    if "subperiods" in rb:
        add("subperiod_share_positive", rb["subperiods"]["share_positive"] >= g.subperiod_share_min,
            rb["subperiods"]["share_positive"], f">= {g.subperiod_share_min}")  # fmt: skip
    if "pbo" in rb:
        add("pbo", rb["pbo"]["pbo"] < g.pbo_max, rb["pbo"]["pbo"], f"< {g.pbo_max}")
    fc = res["settings"].get("features_causal")
    add("features_causal", fc, fc, "feature code passed the causality check (qar.py causality)")
    if hard_fail:
        verdict = "REJECT"
    elif any(c["pass"] is False for c in checks):
        verdict = "WATCH"
    else:
        verdict = "PROMISING"
    # too good to be true: stop and look for look-ahead before believing anything
    strength = dev["ic"]["mean"] if "ic" in dev else dev["predictive_regression"]["corr"]
    too_good = abs(strength) > g.suspicious_ic or dev["net"]["sr_annual"] > g.suspicious_sharpe
    add("plausibility", not too_good, strength,
        f"|IC or corr| <= {g.suspicious_ic} and net Sharpe <= {g.suspicious_sharpe}")  # fmt: skip
    if too_good and fc is not True and verdict != "REJECT":
        return {"verdict": "SUSPICIOUS", "checks": checks}
    ho = res["windows"].get("holdout")
    if ho is not None and verdict != "REJECT":
        ok = ho["net"]["mean"] > 0
        add("holdout_net", ok, ho["net"]["mean"], "> 0 (one run)")
        verdict = (
            ("VALIDATED" if ho["net"]["nw_t"] >= g.holdout_t_min else "WATCH") if ok else "REJECT"
        )
    return {"verdict": verdict, "checks": checks}


def _fmt(v: Any, nd: int = 4) -> str:
    if isinstance(v, float):
        if not math.isfinite(v):
            return "n/a"
        return (
            f"{v:.{nd}g}"
            if abs(v) < 1e-3 or abs(v) >= 1e4
            else f"{v:.{nd}f}".rstrip("0").rstrip(".")
        )
    return str(v)


def render_report(res: dict[str, Any], title: str) -> str:
    """Markdown report from a pipeline result."""
    lines = [f"# {title}", "", f"**Verdict: {res['decision']['verdict']}**", ""]
    lines += ["| gate | value | rule | pass |", "|---|---|---|---|"]
    for c in res["decision"]["checks"]:
        mark = {True: "yes", False: "NO", None: "n/a"}[c["pass"]]
        lines.append(f"| {c['gate']} | {_fmt(c['value'])} | {c['rule']} | {mark} |")
    v = res["validation"]
    lines += ["", "## 1. Data validation", "",
          f"{v['rows']} rows, {v['start']} to {v['end']}; blocking issues: {v['blocking']}.", ""]  # fmt: skip
    for i in v["issues"]:
        lines.append(f"- [{i['severity']}] {i['check']}: {i['detail']} ({i['count']})")
    lines += ["", "## 2. Signal statistics by window", "",
          "| window | dates | IC / corr | t | gross mean | gross t | net mean | net t | net Sharpe (ann.) | turnover | breakeven bps |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for name, w in res["windows"].items():
        if "ic" in w:
            a, t = w["ic"]["mean"], w["ic"]["nw_t"]
        else:
            a, t = w["predictive_regression"]["corr"], w["predictive_regression"]["nw_t"]
        lines.append(f"| {name} | {w['dates']} | {_fmt(a)} | {_fmt(t, 3)} | {_fmt(w['gross']['mean'])} | "
                 f"{_fmt(w['gross']['nw_t'], 3)} | {_fmt(w['net']['mean'])} | {_fmt(w['net']['nw_t'], 3)} | "
                 f"{_fmt(w['net']['sr_annual'], 3)} | {_fmt(w['turnover_mean'], 3)} | "
                 f"{_fmt(w['breakeven_cost_bps'], 3)} |")  # fmt: skip
    rb = res.get("robustness", {})
    lines += ["", "## 3. Robustness and multiple testing", ""]
    if "dsr" in rb:
        d = rb["dsr"]
        lines.append(f"- Deflated Sharpe: {_fmt(d['dsr'], 3)} for {d['n_trials']} trials "
                 f"(benchmark SR0 {_fmt(d['sr0'], 3)} per period"
                 f"{', cross-trial s.d. assumed' if d['sr_trials_std_assumed'] else ''}); "
                 f"PSR(0) {_fmt(d['psr0'], 3)}.")  # fmt: skip
    if "haircut" in rb:
        h = rb["haircut"]
        lines.append(f"- Multiple-testing haircut ({rb['haircut_method']}): p {_fmt(h['p'], 3)} -> "
                 f"{_fmt(h['p_adj'], 3)}; Sharpe cut by {_fmt(100 * h['haircut'], 3)}%.")  # fmt: skip
    if "permutation" in rb:
        p = rb["permutation"]
        lines.append(f"- Permutation test: observed {_fmt(p['observed'])}, null s.d. "
                 f"{_fmt(p['null_sd'])}, p = {_fmt(p['p_value'], 3)} ({p['n_perm']} draws).")  # fmt: skip
    if "bootstrap_net_mean" in rb:
        b = rb["bootstrap_net_mean"]
        lines.append(f"- Block-bootstrap 95% CI of validation net mean: [{_fmt(b['lo'])}, {_fmt(b['hi'])}] "
                 f"(block {b['block']}).")  # fmt: skip
    if "subperiods" in rb:
        s = rb["subperiods"]
        lines.append(
            f"- Subperiods: {s['n_periods']} periods, share positive {_fmt(s['share_positive'], 3)}."
        )
    if "concentration" in rb:
        c = rb["concentration"]
        lines.append(f"- Concentration: top 1% of periods carry {_fmt(100 * c['top1pct_share'], 3)}% of the "
                 f"total; mean without the best period {_fmt(c['mean_without_best'])}.")  # fmt: skip
    if "pbo" in rb:
        p = rb["pbo"]
        lines.append(f"- PBO (CSCV, {p['N']} configs, S={p['S']}): {_fmt(p['pbo'], 3)}; degradation "
                 f"slope {_fmt(p['degradation_slope'], 3)}; P(OOS loss) {_fmt(p['prob_oos_loss'], 3)}.")  # fmt: skip
    lines += ["", "## 4. Settings", "", "```", json.dumps(res["settings"], indent=1, default=str), "```",
          "", "Verdicts: FIX_DATA, SUSPICIOUS (too good to be true and features not shown causal: look for look-ahead first), REJECT, WATCH (passes dev and validation but fails a robustness "
          "gate), PROMISING (eligible for one holdout run), VALIDATED (holdout net > 0 with "
          "t >= the holdout threshold)."]  # fmt: skip
    return "\n".join(lines) + "\n"


def pipeline(df: pd.DataFrame, mode: str, dev_end: str, val_end: str | None, horizon: int,
             periods_per_year: float, cost_bps: float, n_trials: int, out: Path,
             impact_coef: float = 0.0, grid: pd.DataFrame | None = None, holdout_run: bool = False,
             gates: Gates | None = None, quantiles: int = 5, position: str = "zscore",
             n_perm: int = 200, seed: int = 0, title: str = "Signal study",
             features_causal: bool | None = None) -> dict[str, Any]:  # fmt: skip
    """Run the whole study and write validation.json, results.json and report.md into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    g = gates or Gates()
    d = df.copy()
    d["date"] = pd.to_datetime(d["date"])
    asset = "asset" if "asset" in d.columns else None
    v = validate(d, "date", asset)
    settings = {"mode": mode, "dev_end": dev_end, "val_end": val_end, "horizon": horizon,
                "periods_per_year": periods_per_year, "cost_bps_one_way": cost_bps,
                "impact_coef": impact_coef, "n_trials": n_trials, "quantiles": quantiles,
                "position": position, "gates": asdict(g), "holdout_run": holdout_run,
                "features_causal": features_causal}  # fmt: skip
    res: dict[str, Any] = {"settings": settings, "validation": v, "windows": {}}
    if v["ok"]:
        d = d.dropna(subset=["signal", "fwd_ret"]).sort_values(
            ["date", *([asset] if asset else [])]
        )
        cut1 = pd.Timestamp(dev_end)
        wins = {"development": d[d["date"] <= cut1]}
        if val_end:
            cut2 = pd.Timestamp(val_end)
            wins["validation"] = d[(d["date"] > cut1) & (d["date"] <= cut2)]
            if holdout_run:
                holdout_ledger(out / "holdout_ledger.json", settings)
                wins["holdout"] = d[d["date"] > cut2]
        series = {}
        for name, w in wins.items():
            if len(w) == 0:
                continue
            st = window_stats(w, mode, horizon, periods_per_year, cost_bps, impact_coef,
                              quantiles, position)  # fmt: skip
            series[name] = st.pop("_series")
            res["windows"][name] = st
        rb: dict[str, Any] = {}
        dev_w = wins["development"]
        rb["permutation"] = permutation_test(dev_w, mode, horizon, n_perm, seed)
        ref = "validation" if "validation" in series else "development"
        net = series[ref]["net"].to_numpy()
        rb["dsr"] = dsr(net, max(n_trials, 1))
        t_dev = res["windows"]["development"]["net"]["nw_t"]
        if n_trials > 1 and math.isfinite(t_dev):
            rb["haircut_method"] = "holm"
            rb["haircut"] = haircut_sharpe(res["windows"]["development"]["net"]["sr_annual"],
                                           t_dev, n_trials, "holm")  # fmt: skip
        rb["bootstrap_net_mean"] = block_bootstrap_ci(net, lambda x: float(np.mean(x)), seed=seed)
        all_net = pd.concat([series[k]["net"] for k in series if k != "holdout"])
        rb["subperiods"] = subperiod_stability(all_net)
        rb["concentration"] = concentration(all_net)
        if grid is not None:
            rb["pbo"] = pbo_cscv(grid.to_numpy(dtype=float))
        res["robustness"] = rb
    res["decision"] = decide(res, g, cost_bps)
    write_json(v, out / "validation.json")
    write_json(res, out / "results.json")
    (out / "report.md").write_text(render_report(res, title))
    return res


# --------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("validate", help="data-quality report")
    a.add_argument("data")
    a.add_argument("--date", default="date")
    a.add_argument("--asset", default="asset")
    a.add_argument("--cols", default="signal,fwd_ret")
    a.add_argument("--available", default="available_at")
    a.add_argument("--out")

    a = sub.add_parser("stats", help="signal statistics for one table/window")
    a.add_argument("data")
    a.add_argument("--mode", choices=["panel", "ts"], required=True)
    a.add_argument("--horizon", type=int, default=1)
    a.add_argument("--periods-per-year", type=float, default=252)
    a.add_argument("--cost-bps", type=float, default=0.0)
    a.add_argument("--out")

    a = sub.add_parser("sharpe", help="PSR / DSR / MinTRL of a return column")
    a.add_argument("data")
    a.add_argument("--col", default="ret")
    a.add_argument("--n-trials", type=int, default=1)
    a.add_argument("--sr-trials-std", type=float)
    a.add_argument("--periods-per-year", type=float, default=252)

    a = sub.add_parser("mtest", help="adjust p-values or t-stats for multiple testing")
    a.add_argument("--t", type=float, nargs="+", required=True, help="t-stats of all tests")
    a.add_argument("--method", default="holm", choices=["bonferroni", "holm", "bh", "by"])
    a.add_argument("--n-tests", type=int, help="total tests if more than listed")

    a = sub.add_parser("pbo", help="PBO by CSCV from a wide CSV (rows = periods, cols = configs)")
    a.add_argument("data")
    a.add_argument("--blocks", type=int, default=16, help="CSCV blocks S (even)")

    a = sub.add_parser("pipeline", help="the whole study -> report.md")
    a.add_argument("data")
    a.add_argument("--mode", choices=["panel", "ts"], required=True)
    a.add_argument("--dev-end", required=True)
    a.add_argument("--val-end")
    a.add_argument("--horizon", type=int, default=1)
    a.add_argument("--periods-per-year", type=float, default=252)
    a.add_argument("--cost-bps", type=float, required=True, help="one-way cost per unit turnover")
    a.add_argument("--impact-coef", type=float, default=0.0)
    a.add_argument("--n-trials", type=int, required=True, help="every variant tried so far")
    a.add_argument("--grid", help="wide CSV of per-period returns of every config tried (for PBO)")
    a.add_argument("--holdout-run", action="store_true")
    a.add_argument("--position", choices=["zscore", "sign"], default="zscore")
    a.add_argument("--quantiles", type=int, default=5)
    a.add_argument("--n-perm", type=int, default=200)
    a.add_argument("--title", default="Signal study")
    a.add_argument("--features-causal", choices=["yes", "no", "unknown"], default="unknown",
                   help="result of qar.py causality on the feature code")  # fmt: skip
    a.add_argument("--out", required=True)

    a = sub.add_parser("causality", help="look-ahead check of a feature function")
    a.add_argument("data")
    a.add_argument("--fn", required=True, help="path/to/features.py:function")

    ns = ap.parse_args(argv)
    if ns.cmd == "validate":
        df = read_table(ns.data)
        asset = ns.asset if ns.asset in df.columns else None
        rep = validate(df, ns.date, asset, ns.cols.split(","), ns.available)
        print(json.dumps(_jsonable(rep), indent=1))
        if ns.out:
            write_json(rep, ns.out)
        return 0 if rep["ok"] else 2
    if ns.cmd == "stats":
        df = read_table(ns.data)
        df["date"] = pd.to_datetime(df["date"])
        st = window_stats(df, ns.mode, ns.horizon, ns.periods_per_year, ns.cost_bps)
        st.pop("_series")
        print(json.dumps(_jsonable(st), indent=1))
        if ns.out:
            write_json(st, ns.out)
        return 0
    if ns.cmd == "sharpe":
        r = read_table(ns.data)[ns.col].to_numpy(float)
        s = sharpe(r, ns.periods_per_year)
        res = {"sharpe": s, "dsr": dsr(r, ns.n_trials, ns.sr_trials_std),
               "min_track_record_periods": min_track_record(s["sr"], s["skew"], s["kurt"])}  # fmt: skip
        print(json.dumps(_jsonable(res), indent=1))
        return 0
    if ns.cmd == "mtest":
        p = [2 * (1 - sps.norm.cdf(abs(t))) for t in ns.t]
        p += [1.0] * max((ns.n_tests or 0) - len(p), 0)
        adj = adjust_pvalues(p, ns.method)
        print(json.dumps(_jsonable({"t": ns.t, "p": p[: len(ns.t)], "p_adj": adj[: len(ns.t)],
                                    "method": ns.method, "m": len(p)}), indent=1))  # fmt: skip
        return 0
    if ns.cmd == "pbo":
        mat = read_table(ns.data).select_dtypes("number").to_numpy(float)
        print(json.dumps(_jsonable(pbo_cscv(mat, ns.blocks)), indent=1))
        return 0
    if ns.cmd == "pipeline":
        df = read_table(ns.data)
        grid = read_table(ns.grid).select_dtypes("number") if ns.grid else None
        res = pipeline(df, ns.mode, ns.dev_end, ns.val_end, ns.horizon, ns.periods_per_year,
                       ns.cost_bps, ns.n_trials, Path(ns.out), ns.impact_coef, grid,
                       ns.holdout_run, None, ns.quantiles, ns.position, ns.n_perm, 0, ns.title,
                       {"yes": True, "no": False}.get(ns.features_causal))  # fmt: skip
        print(f"verdict: {res['decision']['verdict']}  report: {Path(ns.out) / 'report.md'}")
        return 0
    if ns.cmd == "causality":
        df = read_table(ns.data)
        rep = causality_check(load_function(ns.fn), df)
        print(json.dumps(_jsonable(rep), indent=1))
        return 0 if rep["causal"] else 3
    return 1


if __name__ == "__main__":
    sys.exit(main())
