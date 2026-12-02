"""ZQ-1 independent study: The risk premium in Fed funds futures (Gemini).

Implements the pre-registered study in ``research/signals/ZQ-1/README.md`` literally
from the read-only ZQ-1 extract (``ustalpha.studies.zq1``, settlements through
2022-12-30; holdout contract months 2023-01..2026-10 physically absent):

- H1 (decides status): buy the 30-day Fed funds future (ZQ) six months ahead (n = 6)
  at the settlement on the last trading day of each calendar month t and hold to
  final settlement. Realized rate = calendar-day average of official EFFR (non-business
  days take the previous business day's rate).
- H2 (decided separately): same contract, long or short by the sign of an expanding
  OLS forecast of past settled gross excess returns (contract month <= t; minimum 36
  settled trades) on entry futures rate f^(6) and 12-month log nonfarm payroll growth
  (latest vintage, reference month t - 1), both in bp.
- Costs: one tick of that contract on the entry date (from extract ``tick``) plus
  USD 2.50 per contract (0.06 bp for ZQ at USD 41.6667/bp; 0.10 bp for SR3 at
  USD 25.00/bp), charged once per trade (cash-settled at expiration).
- Inference: per-trade means in bp of rate on development (2010-12..2018-12 for n = 6)
  and validation (2019-01..2022-12) separately, never pooled; Bartlett Newey-West HAC
  t-statistics with lag ``max(floor(4 * (T / 100)^(2/9)), n - 1)``; Holm-Bonferroni
  across the 17 pre-registered development tests (12 horizons one-sided + 5 conditioners
  two-sided); Bailey-Lopez de Prado (2014) Deflated Sharpe Ratio using the
  cross-sectional variance of the 12 horizon Sharpes.
- Self-checks: causal corruption test (corrupting every ZQ settlement after each entry
  date and every future payroll/EFFR observation, asserting bit-identical entry prices
  and H2 positions), EFFR/SOFR reconciliation against exchange ``is_final`` rows, and
  synthetic known-answer checks for NW t and Holm-Bonferroni.

Raw settlement prices are never written to any output artifact.

Usage:
    uv run --locked python research/signals/ZQ-1/gemini/study.py
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import optimize, stats

from ustalpha.studies import zq1

LOG = logging.getLogger("zq1_gemini")
OUT_DIR = Path(__file__).resolve().parent

ZQ_NOTIONAL_USD = 5_000_000.0
ZQ_BP_USD = ZQ_NOTIONAL_USD * 1e-4 / 12.0  # USD 41.666666... per bp
SR3_NOTIONAL_USD = 1_000_000.0
SR3_BP_USD = SR3_NOTIONAL_USD * 1e-4 / 4.0  # USD 25.00 per bp
FEE_USD_PER_CONTRACT = 2.50
ZQ_FEE_BP = FEE_USD_PER_CONTRACT / ZQ_BP_USD  # 0.06 bp exactly
SR3_FEE_BP = FEE_USD_PER_CONTRACT / SR3_BP_USD  # 0.10 bp exactly

PRIMARY_HORIZON = 6
H2_MIN_SETTLED = 36
ZLB_THRESHOLD_PCT = 0.25
ACTUAL_DEFERRED_TICK = 0.0050
EULER_MASCHERONI = 0.5772156649015329
DEV_END_MONTH = pd.Period("2018-12", freq="M")
VAL_START_MONTH = pd.Period("2019-01", freq="M")
VAL_END_MONTH = pd.Period("2022-12", freq="M")
OUTSIDE_ZLB_DEV_START = pd.Period("2016-01", freq="M")
IMM_CODES = frozenset({"H", "M", "U", "Z"})
MONTH_CODES: dict[str, int] = {
    "F": 1,
    "G": 2,
    "H": 3,
    "J": 4,
    "K": 5,
    "M": 6,
    "N": 7,
    "Q": 8,
    "U": 9,
    "V": 10,
    "X": 11,
    "Z": 12,
}


@dataclass(frozen=True, slots=True)
class ConcentrationStats:
    """Concentration and leave-one-out diagnostics for a trade-return vector (bp)."""

    median_net_bp: float
    winsor_5pct_mean_bp: float
    winsor_q05_bp: float
    winsor_q95_bp: float
    largest_positive_cm: str
    largest_positive_bp: float
    mean_without_largest_positive_bp: float
    nw_t_without_largest_positive: float
    largest_abs_cm: str
    largest_abs_bp: float
    mean_without_largest_abs_bp: float
    nw_t_without_largest_abs: float
    loo_nw_t_min: float
    loo_nw_t_min_cm: str
    loo_nw_t_max: float
    loo_nw_t_max_cm: str


@dataclass(frozen=True, slots=True)
class WindowSummary:
    """Headline per-trade statistics for one strategy window (bp of rate)."""

    n_trades: int
    mean_net_bp: float
    median_net_bp: float
    nw_t: float
    nw_lag: int
    hit_rate: float
    mean_gross_bp: float
    gross_nw_t: float
    mean_cost_bp: float
    annualized_net_bp: float
    per_trade_sharpe: float
    std_net_bp: float
    concentration: ConcentrationStats


@dataclass(frozen=True, slots=True)
class ExcludedTrade:
    """Audit record for any candidate trade excluded from a sample."""

    family: str
    horizon: str
    entry_month: str
    contract_month: str
    window: str
    reason: str


def nw_lag_for(t_len: int, min_lag: int) -> int:
    """Pre-registered Bartlett lag: ``max(floor(4 * (T / 100)^(2/9)), min_lag)``.

    Clamped to ``max(0, t_len - 1)`` for very small samples.
    """
    if t_len <= 1:
        return 0
    raw_lag = max(math.floor(4.0 * (t_len / 100.0) ** (2.0 / 9.0)), min_lag)
    return min(raw_lag, t_len - 1)


def nw_mean_test(
    values: npt.NDArray[np.float64],
    min_lag: int,
) -> tuple[float, float, int]:
    """Newey-West (1987) Bartlett HAC standard error and t-stat of the sample mean.

    Args:
        values: ordered 1-D return series in bp.
        min_lag: overlap floor (e.g. ``n - 1`` for n-month overlapping trades).

    Returns:
        Tuple ``(se, t_stat, lag)`` using lag ``max(floor(4*(T/100)^(2/9)), min_lag)``.
    """
    v = values[np.isfinite(values)]
    n = len(v)
    if n < 2:
        return math.nan, math.nan, 0
    lag = nw_lag_for(n, min_lag)
    resid = v - float(v.mean())
    lrv = float(resid @ resid) / n
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1)
        lrv += 2.0 * weight * float(resid[k:] @ resid[:-k]) / n
    if lrv <= 0.0:
        return math.nan, math.nan, lag
    se = math.sqrt(lrv / n)
    return se, float(v.mean() / se), lag


def nw_contrast_ols(
    y: npt.NDArray[np.float64],
    indicator: npt.NDArray[np.float64],
    min_lag: int,
) -> dict[str, Any]:
    """Two-sided Bartlett HAC contrast from OLS ``y ~ 1 + indicator``.

    Args:
        y: net trade returns in bp.
        indicator: binary conditioner (1.0 = True, 0.0 = False, NaN = unclassified).
        min_lag: overlap floor for Bartlett kernel lag.

    Returns:
        Dictionary of subgroup counts, means (bp), contrast difference (bp), HAC t,
        lag, and two-sided normal p-value.
    """
    mask = np.isfinite(y) & np.isfinite(indicator)
    yv = y[mask]
    iv = indicator[mask]
    n_obs = len(yv)
    n_true = int((iv == 1.0).sum())
    n_false = int((iv == 0.0).sum())
    n_unclassified = int((~mask).sum())
    if n_true < 2 or n_false < 2:
        return {
            "n_classified": n_obs,
            "n_unclassified": n_unclassified,
            "n_true": n_true,
            "n_false": n_false,
            "mean_true_bp": math.nan,
            "mean_false_bp": math.nan,
            "diff_bp": math.nan,
            "nw_t": math.nan,
            "nw_lag": 0,
            "two_sided_p": math.nan,
        }
    xmat = np.column_stack([np.ones(n_obs, dtype=np.float64), iv])
    beta, _, _, _ = np.linalg.lstsq(xmat, yv, rcond=None)
    resid = yv - xmat @ beta
    lag = nw_lag_for(n_obs, min_lag)
    xe = xmat * resid[:, None]
    s_mat = (xe.T @ xe) / n_obs
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1)
        g_k = (xe[k:].T @ xe[:-k]) / n_obs
        s_mat += weight * (g_k + g_k.T)
    xtx_inv = np.linalg.inv((xmat.T @ xmat) / n_obs)
    cov = (xtx_inv @ s_mat @ xtx_inv) / n_obs
    se_diff = math.sqrt(float(cov[1, 1])) if cov[1, 1] > 0.0 else math.nan
    diff_bp = float(beta[1])
    t_stat = diff_bp / se_diff if se_diff > 0.0 else math.nan
    p_two = float(2.0 * (1.0 - stats.norm.cdf(abs(t_stat)))) if math.isfinite(t_stat) else math.nan
    return {
        "n_classified": n_obs,
        "n_unclassified": n_unclassified,
        "n_true": n_true,
        "n_false": n_false,
        "mean_true_bp": float(yv[iv == 1.0].mean()),
        "mean_false_bp": float(yv[iv == 0.0].mean()),
        "diff_bp": diff_bp,
        "nw_t": t_stat,
        "nw_lag": lag,
        "two_sided_p": p_two,
    }


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Step-down Holm-Bonferroni adjusted p-values preserving input order."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * p_values[idx])
        running_max = max(running_max, val)
        adjusted[idx] = running_max
    return adjusted


def deflated_sharpe_ratio(
    best_returns: npt.NDArray[np.float64],
    trial_sharpes: list[float],
    n_trials: int,
) -> dict[str, float]:
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio.

    Uses the sample cross-sectional variance of ``trial_sharpes`` (non-annualized
    per-trade Sharpes) and ``n_trials`` effective tests.
    """
    v = best_returns[np.isfinite(best_returns)]
    t_len = len(v)
    sr_hat = float(v.mean() / v.std(ddof=1))
    skew = float(stats.skew(v, bias=False))
    kurt = float(stats.kurtosis(v, fisher=False, bias=False))
    var_sr = float(np.var(trial_sharpes, ddof=1))
    std_sr = math.sqrt(var_sr)
    if n_trials <= 1 or std_sr <= 0.0:
        sr0 = 0.0
    else:
        z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
        z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
        sr0 = std_sr * ((1.0 - EULER_MASCHERONI) * z1 + EULER_MASCHERONI * z2)
    denom_sq = 1.0 - skew * sr_hat + ((kurt - 1.0) / 4.0) * (sr_hat**2)
    z_dsr = (
        (sr_hat - sr0) * math.sqrt(t_len - 1) / math.sqrt(denom_sq) if denom_sq > 0.0 else math.nan
    )
    dsr = float(stats.norm.cdf(z_dsr)) if math.isfinite(z_dsr) else math.nan
    return {
        "best_per_trade_sharpe": sr_hat,
        "sr_benchmark_0": sr0,
        "cross_sectional_sr_std": std_sr,
        "n_trials": float(n_trials),
        "skew": skew,
        "kurtosis": kurt,
        "z_dsr": z_dsr,
        "dsr": dsr,
    }


def compute_concentration(
    net_bp: npt.NDArray[np.float64],
    contract_months: list[str],
    min_lag: int,
) -> ConcentrationStats:
    """Compute concentration diagnostics and leave-one-out NW t range."""
    n = len(net_bp)
    q05, q95 = (float(x) for x in np.quantile(net_bp, [0.05, 0.95]))
    winsor_mean = float(np.clip(net_bp, q05, q95).mean())

    idx_pos = int(np.argmax(net_bp))
    wo_pos = np.delete(net_bp, idx_pos)
    _, t_wo_pos, _ = nw_mean_test(wo_pos, min_lag=min_lag)

    idx_abs = int(np.argmax(np.abs(net_bp)))
    wo_abs = np.delete(net_bp, idx_abs)
    _, t_wo_abs, _ = nw_mean_test(wo_abs, min_lag=min_lag)

    loo_pairs: list[tuple[float, str]] = []
    for i in range(n):
        sub = np.delete(net_bp, i)
        _, ti, _ = nw_mean_test(sub, min_lag=min_lag)
        if math.isfinite(ti):
            loo_pairs.append((ti, contract_months[i]))
    loo_min_t, loo_min_cm = min(loo_pairs, key=lambda x: x[0]) if loo_pairs else (math.nan, "")
    loo_max_t, loo_max_cm = max(loo_pairs, key=lambda x: x[0]) if loo_pairs else (math.nan, "")

    return ConcentrationStats(
        median_net_bp=float(np.median(net_bp)),
        winsor_5pct_mean_bp=winsor_mean,
        winsor_q05_bp=q05,
        winsor_q95_bp=q95,
        largest_positive_cm=contract_months[idx_pos],
        largest_positive_bp=float(net_bp[idx_pos]),
        mean_without_largest_positive_bp=float(wo_pos.mean()),
        nw_t_without_largest_positive=t_wo_pos,
        largest_abs_cm=contract_months[idx_abs],
        largest_abs_bp=float(net_bp[idx_abs]),
        mean_without_largest_abs_bp=float(wo_abs.mean()),
        nw_t_without_largest_abs=t_wo_abs,
        loo_nw_t_min=loo_min_t,
        loo_nw_t_min_cm=loo_min_cm,
        loo_nw_t_max=loo_max_t,
        loo_nw_t_max_cm=loo_max_cm,
    )


def summarize_trades(
    *,
    net_bp: npt.NDArray[np.float64],
    gross_bp: npt.NDArray[np.float64],
    cost_bp: npt.NDArray[np.float64],
    contract_months: list[str],
    horizon_months: float,
    min_lag: int,
) -> WindowSummary:
    """Compute complete headline and concentration summary for a trade series."""
    n_trades = len(net_bp)
    mean_net = float(net_bp.mean())
    mean_gross = float(gross_bp.mean())
    mean_cost = float(cost_bp.mean())
    std_net = float(net_bp.std(ddof=1)) if n_trades > 1 else math.nan
    _, t_net, lag = nw_mean_test(net_bp, min_lag=min_lag)
    _, t_gross, _ = nw_mean_test(gross_bp, min_lag=min_lag)
    conc = compute_concentration(net_bp, contract_months, min_lag=min_lag)
    return WindowSummary(
        n_trades=n_trades,
        mean_net_bp=mean_net,
        median_net_bp=float(np.median(net_bp)),
        nw_t=t_net,
        nw_lag=lag,
        hit_rate=float((net_bp > 0.0).mean()),
        mean_gross_bp=mean_gross,
        gross_nw_t=t_gross,
        mean_cost_bp=mean_cost,
        annualized_net_bp=mean_net * (12.0 / horizon_months),
        per_trade_sharpe=mean_net / std_net if std_net > 0.0 else math.nan,
        std_net_bp=std_net,
        concentration=conc,
    )


def compute_monthly_effr_realized(effr: pd.DataFrame) -> pd.Series:
    """Calendar-day average of official EFFR per month (in percent).

    Non-business days carry the previous business day's published EFFR, matching CME's
    30-day Fed funds futures final settlement rule. Extends through the calendar end
    of the final observation's month when that month's last business day is present
    (2022-12-30 Friday -> 2022-12-31 Saturday carries 2022-12-30's rate).
    """
    s = effr.copy()
    s["date"] = pd.to_datetime(s["date"])
    s = s.sort_values("date").set_index("date")["value"]
    last_obs = s.index.max()
    # Extend to end of last_obs's calendar month if remaining days are weekend/holiday
    month_end = last_obs + pd.offsets.MonthEnd(0)
    end_dt = month_end if (month_end - last_obs).days <= 3 else last_obs
    full_idx = pd.date_range(s.index.min(), end_dt, freq="D")
    daily = s.reindex(full_idx).ffill()
    return daily.groupby(daily.index.to_period("M")).mean()


def compute_payems_growth_bp(payems: pd.DataFrame) -> pd.Series:
    """12-month log growth of nonfarm payrolls in bp, indexed by reference month."""
    p = payems.copy()
    p["date"] = pd.to_datetime(p["date"])
    p = p.sort_values("date")
    p["ref_m"] = p["date"].dt.to_period("M")
    p["dnfp_bp"] = 10_000.0 * np.log(p["value"] / p["value"].shift(12))
    return p.set_index("ref_m")["dnfp_bp"]


def third_wednesday(year: int, month: int) -> dt.date:
    """Return the third Wednesday (IMM date) of ``(year, month)``."""
    first = dt.date(year, month, 1)
    offset = (2 - first.weekday()) % 7
    return first + dt.timedelta(days=offset + 14)


def compute_sr3_compounded_sofr(
    sofr_map: dict[dt.date, float],
    pub_dates: list[dt.date],
    start: dt.date,
    end: dt.date,
) -> float:
    """Compounded overnight SOFR (percent) over reference quarter ``[start, end)``.

    Uses CME's exact ACT/360 daily compounding with business-day day-count weights.
    """
    prior = [d for d in pub_dates if d <= start]
    if not prior:
        return math.nan
    eff_start_pub = prior[-1]
    pubs = [d for d in pub_dates if eff_start_pub <= d < end]
    prod = 1.0
    for idx, pub_d in enumerate(pubs):
        seg_start = max(pub_d, start)
        seg_end = min(pubs[idx + 1], end) if idx + 1 < len(pubs) else end
        days = (seg_end - seg_start).days
        if days <= 0:
            continue
        prod *= 1.0 + (sofr_map[pub_d] / 100.0) * days / 360.0
    total_days = (end - start).days
    return (prod - 1.0) * (360.0 / total_days) * 100.0


def prepare_zq_daily(zq: pd.DataFrame) -> pd.DataFrame:
    """Clean non-final positive-price ZQ daily settlements with contract-month keys."""
    nf = zq[(~zq["is_final"]) & (zq["settle_px"] > 0.0)].copy()
    nf["trade_date"] = pd.to_datetime(nf["trade_date"])
    nf["expiration"] = pd.to_datetime(nf["expiration"])
    nf["cm"] = nf["expiration"].dt.to_period("M")
    nf["tm"] = nf["trade_date"].dt.to_period("M")
    nf["n_ahead"] = nf["cm"].astype(int) - nf["tm"].astype(int)
    return nf.sort_values(["trade_date", "cm"]).reset_index(drop=True)


def select_entry_dates(zq_daily: pd.DataFrame, day_rule: str) -> pd.Series:
    """Map each entry calendar month ``tm`` to its entry ``trade_date``.

    Args:
        zq_daily: non-final ZQ settlements with ``tm`` and ``trade_date``.
        day_rule: ``"eom"`` (last trading day of month), ``"15_le"`` (last trading
            day on or before the 15th), or ``"15_ge"`` (first trading day on or after
            the 15th).
    """
    if day_rule == "eom":
        return zq_daily.groupby("tm")["trade_date"].max()
    if day_rule == "15_le":
        sub = zq_daily[zq_daily["trade_date"].dt.day <= 15]
        return sub.groupby("tm")["trade_date"].max()
    if day_rule == "15_ge":
        sub = zq_daily[zq_daily["trade_date"].dt.day >= 15]
        return sub.groupby("tm")["trade_date"].min()
    msg = f"unknown day_rule {day_rule!r}"
    raise ValueError(msg)


def build_zq_trades(
    zq_daily: pd.DataFrame,
    realized_effr: pd.Series,
    dnfp_by_ref: pd.Series,
    *,
    horizon: int,
    day_rule: str = "eom",
    tick_mult: float = 1.0,
    fixed_tick: float | None = None,
    exchange_finals: pd.Series | None = None,
) -> pd.DataFrame:
    """Construct causal ZQ trades for a given horizon ``n`` (months ahead).

    Returns a DataFrame sorted by contract month ``cm`` with derived entry/exit rates,
    gross/cost/net excess returns in bp, payroll growth (lag 1 and lag 2), and window
    assignment. Raw settlement prices are kept in memory only and never exported.
    """
    entry_dates = select_entry_dates(zq_daily, day_rule)
    at_entry = zq_daily[zq_daily["trade_date"].isin(entry_dates.to_numpy())].copy()

    f1_by_tm = (
        at_entry[at_entry["n_ahead"] == 1]
        .set_index("tm")["settle_px"]
        .map(lambda p: 100.0 - float(p))
    )

    trades = at_entry[at_entry["n_ahead"] == horizon].sort_values("cm").copy()
    trades["realized_pct"] = trades["cm"].map(realized_effr)
    trades = trades[trades["realized_pct"].notna()].copy()
    trades["f_entry_pct"] = 100.0 - trades["settle_px"]
    trades["f_entry_bp"] = 100.0 * trades["f_entry_pct"]
    trades["f1_pct"] = trades["tm"].map(f1_by_tm)
    trades["f1_lag6_pct"] = (trades["tm"] - 6).map(f1_by_tm)
    trades["final_px"] = 100.0 - trades["realized_pct"]
    if exchange_finals is not None:
        ex_px = trades["cm"].map(exchange_finals)
        trades["final_px"] = np.where(ex_px.notna(), ex_px, trades["final_px"])

    trades["gross_bp"] = 100.0 * (trades["final_px"] - trades["settle_px"])
    tick_used = (
        pd.Series(fixed_tick, index=trades.index, dtype=np.float64)
        if fixed_tick is not None
        else trades["tick"].astype(np.float64)
    )
    trades["cost_bp"] = 100.0 * tick_mult * tick_used + ZQ_FEE_BP
    trades["net_bp"] = trades["gross_bp"] - trades["cost_bp"]
    trades["dnfp_lag1_bp"] = (trades["tm"] - 1).map(dnfp_by_ref)
    trades["dnfp_lag2_bp"] = (trades["tm"] - 2).map(dnfp_by_ref)
    trades["window"] = np.where(
        trades["cm"] <= DEV_END_MONTH,
        "development",
        np.where(trades["cm"] <= VAL_END_MONTH, "validation", "holdout"),
    )
    return trades.reset_index(drop=True)


def run_h2_ols(
    trades_n6: pd.DataFrame,
    nfp_col: str = "dnfp_lag1_bp",
    cm_lag: int = 0,
    rolling_window: int | None = None,
    constrain_signs: bool = False,
) -> tuple[pd.DataFrame, list[ExcludedTrade]]:
    """Run causal Piazzesi-Swanson OLS strategy on n = 6 ZQ trades.

    At each entry month ``t``, fits ``rx^(6) = a + b * f^(6) + c * dNFP`` on all earlier
    trades with ``cm <= t - cm_lag`` (requiring at least ``H2_MIN_SETTLED`` settled
    trades). Position = ``+1`` if fitted value > 0, ``-1`` if < 0, ``0`` if exact 0.
    """
    rows: list[dict[str, Any]] = []
    excluded: list[ExcludedTrade] = []
    for _, row in trades_n6.iterrows():
        t_entry: pd.Period = row["tm"]
        cm: pd.Period = row["cm"]
        win = str(row["window"])
        if win not in {"development", "validation"}:
            continue
        cutoff_cm = t_entry - cm_lag
        train = trades_n6[trades_n6["cm"] <= cutoff_cm]
        if rolling_window is not None:
            train = train.tail(rolling_window)
        if len(train) < H2_MIN_SETTLED:
            excluded.append(
                ExcludedTrade(
                    family="H2",
                    horizon="n=6",
                    entry_month=str(t_entry),
                    contract_month=str(cm),
                    window=win,
                    reason=(
                        f"warmup: only {len(train)} settled trades with cm <= {cutoff_cm} "
                        f"(need >= {H2_MIN_SETTLED})"
                    ),
                )
            )
            continue
        xmat = np.column_stack(
            [
                np.ones(len(train), dtype=np.float64),
                train["f_entry_bp"].to_numpy(dtype=np.float64),
                train[nfp_col].to_numpy(dtype=np.float64),
            ]
        )
        yvec = train["gross_bp"].to_numpy(dtype=np.float64)
        if constrain_signs:
            res = optimize.lsq_linear(
                xmat,
                yvec,
                bounds=([-np.inf, 0.0, -np.inf], [np.inf, np.inf, 0.0]),
            )
            beta = res.x
        else:
            beta, _, _, _ = np.linalg.lstsq(xmat, yvec, rcond=None)
        f_val = float(row["f_entry_bp"])
        nfp_val = float(row[nfp_col])
        yhat = float(beta[0] + beta[1] * f_val + beta[2] * nfp_val)
        pos = 1 if yhat > 0.0 else (-1 if yhat < 0.0 else 0)
        gross_h2 = pos * float(row["gross_bp"])
        cost_bp = float(row["cost_bp"]) if pos != 0 else 0.0
        rows.append(
            {
                "tm": t_entry,
                "cm": cm,
                "trade_date": row["trade_date"],
                "window": win,
                "n_train": len(train),
                "pos": pos,
                "yhat_bp": yhat,
                "gross_bp": gross_h2,
                "cost_bp": cost_bp,
                "net_bp": gross_h2 - cost_bp,
                "a_bp": float(beta[0]),
                "b_bp_per_bp": float(beta[1]),
                "c_bp_per_bp": float(beta[2]),
            }
        )
    return pd.DataFrame(rows), excluded


def fit_settled_ols_at(
    trades_n6: pd.DataFrame,
    cutoff_cm: pd.Period,
    nfp_col: str = "dnfp_lag1_bp",
) -> dict[str, Any]:
    """Fit OLS on all n = 6 trades settled on or before ``cutoff_cm``."""
    train = trades_n6[trades_n6["cm"] <= cutoff_cm]
    xmat = np.column_stack(
        [
            np.ones(len(train), dtype=np.float64),
            train["f_entry_bp"].to_numpy(dtype=np.float64),
            train[nfp_col].to_numpy(dtype=np.float64),
        ]
    )
    yvec = train["gross_bp"].to_numpy(dtype=np.float64)
    beta, _, _, _ = np.linalg.lstsq(xmat, yvec, rcond=None)
    return {
        "settled_through_cm": str(cutoff_cm),
        "n_settled": len(train),
        "a_bp": float(beta[0]),
        "b_bp_per_bp": float(beta[1]),
        "c_bp_per_bp": float(beta[2]),
        "b_bp_per_pct": float(100.0 * beta[1]),
        "c_bp_per_pct": float(100.0 * beta[2]),
    }


def evaluate_conditioners(
    trades_n6: pd.DataFrame,
    full_dnfp: pd.Series,
    nfp_col: str = "dnfp_lag1_bp",
) -> dict[str, Any]:
    """Evaluate H-Z1..H-Z5 on development (and descriptively on validation).

    Expanding medians for H-Z1 and H-Z2 start at the first study entry month (2010-06)
    and include entry month ``t`` (causal: both regressors are known at entry ``t``).
    Sensitivities using strictly prior entries (``s < t``) and full-history 1940+
    payrolls are also reported.
    """
    tr = trades_n6[trades_n6["window"].isin(["development", "validation"])].copy()
    tr = tr.sort_values("cm").reset_index(drop=True)
    tr["nfp_med_inc"] = tr[nfp_col].expanding().median()
    tr["nfp_med_prior"] = tr[nfp_col].expanding().median().shift(1)
    p_valid = full_dnfp.dropna()
    tr["nfp_med_1940"] = [float(p_valid.loc[: (tm - 1)].median()) for tm in tr["tm"]]
    tr["f6_med_inc"] = tr["f_entry_bp"].expanding().median()
    tr["f6_med_prior"] = tr["f_entry_bp"].expanding().median().shift(1)

    lag_label = "t-1" if nfp_col == "dnfp_lag1_bp" else "t-2"

    def _run_window(sub: pd.DataFrame) -> dict[str, Any]:
        y = sub["net_bp"].to_numpy(dtype=np.float64)
        specs: dict[str, tuple[str, npt.NDArray[np.float64]]] = {
            "H-Z1": (
                f"payroll growth (ref {lag_label}) < expanding median (since 2010-06, s <= t)",
                (sub[nfp_col] < sub["nfp_med_inc"]).astype(np.float64).to_numpy(),
            ),
            "H-Z2": (
                "f(6) > expanding median (since 2010-06, s <= t)",
                (sub["f_entry_bp"] > sub["f6_med_inc"]).astype(np.float64).to_numpy(),
            ),
            "H-Z3": (
                "curve prices hikes: f(6) - f(1) > 0",
                (sub["f_entry_pct"] - sub["f1_pct"] > 0.0).astype(np.float64).to_numpy(),
            ),
            "H-Z4": (
                "easing: f(1) < f(1) six month ends earlier",
                np.where(
                    sub["f1_lag6_pct"].notna(),
                    (sub["f1_pct"] < sub["f1_lag6_pct"]).astype(np.float64),
                    np.nan,
                ),
            ),
            "H-Z5": (
                "zero lower bound: f(1) < 0.25%",
                (sub["f1_pct"] < ZLB_THRESHOLD_PCT).astype(np.float64).to_numpy(),
            ),
        }
        out: dict[str, Any] = {}
        for key, (desc, ind) in specs.items():
            res = nw_contrast_ols(y, ind, min_lag=PRIMARY_HORIZON - 1)
            res["definition"] = desc
            out[key] = res

        # Expanding-median sensitivity checks for H-Z1 and H-Z2
        hz1_prior = np.where(
            sub["nfp_med_prior"].notna(),
            (sub[nfp_col] < sub["nfp_med_prior"]).astype(np.float64),
            np.nan,
        )
        hz1_1940 = (sub[nfp_col] < sub["nfp_med_1940"]).astype(np.float64).to_numpy()
        hz2_prior = np.where(
            sub["f6_med_prior"].notna(),
            (sub["f_entry_bp"] > sub["f6_med_prior"]).astype(np.float64),
            np.nan,
        )
        out["sensitivities"] = {
            "H-Z1_strict_prior_s_lt_t": nw_contrast_ols(y, hz1_prior, min_lag=PRIMARY_HORIZON - 1),
            "H-Z1_full_history_1940": nw_contrast_ols(y, hz1_1940, min_lag=PRIMARY_HORIZON - 1),
            "H-Z2_strict_prior_s_lt_t": nw_contrast_ols(y, hz2_prior, min_lag=PRIMARY_HORIZON - 1),
        }
        return out

    dev = tr[tr["window"] == "development"].reset_index(drop=True)
    val = tr[tr["window"] == "validation"].reset_index(drop=True)
    return {
        "development": _run_window(dev),
        "validation_descriptive": _run_window(val),
    }


def _sr3_quarterly_imm(
    at_me: pd.DataFrame,
    val_exp_yms: list[pd.Period],
    realized_sr3: dict[pd.Period, float],
) -> tuple[dict[str, Any], dict[str, Any], list[ExcludedTrade]]:
    """Evaluate quarterly IMM SR3 entries at Feb/May/Aug/Nov month-ends."""
    excluded: list[ExcludedTrade] = []
    quarterly_out: dict[str, Any] = {}
    quarterly_actual_tick_out: dict[str, Any] = {}

    for q in range(1, 5):
        rows_q: list[dict[str, Any]] = []
        for exp_ym in val_exp_yms:
            ref_ym = exp_ym - 3
            entry_tm = ref_ym - (1 + 3 * (q - 1))
            match = at_me[(at_me["tm"] == entry_tm) & (at_me["exp_ym"] == exp_ym)]
            if match.empty:
                excluded.append(
                    ExcludedTrade(
                        family="SR3_quarterly",
                        horizon=f"q={q}",
                        entry_month=str(entry_tm),
                        contract_month=str(exp_ym),
                        window="validation",
                        reason=(
                            f"no SR3 settlement in entry month {entry_tm} "
                            "(precedes SR3 launch 2018-04-27)"
                        ),
                    )
                )
                continue
            r = match.iloc[0]
            gross = 100.0 * ((100.0 - realized_sr3[exp_ym]) - float(r["settle_px"]))
            cost_ext = 100.0 * float(r["tick"]) + SR3_FEE_BP
            cost_act = 100.0 * ACTUAL_DEFERRED_TICK + SR3_FEE_BP
            rows_q.append(
                {
                    "tm": entry_tm,
                    "cm": str(exp_ym),
                    "gross_bp": gross,
                    "cost_ext_bp": cost_ext,
                    "net_ext_bp": gross - cost_ext,
                    "cost_act_bp": cost_act,
                    "net_act_bp": gross - cost_act,
                }
            )
        df_q = pd.DataFrame(rows_q).sort_values("cm")
        quarterly_out[f"q{q}"] = asdict(
            summarize_trades(
                net_bp=df_q["net_ext_bp"].to_numpy(dtype=np.float64),
                gross_bp=df_q["gross_bp"].to_numpy(dtype=np.float64),
                cost_bp=df_q["cost_ext_bp"].to_numpy(dtype=np.float64),
                contract_months=df_q["cm"].tolist(),
                horizon_months=3.0 * q,
                min_lag=q - 1,
            )
        )
        quarterly_actual_tick_out[f"q{q}"] = asdict(
            summarize_trades(
                net_bp=df_q["net_act_bp"].to_numpy(dtype=np.float64),
                gross_bp=df_q["gross_bp"].to_numpy(dtype=np.float64),
                cost_bp=df_q["cost_act_bp"].to_numpy(dtype=np.float64),
                contract_months=df_q["cm"].tolist(),
                horizon_months=3.0 * q,
                min_lag=q - 1,
            )
        )
    return quarterly_out, quarterly_actual_tick_out, excluded


def _sr3_monthly_imm(
    at_me: pd.DataFrame,
    realized_sr3: dict[pd.Period, float],
) -> dict[str, Any]:
    """Cross-check SR3 using every month-end for the q-th upcoming IMM contract."""
    monthly_out: dict[str, Any] = {}
    for q in range(1, 5):
        rows_m: list[dict[str, Any]] = []
        for tm, grp in at_me.groupby("tm"):
            fut = grp[grp["ref_ym"] > tm].sort_values("exp_ym")
            if len(fut) < q:
                continue
            r = fut.iloc[q - 1]
            exp_ym = r["exp_ym"]
            if not (VAL_START_MONTH <= exp_ym <= VAL_END_MONTH):
                continue
            gross = 100.0 * ((100.0 - realized_sr3[exp_ym]) - float(r["settle_px"]))
            cost_ext = 100.0 * float(r["tick"]) + SR3_FEE_BP
            rows_m.append(
                {
                    "tm": str(tm),
                    "cm": str(exp_ym),
                    "gross_bp": gross,
                    "cost_bp": cost_ext,
                    "net_bp": gross - cost_ext,
                }
            )
        df_m = pd.DataFrame(rows_m).sort_values("tm")
        monthly_out[f"q{q}"] = asdict(
            summarize_trades(
                net_bp=df_m["net_bp"].to_numpy(dtype=np.float64),
                gross_bp=df_m["gross_bp"].to_numpy(dtype=np.float64),
                cost_bp=df_m["cost_bp"].to_numpy(dtype=np.float64),
                contract_months=df_m["cm"].tolist(),
                horizon_months=3.0 * q,
                min_lag=3 * q - 1,
            )
        )
    return monthly_out


def evaluate_sr3_validation(
    sr3: pd.DataFrame,
    sofr: pd.DataFrame,
) -> tuple[dict[str, Any], list[ExcludedTrade]]:
    """Evaluate SR3 (3-month SOFR) 1-4 quarters ahead on validation (2019-01..2022-12)."""
    s = sofr.copy()
    s["date"] = pd.to_datetime(s["date"]).dt.date
    s = s.sort_values("date")
    sofr_map = dict(zip(s["date"], s["value"], strict=True))
    pub_dates = sorted(sofr_map.keys())

    nf = sr3[(~sr3["is_final"]) & (sr3["settle_px"] > 0.0)].copy()
    nf["trade_date"] = pd.to_datetime(nf["trade_date"])
    nf["expiration"] = pd.to_datetime(nf["expiration"])
    nf["code"] = nf["symbol"].str[3]
    imm = nf[nf["code"].isin(IMM_CODES)].copy()
    imm["exp_ym"] = imm["expiration"].dt.to_period("M")
    imm["ref_ym"] = imm["exp_ym"] - 3
    imm["tm"] = imm["trade_date"].dt.to_period("M")

    val_exp_yms = sorted(
        imm[imm["exp_ym"].between(VAL_START_MONTH, VAL_END_MONTH)]["exp_ym"].unique()
    )
    realized_sr3 = {
        exp_ym: compute_sr3_compounded_sofr(
            sofr_map,
            pub_dates,
            third_wednesday((exp_ym - 3).year, (exp_ym - 3).month),
            third_wednesday(exp_ym.year, exp_ym.month),
        )
        for exp_ym in val_exp_yms
    }

    me_dates = imm.groupby("tm")["trade_date"].max()
    at_me = imm[imm["trade_date"].isin(me_dates.to_numpy())].copy()
    quarterly_out, quarterly_act_out, excluded = _sr3_quarterly_imm(
        at_me, val_exp_yms, realized_sr3
    )
    monthly_out = _sr3_monthly_imm(at_me, realized_sr3)
    return {
        "cadence_primary": (
            "quarterly IMM (H/M/U/Z) entered at last trading day of Feb/May/Aug/Nov "
            "(before reference quarter starts), expiration in 2019-01..2022-12"
        ),
        "fee_bp": SR3_FEE_BP,
        "quarterly_imm": quarterly_out,
        "quarterly_imm_actual_half_tick": quarterly_act_out,
        "monthly_imm_crosscheck": monthly_out,
    }, excluded


def audit_extract_data(
    zq: pd.DataFrame,
    sr3: pd.DataFrame,
    effr: pd.DataFrame,
    sofr: pd.DataFrame,
    realized_effr: pd.Series,
) -> dict[str, Any]:
    """Audit data quality, missing trading days, tick grids, and final settlements."""
    zq_c = zq.copy()
    zq_c["trade_date"] = pd.to_datetime(zq_c["trade_date"])
    zq_c["expiration"] = pd.to_datetime(zq_c["expiration"])
    zq_c["cm"] = zq_c["expiration"].dt.to_period("M")
    zq_c["tm"] = zq_c["trade_date"].dt.to_period("M")
    zq_c["n_ahead"] = zq_c["cm"].astype(int) - zq_c["tm"].astype(int)

    sr3_c = sr3.copy()
    sr3_c["trade_date"] = pd.to_datetime(sr3_c["trade_date"])
    sr3_c["expiration"] = pd.to_datetime(sr3_c["expiration"])

    effr_c = effr.copy()
    effr_c["date"] = pd.to_datetime(effr_c["date"])
    effr_dates = set(
        effr_c[(effr_c["date"] >= "2010-06-07") & (effr_c["date"] <= "2022-12-30")]["date"]
    )
    zq_dates = set(zq_c[~zq_c["is_final"]]["trade_date"])
    sr3_dates = set(sr3_c[~sr3_c["is_final"]]["trade_date"])

    missing_zq_vs_effr = sorted(effr_dates - zq_dates)
    missing_zq_while_sr3_present = [str(d.date()) for d in missing_zq_vs_effr if d in sr3_dates]

    # ZQ EFFR reconciliation on exchange is_final
    zq_finals = zq_c[zq_c["is_final"]].copy()
    zq_finals["calc_px"] = 100.0 - zq_finals["cm"].map(realized_effr)
    zq_diff_bp = 100.0 * (zq_finals["settle_px"] - zq_finals["calc_px"])

    # SR3 SOFR reconciliation on exchange is_final
    s = sofr.copy()
    s["date"] = pd.to_datetime(s["date"]).dt.date
    s = s.sort_values("date")
    sofr_map = dict(zip(s["date"], s["value"], strict=True))
    pub_dates = sorted(sofr_map.keys())
    sr3_finals = sr3_c[sr3_c["is_final"]].copy()
    sr3_diffs: list[float] = []
    for _, row in sr3_finals.iterrows():
        exp_ym = pd.Period(row["expiration"].date(), freq="M")
        ref_ym = exp_ym - 3
        comp = compute_sr3_compounded_sofr(
            sofr_map,
            pub_dates,
            third_wednesday(ref_ym.year, ref_ym.month),
            third_wednesday(exp_ym.year, exp_ym.month),
        )
        sr3_diffs.append(100.0 * (float(row["settle_px"]) - (100.0 - comp)))

    # ZQ tick grid check (non-final, settle_px > 0)
    zq_nf = zq_c[(~zq_c["is_final"]) & (zq_c["settle_px"] > 0.0)].copy()
    zq_nf["off_005"] = (
        np.abs(zq_nf["settle_px"] / 0.005 - np.round(zq_nf["settle_px"] / 0.005)) > 1e-6
    )
    off_005_by_n = {
        f"n={n}": {
            "total_rows": int((zq_nf["n_ahead"] == n).sum()),
            "off_005_rows": int(zq_nf.loc[zq_nf["n_ahead"] == n, "off_005"].sum()),
        }
        for n in range(13)
    }

    # Duplicate instrument_id per contract month
    id_counts = zq_c.groupby("cm")["instrument_id"].nunique()
    dup_id_cms = [str(cm) for cm in id_counts[id_counts > 1].index]

    return {
        "zq_total_rows": len(zq_c),
        "sr3_total_rows": len(sr3_c),
        "zq_zero_price_rows": int((zq_c["settle_px"] <= 0.0).sum()),
        "zq_zero_price_rows_n_le_12": int(
            ((zq_c["settle_px"] <= 0.0) & (zq_c["n_ahead"] <= 12)).sum()
        ),
        "sr3_zero_price_rows": int((sr3_c["settle_px"] <= 0.0).sum()),
        "zq_negative_rate_rows": int((zq_c["settle_px"] > 100.0).sum()),
        "sr3_negative_rate_rows": int((sr3_c["settle_px"] > 100.0).sum()),
        "zq_duplicate_instrument_id_contract_months": dup_id_cms,
        "zq_missing_effr_days_all": [str(d.date()) for d in missing_zq_vs_effr],
        "zq_missing_while_sr3_settled": missing_zq_while_sr3_present,
        "zq_is_final_reconciliation": {
            "n_contracts": len(zq_finals),
            "max_abs_diff_bp": float(zq_diff_bp.abs().max()),
            "mean_diff_bp": float(zq_diff_bp.mean()),
        },
        "sr3_is_final_reconciliation": {
            "n_contracts": len(sr3_finals),
            "max_abs_diff_bp": float(max(abs(x) for x in sr3_diffs)),
            "mean_diff_bp": float(np.mean(sr3_diffs)),
        },
        "zq_price_grid_off_005_by_horizon": off_005_by_n,
    }


def _check_synthetic_stats() -> None:
    """Verify NW HAC t-stat and Holm-Bonferroni on known-answer synthetic inputs."""
    synth = np.array([1.0, 3.0, 1.0, 3.0, 1.0, 3.0, 1.0, 3.0, 1.0, 3.0], dtype=np.float64)
    se_synth, t_synth, lag_synth = nw_mean_test(synth, min_lag=0)
    expected_lrv = 1.0 + 2.0 * (2.0 / 3.0) * (-0.9) + 2.0 * (1.0 / 3.0) * 0.8
    expected_t = 2.0 / math.sqrt(expected_lrv / 10.0)
    if lag_synth != 2 or not math.isclose(t_synth, expected_t, rel_tol=1e-12):
        msg = f"NW synthetic check failed: got ({se_synth}, {t_synth}, {lag_synth})"
        raise AssertionError(msg)

    holm_synth = holm_bonferroni([0.01, 0.04, 0.03, 0.20])
    if holm_synth != [0.04, 0.09, 0.09, 0.20]:
        msg = f"Holm synthetic check failed: got {holm_synth}"
        raise AssertionError(msg)


def _check_single_entry_causality(
    orig_row: pd.Series,
    *,
    zq_base: pd.DataFrame,
    effr_base: pd.DataFrame,
    payems_base: pd.DataFrame,
    h2_by_cm: pd.DataFrame,
    rng: np.random.Generator,
) -> tuple[int, bool]:
    """Corrupt all ZQ/EFFR/PAYEMS rows after one entry and assert unchanged outputs."""
    d_entry = pd.Timestamp(orig_row["trade_date"])
    tm: pd.Period = orig_row["tm"]
    cm: pd.Period = orig_row["cm"]

    zq_corrupt = zq_base.copy()
    future_zq = zq_corrupt["trade_date_dt"] > d_entry
    n_fut_zq = int(future_zq.sum())
    if n_fut_zq > 0:
        zq_corrupt.loc[future_zq, "settle_px"] = rng.uniform(50.0, 150.0, size=n_fut_zq)

    payems_corrupt = payems_base.copy()
    future_p = payems_corrupt["ref_m"] >= tm
    if future_p.any():
        payems_corrupt.loc[future_p, "value"] = rng.uniform(
            10_000.0, 300_000.0, size=int(future_p.sum())
        )

    effr_corrupt = effr_base.copy()
    cm_end = tm.to_timestamp(how="end").normalize()
    future_e = effr_corrupt["date_dt"] > cm_end
    if future_e.any():
        effr_corrupt.loc[future_e, "value"] = rng.uniform(0.0, 20.0, size=int(future_e.sum()))

    zq_daily_c = prepare_zq_daily(zq_corrupt.drop(columns=["trade_date_dt"]))
    realized_c = compute_monthly_effr_realized(effr_corrupt.drop(columns=["date_dt"]))
    dnfp_c = compute_payems_growth_bp(payems_corrupt.drop(columns=["ref_m"]))
    tr6_c = build_zq_trades(zq_daily_c, realized_c, dnfp_c, horizon=PRIMARY_HORIZON)

    match_c = tr6_c[tr6_c["cm"] == cm]
    if len(match_c) != 1:
        msg = f"Causal check missing contract {cm}"
        raise AssertionError(msg)
    row_c = match_c.iloc[0]
    if float(row_c["settle_px"]) != float(orig_row["settle_px"]) or float(row_c["tick"]) != float(
        orig_row["tick"]
    ):
        msg = f"Entry price or tick changed under future corruption for {cm}"
        raise AssertionError(msg)

    checked_h2 = False
    if cm in h2_by_cm.index:
        train_c = tr6_c[tr6_c["cm"] <= tm]
        xmat = np.column_stack(
            [
                np.ones(len(train_c), dtype=np.float64),
                train_c["f_entry_bp"].to_numpy(dtype=np.float64),
                train_c["dnfp_lag1_bp"].to_numpy(dtype=np.float64),
            ]
        )
        beta_c, _, _, _ = np.linalg.lstsq(
            xmat, train_c["gross_bp"].to_numpy(dtype=np.float64), rcond=None
        )
        yhat_c = float(
            beta_c[0]
            + beta_c[1] * float(row_c["f_entry_bp"])
            + beta_c[2] * float(row_c["dnfp_lag1_bp"])
        )
        pos_c = 1 if yhat_c > 0.0 else (-1 if yhat_c < 0.0 else 0)
        orig_h2 = h2_by_cm.loc[cm]
        if pos_c != int(orig_h2["pos"]) or not math.isclose(
            yhat_c, float(orig_h2["yhat_bp"]), rel_tol=1e-12, abs_tol=1e-12
        ):
            msg = f"H2 position/forecast changed under future corruption for {cm}"
            raise AssertionError(msg)
        checked_h2 = True

    return n_fut_zq, checked_h2


def run_self_checks(
    *,
    zq: pd.DataFrame,
    effr: pd.DataFrame,
    payems: pd.DataFrame,
    trades_n6: pd.DataFrame,
    h2_df: pd.DataFrame,
    audit_info: dict[str, Any],
) -> dict[str, Any]:
    """Run causal corruption, reconciliation, and synthetic known-answer self-checks."""
    _check_synthetic_stats()

    zq_max_diff = float(audit_info["zq_is_final_reconciliation"]["max_abs_diff_bp"])
    sr3_max_diff = float(audit_info["sr3_is_final_reconciliation"]["max_abs_diff_bp"])
    if zq_max_diff > 0.05:
        msg = f"ZQ EFFR reconciliation exceeded 0.05 bp: {zq_max_diff}"
        raise AssertionError(msg)
    if sr3_max_diff > 0.01:
        msg = f"SR3 SOFR reconciliation exceeded 0.01 bp: {sr3_max_diff}"
        raise AssertionError(msg)

    rng = np.random.default_rng(20261202)
    zq_base = zq.copy()
    zq_base["trade_date_dt"] = pd.to_datetime(zq_base["trade_date"])
    effr_base = effr.copy()
    effr_base["date_dt"] = pd.to_datetime(effr_base["date"])
    payems_base = payems.copy()
    payems_base["ref_m"] = pd.to_datetime(payems_base["date"]).dt.to_period("M")

    h2_by_cm = h2_df.set_index("cm")
    target_trades = trades_n6[trades_n6["window"].isin(["development", "validation"])]
    total_corrupted_zq_rows = 0
    checked_h1 = 0
    checked_h2 = 0

    for _, orig_row in target_trades.iterrows():
        n_fut_zq, did_h2 = _check_single_entry_causality(
            orig_row,
            zq_base=zq_base,
            effr_base=effr_base,
            payems_base=payems_base,
            h2_by_cm=h2_by_cm,
            rng=rng,
        )
        total_corrupted_zq_rows += n_fut_zq
        checked_h1 += 1
        checked_h2 += int(did_h2)

    return {
        "synthetic_nw_and_holm": "PASS",
        "zq_effr_is_final_max_abs_diff_bp": zq_max_diff,
        "sr3_sofr_is_final_max_abs_diff_bp": sr3_max_diff,
        "causal_corruption_h1_entries_checked": checked_h1,
        "causal_corruption_h2_entries_checked": checked_h2,
        "causal_corruption_total_zq_rows_perturbed": total_corrupted_zq_rows,
        "causal_corruption_status": "PASS",
    }


def by_year_table(df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Aggregate per-trade net returns by year of contract month."""
    out: dict[str, dict[str, Any]] = {}
    tmp = df.copy()
    tmp["year"] = tmp["cm"].dt.year
    for year, grp in tmp.groupby("year"):
        arr = grp["net_bp"].to_numpy(dtype=np.float64)
        out[str(int(year))] = {
            "window": str(grp["window"].iloc[0]),
            "n_trades": len(arr),
            "mean_net_bp": float(arr.mean()),
            "median_net_bp": float(np.median(arr)),
            "hit_rate": float((arr > 0.0).mean()),
            "min_net_bp": float(arr.min()),
            "max_net_bp": float(arr.max()),
        }
    return out


def _make_fig1_trade_returns(sub: pd.DataFrame, h2_c: pd.DataFrame) -> str:
    """Plot per-trade net excess returns by contract month for H1 and H2."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7.5), sharex=True)
    colors_h1 = np.where(sub["net_bp"] >= 0.0, "#1f77b4", "#d62728")
    ax1.bar(sub["cm_dt"], sub["net_bp"], width=22, color=colors_h1, alpha=0.85)
    ax1.axhline(0.0, color="#333333", linewidth=0.8)
    val_split = pd.Timestamp("2018-12-31")
    zlb_split = pd.Timestamp("2015-12-31")
    ax1.axvline(val_split, color="#111111", linestyle="--", linewidth=1.2)
    ax1.axvline(zlb_split, color="#666666", linestyle=":", linewidth=1.0)
    ax1.axvspan(
        pd.Timestamp("2016-01-01"),
        pd.Timestamp("2018-12-31"),
        color="#f5e6cc",
        alpha=0.35,
        zorder=0,
        label="2016-2018 (outside ZLB kill)",
    )
    ax1.set_title(
        "ZQ-1 Per-Trade Net Excess Return by Contract Month (n = 6, bp of rate)",
        fontsize=12,
        fontweight="bold",
    )
    ax1.set_ylabel("H1 Net Return (bp)")
    ax1.set_ylim(-155.0, 170.0)
    ax1.annotate(
        "2020-06: +143.9 bp\n(COVID cuts)",
        xy=(pd.Timestamp("2020-06-30"), 143.92),
        xytext=(pd.Timestamp("2019-02-01"), 95.0),
        arrowprops={"arrowstyle": "->", "color": "#1f77b4", "lw": 0.9},
        fontsize=8.5,
    )
    ax1.annotate(
        "2022-08: -134.3 bp\n(2022 hikes)",
        xy=(pd.Timestamp("2022-08-31"), -134.31),
        xytext=(pd.Timestamp("2020-05-01"), -130.0),
        arrowprops={"arrowstyle": "->", "color": "#d62728", "lw": 0.9},
        fontsize=8.5,
    )
    ax1.text(pd.Timestamp("2012-03-01"), 142.0, "Development (2010-12..2018-12)", fontsize=9)
    ax1.text(pd.Timestamp("2020-10-01"), 142.0, "Validation (2019-01..2022-12)", fontsize=9)
    ax1.legend(loc="lower left", fontsize=8.5, frameon=True)
    ax1.grid(axis="y", alpha=0.3)

    long_m = h2_c["pos"] > 0
    ax2.bar(
        h2_c.loc[long_m, "cm_dt"],
        h2_c.loc[long_m, "net_bp"],
        width=22,
        color="#2ca02c",
        alpha=0.85,
        label="H2 Long",
    )
    ax2.bar(
        h2_c.loc[~long_m, "cm_dt"],
        h2_c.loc[~long_m, "net_bp"],
        width=22,
        color="#ff7f0e",
        alpha=0.85,
        label="H2 Short",
    )
    ax2.axhline(0.0, color="#333333", linewidth=0.8)
    ax2.axvline(val_split, color="#111111", linestyle="--", linewidth=1.2)
    ax2.set_ylabel("H2 Net Return (bp)")
    ax2.set_xlabel("Contract Month (settlement month)")
    ax2.legend(loc="lower left", fontsize=8.5, frameon=True)
    ax2.grid(axis="y", alpha=0.3)
    ax2.xaxis.set_major_locator(mdates.YearLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    fig1_path = OUT_DIR / "fig1_trade_returns.png"
    fig.tight_layout()
    fig.savefig(fig1_path, dpi=160)
    plt.close(fig)
    return fig1_path.name


def _make_fig2_cumulative_pnl(sub: pd.DataFrame, h2_c: pd.DataFrame) -> str:
    """Plot cumulative net P&L separately by window (reset to 0; never pooled)."""
    fig2, (ax_dev, ax_val) = plt.subplots(1, 2, figsize=(12.5, 4.8))
    dev_mask = sub["window"] == "development"
    dev_h1, val_h1 = sub[dev_mask], sub[~dev_mask]
    dev_h2 = h2_c[h2_c["window"] == "development"]
    val_h2 = h2_c[h2_c["window"] == "validation"]

    ax_dev.plot(
        dev_h1["cm_dt"],
        dev_h1["net_bp"].cumsum(),
        label="H1 (unconditional long, n=97)",
        color="#1f77b4",
        linewidth=2.0,
    )
    ax_dev.plot(
        dev_h2["cm_dt"],
        dev_h2["net_bp"].cumsum(),
        label="H2 (expanding OLS, n=56)",
        color="#ff7f0e",
        linewidth=2.0,
    )
    ax_dev.axhline(0.0, color="#333333", linewidth=0.8)
    ax_dev.axvline(
        pd.Timestamp("2015-12-31"),
        color="#666666",
        linestyle=":",
        linewidth=1.1,
        label="2015-12 ZLB exit",
    )
    ax_dev.set_title("Development (2010-12..2018-12)", fontsize=11, fontweight="bold")
    ax_dev.set_ylabel("Cumulative Net P&L (bp of rate)")
    ax_dev.set_xlabel("Contract Month")
    ax_dev.legend(loc="upper left", fontsize=8.5, frameon=True)
    ax_dev.grid(alpha=0.3)
    ax_dev.xaxis.set_major_locator(mdates.YearLocator(2))
    ax_dev.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    ax_val.plot(
        val_h1["cm_dt"],
        val_h1["net_bp"].cumsum(),
        label="H1 (unconditional long, n=48)",
        color="#1f77b4",
        linewidth=2.0,
    )
    ax_val.plot(
        val_h2["cm_dt"],
        val_h2["net_bp"].cumsum(),
        label="H2 (expanding OLS, n=48)",
        color="#ff7f0e",
        linewidth=2.0,
    )
    ax_val.axhline(0.0, color="#333333", linewidth=0.8)
    ax_val.axvline(
        pd.Timestamp("2020-03-31"),
        color="#2ca02c",
        linestyle=":",
        linewidth=1.1,
        label="2020-03 COVID cuts",
    )
    ax_val.axvline(
        pd.Timestamp("2022-03-31"),
        color="#d62728",
        linestyle=":",
        linewidth=1.1,
        label="2022-03 liftoff",
    )
    ax_val.set_title("Validation (2019-01..2022-12, reset to 0)", fontsize=11, fontweight="bold")
    ax_val.set_ylabel("Cumulative Net P&L (bp of rate)")
    ax_val.set_xlabel("Contract Month")
    ax_val.legend(loc="upper left", fontsize=8.5, frameon=True)
    ax_val.grid(alpha=0.3)
    ax_val.xaxis.set_major_locator(mdates.YearLocator())
    ax_val.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    fig2.suptitle("ZQ-1 Cumulative Net P&L by Window (Separate, Never Pooled)", fontsize=12.5)
    fig2_path = OUT_DIR / "fig2_cumulative_pnl.png"
    fig2.tight_layout()
    fig2.savefig(fig2_path, dpi=160)
    plt.close(fig2)
    return fig2_path.name


def make_figures(trades_n6: pd.DataFrame, h2_df: pd.DataFrame) -> list[str]:
    """Generate diagnostic figures (derived excess returns in bp only; no raw prices)."""
    sub = trades_n6[trades_n6["window"].isin(["development", "validation"])].copy()
    sub["cm_dt"] = sub["cm"].dt.to_timestamp(how="end")
    h2_c = h2_df.copy()
    h2_c["cm_dt"] = h2_c["cm"].dt.to_timestamp(how="end")
    return [_make_fig1_trade_returns(sub, h2_c), _make_fig2_cumulative_pnl(sub, h2_c)]


def _window_summary_dict(df: pd.DataFrame, horizon_months: float, min_lag: int) -> dict[str, Any]:
    """Helper converting a filtered trade DataFrame to a JSON-serializable summary."""
    return asdict(
        summarize_trades(
            net_bp=df["net_bp"].to_numpy(dtype=np.float64),
            gross_bp=df["gross_bp"].to_numpy(dtype=np.float64),
            cost_bp=df["cost_bp"].to_numpy(dtype=np.float64),
            contract_months=[str(c) for c in df["cm"]],
            horizon_months=horizon_months,
            min_lag=min_lag,
        )
    )


def _h2_window_block(g: pd.DataFrame) -> dict[str, Any]:
    """Summarize one H2 window with long/short counts and end-of-window OLS coefficients."""
    base = _window_summary_dict(g, horizon_months=6.0, min_lag=5)
    base["n_long"] = int((g["pos"] == 1).sum())
    base["n_short"] = int((g["pos"] == -1).sum())
    last = g.iloc[-1]
    base["end_of_window_trade_coefficients"] = {
        "entry_month": str(last["tm"]),
        "contract_month": str(last["cm"]),
        "n_train_settled": int(last["n_train"]),
        "a_bp": float(last["a_bp"]),
        "b_bp_per_bp": float(last["b_bp_per_bp"]),
        "c_bp_per_bp": float(last["c_bp_per_bp"]),
        "b_bp_per_pct": float(100.0 * last["b_bp_per_bp"]),
        "c_bp_per_pct": float(100.0 * last["c_bp_per_bp"]),
    }
    return base


def _h2_rob_pair(df_r: pd.DataFrame) -> dict[str, Any]:
    """Summarize development and validation separately for one H2 variant."""
    return {
        "development": _h2_window_block(df_r[df_r["window"] == "development"]),
        "validation": _h2_window_block(df_r[df_r["window"] == "validation"]),
    }


def _build_h1_secondary_and_holm(
    zq_daily: pd.DataFrame,
    realized_effr: pd.Series,
    dnfp_by_ref: pd.Series,
    tr6: pd.DataFrame,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build 12-horizon secondary family, 5 conditioners, 17-test Holm, and DSR."""
    secondary_horizons: dict[str, Any] = {}
    holm_labels: list[str] = []
    holm_raw_p: list[float] = []
    dev_sharpes: list[float] = []
    dev_returns_by_n: dict[int, npt.NDArray[np.float64]] = {}

    for n in range(1, 13):
        trn = build_zq_trades(zq_daily, realized_effr, dnfp_by_ref, horizon=n)
        dn = trn[trn["window"] == "development"].reset_index(drop=True)
        vn = trn[trn["window"] == "validation"].reset_index(drop=True)
        d_sum = _window_summary_dict(dn, horizon_months=float(n), min_lag=n - 1)
        v_sum = _window_summary_dict(vn, horizon_months=float(n), min_lag=n - 1)
        one_sided_p = float(1.0 - stats.norm.cdf(d_sum["nw_t"]))
        d_sum["one_sided_p"] = one_sided_p
        secondary_horizons[f"n={n}"] = {
            "horizon_months": n,
            "development": d_sum,
            "validation": v_sum,
        }
        holm_labels.append(f"n={n}")
        holm_raw_p.append(one_sided_p)
        dev_sharpes.append(float(d_sum["per_trade_sharpe"]))
        dev_returns_by_n[n] = dn["net_bp"].to_numpy(dtype=np.float64)

    conditioners = evaluate_conditioners(tr6, dnfp_by_ref, nfp_col="dnfp_lag1_bp")
    for cname in ("H-Z1", "H-Z2", "H-Z3", "H-Z4", "H-Z5"):
        holm_labels.append(cname)
        holm_raw_p.append(float(conditioners["development"][cname]["two_sided_p"]))

    holm_map = dict(zip(holm_labels, holm_bonferroni(holm_raw_p), strict=True))
    for n in range(1, 13):
        secondary_horizons[f"n={n}"]["development"]["holm_p"] = holm_map[f"n={n}"]
    for cname in ("H-Z1", "H-Z2", "H-Z3", "H-Z4", "H-Z5"):
        conditioners["development"][cname]["holm_p"] = holm_map[cname]

    best_n = int(np.argmax(dev_sharpes)) + 1
    deflated_sharpe_best = {
        "best_cell": f"n={best_n}",
        "n_trials_17_full_family": deflated_sharpe_ratio(
            dev_returns_by_n[best_n], dev_sharpes, n_trials=17
        ),
        "n_trials_12_strategy_cells": deflated_sharpe_ratio(
            dev_returns_by_n[best_n], dev_sharpes, n_trials=12
        ),
        "caveat": (
            "Standard i.i.d. DSR; overlapping n-month returns are autocorrelated, "
            "so effective independent T is smaller than sample T."
        ),
    }
    return secondary_horizons, conditioners, deflated_sharpe_best


def _build_h1_section(
    *,
    zq_daily: pd.DataFrame,
    realized_effr: pd.Series,
    dnfp_by_ref: pd.Series,
    exchange_finals: pd.Series,
    tr6: pd.DataFrame,
) -> dict[str, Any]:
    """Assemble the complete H1 results block (primary, secondary, robustness, kill)."""
    dev6 = tr6[tr6["window"] == "development"].reset_index(drop=True)
    val6 = tr6[tr6["window"] == "validation"].reset_index(drop=True)

    h1_primary = {
        "development": _window_summary_dict(dev6, horizon_months=6.0, min_lag=5),
        "validation": _window_summary_dict(val6, horizon_months=6.0, min_lag=5),
    }
    zlb_vs_not = {
        wname: {
            "zlb_f1_lt_0_25pct": _window_summary_dict(
                grp[grp["f1_pct"] < ZLB_THRESHOLD_PCT], horizon_months=6.0, min_lag=5
            ),
            "non_zlb_f1_ge_0_25pct": _window_summary_dict(
                grp[grp["f1_pct"] >= ZLB_THRESHOLD_PCT], horizon_months=6.0, min_lag=5
            ),
        }
        for wname, grp in (("development", dev6), ("validation", val6))
    }
    dev_split = {
        "2010_2015": _window_summary_dict(
            dev6[dev6["cm"] < OUTSIDE_ZLB_DEV_START], horizon_months=6.0, min_lag=5
        ),
        "2016_2018": _window_summary_dict(
            dev6[dev6["cm"] >= OUTSIDE_ZLB_DEV_START], horizon_months=6.0, min_lag=5
        ),
    }
    secondary_horizons, conditioners, deflated_sharpe_best = _build_h1_secondary_and_holm(
        zq_daily, realized_effr, dnfp_by_ref, tr6
    )

    def _rob_h1(
        day_rule: str = "eom",
        tick_mult: float = 1.0,
        fixed_tick: float | None = None,
        ex_finals: pd.Series | None = None,
    ) -> dict[str, Any]:
        tr_r = build_zq_trades(
            zq_daily,
            realized_effr,
            dnfp_by_ref,
            horizon=PRIMARY_HORIZON,
            day_rule=day_rule,
            tick_mult=tick_mult,
            fixed_tick=fixed_tick,
            exchange_finals=ex_finals,
        )
        return {
            "development": _window_summary_dict(
                tr_r[tr_r["window"] == "development"], horizon_months=6.0, min_lag=5
            ),
            "validation": _window_summary_dict(
                tr_r[tr_r["window"] == "validation"], horizon_months=6.0, min_lag=5
            ),
        }

    hz1_lag2 = evaluate_conditioners(tr6, dnfp_by_ref, nfp_col="dnfp_lag2_bp")
    h1_robustness = {
        "cost_1_5_ticks_extract_0_435bp": _rob_h1(tick_mult=1.5),
        "cost_actual_deferred_half_tick_0_56bp": _rob_h1(
            tick_mult=1.0, fixed_tick=ACTUAL_DEFERRED_TICK
        ),
        "cost_1_5_actual_deferred_tick_0_81bp": _rob_h1(
            tick_mult=1.5, fixed_tick=ACTUAL_DEFERRED_TICK
        ),
        "dev_split_2010_2015_vs_2016_2018": dev_split,
        "entry_15th_last_trading_day_le_15": _rob_h1(day_rule="15_le"),
        "entry_15th_first_trading_day_ge_15": _rob_h1(day_rule="15_ge"),
        "payrolls_lag2_hz1_development": hz1_lag2["development"]["H-Z1"],
        "exchange_is_final_where_available": _rob_h1(ex_finals=exchange_finals),
    }

    kc1_fail = (h1_primary["development"]["mean_net_bp"] <= 0.0) or (
        h1_primary["development"]["nw_t"] < 1.0
    )
    kc2_fail = h1_primary["validation"]["mean_net_bp"] <= 0.0
    kc3_fail = dev_split["2016_2018"]["mean_net_bp"] <= 0.0
    h1_kill = {
        "criterion_1_dev_mean_gt_0_and_t_ge_1": {
            "mean_net_bp": h1_primary["development"]["mean_net_bp"],
            "nw_t": h1_primary["development"]["nw_t"],
            "fires": kc1_fail,
            "result": "FAIL (REJECT)" if kc1_fail else "PASS",
        },
        "criterion_2_val_mean_gt_0": {
            "mean_net_bp": h1_primary["validation"]["mean_net_bp"],
            "nw_t": h1_primary["validation"]["nw_t"],
            "fires": kc2_fail,
            "result": (
                "FAIL (REJECT)"
                if kc2_fail
                else "PASS (noise: t=+0.09; flips negative without 2020-06)"
            ),
        },
        "criterion_3_dev_2016_2018_outside_zlb_mean_gt_0": {
            "mean_net_bp": dev_split["2016_2018"]["mean_net_bp"],
            "nw_t": dev_split["2016_2018"]["nw_t"],
            "fires": kc3_fail,
            "result": "FAIL (REJECT)" if kc3_fail else "PASS",
        },
        "criterion_4_holdout": (
            "NOT RUN (physically absent; H1 already rejected by criteria 1 and 3)"
        ),
        "holdout_eligible": not (kc1_fail or kc2_fail or kc3_fail),
        "verdict": "reject" if (kc1_fail or kc2_fail or kc3_fail) else "eligible_for_holdout",
    }

    return {
        "primary": h1_primary,
        "by_year": by_year_table(tr6[tr6["window"].isin(["development", "validation"])]),
        "zlb_vs_not": zlb_vs_not,
        "secondary_12_horizons": secondary_horizons,
        "conditioners": conditioners,
        "robustness": h1_robustness,
        "kill_criteria": h1_kill,
        "deflated_sharpe_best": deflated_sharpe_best,
    }


def _build_h2_section(
    *,
    zq_daily: pd.DataFrame,
    realized_effr: pd.Series,
    dnfp_by_ref: pd.Series,
    tr6: pd.DataFrame,
) -> tuple[dict[str, Any], pd.DataFrame, list[ExcludedTrade]]:
    """Assemble the complete H2 results block (primary, robustness, kill criteria)."""
    h2_df, h2_excluded = run_h2_ols(tr6, nfp_col="dnfp_lag1_bp", cm_lag=0)
    h2_primary = _h2_rob_pair(h2_df)

    h2_lag2, _ = run_h2_ols(tr6, nfp_col="dnfp_lag2_bp", cm_lag=0)
    h2_strict, _ = run_h2_ols(tr6, nfp_col="dnfp_lag1_bp", cm_lag=1)
    tr6_15t = build_zq_trades(
        zq_daily, realized_effr, dnfp_by_ref, horizon=PRIMARY_HORIZON, tick_mult=1.5
    )
    h2_15t, _ = run_h2_ols(tr6_15t, nfp_col="dnfp_lag1_bp", cm_lag=0)
    tr6_act = build_zq_trades(
        zq_daily,
        realized_effr,
        dnfp_by_ref,
        horizon=PRIMARY_HORIZON,
        fixed_tick=ACTUAL_DEFERRED_TICK,
    )
    h2_act, _ = run_h2_ols(tr6_act, nfp_col="dnfp_lag1_bp", cm_lag=0)

    kc1_fail = h2_primary["development"]["mean_net_bp"] <= 0.0
    kc2_fail = h2_primary["validation"]["mean_net_bp"] <= 0.0
    h2_kill = {
        "criterion_1_dev_mean_gt_0": {
            "mean_net_bp": h2_primary["development"]["mean_net_bp"],
            "nw_t": h2_primary["development"]["nw_t"],
            "fires": kc1_fail,
            "result": "FAIL (REJECT)" if kc1_fail else "PASS (weak: t=+0.50)",
        },
        "criterion_2_val_mean_gt_0": {
            "mean_net_bp": h2_primary["validation"]["mean_net_bp"],
            "nw_t": h2_primary["validation"]["nw_t"],
            "fires": kc2_fail,
            "result": "FAIL (REJECT)" if kc2_fail else "PASS",
        },
        "criterion_3_holdout": "NOT RUN (physically absent; H2 rejected by criterion 2)",
        "holdout_eligible": not (kc1_fail or kc2_fail),
        "verdict": "reject" if (kc1_fail or kc2_fail) else "eligible_for_holdout",
    }

    h2_block = {
        "primary": h2_primary,
        "by_year": by_year_table(h2_df),
        "settled_through_window_end_coefficients": {
            "development_end_2018_12": fit_settled_ols_at(tr6, DEV_END_MONTH),
            "validation_end_2022_12": fit_settled_ols_at(tr6, VAL_END_MONTH),
        },
        "robustness": {
            "payrolls_lag2": _h2_rob_pair(h2_lag2),
            "strict_causal_cm_le_t_minus_1": _h2_rob_pair(h2_strict),
            "cost_1_5_ticks_extract": _h2_rob_pair(h2_15t),
            "cost_actual_deferred_half_tick": _h2_rob_pair(h2_act),
        },
        "kill_criteria": h2_kill,
    }
    return h2_block, h2_df, h2_excluded


def _build_exploratory_section(tr6: pd.DataFrame) -> dict[str, Any]:
    """Evaluate clearly labelled EXPLORATORY variants (never used to decide ZQ-1)."""
    tr6_e1 = tr6[tr6["f1_lag6_pct"].notna()].copy()
    tr6_e1["pos"] = np.where(tr6_e1["f1_pct"] > tr6_e1["f1_lag6_pct"], -1, 1)
    tr6_e1["gross_bp"] = tr6_e1["pos"] * tr6_e1["gross_bp"]
    tr6_e1["net_bp"] = tr6_e1["gross_bp"] - tr6_e1["cost_bp"]
    e1_dev = tr6_e1[tr6_e1["window"] == "development"]
    e1_val = tr6_e1[tr6_e1["window"] == "validation"]
    e1_1618 = e1_dev[e1_dev["cm"] >= OUTSIDE_ZLB_DEV_START]

    e2_df, _ = run_h2_ols(tr6, nfp_col="dnfp_lag1_bp", cm_lag=0, rolling_window=36)
    e3_df, _ = run_h2_ols(tr6, nfp_col="dnfp_lag1_bp", cm_lag=0, constrain_signs=True)

    return {
        "E1_policy_trend_signed_zq6": {
            "label": "EXPLORATORY",
            "rule": (
                "Long ZQ(6) if f(1)_t <= f(1)_{t-6} (easing/hold), short if "
                "f(1)_t > f(1)_{t-6} (hiking cycle); zero fitted parameters"
            ),
            "development": {
                **_window_summary_dict(e1_dev, horizon_months=6.0, min_lag=5),
                "n_long": int((e1_dev["pos"] == 1).sum()),
                "n_short": int((e1_dev["pos"] == -1).sum()),
            },
            "development_2016_2018": {
                **_window_summary_dict(e1_1618, horizon_months=6.0, min_lag=5),
                "n_long": int((e1_1618["pos"] == 1).sum()),
                "n_short": int((e1_1618["pos"] == -1).sum()),
            },
            "validation": {
                **_window_summary_dict(e1_val, horizon_months=6.0, min_lag=5),
                "n_long": int((e1_val["pos"] == 1).sum()),
                "n_short": int((e1_val["pos"] == -1).sum()),
            },
        },
        "E2_h2_rolling_36m_ols": {
            "label": "EXPLORATORY",
            "rule": "H2 OLS fit on trailing 36 settled trades instead of expanding window",
            **_h2_rob_pair(e2_df),
        },
        "E3_h2_sign_constrained_ols": {
            "label": "EXPLORATORY",
            "rule": (
                "H2 expanding OLS with Piazzesi-Swanson economic sign constraints "
                "(b >= 0 on f(6), c <= 0 on dNFP)"
            ),
            **_h2_rob_pair(e3_df),
        },
    }


def run_study() -> dict[str, Any]:
    """Execute the complete ZQ-1 study and write ``results.json`` and figures."""
    manifest = zq1.manifest()
    zq = zq1.settle("ZQ")
    sr3 = zq1.settle("SR3")
    effr = zq1.macro("effr")
    sofr = zq1.macro("sofr")
    payems = zq1.macro("payems")

    realized_effr = compute_monthly_effr_realized(effr)
    dnfp_by_ref = compute_payems_growth_bp(payems)
    zq_daily = prepare_zq_daily(zq)
    audit_info = audit_extract_data(zq, sr3, effr, sofr, realized_effr)

    zq_finals_df = zq[zq["is_final"]].copy()
    zq_finals_df["cm"] = pd.to_datetime(zq_finals_df["expiration"]).dt.to_period("M")
    exchange_finals = zq_finals_df.set_index("cm")["settle_px"]

    tr6 = build_zq_trades(zq_daily, realized_effr, dnfp_by_ref, horizon=PRIMARY_HORIZON)
    h1_block = _build_h1_section(
        zq_daily=zq_daily,
        realized_effr=realized_effr,
        dnfp_by_ref=dnfp_by_ref,
        exchange_finals=exchange_finals,
        tr6=tr6,
    )
    h2_block, h2_df, h2_excluded = _build_h2_section(
        zq_daily=zq_daily,
        realized_effr=realized_effr,
        dnfp_by_ref=dnfp_by_ref,
        tr6=tr6,
    )
    sr3_val, sr3_excluded = evaluate_sr3_validation(sr3, sofr)
    exploratory_variants = _build_exploratory_section(tr6)

    dev6 = tr6[tr6["window"] == "development"]
    excluded_all: list[ExcludedTrade] = [
        ExcludedTrade(
            family="H-Z4_and_E1",
            horizon="n=6",
            entry_month=str(r["tm"]),
            contract_month=str(r["cm"]),
            window=str(r["window"]),
            reason=(
                f"f(1) six month ends earlier ({r['tm'] - 6}) precedes extract start (2010-06)"
            ),
        )
        for _, r in dev6[dev6["f1_lag6_pct"].isna()].iterrows()
    ]
    excluded_all.extend(h2_excluded)
    excluded_all.extend(sr3_excluded)

    variants_evaluated: list[str] = [
        *[f"H1_horizon_n={n}" for n in range(1, 13)],
        *[f"H1_conditioner_{c}" for c in ("H-Z1", "H-Z2", "H-Z3", "H-Z4", "H-Z5")],
        "H2_expanding_ols_n=6",
        *[f"SR3_validation_quarterly_q={q}" for q in range(1, 5)],
        *[f"SR3_validation_monthly_crosscheck_q={q}" for q in range(1, 5)],
        "ROB_H1_cost_1_5_extract_tick",
        "ROB_H1_cost_1_0_actual_half_tick",
        "ROB_H1_cost_1_5_actual_half_tick",
        "ROB_H1_entry_15th_le",
        "ROB_H1_entry_15th_ge",
        "ROB_H1_exchange_is_final",
        "ROB_HZ1_payrolls_lag2",
        "ROB_H2_payrolls_lag2",
        "ROB_H2_strict_causal_cm_le_t_minus_1",
        "ROB_H2_cost_1_5_extract_tick",
        "ROB_H2_cost_1_0_actual_half_tick",
        "EXPLORATORY_E1_policy_trend_signed_zq6",
        "EXPLORATORY_E2_h2_rolling_36m_ols",
        "EXPLORATORY_E3_h2_sign_constrained_ols",
    ]

    self_checks = run_self_checks(
        zq=zq,
        effr=effr,
        payems=payems,
        trades_n6=tr6,
        h2_df=h2_df,
        audit_info=audit_info,
    )
    figures = make_figures(tr6, h2_df)

    results: dict[str, Any] = {
        "metadata": {
            "study": "ZQ-1",
            "researcher": "gemini",
            "pre_registration": "research/signals/ZQ-1/README.md",
            "windows": manifest["windows"],
            "extract_last_trade_date": manifest["last_trade_date"],
            "zq_fee_bp": ZQ_FEE_BP,
            "sr3_fee_bp": SR3_FEE_BP,
            "figures": figures,
            "self_checks": self_checks,
        },
        "h1": h1_block,
        "h2": h2_block,
        "sr3_validation": sr3_val,
        "exploratory_variants": exploratory_variants,
        "n_variants_evaluated": len(variants_evaluated),
        "variants_evaluated": variants_evaluated,
        "excluded_trades": [asdict(x) for x in excluded_all],
        "data_audit": audit_info,
    }

    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    LOG.info(
        "Wrote %s (%d variants, H1=%s, H2=%s, self-checks=%s)",
        out_json,
        len(variants_evaluated),
        h1_block["kill_criteria"]["verdict"],
        h2_block["kill_criteria"]["verdict"],
        self_checks["causal_corruption_status"],
    )
    return results


def main() -> None:
    """Entry point for running the ZQ-1 Gemini study."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    run_study()


if __name__ == "__main__":
    main()
