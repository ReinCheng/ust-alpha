"""FOMC-1 independent study: Treasury futures returns around FOMC meetings.

Implements the pre-registration in ``research/signals/FOMC-1/README.md`` (including
Amendments 1-4 / shared conventions C1-C6) deterministically and causally from the
read-only FOMC-1 study extract (``ustalpha.studies.fomc1``, 2010-06-08..2022-12-30;
holdout 2023-01-01..2026-10-31 physically absent):

- H1 (decides status): long ZN from 15:00 New York on T-2 to 15:00 on T+1 around
  scheduled FOMC statement days T (Hillenbrand, RFS 2025; BIS WP 1252).
- H2 (decided separately): at the start P of the Chair's press conference, follow or
  fade the ZN statement move (S-10 to P) according to the sign of the trailing
  8-meeting (minimum 6) Pearson correlation of (m_S, r_{P+60}); exit at P+60
  (FRBSF WP 2025-30).
- Calendar: regular CME sessions trading to at least 13:00 New York on their own date.
- Contract: entry session's front unless its First Notice Day (last business day of
  the month before expiry) is on or before the exit day, in which case the entry
  session's second contract; never spliced inside a trade.
- Costs: one tick of that contract on that date (from ``instruments.parquet`` matched
  on root, instrument_id, raw_symbol, and first_seen <= date <= last_seen) plus
  USD 2.50 per round trip at the entry price; 1.5-tick stress scales the tick only.
- Inference: per-event means on development (2010-06..2018-12) and validation
  (2019-01..2022-12) separately (never pooled), Bartlett Newey-West HAC t-statistics
  with lag ``floor(4 * (T / 100)^(2/9))``, Holm-Bonferroni within each pre-registered
  secondary family (39 tests for H1; 47 tests for H2), and Bailey-Lopez de Prado (2014)
  Deflated Sharpe Ratio.
- Public-repo hygiene: no raw futures prices are written to any output file.

Usage:
    uv run --locked python research/signals/FOMC-1/gemini/study.py
"""

from __future__ import annotations

import calendar
import csv
import datetime as dt
import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.studies import fomc1

LOG = logging.getLogger("fomc1_gemini")

OUT_DIR = Path(__file__).resolve().parent
NY_TZ = ZoneInfo("America/New_York")
UTC_TZ = dt.UTC

ROOTS: tuple[str, ...] = fomc1.ROOTS
BASKET_ROOTS: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
H1_INSTRUMENTS: tuple[str, ...] = (*ROOTS, "DV01_BASKET")
H1_WINDOWS: tuple[tuple[str, int, int], ...] = (
    ("T", -1, 0),
    ("T-1..T", -2, 0),
    ("T..T+1", -1, 1),
    ("T-1..T+1", -2, 1),
    ("T-2..T+2", -3, 2),
)
H2_ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "ZB", "UB")
H2_RULES: tuple[str, ...] = ("regime", "always_follow", "always_fade")
H2_EXITS_MIN: tuple[int, ...] = (30, 60, 90)

DURATION_BY_ROOT: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
BASKET_HARMONIC_DUR = len(BASKET_ROOTS) / sum(1.0 / DURATION_BY_ROOT[r] for r in BASKET_ROOTS)
FACE_USD_BY_ROOT: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}

FEE_USD_ROUND_TRIP = 2.50
BASE_TICK_MULT = 1.0
STRESS_TICK_MULT = 1.5
TN_LAUNCH_DATE = dt.date(2016, 1, 12)
ZT_ACTUAL_TICK_SWITCH_DATE = dt.date(2019, 1, 14)
EULER_MASCHERONI = 0.5772156649015329
TREND_LOOKBACK_DAYS = 20
H2_DEFAULT_LOOKBACK = 8
H2_DEFAULT_MIN_OBS = 6
VOL_SCALE_TARGET_DAILY_PBPS = 35.0

BarIndex = dict[tuple[dt.date, int], tuple[npt.NDArray[np.int64], npt.NDArray[np.float64]]]


@dataclass(frozen=True, slots=True)
class RollEntry:
    """Front and second contract identity on one ``(root, session_date)``."""

    front_id: int
    front_symbol: str
    second_id: int | None
    second_symbol: str | None
    rolled: bool


@dataclass(frozen=True, slots=True)
class FomcEvent:
    """One FOMC event from ``configs/calendars/fomc_events.csv``."""

    date: dt.date
    statement_et: str
    scheduled: bool
    sep: bool
    press_conference_et: str | None
    window: str


@dataclass(frozen=True, slots=True)
class StudyInputs:
    """Immutable metadata, calendars, and indexed 1-minute bars loaded once."""

    manifest: dict[str, Any]
    windows: dict[str, tuple[dt.date, dt.date]]
    tdays: tuple[dt.date, ...]
    tday_idx: dict[dt.date, int]
    eom_earned: frozenset[dt.date]
    eom_by_ym: dict[str, dt.date]
    events_all: tuple[FomcEvent, ...]
    events_sched: tuple[FomcEvent, ...]
    events_unsched: tuple[FomcEvent, ...]
    rolls_by_root: dict[str, dict[dt.date, RollEntry]]
    tick_by_contract: dict[tuple[str, dt.date, int], float]
    bars_by_root: dict[str, BarIndex]
    nfp_cpi_dates: frozenset[dt.date]
    degraded_dates: frozenset[dt.date]
    data_audit: dict[str, Any]


def _clean_float(val: float | None) -> float | None:
    """Convert non-finite floats to ``None`` for strict JSON output."""
    if val is None or not math.isfinite(val):
        return None
    return float(val)


def _clock_ns(session_date: dt.date, hm_et: str) -> int:
    """Convert ``(session_date, HH:MM)`` in ``America/New_York`` to UTC epoch nanoseconds."""
    hh, mm = map(int, hm_et.split(":"))
    ts = pd.Timestamp(
        dt.datetime(session_date.year, session_date.month, session_date.day, hh, mm, tzinfo=NY_TZ)
    ).tz_convert("UTC")
    return int(ts.value)


def _shift_hm(session_date: dt.date, hm_et: str, delta_minutes: int) -> str:
    """Shift an ``HH:MM`` New York clock string by ``delta_minutes`` on ``session_date``."""
    hh, mm = map(int, hm_et.split(":"))
    ts = pd.Timestamp(
        dt.datetime(session_date.year, session_date.month, session_date.day, hh, mm, tzinfo=NY_TZ)
    ) + pd.Timedelta(minutes=delta_minutes)
    return str(ts.strftime("%H:%M"))


def load_quality_csv(path: Path) -> pd.DataFrame:
    """Parse ``quality.csv`` safely, handling unquoted commas in trailing fields."""
    rows: list[dict[str, str]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        n_cols = len(header)
        for raw in reader:
            if not raw:
                continue
            fields = [*raw[: n_cols - 1], ",".join(raw[n_cols - 1 :])] if len(raw) > n_cols else raw
            rows.append(dict(zip(header, fields, strict=True)))
    return pd.DataFrame(rows)


def first_notice_day(
    symbol: str,
    root: str,
    ref_date: dt.date,
    *,
    eom_by_ym: dict[str, dt.date] | None = None,
) -> dt.date | None:
    """Return the First Notice Day (last business day of month before expiry).

    When ``eom_by_ym`` is ``None``, uses the last Mon-Fri weekday of ``expiry_month - 1``.
    When ``eom_by_ym`` is provided, uses the last bond-market trading day of that month
    if available (falling back to last weekday).
    """
    if not symbol.startswith(root):
        return None
    rest = symbol[len(root) :]
    if len(rest) < 2:
        return None
    exp_month = MONTH_CODE.get(rest[0])
    if exp_month is None or not rest[1:].isdigit():
        return None
    yr_str = rest[1:]
    yr_val = int(yr_str)
    if len(yr_str) == 1:
        decade = (ref_date.year // 10) * 10
        candidates = [decade + yr_val, decade + 10 + yr_val, decade - 10 + yr_val]
        exp_year = min(candidates, key=lambda y: abs(y - ref_date.year))
    else:
        exp_year = 2000 + yr_val if yr_val < 100 else yr_val
    prev_month = exp_month - 1
    if eom_by_ym is not None:
        ym_key = f"{exp_year:04d}-{prev_month:02d}"
        if ym_key in eom_by_ym:
            return eom_by_ym[ym_key]
    last_day = calendar.monthrange(exp_year, prev_month)[1]
    day = dt.date(exp_year, prev_month, last_day)
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    return day


def select_contract(
    rolls_for_root: dict[dt.date, RollEntry],
    root: str,
    entry_date: dt.date,
    exit_date: dt.date,
    *,
    eom_by_ym: dict[str, dt.date] | None = None,
) -> tuple[int, str] | None:
    """Choose entry contract: front unless its FND is on or before ``exit_date``."""
    entry = rolls_for_root.get(entry_date)
    if entry is None:
        return None
    fnd = first_notice_day(entry.front_symbol, root, entry_date, eom_by_ym=eom_by_ym)
    if fnd is not None and fnd <= exit_date:
        if entry.second_id is None or entry.second_symbol is None:
            return None
        return (entry.second_id, entry.second_symbol)
    return (entry.front_id, entry.front_symbol)


def price_at_clock(
    bar_index: BarIndex,
    session_date: dt.date,
    instrument_id: int,
    hm_et: str,
) -> float | None:
    """Close of the last 1-minute bar starting strictly before ``hm_et`` on ``session_date``.

    Automatically returns the session's last trade on early-close days if at least one
    bar precedes the clock. Returns ``None`` if no bar precedes ``hm_et``.
    """
    pair = bar_index.get((session_date, instrument_id))
    if pair is None:
        return None
    ts_arr, close_arr = pair
    cutoff = _clock_ns(session_date, hm_et)
    pos = int(np.searchsorted(ts_arr, cutoff, side="left")) - 1
    if pos < 0:
        return None
    px = float(close_arr[pos])
    return px if math.isfinite(px) and px > 0.0 else None


def round_trip_cost_pbps(
    root: str,
    entry_price_pts: float,
    tick_pts: float,
    *,
    tick_mult: float = BASE_TICK_MULT,
    fee_usd: float = FEE_USD_ROUND_TRIP,
) -> float:
    """One-tick + USD 2.50 round-trip cost in price bps at ``entry_price_pts``."""
    point_usd = FACE_USD_BY_ROOT[root] / 100.0
    cost_pts = tick_mult * tick_pts + fee_usd / point_usd
    return (cost_pts / entry_price_pts) * 1e4


def newey_west_lag(n: int) -> int:
    """Bartlett Newey-West lag ``floor(4 * (T / 100)^(2/9))``."""
    if n < 3:
        return 0
    raw = math.floor(4.0 * ((float(n) / 100.0) ** (2.0 / 9.0)))
    return min(max(0, raw), n - 2)


def newey_west_mean(values: npt.NDArray[np.float64]) -> tuple[float, float, int]:
    """Return ``(nw_t, nw_se, lag)`` for the sample mean of ``values``."""
    arr = values[np.isfinite(values)]
    n = len(arr)
    lag = newey_west_lag(n)
    if n < 3 or float(np.std(arr, ddof=1)) == 0.0:
        return (math.nan, math.nan, lag)
    fit = sm.OLS(arr, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return (float(fit.tvalues[0]), float(fit.bse[0]), lag)


def newey_west_diff(
    y: npt.NDArray[np.float64],
    indicator: npt.NDArray[np.float64],
) -> tuple[float, float, float, int]:
    """HAC difference in means ``mean(y | ind=1) - mean(y | ind=0)``."""
    valid = np.isfinite(y) & np.isfinite(indicator)
    yv, iv = y[valid], indicator[valid]
    n = len(yv)
    lag = newey_west_lag(n)
    if n < 5 or float(np.std(iv)) == 0.0 or float(np.std(yv, ddof=1)) == 0.0:
        return (math.nan, math.nan, math.nan, lag)
    fit = sm.OLS(yv, sm.add_constant(iv)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return (float(fit.params[1]), float(fit.bse[1]), float(fit.tvalues[1]), lag)


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Step-down Holm-Bonferroni adjusted p-values preserving input order."""
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(np.asarray(p_values, dtype=np.float64))
    adj_sorted = np.empty(m, dtype=np.float64)
    running_max = 0.0
    for rank, idx in enumerate(order):
        p = p_values[int(idx)]
        val = 1.0 if not math.isfinite(p) else min(1.0, (m - rank) * p)
        running_max = max(running_max, val)
        adj_sorted[rank] = running_max
    out = [1.0] * m
    for rank, idx in enumerate(order):
        out[int(idx)] = float(adj_sorted[rank])
    return out


def deflated_sharpe_ratio(
    returns: npt.NDArray[np.float64],
    trial_per_obs_srs: list[float],
    n_trials: int,
    *,
    events_per_year: float = 8.0,
) -> dict[str, float | int | None]:
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio on per-event returns.

    Uses cross-sectional variance of ``trial_per_obs_srs`` and Pearson (raw) kurtosis
    so Gaussian returns have ``(gamma4 - 1) / 4 = 0.5``.
    """
    arr = returns[np.isfinite(returns)]
    t_obs = len(arr)
    sd = float(np.std(arr, ddof=1)) if t_obs > 1 else math.nan
    if t_obs < 4 or not math.isfinite(sd) or sd == 0.0 or n_trials < 1:
        return {
            "dsr": None,
            "sr_per_event": None,
            "sr_ann": None,
            "sr0_per_event": None,
            "n_obs": int(t_obs),
            "n_trials": int(n_trials),
        }
    sr = float(np.mean(arr)) / sd
    skew = float(stats.skew(arr, bias=False))
    kurt_raw = float(stats.kurtosis(arr, fisher=False, bias=False))

    finite_srs = np.asarray([v for v in trial_per_obs_srs if math.isfinite(v)], dtype=np.float64)
    var_sr = float(np.var(finite_srs, ddof=1)) if len(finite_srs) > 1 else 0.0
    if n_trials == 1:
        sr0 = 0.0
    else:
        z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
        z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
        sr0 = math.sqrt(max(var_sr, 0.0)) * ((1.0 - EULER_MASCHERONI) * z1 + EULER_MASCHERONI * z2)

    denom_sq = 1.0 - skew * sr + ((kurt_raw - 1.0) / 4.0) * (sr**2)
    if denom_sq <= 0.0:
        return {
            "dsr": None,
            "sr_per_event": _clean_float(sr),
            "sr_ann": _clean_float(sr * math.sqrt(events_per_year)),
            "sr0_per_event": _clean_float(sr0),
            "n_obs": int(t_obs),
            "n_trials": int(n_trials),
        }
    z_stat = (sr - sr0) * math.sqrt(t_obs - 1) / math.sqrt(denom_sq)
    return {
        "dsr": _clean_float(float(stats.norm.cdf(z_stat))),
        "sr_per_event": _clean_float(sr),
        "sr_ann": _clean_float(sr * math.sqrt(events_per_year)),
        "sr0_per_event": _clean_float(sr0),
        "sr_cross_sectional_std": _clean_float(math.sqrt(max(var_sr, 0.0))),
        "skewness": _clean_float(skew),
        "kurtosis_pearson": _clean_float(kurt_raw),
        "n_obs": int(t_obs),
        "n_trials": int(n_trials),
    }


def concentration_stats(
    values: npt.NDArray[np.float64],
    dates: list[dt.date],
) -> dict[str, Any]:
    """C5 concentration metrics: median, 5/95 winsorised mean, extrema, leave-one-out."""
    mask = np.isfinite(values)
    arr = values[mask]
    valid_dates = [d for d, ok in zip(dates, mask, strict=True) if ok]
    n = len(arr)
    if n < 3:
        return {"n": int(n)}
    idx_max = int(np.argmax(arr))
    idx_min = int(np.argmin(arr))
    lo_q, hi_q = np.quantile(arr, [0.05, 0.95])
    winsor = np.clip(arr, lo_q, hi_q)
    w_t, _, _ = newey_west_mean(winsor)
    loo_max = np.delete(arr, idx_max)
    loo_max_t, _, _ = newey_west_mean(loo_max)
    loo_min = np.delete(arr, idx_min)
    loo_min_t, _, _ = newey_west_mean(loo_min)
    return {
        "median_pbps": _clean_float(float(np.median(arr))),
        "winsor_5_95_mean_pbps": _clean_float(float(np.mean(winsor))),
        "winsor_5_95_nw_t": _clean_float(w_t),
        "largest_event": {
            "date": valid_dates[idx_max].isoformat(),
            "net_pbps": _clean_float(float(arr[idx_max])),
        },
        "smallest_event": {
            "date": valid_dates[idx_min].isoformat(),
            "net_pbps": _clean_float(float(arr[idx_min])),
        },
        "leave_one_out_drop_largest": {
            "mean_pbps": _clean_float(float(np.mean(loo_max))),
            "nw_t": _clean_float(loo_max_t),
        },
        "leave_one_out_drop_smallest": {
            "mean_pbps": _clean_float(float(np.mean(loo_min))),
            "nw_t": _clean_float(loo_min_t),
        },
    }


def _build_tick_lookup(
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
) -> tuple[dict[tuple[str, dt.date, int], float], dict[str, Any]]:
    """Map ``(root, session_date, instrument_id)`` to ``min_price_increment``."""
    inst = instruments.loc[
        instruments["root"].isin(ROOTS),
        ["root", "instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
    ].copy()
    inst["fs"] = pd.to_datetime(inst["first_seen"]).dt.date
    inst["ls"] = pd.to_datetime(inst["last_seen"]).dt.date

    r_df = rolls.copy()
    r_df["d"] = pd.to_datetime(r_df["session_date"]).dt.date
    lookup: dict[tuple[str, dt.date, int], float] = {}
    zt_backfill_dates: list[dt.date] = []

    for root in ROOTS:
        r_root = r_df.loc[r_df["root"] == root]
        if root == "TN":
            r_root = r_root.loc[r_root["d"] >= TN_LAUNCH_DATE]
        i_root = inst.loc[inst["root"] == root]
        for id_col, sym_col in (("front_id", "front_symbol"), ("second_id", "second_symbol")):
            sub = r_root.loc[r_root[id_col].notna(), ["d", id_col, sym_col]].copy()
            sub["cid"] = sub[id_col].astype(int)
            merged = sub.merge(
                i_root[["instrument_id", "raw_symbol", "min_price_increment", "fs", "ls"]],
                left_on=["cid", sym_col],
                right_on=["instrument_id", "raw_symbol"],
                how="left",
            )
            matched = merged.loc[(merged["fs"] <= merged["d"]) & (merged["ls"] >= merged["d"])]
            for row in matched.itertuples(index=False):
                tick = float(row.min_price_increment)
                lookup[(root, row.d, int(row.cid))] = tick
                if (
                    root == "ZT"
                    and id_col == "front_id"
                    and row.d < ZT_ACTUAL_TICK_SWITCH_DATE
                    and math.isclose(tick, 1.0 / 256.0, rel_tol=1e-9)
                ):
                    zt_backfill_dates.append(row.d)

    audit = {
        "n_mapped_keys": len(lookup),
        "zt_pre_2019_01_14_backfilled_front_days": len(zt_backfill_dates),
        "zt_backfill_first_date": (
            min(zt_backfill_dates).isoformat() if zt_backfill_dates else None
        ),
        "zt_backfill_last_date": max(zt_backfill_dates).isoformat() if zt_backfill_dates else None,
    }
    return lookup, audit


def _index_root_bars(bars: pd.DataFrame) -> tuple[BarIndex, dict[str, Any]]:
    """Index 1-minute bars by ``(session_date, instrument_id)`` into sorted NumPy arrays."""
    df = bars.sort_values(["session_date", "instrument_id", "ts"], kind="mergesort")
    dates = pd.to_datetime(df["session_date"]).dt.date.to_numpy()
    iids = df["instrument_id"].to_numpy(dtype=np.int64)
    ts_ns = df["ts"].astype("int64").to_numpy()
    closes = df["close"].to_numpy(dtype=np.float64)

    index: BarIndex = {}
    n = len(df)
    if n > 0:
        start = 0
        for pos in range(1, n):
            if dates[pos] != dates[start] or iids[pos] != iids[start]:
                index[(dates[start], int(iids[start]))] = (
                    ts_ns[start:pos].copy(),
                    closes[start:pos].copy(),
                )
                start = pos
        index[(dates[start], int(iids[start]))] = (ts_ns[start:n].copy(), closes[start:n].copy())

    dups = int(bars.duplicated(subset=["ts", "instrument_id"]).sum())
    bad_px = int(((bars["close"] <= 0) | bars["close"].isna()).sum())
    stats_out = {
        "n_rows": n,
        "n_day_contract_groups": len(index),
        "n_duplicates": dups,
        "n_nonpositive_or_na_close": bad_px,
    }
    return index, stats_out


def _load_bars_and_audit() -> tuple[dict[str, BarIndex], dict[str, Any], dict[str, int], int]:
    """Load and index 1-minute bars for all roots with grid and holiday diagnostics."""
    bars_by_root: dict[str, BarIndex] = {}
    bars_audit: dict[str, Any] = {}
    zt_grid_audit: dict[str, int] = {}
    mem_day_bars = 0
    for root in ROOTS:
        b = fomc1.bars_1m(root)
        bars_by_root[root], bars_audit[root] = _index_root_bars(b)
        if root == "ZT":
            bd = pd.to_datetime(b["session_date"]).dt.date
            pre = b.loc[(bd >= dt.date(2018, 12, 3)) & (bd <= dt.date(2019, 1, 11)) & b["is_front"]]
            post = b.loc[
                (bd >= dt.date(2019, 1, 14)) & (bd <= dt.date(2019, 1, 31)) & b["is_front"]
            ]
            zt_grid_audit = {
                "pre_2019_01_14_bars": len(pre),
                "pre_2019_01_14_eighth_32nd_bars": int(
                    (np.abs(pre["close"] * 128 - np.round(pre["close"] * 128)) > 1e-6).sum()
                ),
                "post_2019_01_14_bars": len(post),
                "post_2019_01_14_eighth_32nd_bars": int(
                    (np.abs(post["close"] * 128 - np.round(post["close"] * 128)) > 1e-6).sum()
                ),
            }
        if root == "ZN":
            bd = pd.to_datetime(b["session_date"]).dt.date
            ts_ny = b.loc[bd == dt.date(2018, 5, 28), "ts"].dt.tz_convert(NY_TZ)
            mem_day_bars = int((ts_ny.dt.strftime("%H:%M") == "13:00").sum())
    return bars_by_root, bars_audit, zt_grid_audit, mem_day_bars


def _load_fomc_calendars(
    dev_s: dt.date,
    dev_e: dt.date,
    val_e: dt.date,
) -> tuple[
    tuple[FomcEvent, ...], tuple[FomcEvent, ...], tuple[FomcEvent, ...], list[str], list[str]
]:
    """Load FOMC event schedule and cross-check against Federal Reserve calendar dates."""
    ev_df = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    ev_df["d"] = pd.to_datetime(ev_df["date"]).dt.date
    ev_in = ev_df.loc[(ev_df["d"] >= dev_s) & (ev_df["d"] <= val_e)].sort_values("d")
    events_all_list: list[FomcEvent] = []
    for row in ev_in.itertuples(index=False):
        d: dt.date = row.d
        win = "development" if d <= dev_e else "validation"
        pc_str = None if pd.isna(row.press_conference_et) else str(row.press_conference_et)
        events_all_list.append(
            FomcEvent(
                date=d,
                statement_et=str(row.statement_et),
                scheduled=bool(int(row.scheduled) == 1),
                sep=bool(int(row.sep) == 1),
                press_conference_et=pc_str,
                window=win,
            )
        )
    events_all = tuple(events_all_list)
    events_sched = tuple(e for e in events_all if e.scheduled)
    events_unsched = tuple(e for e in events_all if not e.scheduled)

    fd_df = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    fd_df["d"] = pd.to_datetime(fd_df["date"]).dt.date
    fd_in = fd_df.loc[(fd_df["d"] >= dev_s) & (fd_df["d"] <= val_e)]
    fd_sched = set(fd_in.loc[fd_in["kind"] == "statement", "d"])
    ev_sched_set = {e.date for e in events_sched}
    mismatch = sorted(d.isoformat() for d in (fd_sched ^ ev_sched_set))
    fd_unsched = sorted(
        d.isoformat() for d in fd_in.loc[fd_in["kind"] == "unscheduled_statement", "d"]
    )
    return events_all, events_sched, events_unsched, mismatch, fd_unsched


def _load_rolls_map(rolls_df: pd.DataFrame) -> dict[str, dict[dt.date, RollEntry]]:
    """Build per-root mapping from session_date to ``RollEntry``."""
    rolls_by_root: dict[str, dict[dt.date, RollEntry]] = {r: {} for r in ROOTS}
    for row in rolls_df.itertuples(index=False):
        root_s = str(row.root)
        if root_s not in rolls_by_root:
            continue
        sec_id = None if pd.isna(row.second_id) else int(row.second_id)
        sec_sym = None if pd.isna(row.second_symbol) else str(row.second_symbol)
        rolls_by_root[root_s][row.d] = RollEntry(
            front_id=int(row.front_id),
            front_symbol=str(row.front_symbol),
            second_id=sec_id,
            second_symbol=sec_sym,
            rolled=bool(row.rolled),
        )
    return rolls_by_root


def load_study_inputs() -> StudyInputs:
    """Load the FOMC-1 extract, calendars, and hygiene diagnostics."""
    sdir = fomc1.study_dir()
    man = fomc1.manifest()
    windows = {
        k: (dt.date.fromisoformat(v[0]), dt.date.fromisoformat(v[1]))
        for k, v in man["windows"].items()
        if k in ("development", "validation")
    }
    dev_s, dev_e = windows["development"]
    _val_s, val_e = windows["validation"]

    sess = fomc1.sessions().copy()
    sess["d"] = pd.to_datetime(sess["session_date"]).dt.date
    tdays_df = sess.loc[sess["regular"] & (sess["last_hm_own_date"] >= "13:00")].sort_values("d")
    tdays = tuple(tdays_df["d"].tolist())
    tday_idx = {d: i for i, d in enumerate(tdays)}

    per = pd.Series([pd.Period(d, "M") for d in tdays])
    idx_s = pd.Series(range(len(tdays)))
    eom_ends = idx_s.groupby(per.to_numpy()).max()
    eom_by_ym = {str(p): tdays[int(ie)] for p, ie in eom_ends.items()}
    eom_earned = frozenset(
        tdays[k] for _, ie in eom_ends.items() if int(ie) >= 3 for k in (ie - 2, ie - 1, ie)
    )

    rolls_df = pd.read_parquet(sdir / "rolls.parquet")
    rolls_df["d"] = pd.to_datetime(rolls_df["session_date"]).dt.date
    rolls_by_root = _load_rolls_map(rolls_df)
    tick_lookup, tick_audit = _build_tick_lookup(
        rolls_df, pd.read_parquet(sdir / "instruments.parquet")
    )
    bars_by_root, bars_audit, zt_grid_audit, mem_day_bars = _load_bars_and_audit()
    events_all, events_sched, events_unsched, mismatch, fd_unsched = _load_fomc_calendars(
        dev_s, dev_e, val_e
    )

    bls_df = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls_df["d"] = pd.to_datetime(bls_df["date"]).dt.date
    nfp_cpi_dates = frozenset(bls_df.loc[bls_df["event"].isin(["empsit", "cpi"]), "d"].tolist())

    dc_df = pd.read_parquet(sdir / "dataset_condition.parquet")
    dc_df["d"] = pd.to_datetime(dc_df["date"]).dt.date
    dc_in = dc_df.loc[(dc_df["d"] >= dev_s) & (dc_df["d"] <= val_e)]
    degraded_dates = frozenset(dc_in.loc[dc_in["condition"] != "available", "d"].tolist())

    quality_df = load_quality_csv(sdir / "quality.csv")
    non_reg = sess.loc[~sess["regular"], ["session_date", "n_bars", "last_hm_own_date"]]
    reg_lt13 = sess.loc[sess["regular"] & (sess["last_hm_own_date"] < "13:00")]
    early_closes = tdays_df.loc[tdays_df["last_hm_own_date"] < "15:00"]

    data_audit: dict[str, Any] = {
        "n_sessions_total": len(sess),
        "n_trading_days": len(tdays),
        "n_non_regular_sessions": len(non_reg),
        "non_regular_dates": [str(x) for x in non_reg["session_date"].tolist()],
        "n_regular_dropped_lt_1300": len(reg_lt13),
        "n_early_close_trading_days": len(early_closes),
        "memorial_day_2018_05_28_admitted": dt.date(2018, 5, 28) in tday_idx,
        "memorial_day_2018_05_28_zn_1300_bars": mem_day_bars,
        "degraded_2020_06_30_excluded_by_lt1300": dt.date(2020, 6, 30) not in tday_idx,
        "vendor_gap_2014_10_03_absent_from_sessions": dt.date(2014, 10, 3) not in set(sess["d"]),
        "n_degraded_dates_in_extract": len(degraded_dates),
        "degraded_dates": sorted(d.isoformat() for d in degraded_dates),
        "calendar_scheduled_mismatch": mismatch,
        "fomc_events_unscheduled_dates": [e.date.isoformat() for e in events_unsched],
        "fomc_dates_unscheduled_dates": fd_unsched,
        "quality_csv_rows": len(quality_df),
        "tick_audit": tick_audit,
        "zt_grid_audit": zt_grid_audit,
        "bars_audit": bars_audit,
    }

    return StudyInputs(
        manifest=man,
        windows=windows,
        tdays=tdays,
        tday_idx=tday_idx,
        eom_earned=eom_earned,
        eom_by_ym=eom_by_ym,
        events_all=events_all,
        events_sched=events_sched,
        events_unsched=events_unsched,
        rolls_by_root=rolls_by_root,
        tick_by_contract=tick_lookup,
        bars_by_root=bars_by_root,
        nfp_cpi_dates=nfp_cpi_dates,
        degraded_dates=degraded_dates,
        data_audit=data_audit,
    )


def evaluate_h1_single_root(
    inputs: StudyInputs,
    root: str,
    off_in: int,
    off_out: int,
    clock_et: str = "15:00",
    *,
    tick_mult: float = BASE_TICK_MULT,
    use_actual_zt_tick: bool = False,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Compute H1 scheduled-FOMC trades for one ``(root, off_in, off_out, clock_et)`` cell."""
    bars = inputs.bars_by_root[root]
    rmap = inputs.rolls_by_root[root]
    dur = DURATION_BY_ROOT[root]
    rows: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for ev in inputs.events_sched:
        if root == "TN" and ev.date < TN_LAUNCH_DATE:
            continue
        idx_t = inputs.tday_idx.get(ev.date)
        if idx_t is None:
            excluded.append({"date": ev.date.isoformat(), "root": root, "reason": "T_not_tday"})
            continue
        i_in, i_out = idx_t + off_in, idx_t + off_out
        if i_in < 0 or i_out >= len(inputs.tdays):
            excluded.append({"date": ev.date.isoformat(), "root": root, "reason": "out_of_range"})
            continue
        d_in, d_out = inputs.tdays[i_in], inputs.tdays[i_out]
        if root == "TN" and d_in < TN_LAUNCH_DATE:
            continue
        c_spec = select_contract(rmap, root, d_in, d_out)
        if c_spec is None:
            excluded.append({"date": ev.date.isoformat(), "root": root, "reason": "no_contract"})
            continue
        cid, csym = c_spec
        p_in = price_at_clock(bars, d_in, cid, clock_et)
        p_out = price_at_clock(bars, d_out, cid, clock_et)
        if p_in is None or p_out is None:
            excluded.append(
                {
                    "date": ev.date.isoformat(),
                    "root": root,
                    "contract": csym,
                    "reason": "missing_entry_or_exit_bar",
                }
            )
            continue
        tick_pts = inputs.tick_by_contract[(root, d_in, cid)]
        if use_actual_zt_tick and root == "ZT" and d_in < ZT_ACTUAL_TICK_SWITCH_DATE:
            tick_pts = 1.0 / 128.0
        gross_pbps = 1e4 * (p_out - p_in) / p_in
        cost_pbps = round_trip_cost_pbps(root, p_in, tick_pts, tick_mult=tick_mult)
        net_pbps = gross_pbps - cost_pbps
        earned = frozenset(inputs.tdays[k] for k in range(i_in + 1, i_out + 1))
        rows.append(
            {
                "date": ev.date,
                "year": ev.date.year,
                "window": ev.window,
                "entry_date": d_in,
                "exit_date": d_out,
                "contract_id": cid,
                "contract_symbol": csym,
                "sep": ev.sep,
                "has_pc": ev.press_conference_et is not None,
                "month_end_overlap": bool(earned & inputs.eom_earned),
                "has_nfp_cpi": bool(earned & inputs.nfp_cpi_dates),
                "gross_pbps": gross_pbps,
                "cost_pbps": cost_pbps,
                "net_pbps": net_pbps,
                "gross_bp": gross_pbps / dur,
                "cost_bp": cost_pbps / dur,
                "net_bp": net_pbps / dur,
            }
        )
    return pd.DataFrame(rows), excluded


def evaluate_h1_dv01_basket(
    inputs: StudyInputs,
    off_in: int,
    off_out: int,
    clock_et: str = "15:00",
) -> pd.DataFrame:
    """Equal-DV01 basket of ``ZF, ZN, ZB, UB`` for one H1 window."""
    legs = {
        r: evaluate_h1_single_root(inputs, r, off_in, off_out, clock_et)[0].set_index("date")
        for r in BASKET_ROOTS
    }
    common = sorted(set.intersection(*(set(df.index) for df in legs.values())))
    rows: list[dict[str, Any]] = []
    for d in common:
        ref = legs["ZN"].loc[d]
        g_bp = float(np.mean([float(legs[r].loc[d, "gross_bp"]) for r in BASKET_ROOTS]))
        c_bp = float(np.mean([float(legs[r].loc[d, "cost_bp"]) for r in BASKET_ROOTS]))
        n_bp = float(np.mean([float(legs[r].loc[d, "net_bp"]) for r in BASKET_ROOTS]))
        rows.append(
            {
                "date": d,
                "year": int(ref["year"]),
                "window": str(ref["window"]),
                "entry_date": ref["entry_date"],
                "exit_date": ref["exit_date"],
                "gross_bp": g_bp,
                "cost_bp": c_bp,
                "net_bp": n_bp,
                "gross_pbps": g_bp * BASKET_HARMONIC_DUR,
                "cost_pbps": c_bp * BASKET_HARMONIC_DUR,
                "net_pbps": n_bp * BASKET_HARMONIC_DUR,
            }
        )
    return pd.DataFrame(rows)


def summarize_h1_trades(df: pd.DataFrame, *, is_basket: bool = False) -> dict[str, Any]:
    """Compute required headline and C5 concentration statistics for H1 trades."""
    n = len(df)
    if n == 0:
        return {"n_events": 0}
    net_pbps = df["net_pbps"].to_numpy(dtype=np.float64)
    gross_pbps = df["gross_pbps"].to_numpy(dtype=np.float64)
    cost_pbps = df["cost_pbps"].to_numpy(dtype=np.float64)
    net_bp = df["net_bp"].to_numpy(dtype=np.float64)
    dates = df["date"].tolist()

    nw_t, nw_se, lag = newey_west_mean(net_pbps)
    g_t, _, _ = newey_west_mean(gross_pbps)
    sd = float(np.std(net_pbps, ddof=1)) if n > 1 else math.nan
    sr_evt = float(np.mean(net_pbps)) / sd if (math.isfinite(sd) and sd > 0.0) else math.nan
    ci95 = (
        [
            _clean_float(float(np.mean(net_pbps)) - 1.96 * nw_se),
            _clean_float(float(np.mean(net_pbps)) + 1.96 * nw_se),
        ]
        if math.isfinite(nw_se)
        else [None, None]
    )
    out: dict[str, Any] = {
        "n_events": int(n),
        "mean_net_pbps": _clean_float(float(np.mean(net_pbps))),
        "mean_net_bp": _clean_float(float(np.mean(net_bp))),
        "median_net_pbps": _clean_float(float(np.median(net_pbps))),
        "median_net_bp": _clean_float(float(np.median(net_bp))),
        "nw_t": _clean_float(nw_t),
        "nw_se_pbps": _clean_float(nw_se),
        "nw_lag": int(lag),
        "ci95_net_pbps": ci95,
        "hit_rate": _clean_float(float(np.mean(net_pbps > 0.0))),
        "mean_gross_pbps": _clean_float(float(np.mean(gross_pbps))),
        "mean_gross_bp": _clean_float(float(np.mean(df["gross_bp"].to_numpy(dtype=np.float64)))),
        "gross_nw_t": _clean_float(g_t),
        "mean_cost_pbps": _clean_float(float(np.mean(cost_pbps))),
        "sharpe_per_event": _clean_float(sr_evt),
        "sharpe_ann": _clean_float(sr_evt * math.sqrt(8.0)) if math.isfinite(sr_evt) else None,
        "concentration": concentration_stats(net_pbps, dates),
    }
    if is_basket:
        out["basket_harmonic_duration"] = _clean_float(BASKET_HARMONIC_DUR)
    return out


def _fmt_gross_vec(vals: list[float], dur: float) -> dict[str, Any]:
    """Summarize one gross return vector in price bps and yield bp."""
    arr = np.asarray(vals, dtype=np.float64)
    t_val, se_val, lag = newey_west_mean(arr)
    return {
        "n": len(arr),
        "mean_gross_pbps": _clean_float(float(np.mean(arr))),
        "mean_gross_bp": _clean_float(float(np.mean(arr)) / dur),
        "nw_t": _clean_float(t_val),
        "nw_se_pbps": _clean_float(se_val),
        "nw_lag": int(lag),
        "hit_rate": _clean_float(float(np.mean(arr > 0.0))),
    }


def _decompose_window(
    inputs: StudyInputs,
    win_name: str,
    w_start: dt.date,
    w_end: dt.date,
) -> dict[str, Any]:
    """Compute daily T-5..T+5 gross ZN returns and statement-day T split for one window."""
    zn_bars = inputs.bars_by_root["ZN"]
    zn_rolls = inputs.rolls_by_root["ZN"]
    dur = DURATION_BY_ROOT["ZN"]
    evs = [e for e in inputs.events_sched if e.window == win_name]
    day_series: dict[int, list[float]] = {k: [] for k in range(-5, 6)}
    t_pre_list: list[float] = []
    t_stmt_list: list[float] = []
    cum_matrix: list[list[float]] = []

    for ev in evs:
        idx_t = inputs.tday_idx[ev.date]
        daily_for_ev: list[float] = []
        for k in range(-5, 6):
            d_prev, d_curr = inputs.tdays[idx_t + k - 1], inputs.tdays[idx_t + k]
            if not (w_start <= d_prev and d_curr <= w_end):
                daily_for_ev.append(math.nan)
                continue
            c_spec = select_contract(zn_rolls, "ZN", d_prev, d_curr)
            assert c_spec is not None
            p0 = price_at_clock(zn_bars, d_prev, c_spec[0], "15:00")
            p1 = price_at_clock(zn_bars, d_curr, c_spec[0], "15:00")
            assert p0 is not None
            assert p1 is not None
            ret = 1e4 * (p1 - p0) / p0
            day_series[k].append(ret)
            daily_for_ev.append(ret)
        cum_matrix.append(daily_for_ev)

        d_tm1 = inputs.tdays[idx_t - 1]
        c_t = select_contract(zn_rolls, "ZN", d_tm1, ev.date)
        assert c_t is not None
        s10_hm = _shift_hm(ev.date, ev.statement_et, -10)
        p_tm1 = price_at_clock(zn_bars, d_tm1, c_t[0], "15:00")
        p_s10 = price_at_clock(zn_bars, ev.date, c_t[0], s10_hm)
        p_t15 = price_at_clock(zn_bars, ev.date, c_t[0], "15:00")
        assert p_tm1 is not None
        assert p_s10 is not None
        assert p_t15 is not None
        t_pre_list.append(1e4 * (p_s10 - p_tm1) / p_tm1)
        t_stmt_list.append(1e4 * (p_t15 - p_s10) / p_s10)

    days_t2 = {
        ("T" if k == 0 else (f"T+{k}" if k > 0 else f"T{k}")): _fmt_gross_vec(day_series[k], dur)
        for k in (-2, -1, 0, 1, 2)
    }
    mat = np.asarray(cum_matrix, dtype=np.float64)
    cum_mat = np.cumsum(mat, axis=1)
    profile_t5: list[dict[str, Any]] = []
    for col_idx, k in enumerate(range(-5, 6)):
        lbl = "T" if k == 0 else (f"T+{k}" if k > 0 else f"T{k}")
        d_arr, c_arr = mat[:, col_idx], cum_mat[:, col_idx]
        dt_val, dse_val, _ = newey_west_mean(d_arr)
        ct_val, cse_val, _ = newey_west_mean(c_arr)
        profile_t5.append(
            {
                "offset": int(k),
                "label": lbl,
                "daily_mean_gross_pbps": _clean_float(float(np.nanmean(d_arr))),
                "daily_nw_se_pbps": _clean_float(dse_val),
                "daily_nw_t": _clean_float(dt_val),
                "cum_mean_gross_pbps": _clean_float(float(np.nanmean(c_arr))),
                "cum_nw_se_pbps": _clean_float(cse_val),
                "cum_nw_t": _clean_float(ct_val),
            }
        )

    return {
        "days_T_minus_2_to_T_plus_2": days_t2,
        "statement_day_split": {
            "pre_statement_Tm1_1500_to_S_minus_10": _fmt_gross_vec(t_pre_list, dur),
            "statement_S_minus_10_to_T_1500": _fmt_gross_vec(t_stmt_list, dur),
        },
        "profile_T_minus_5_to_T_plus_5": profile_t5,
    }


def compute_h1_decomposition(inputs: StudyInputs) -> dict[str, Any]:
    """Daily gross ZN returns from T-5..T+5 and statement-day T split, per window."""
    return {
        win_name: _decompose_window(inputs, win_name, w_start, w_end)
        for win_name, (w_start, w_end) in inputs.windows.items()
    }


def compute_h1_placebo(inputs: StudyInputs) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Other-days 3-day long ZN hold (15:00 to 15:00), gross vs gross.

    Anchors any non-trading-day FOMC statement (e.g. Sunday 2020-03-15 -> Monday
    2020-03-16) to the next trading day per Amendment 2 (C1), and excludes any 3-day
    hold whose earned days {i+1, i+2, i+3} intersect [idx(T)-2, idx(T)+2] for any
    FOMC statement (scheduled or unscheduled).
    """
    zn_bars = inputs.bars_by_root["ZN"]
    zn_rolls = inputs.rolls_by_root["ZN"]
    dur = DURATION_BY_ROOT["ZN"]

    anchored: list[dict[str, str]] = []
    fomc_anchor_idxs: list[int] = []
    for ev in inputs.events_all:
        if ev.date in inputs.tday_idx:
            fomc_anchor_idxs.append(inputs.tday_idx[ev.date])
        else:
            nxt = [i for i, d in enumerate(inputs.tdays) if d > ev.date]
            if nxt:
                fomc_anchor_idxs.append(nxt[0])
                anchored.append(
                    {
                        "event_date": ev.date.isoformat(),
                        "anchored_trading_day": inputs.tdays[nxt[0]].isoformat(),
                    }
                )
    blackout = {k for fi in fomc_anchor_idxs for k in range(fi - 2, fi + 3)}

    out: dict[str, Any] = {"anchored_non_trading_events": anchored}
    missing_records: list[dict[str, Any]] = []

    for win_name, (w_start, w_end) in inputs.windows.items():
        all_gross: list[float] = []
        no_eom_gross: list[float] = []
        incl_blackout_gross: list[float] = []
        n_miss = 0
        for i in range(len(inputs.tdays) - 3):
            d_in, d_out = inputs.tdays[i], inputs.tdays[i + 3]
            if not (w_start <= d_in and d_out <= w_end):
                continue
            earned_idxs = {i + 1, i + 2, i + 3}
            if earned_idxs & blackout:
                continue
            c_spec = select_contract(zn_rolls, "ZN", d_in, d_out)
            if c_spec is None:
                n_miss += 1
                missing_records.append(
                    {
                        "window": win_name,
                        "entry_date": d_in.isoformat(),
                        "exit_date": d_out.isoformat(),
                        "reason": "placebo_no_contract",
                    }
                )
                continue
            p0 = price_at_clock(zn_bars, d_in, c_spec[0], "15:00")
            p1 = price_at_clock(zn_bars, d_out, c_spec[0], "15:00")
            if p0 is None or p1 is None:
                n_miss += 1
                missing_records.append(
                    {
                        "window": win_name,
                        "entry_date": d_in.isoformat(),
                        "exit_date": d_out.isoformat(),
                        "contract": c_spec[1],
                        "reason": "placebo_missing_bar_before_1500",
                    }
                )
                continue
            gross = 1e4 * (p1 - p0) / p0
            all_gross.append(gross)
            earned_dates = {inputs.tdays[i + 1], inputs.tdays[i + 2], inputs.tdays[i + 3]}
            if not (earned_dates & inputs.eom_earned):
                no_eom_gross.append(gross)
            if not ({i, i + 1, i + 2, i + 3} & blackout):
                incl_blackout_gross.append(gross)

        def _fmt_plc(vals: list[float]) -> dict[str, Any]:
            arr = np.asarray(vals, dtype=np.float64)
            t_val, se_val, lag = newey_west_mean(arr)
            return {
                "n_days": len(arr),
                "mean_gross_pbps": _clean_float(float(np.mean(arr))),
                "mean_gross_bp": _clean_float(float(np.mean(arr)) / dur),
                "nw_t": _clean_float(t_val),
                "nw_se_pbps": _clean_float(se_val),
                "nw_lag": int(lag),
            }

        out[win_name] = {
            "all_other_days": _fmt_plc(all_gross),
            "excluding_month_end": _fmt_plc(no_eom_gross),
            "sensitivity_inclusive_blackout": _fmt_plc(incl_blackout_gross),
            "n_missing_days": int(n_miss),
        }
    return out, missing_records


def compute_zt_20d_trend(
    inputs: StudyInputs,
    events: tuple[FomcEvent, ...],
) -> tuple[dict[dt.date, float], list[dict[str, Any]]]:
    """Sum of 20 one-day ZT returns ending at 15:00 on T-2 (strictly causal, C2).

    For each 1-day step ``(d0 -> d1)`` with ``d1 <= d_entry``, uses ``d1``'s front
    contract if priced on both days (known at ``d1 <= d_entry``, avoiding roll drops
    without splicing contracts), falling back to ``d0``'s front contract.
    """
    zt_bars = inputs.bars_by_root["ZT"]
    zt_rolls = inputs.rolls_by_root["ZT"]
    trend_by_date: dict[dt.date, float] = {}
    excluded: list[dict[str, Any]] = []

    for ev in events:
        idx_t = inputs.tday_idx[ev.date]
        idx_in = idx_t - 2
        if idx_in < TREND_LOOKBACK_DAYS:
            excluded.append(
                {
                    "date": ev.date.isoformat(),
                    "component": "H-F3_ZT_20d_trend",
                    "reason": f"only_{idx_in}_trading_days_before_entry_need_{TREND_LOOKBACK_DAYS}",
                }
            )
            continue
        step_rets: list[float] = []
        ok = True
        for k in range(idx_in - TREND_LOOKBACK_DAYS, idx_in):
            d0, d1 = inputs.tdays[k], inputs.tdays[k + 1]
            r0, r1 = zt_rolls.get(d0), zt_rolls.get(d1)
            if r0 is None or r1 is None:
                ok = False
                break
            # Prefer d1's front contract (causal at d1 <= d_entry, avoids roll drop)
            p0 = price_at_clock(zt_bars, d0, r1.front_id, "15:00")
            p1 = price_at_clock(zt_bars, d1, r1.front_id, "15:00")
            if p0 is None or p1 is None:
                p0 = price_at_clock(zt_bars, d0, r0.front_id, "15:00")
                p1 = price_at_clock(zt_bars, d1, r0.front_id, "15:00")
            if p0 is None or p1 is None:
                ok = False
                break
            step_rets.append(1e4 * (p1 - p0) / p0)
        if ok and len(step_rets) == TREND_LOOKBACK_DAYS:
            trend_by_date[ev.date] = float(np.sum(step_rets))
        else:
            excluded.append(
                {
                    "date": ev.date.isoformat(),
                    "component": "H-F3_ZT_20d_trend",
                    "reason": "missing_zt_bar_in_20d_lookback",
                }
            )
    return trend_by_date, excluded


def _contrast_block(
    df: pd.DataFrame,
    mask: pd.Series,
    label_1: str,
    label_0: str,
) -> dict[str, Any]:
    """Compute subgroup means and two-sided HAC difference-in-means test."""
    g1 = df.loc[mask]
    g0 = df.loc[~mask]
    y = df["net_pbps"].to_numpy(dtype=np.float64)
    ind = mask.to_numpy(dtype=np.float64)
    diff, se, nw_t, lag = newey_west_diff(y, ind)
    p_two = float(2.0 * stats.norm.sf(abs(nw_t))) if math.isfinite(nw_t) else math.nan

    def _sub(sub: pd.DataFrame) -> dict[str, Any]:
        arr = sub["net_pbps"].to_numpy(dtype=np.float64)
        t_v, _, _ = newey_west_mean(arr)
        return {
            "n": len(sub),
            "mean_net_pbps": _clean_float(float(np.mean(arr))) if len(arr) else None,
            "mean_net_bp": (
                _clean_float(float(np.mean(sub["net_bp"].to_numpy(dtype=np.float64))))
                if len(arr)
                else None
            ),
            "nw_t": _clean_float(t_v),
            "hit_rate": _clean_float(float(np.mean(arr > 0.0))) if len(arr) else None,
        }

    return {
        label_1: _sub(g1),
        label_0: _sub(g0),
        "diff_pbps": _clean_float(diff),
        "diff_se_pbps": _clean_float(se),
        "diff_nw_t": _clean_float(nw_t),
        "diff_nw_lag": int(lag),
        "p_value_two_sided": _clean_float(p_two),
    }


def compute_h1_secondary_and_conditioners(
    inputs: StudyInputs,
    primary_dev: pd.DataFrame,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Evaluate all 39 pre-registered H1 development tests, Holm p-values, and DSR."""
    cells: list[dict[str, Any]] = []
    cell_returns: list[npt.NDArray[np.float64]] = []
    cell_srs: list[float] = []
    raw_p: list[float] = []

    for inst in H1_INSTRUMENTS:
        is_basket = inst == "DV01_BASKET"
        for w_label, off_in, off_out in H1_WINDOWS:
            if is_basket:
                panel = evaluate_h1_dv01_basket(inputs, off_in, off_out, "15:00")
            else:
                panel, _ = evaluate_h1_single_root(inputs, inst, off_in, off_out, "15:00")
            dev = panel.loc[panel["window"] == "development"].copy()
            summ = summarize_h1_trades(dev, is_basket=is_basket)
            nw_t = summ.get("nw_t")
            p_one = float(stats.norm.sf(nw_t)) if isinstance(nw_t, float) else math.nan
            raw_p.append(p_one)
            arr = dev["net_pbps"].to_numpy(dtype=np.float64)
            cell_returns.append(arr)
            sr_evt = summ.get("sharpe_per_event")
            cell_srs.append(float(sr_evt) if isinstance(sr_evt, float) else math.nan)
            cells.append(
                {
                    "instrument": inst,
                    "window_spec": w_label,
                    "off_in": off_in,
                    "off_out": off_out,
                    "clock_et": "15:00",
                    "n_events": summ["n_events"],
                    "mean_net_pbps": summ.get("mean_net_pbps"),
                    "mean_net_bp": summ.get("mean_net_bp"),
                    "nw_t": nw_t,
                    "hit_rate": summ.get("hit_rate"),
                    "sharpe_per_event": summ.get("sharpe_per_event"),
                    "sharpe_ann": summ.get("sharpe_ann"),
                    "p_value_one_sided": _clean_float(p_one),
                }
            )

    # 4 conditioners on primary ZN T-1..T+1 in development
    dev_events = tuple(e for e in inputs.events_sched if e.window == "development")
    zt_trend, hf3_excl = compute_zt_20d_trend(inputs, dev_events)

    hf1 = _contrast_block(primary_dev, primary_dev["sep"].astype(bool), "sep", "no_sep")
    dev_2011 = primary_dev.loc[primary_dev["year"] >= 2011].copy()
    hf2 = _contrast_block(dev_2011, dev_2011["has_pc"].astype(bool), "with_pc", "without_pc")
    # Sensitivity: 2011-04..2018-12 (starting from first PC meeting)
    dev_2011_04 = primary_dev.loc[primary_dev["date"] >= dt.date(2011, 4, 1)].copy()
    hf2["sensitivity_from_2011_04"] = _contrast_block(
        dev_2011_04, dev_2011_04["has_pc"].astype(bool), "with_pc", "without_pc"
    )

    dev_hf3 = primary_dev.loc[primary_dev["date"].isin(zt_trend)].copy()
    dev_hf3["zt_20d_pbps"] = [zt_trend[d] for d in dev_hf3["date"]]
    hf3 = _contrast_block(dev_hf3, dev_hf3["zt_20d_pbps"] > 0.0, "rates_falling", "rates_rising")

    hf4 = _contrast_block(
        primary_dev,
        primary_dev["month_end_overlap"].astype(bool),
        "overlapping_eom",
        "non_overlapping_eom",
    )

    cond_keys = ("H-F1_SEP", "H-F2_press_conference", "H-F3_rates_falling", "H-F4_month_end")
    cond_blocks = [hf1, hf2, hf3, hf4]
    for blk in cond_blocks:
        p_two = blk["p_value_two_sided"]
        raw_p.append(float(p_two) if p_two is not None else math.nan)

    assert len(raw_p) == 39
    holm_p = holm_bonferroni(raw_p)
    for i, cell in enumerate(cells):
        cell["holm_p"] = _clean_float(holm_p[i])
    conditioners: dict[str, Any] = {}
    for j, (ckey, blk) in enumerate(zip(cond_keys, cond_blocks, strict=True)):
        blk["holm_p"] = _clean_float(holm_p[35 + j])
        conditioners[ckey] = blk

    # Best cell by per-event Sharpe for DSR (N = 39 trials per Amendment 2 C4)
    best_idx = int(np.nanargmax(np.asarray(cell_srs, dtype=np.float64)))
    dsr_best = deflated_sharpe_ratio(cell_returns[best_idx], cell_srs, n_trials=39)
    dsr_best["best_cell"] = {
        "instrument": cells[best_idx]["instrument"],
        "window_spec": cells[best_idx]["window_spec"],
        "n_events": cells[best_idx]["n_events"],
        "mean_net_pbps": cells[best_idx]["mean_net_pbps"],
        "mean_net_bp": cells[best_idx]["mean_net_bp"],
        "nw_t": cells[best_idx]["nw_t"],
        "holm_p": cells[best_idx]["holm_p"],
    }
    return cells, conditioners, dsr_best, hf3_excl


def compute_h1_robustness(inputs: StudyInputs, primary_df: pd.DataFrame) -> dict[str, Any]:
    """H1 robustness checks (reported, not counted inside the 39-test family)."""
    by_year: dict[str, dict[str, Any]] = {}
    for win_name in ("development", "validation"):
        sub_w = primary_df.loc[primary_df["window"] == win_name]
        by_year[win_name] = {
            str(int(yr)): summarize_h1_trades(g) for yr, g in sub_w.groupby("year", sort=True)
        }

    dev = primary_df.loc[primary_df["window"] == "development"]
    zlb_vs_hike = {
        "2010_2015_zlb": summarize_h1_trades(dev.loc[dev["year"] <= 2015]),
        "2016_2018_post_liftoff": summarize_h1_trades(dev.loc[dev["year"] >= 2016]),
    }

    p_15, _ = evaluate_h1_single_root(inputs, "ZN", -2, 1, "15:00", tick_mult=STRESS_TICK_MULT)
    cost_15 = {
        w: summarize_h1_trades(p_15.loc[p_15["window"] == w]) for w in ("development", "validation")
    }

    drop_nfp_cpi = {
        w: {
            "kept": summarize_h1_trades(
                primary_df.loc[(primary_df["window"] == w) & (~primary_df["has_nfp_cpi"])]
            ),
            "dropped_n_events": int(
                ((primary_df["window"] == w) & primary_df["has_nfp_cpi"]).sum()
            ),
        }
        for w in ("development", "validation")
    }

    p_16, _ = evaluate_h1_single_root(inputs, "ZN", -2, 1, "16:00")
    clock_16 = {
        w: summarize_h1_trades(p_16.loc[p_16["window"] == w]) for w in ("development", "validation")
    }

    # ZT actual tick sensitivity (2018-12-19 meeting backfilled tick check)
    zt_lit, _ = evaluate_h1_single_root(inputs, "ZT", -2, 1, "15:00", use_actual_zt_tick=False)
    zt_act, _ = evaluate_h1_single_root(inputs, "ZT", -2, 1, "15:00", use_actual_zt_tick=True)
    zt_tick_sens = {
        "development_literal_instruments_mean_net_pbps": _clean_float(
            float(zt_lit.loc[zt_lit["window"] == "development", "net_pbps"].mean())
        ),
        "development_actual_pre_2019_01_14_tick_mean_net_pbps": _clean_float(
            float(zt_act.loc[zt_act["window"] == "development", "net_pbps"].mean())
        ),
    }

    return {
        "by_year": by_year,
        "zlb_2010_2015_vs_2016_2018": zlb_vs_hike,
        "cost_1_5_ticks": cost_15,
        "drop_payroll_or_cpi_in_window": drop_nfp_cpi,
        "clock_1600_et": clock_16,
        "zt_actual_tick_sensitivity": zt_tick_sens,
    }


def evaluate_h1_kill_criteria(
    dev_summ: dict[str, Any],
    val_summ: dict[str, Any],
    placebo: dict[str, Any],
    overlap_dev: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate H1 pre-registered kill criteria 1-5."""
    kc1_fail = (dev_summ["mean_net_pbps"] <= 0.0) or (dev_summ["nw_t"] < 1.0)
    kc2_fail = val_summ["mean_net_pbps"] <= 0.0
    plc_dev = placebo["development"]["all_other_days"]
    kc3_fail = (plc_dev["mean_gross_pbps"] >= 0.5 * dev_summ["mean_gross_pbps"]) and (
        plc_dev["nw_t"] >= 2.0
    )
    non_ov_dev = overlap_dev["non_overlapping"]
    kc4_fail = non_ov_dev["mean_net_pbps"] <= 0.0
    all_pass = not (kc1_fail or kc2_fail or kc3_fail or kc4_fail)
    return {
        "kc1_development": {
            "rule": "mean_net <= 0 or nw_t < 1.0 -> reject",
            "verdict": "FAIL" if kc1_fail else "PASS",
            "evidence": {
                "mean_net_pbps": dev_summ["mean_net_pbps"],
                "nw_t": dev_summ["nw_t"],
                "margin_above_t_1": _clean_float(dev_summ["nw_t"] - 1.0),
            },
        },
        "kc2_validation": {
            "rule": "mean_net <= 0 -> reject",
            "verdict": "FAIL" if kc2_fail else "PASS",
            "evidence": {
                "mean_net_pbps": val_summ["mean_net_pbps"],
                "nw_t": val_summ["nw_t"],
            },
        },
        "kc3_placebo": {
            "rule": "other-days 3-day hold gross >= 0.5 * FOMC gross with nw_t >= 2 -> reject",
            "verdict": "FAIL" if kc3_fail else "PASS",
            "evidence": {
                "fomc_dev_gross_pbps": dev_summ["mean_gross_pbps"],
                "placebo_dev_gross_pbps": plc_dev["mean_gross_pbps"],
                "placebo_dev_nw_t": plc_dev["nw_t"],
                "ratio_placebo_to_fomc_gross": _clean_float(
                    plc_dev["mean_gross_pbps"] / dev_summ["mean_gross_pbps"]
                ),
            },
        },
        "kc4_month_end_overlap": {
            "rule": "non-overlapping dev meetings mean_net <= 0 -> reject",
            "verdict": "FAIL" if kc4_fail else "PASS",
            "evidence": {
                "non_overlapping_n": non_ov_dev["n"],
                "non_overlapping_mean_net_pbps": non_ov_dev["mean_net_pbps"],
                "non_overlapping_nw_t": non_ov_dev["nw_t"],
            },
        },
        "kc5_holdout": {
            "rule": "run once by Claude only if KC1-KC4 pass",
            "verdict": "ELIGIBLE_NOT_RUN" if all_pass else "BLOCKED",
            "evidence": "Holdout 2023-01..2026-10 physically absent from extract.",
        },
        "overall_pre_holdout_verdict": ("PASS_ELIGIBLE_FOR_HOLDOUT" if all_pass else "REJECT"),
    }


def _h2_regime_and_position(
    rule: str,
    m_s: float,
    hist_ms: list[float],
    hist_rp60: list[float],
    *,
    lookback: int,
    min_obs: int,
    expanding: bool,
    mag_filter: bool,
) -> tuple[float, int, int]:
    """Compute causal ``(corr_prev, regime, position)`` for one H2 press conference."""
    corr_prev = math.nan
    if rule == "always_follow":
        regime = 1
    elif rule == "always_fade":
        regime = -1
    elif rule == "regime":
        w_ms = hist_ms if expanding else hist_ms[-lookback:]
        w_rp = hist_rp60 if expanding else hist_rp60[-lookback:]
        if len(w_ms) >= min_obs and float(np.std(w_ms)) > 0.0 and float(np.std(w_rp)) > 0.0:
            corr_prev = float(np.corrcoef(w_ms, w_rp)[0, 1])
            regime = 1 if corr_prev > 0.0 else (-1 if corr_prev < 0.0 else 0)
        else:
            regime = 0
    else:
        msg = f"unknown H2 rule: {rule}"
        raise ValueError(msg)

    m_sign = 1 if m_s > 0.0 else (-1 if m_s < 0.0 else 0)
    pos = regime * m_sign
    if mag_filter and pos != 0:
        if len(hist_ms) < min_obs:
            pos = 0
        else:
            med_abs = float(np.median(np.abs(np.asarray(hist_ms, dtype=np.float64))))
            if abs(m_s) < med_abs:
                pos = 0
    return corr_prev, regime, pos


def evaluate_h2_cell(
    inputs: StudyInputs,
    root: str,
    rule: str,
    exit_min: int,
    *,
    lookback: int = H2_DEFAULT_LOOKBACK,
    min_obs: int = H2_DEFAULT_MIN_OBS,
    tick_mult: float = BASE_TICK_MULT,
    expanding: bool = False,
    mag_filter: bool = False,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Evaluate one H2 press-conference strategy cell (strictly causal, C3)."""
    bars = inputs.bars_by_root[root]
    rmap = inputs.rolls_by_root[root]
    dur = DURATION_BY_ROOT[root]
    pc_events = [e for e in inputs.events_sched if e.press_conference_et is not None]

    hist_ms: list[float] = []
    hist_rp60: list[float] = []
    rows: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for ev in pc_events:
        assert ev.press_conference_et is not None
        c_spec = select_contract(rmap, root, ev.date, ev.date)
        if c_spec is None:
            excluded.append({"date": ev.date.isoformat(), "root": root, "reason": "no_contract"})
            continue
        cid, csym = c_spec
        p_hm = ev.press_conference_et
        px_s10 = price_at_clock(bars, ev.date, cid, _shift_hm(ev.date, ev.statement_et, -10))
        px_p = price_at_clock(bars, ev.date, cid, p_hm)
        px_60 = price_at_clock(bars, ev.date, cid, _shift_hm(ev.date, p_hm, 60))
        px_exit = price_at_clock(bars, ev.date, cid, _shift_hm(ev.date, p_hm, exit_min))
        if px_s10 is None or px_p is None or px_60 is None or px_exit is None:
            excluded.append(
                {
                    "date": ev.date.isoformat(),
                    "root": root,
                    "contract": csym,
                    "reason": "missing_h2_bar",
                }
            )
            continue

        m_s = 1e4 * (px_p - px_s10) / px_s10
        r_p60 = 1e4 * (px_60 - px_p) / px_p
        r_exit = 1e4 * (px_exit - px_p) / px_p
        cost_pbps = round_trip_cost_pbps(
            root, px_p, inputs.tick_by_contract[(root, ev.date, cid)], tick_mult=tick_mult
        )
        corr_prev, regime, pos = _h2_regime_and_position(
            rule,
            m_s,
            hist_ms,
            hist_rp60,
            lookback=lookback,
            min_obs=min_obs,
            expanding=expanding,
            mag_filter=mag_filter,
        )
        traded = pos != 0
        gross = float(pos) * r_exit if traded else math.nan
        net = (gross - cost_pbps) if traded else math.nan
        rows.append(
            {
                "date": ev.date,
                "year": ev.date.year,
                "window": ev.window,
                "contract_id": cid,
                "contract_symbol": csym,
                "m_s_pbps": m_s,
                "r_p60_pbps": r_p60,
                "r_exit_pbps": r_exit,
                "corr_prev": corr_prev,
                "regime": regime,
                "pos": pos,
                "traded": traded,
                "gross_pbps": gross,
                "cost_pbps": cost_pbps if traded else math.nan,
                "net_pbps": net,
                "net_bp": (net / dur) if traded else math.nan,
            }
        )
        hist_ms.append(m_s)
        hist_rp60.append(r_p60)
    return pd.DataFrame(rows), excluded


def summarize_h2_trades(df: pd.DataFrame) -> dict[str, Any]:
    """Compute required H2 per-traded-press-conference statistics (C3)."""
    n_events = len(df)
    tr = df.loc[df["traded"]].copy()
    n_traded = len(tr)
    if n_traded == 0:
        return {
            "n_events": int(n_events),
            "n_traded": 0,
            "n_follow": 0,
            "n_fade": 0,
        }
    net = tr["net_pbps"].to_numpy(dtype=np.float64)
    gross = tr["gross_pbps"].to_numpy(dtype=np.float64)
    cost = tr["cost_pbps"].to_numpy(dtype=np.float64)
    net_bp = tr["net_bp"].to_numpy(dtype=np.float64)
    nw_t, nw_se, lag = newey_west_mean(net)
    g_t, _, _ = newey_west_mean(gross)
    sd = float(np.std(net, ddof=1)) if n_traded > 1 else math.nan
    sr_evt = float(np.mean(net)) / sd if (math.isfinite(sd) and sd > 0.0) else math.nan
    return {
        "n_events": int(n_events),
        "n_traded": int(n_traded),
        "mean_net_pbps": _clean_float(float(np.mean(net))),
        "mean_net_bp": _clean_float(float(np.mean(net_bp))),
        "median_net_pbps": _clean_float(float(np.median(net))),
        "nw_t": _clean_float(nw_t),
        "nw_se_pbps": _clean_float(nw_se),
        "nw_lag": int(lag),
        "hit_rate": _clean_float(float(np.mean(net > 0.0))),
        "mean_gross_pbps": _clean_float(float(np.mean(gross))),
        "gross_nw_t": _clean_float(g_t),
        "mean_cost_pbps": _clean_float(float(np.mean(cost))),
        "n_follow": int((tr["regime"] == 1).sum()),
        "n_fade": int((tr["regime"] == -1).sum()),
        "sharpe_per_event": _clean_float(sr_evt),
        "concentration": concentration_stats(net, tr["date"].tolist()),
    }


def compute_h2_correlations(primary_h2: pd.DataFrame) -> dict[str, Any]:
    """Pearson correlation of ``(m_S, r_P)`` by year and FRBSF WP 2025-30 subperiods."""
    by_year: dict[str, dict[str, Any]] = {}
    for yr, grp in primary_h2.groupby("year", sort=True):
        ms = grp["m_s_pbps"].to_numpy(dtype=np.float64)
        rp = grp["r_p60_pbps"].to_numpy(dtype=np.float64)
        corr = float(np.corrcoef(ms, rp)[0, 1]) if len(grp) >= 2 else math.nan
        by_year[str(int(yr))] = {
            "n_press_conferences": len(grp),
            "pearson_corr": _clean_float(corr),
        }

    subperiods: dict[str, dict[str, Any]] = {}
    masks = {
        "development_2011_04_to_2018_12": primary_h2["window"] == "development",
        "validation_2019_01_to_2022_12": primary_h2["window"] == "validation",
        "pre_liftoff_2011_04_to_2022_01": primary_h2["date"] <= dt.date(2022, 1, 31),
        "subperiod_2015_to_2019": (primary_h2["year"] >= 2015) & (primary_h2["year"] <= 2019),
        "post_liftoff_2022_03_to_2022_12": primary_h2["date"] >= dt.date(2022, 3, 1),
    }
    for label, mask in masks.items():
        grp = primary_h2.loc[mask]
        ms = grp["m_s_pbps"].to_numpy(dtype=np.float64)
        rp = grp["r_p60_pbps"].to_numpy(dtype=np.float64)
        corr = float(np.corrcoef(ms, rp)[0, 1]) if len(grp) >= 2 else math.nan
        subperiods[label] = {
            "n_press_conferences": len(grp),
            "pearson_corr": _clean_float(corr),
        }
    return {"by_year": by_year, "subperiods": subperiods}


def compute_h2_secondary(inputs: StudyInputs) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Evaluate all 47 pre-registered H2 development tests, Holm p-values, and DSR."""
    specs: list[tuple[str, str, int, int, int]] = []
    for root in H2_ROOTS:
        for rule in H2_RULES:
            for exit_min in H2_EXITS_MIN:
                specs.append((root, rule, exit_min, H2_DEFAULT_LOOKBACK, H2_DEFAULT_MIN_OBS))  # noqa: PERF401
    # Plus ZN P+60 regime with 4- and 12-meeting lookbacks
    specs.append(("ZN", "regime", 60, 4, 4))
    specs.append(("ZN", "regime", 60, 12, 6))
    assert len(specs) == 47

    cells: list[dict[str, Any]] = []
    raw_p: list[float] = []
    cell_returns: list[npt.NDArray[np.float64]] = []
    cell_srs: list[float] = []

    for root, rule, exit_min, lb, min_o in specs:
        panel, _ = evaluate_h2_cell(inputs, root, rule, exit_min, lookback=lb, min_obs=min_o)
        dev = panel.loc[panel["window"] == "development"]
        summ = summarize_h2_trades(dev)
        nw_t = summ.get("nw_t")
        p_one = float(stats.norm.sf(nw_t)) if isinstance(nw_t, float) else math.nan
        raw_p.append(p_one)
        tr = dev.loc[dev["traded"]]
        cell_returns.append(tr["net_pbps"].to_numpy(dtype=np.float64))
        sr_evt = summ.get("sharpe_per_event")
        cell_srs.append(float(sr_evt) if isinstance(sr_evt, float) else math.nan)
        cells.append(
            {
                "root": root,
                "rule": rule,
                "exit_min": exit_min,
                "lookback": lb if rule == "regime" else None,
                "min_obs": min_o if rule == "regime" else None,
                "n_events": summ["n_events"],
                "n_traded": summ["n_traded"],
                "mean_net_pbps": summ.get("mean_net_pbps"),
                "nw_t": nw_t,
                "hit_rate": summ.get("hit_rate"),
                "sharpe_per_event": summ.get("sharpe_per_event"),
                "p_value_one_sided": _clean_float(p_one),
            }
        )

    holm_p = holm_bonferroni(raw_p)
    for i, cell in enumerate(cells):
        cell["holm_p"] = _clean_float(holm_p[i])

    best_idx = int(np.nanargmax(np.asarray(cell_srs, dtype=np.float64)))
    dsr_best = deflated_sharpe_ratio(
        cell_returns[best_idx], cell_srs, n_trials=47, events_per_year=4.0
    )
    dsr_best["best_cell"] = {
        "root": cells[best_idx]["root"],
        "rule": cells[best_idx]["rule"],
        "exit_min": cells[best_idx]["exit_min"],
        "lookback": cells[best_idx]["lookback"],
        "mean_net_pbps": cells[best_idx]["mean_net_pbps"],
        "nw_t": cells[best_idx]["nw_t"],
        "holm_p": cells[best_idx]["holm_p"],
    }
    return cells, dsr_best


def evaluate_h2_kill_criteria(
    dev_summ: dict[str, Any],
    val_summ: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate H2 pre-registered kill criteria 1-3."""
    kc1_fail = dev_summ["mean_net_pbps"] <= 0.0
    kc2_fail = val_summ["mean_net_pbps"] <= 0.0
    passed_12 = not (kc1_fail or kc2_fail)
    return {
        "kc1_development": {
            "rule": "mean_net <= 0 -> reject",
            "verdict": "FAIL" if kc1_fail else "PASS",
            "evidence": {
                "n_traded": dev_summ["n_traded"],
                "mean_net_pbps": dev_summ["mean_net_pbps"],
                "nw_t": dev_summ["nw_t"],
            },
        },
        "kc2_validation": {
            "rule": "mean_net <= 0 -> reject",
            "verdict": "FAIL" if kc2_fail else "PASS",
            "evidence": {
                "n_traded": val_summ["n_traded"],
                "mean_net_pbps": val_summ["mean_net_pbps"],
                "nw_t": val_summ["nw_t"],
            },
        },
        "kc3_holdout": {
            "rule": "run only if KC1-KC2 pass",
            "verdict": "ELIGIBLE_NOT_RUN" if passed_12 else "BLOCKED_BY_KC2",
            "evidence": "KC2 fires in validation; holdout is not run.",
        },
        "overall_verdict": "PASS_ELIGIBLE_FOR_HOLDOUT" if passed_12 else "REJECT",
    }


def compute_exploratory_variants(inputs: StudyInputs) -> dict[str, Any]:
    """Clearly labelled EXPLORATORY variants (counted in ``n_variants_evaluated``)."""
    # EXPL-1: DV01-neutral 2s30s curve flattener (long UB, short ZT) over T-1..T+1
    ub_df, _ = evaluate_h1_single_root(inputs, "UB", -2, 1, "15:00")
    zt_df, _ = evaluate_h1_single_root(inputs, "ZT", -2, 1, "15:00")
    m_flattener = ub_df.merge(
        zt_df[["date", "gross_bp", "cost_bp", "net_bp"]],
        on="date",
        suffixes=("_ub", "_zt"),
    )
    m_flattener["gross_bp"] = m_flattener["gross_bp_ub"] - m_flattener["gross_bp_zt"]
    m_flattener["cost_bp"] = m_flattener["cost_bp_ub"] + m_flattener["cost_bp_zt"]
    m_flattener["net_bp"] = m_flattener["gross_bp"] - m_flattener["cost_bp"]
    # Express in ZN-duration-equivalent pbps so units are comparable to H1 primary
    m_flattener["gross_pbps"] = m_flattener["gross_bp"] * DURATION_BY_ROOT["ZN"]
    m_flattener["cost_pbps"] = m_flattener["cost_bp"] * DURATION_BY_ROOT["ZN"]
    m_flattener["net_pbps"] = m_flattener["net_bp"] * DURATION_BY_ROOT["ZN"]
    expl1 = {
        "label": "EXPLORATORY",
        "description": (
            "DV01-neutral 2s30s curve flattener (long UB, short ZT, equal DV01) on "
            "T-1..T+1, scaled to 10Y (ZN) duration equivalent."
        ),
        "development": summarize_h1_trades(m_flattener.loc[m_flattener["window"] == "development"]),
        "validation": summarize_h1_trades(m_flattener.loc[m_flattener["window"] == "validation"]),
    }

    # EXPL-2: Causal inverse-volatility scaled ZN T-1..T+1 (trailing 20d ZN daily std)
    zn_bars = inputs.bars_by_root["ZN"]
    zn_rolls = inputs.rolls_by_root["ZN"]
    zn_prim, _ = evaluate_h1_single_root(inputs, "ZN", -2, 1, "15:00")
    vol_rows: list[dict[str, Any]] = []
    for row in zn_prim.itertuples(index=False):
        idx_in = inputs.tday_idx[row.entry_date]
        if idx_in < TREND_LOOKBACK_DAYS:
            continue
        d_rets: list[float] = []
        ok = True
        for k in range(idx_in - TREND_LOOKBACK_DAYS, idx_in):
            d0, d1 = inputs.tdays[k], inputs.tdays[k + 1]
            r0, r1 = zn_rolls.get(d0), zn_rolls.get(d1)
            if r0 is None or r1 is None:
                ok = False
                break
            p0 = price_at_clock(zn_bars, d0, r1.front_id, "15:00")
            p1 = price_at_clock(zn_bars, d1, r1.front_id, "15:00")
            if p0 is None or p1 is None:
                p0 = price_at_clock(zn_bars, d0, r0.front_id, "15:00")
                p1 = price_at_clock(zn_bars, d1, r0.front_id, "15:00")
            if p0 is None or p1 is None:
                ok = False
                break
            d_rets.append(1e4 * (p1 - p0) / p0)
        if not ok:
            continue
        sig = float(np.std(np.asarray(d_rets, dtype=np.float64), ddof=1))
        w = min(2.0, max(0.5, VOL_SCALE_TARGET_DAILY_PBPS / sig)) if sig > 0.0 else 1.0
        vol_rows.append(
            {
                "date": row.date,
                "window": row.window,
                "gross_pbps": w * float(row.gross_pbps),
                "cost_pbps": w * float(row.cost_pbps),
                "net_pbps": w * float(row.net_pbps),
                "gross_bp": w * float(row.gross_bp),
                "net_bp": w * float(row.net_bp),
            }
        )
    vol_df = pd.DataFrame(vol_rows)
    expl2 = {
        "label": "EXPLORATORY",
        "description": (
            "Causal inverse-vol scaled ZN T-1..T+1: weight = clip(35 / sigma_20d_pbps, "
            "0.5, 2.0) using trailing 20 daily ZN returns ending at 15:00 on T-2."
        ),
        "development": summarize_h1_trades(vol_df.loc[vol_df["window"] == "development"]),
        "validation": summarize_h1_trades(vol_df.loc[vol_df["window"] == "validation"]),
    }

    # EXPL-3: H2 expanding-window correlation regime (all prior press conferences, min 6)
    h2_exp, _ = evaluate_h2_cell(inputs, "ZN", "regime", 60, expanding=True, min_obs=6)
    expl3 = {
        "label": "EXPLORATORY",
        "description": "H2 ZN P+60 regime using expanding-window correlation (min 6) vs rolling 8.",
        "development": summarize_h2_trades(h2_exp.loc[h2_exp["window"] == "development"]),
        "validation": summarize_h2_trades(h2_exp.loc[h2_exp["window"] == "validation"]),
    }

    # EXPL-4: H2 causal magnitude filter (|m_S| >= expanding median |m_S| of prior PCs)
    h2_mag, _ = evaluate_h2_cell(inputs, "ZN", "regime", 60, lookback=8, min_obs=6, mag_filter=True)
    expl4 = {
        "label": "EXPLORATORY",
        "description": (
            "H2 ZN P+60 regime traded only when |m_S| >= expanding median |m_S| of "
            "prior press conferences (causal)."
        ),
        "development": summarize_h2_trades(h2_mag.loc[h2_mag["window"] == "development"]),
        "validation": summarize_h2_trades(h2_mag.loc[h2_mag["window"] == "validation"]),
    }

    return {
        "EXPL_1_h1_2s30s_flattener": expl1,
        "EXPL_2_h1_causal_vol_scaled_zn": expl2,
        "EXPL_3_h2_expanding_corr_regime": expl3,
        "EXPL_4_h2_causal_mag_filter": expl4,
    }


def _corrupt_bar_index_from(bar_index: BarIndex, cutoff_ns: int) -> tuple[BarIndex, int]:
    """Return a copy of ``bar_index`` with every bar at ``ts >= cutoff_ns`` corrupted."""
    corrupted: BarIndex = {}
    n_corrupted = 0
    for key, (ts_arr, close_arr) in bar_index.items():
        pos = int(np.searchsorted(ts_arr, cutoff_ns, side="left"))
        if pos < len(ts_arr):
            new_c = close_arr.copy()
            new_c[pos:] = 999_999.0
            corrupted[key] = (ts_arr, new_c)
            n_corrupted += len(ts_arr) - pos
        else:
            corrupted[key] = (ts_arr, close_arr)
    return corrupted, n_corrupted


def _check_h1_causality(inputs: StudyInputs, primary_h1: pd.DataFrame) -> tuple[int, int]:
    """Corrupt every ZN/ZT bar from 15:00 on T-2 onward and verify H1 + H-F3 invariance."""
    zn_bars, zt_bars = inputs.bars_by_root["ZN"], inputs.bars_by_root["ZT"]
    zn_rolls, zt_rolls = inputs.rolls_by_root["ZN"], inputs.rolls_by_root["ZT"]
    dev_events = tuple(e for e in inputs.events_sched if e.window == "development")
    orig_zt_trend, _ = compute_zt_20d_trend(inputs, dev_events)
    bars_corrupted = 0
    checked = 0

    for row in primary_h1.itertuples(index=False):
        d_in: dt.date = row.entry_date
        d_out: dt.date = row.exit_date
        cutoff = _clock_ns(d_in, "15:00")
        c_spec = select_contract(zn_rolls, "ZN", d_in, d_out)
        assert c_spec is not None
        assert c_spec[0] == int(row.contract_id)
        orig_p = price_at_clock(zn_bars, d_in, c_spec[0], "15:00")
        assert orig_p is not None

        corr_zn, n_czn = _corrupt_bar_index_from(zn_bars, cutoff)
        bars_corrupted += n_czn
        new_p = price_at_clock(corr_zn, d_in, c_spec[0], "15:00")
        if new_p != orig_p:
            msg = f"H1 causal violation on {row.date}: {orig_p} != {new_p}"
            raise AssertionError(msg)

        if row.date in orig_zt_trend:
            corr_zt, n_czt = _corrupt_bar_index_from(zt_bars, cutoff)
            bars_corrupted += n_czt
            idx_in = inputs.tday_idx[d_in]
            rets: list[float] = []
            for k in range(idx_in - TREND_LOOKBACK_DAYS, idx_in):
                d0, d1 = inputs.tdays[k], inputs.tdays[k + 1]
                r0, r1 = zt_rolls[d0], zt_rolls[d1]
                p0 = price_at_clock(corr_zt, d0, r1.front_id, "15:00")
                p1 = price_at_clock(corr_zt, d1, r1.front_id, "15:00")
                if p0 is None or p1 is None:
                    p0 = price_at_clock(corr_zt, d0, r0.front_id, "15:00")
                    p1 = price_at_clock(corr_zt, d1, r0.front_id, "15:00")
                assert p0 is not None
                assert p1 is not None
                rets.append(1e4 * (p1 - p0) / p0)
            if float(np.sum(rets)) != orig_zt_trend[row.date]:
                msg = f"H-F3 causal violation on {row.date}"
                raise AssertionError(msg)
        checked += 1
    return checked, bars_corrupted


def _check_h2_causality(inputs: StudyInputs, primary_h2: pd.DataFrame) -> tuple[int, int]:
    """Corrupt every ZN bar from press-conference start P onward and verify H2 invariance."""
    zn_bars = inputs.bars_by_root["ZN"]
    zn_rolls = inputs.rolls_by_root["ZN"]
    pc_events = [e for e in inputs.events_sched if e.press_conference_et is not None]
    bars_corrupted = 0
    checked = 0

    for idx_ev, ev in enumerate(pc_events):
        assert ev.press_conference_et is not None
        orig_row = primary_h2.iloc[idx_ev]
        assert orig_row["date"] == ev.date
        corr_zn, n_c = _corrupt_bar_index_from(zn_bars, _clock_ns(ev.date, ev.press_conference_et))
        bars_corrupted += n_c

        hist_ms: list[float] = []
        hist_rp60: list[float] = []
        for past_ev in pc_events[:idx_ev]:
            assert past_ev.press_conference_et is not None
            pc_c = select_contract(zn_rolls, "ZN", past_ev.date, past_ev.date)
            assert pc_c is not None
            ps10 = price_at_clock(
                corr_zn, past_ev.date, pc_c[0], _shift_hm(past_ev.date, past_ev.statement_et, -10)
            )
            pp = price_at_clock(corr_zn, past_ev.date, pc_c[0], past_ev.press_conference_et)
            p60 = price_at_clock(
                corr_zn,
                past_ev.date,
                pc_c[0],
                _shift_hm(past_ev.date, past_ev.press_conference_et, 60),
            )
            assert ps10 is not None
            assert pp is not None
            assert p60 is not None
            hist_ms.append(1e4 * (pp - ps10) / ps10)
            hist_rp60.append(1e4 * (p60 - pp) / pp)

        curr_c = select_contract(zn_rolls, "ZN", ev.date, ev.date)
        assert curr_c is not None
        assert curr_c[0] == int(orig_row["contract_id"])
        p_s10_new = price_at_clock(
            corr_zn, ev.date, curr_c[0], _shift_hm(ev.date, ev.statement_et, -10)
        )
        p_p_new = price_at_clock(corr_zn, ev.date, curr_c[0], ev.press_conference_et)
        p_p_orig = price_at_clock(zn_bars, ev.date, curr_c[0], ev.press_conference_et)
        assert p_s10_new is not None
        assert p_p_new is not None
        assert p_p_orig is not None
        if p_p_new != p_p_orig:
            msg = f"H2 entry price causal violation on {ev.date}"
            raise AssertionError(msg)
        ms_new = 1e4 * (p_p_new - p_s10_new) / p_s10_new
        if ms_new != float(orig_row["m_s_pbps"]):
            msg = f"H2 m_S causal violation on {ev.date}"
            raise AssertionError(msg)
        _, reg_new, pos_new = _h2_regime_and_position(
            "regime",
            ms_new,
            hist_ms,
            hist_rp60,
            lookback=H2_DEFAULT_LOOKBACK,
            min_obs=H2_DEFAULT_MIN_OBS,
            expanding=False,
            mag_filter=False,
        )
        if reg_new != int(orig_row["regime"]) or pos_new != int(orig_row["pos"]):
            msg = f"H2 direction causal violation on {ev.date}"
            raise AssertionError(msg)
        checked += 1
    return checked, bars_corrupted


def run_causal_self_checks(
    inputs: StudyInputs,
    primary_h1: pd.DataFrame,
    primary_h2: pd.DataFrame,
) -> dict[str, Any]:
    """Corrupt every bar from each trade's entry minute onward; verify invariance."""
    h1_checked, h1_bars_corrupted = _check_h1_causality(inputs, primary_h1)
    h2_checked, h2_bars_corrupted = _check_h2_causality(inputs, primary_h2)
    return {
        "h1_causal_corruption_passed": True,
        "h1_events_checked": h1_checked,
        "h1_total_future_bars_corrupted": h1_bars_corrupted,
        "h2_causal_corruption_passed": True,
        "h2_press_conferences_checked": h2_checked,
        "h2_total_future_bars_corrupted": h2_bars_corrupted,
    }


def _plot_event_study_profile(decomposition: dict[str, Any], colors: dict[str, str]) -> str:
    """Plot Figure 1: average cumulative ZN return T-5..T+5 and daily decomposition."""
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.5, 4.4), gridspec_kw={"width_ratios": [1.35, 1.0]}
    )
    labels = {
        "development": "Development (2010-2018, n=69)",
        "validation": "Validation (2019-2022, n=31)",
    }
    ax1.axvspan(-1.5, 1.5, color="#e8f1fa", alpha=0.8, label="H1 earned days (T-1..T+1)")
    ax1.axhline(0.0, color="#444444", linewidth=0.8, linestyle="--")
    for w in ("development", "validation"):
        prof = decomposition[w]["profile_T_minus_5_to_T_plus_5"]
        xs = np.array([p["offset"] for p in prof], dtype=float)
        ys = np.array([p["cum_mean_gross_pbps"] for p in prof], dtype=float)
        ses = np.array([p["cum_nw_se_pbps"] for p in prof], dtype=float)
        ax1.plot(xs, ys, marker="o", linewidth=2.0, color=colors[w], label=labels[w])
        ax1.fill_between(xs, ys - ses, ys + ses, color=colors[w], alpha=0.14)
    ax1.set_xticks(range(-5, 6))
    ax1.set_xticklabels([f"T{k}" if k < 0 else ("T" if k == 0 else f"T+{k}") for k in range(-5, 6)])
    ax1.set_xlabel("Trading day relative to scheduled FOMC statement (T)")
    ax1.set_ylabel("Cumulative mean ZN gross return (price bps)")
    ax1.set_title("A. Average cumulative ZN return (T-5 to T+5, +/-1 NW SE)")
    ax1.legend(loc="upper left", frameon=True, fontsize=8.5)

    bar_labels = ["T-2", "T-1", "T pre\n(to S-10)", "T stmt\n(to 15:00)", "T+1", "T+2"]
    x_pos = np.arange(len(bar_labels))
    width = 0.36
    for idx_w, w in enumerate(("development", "validation")):
        d2 = decomposition[w]["days_T_minus_2_to_T_plus_2"]
        sp = decomposition[w]["statement_day_split"]
        vals = [
            d2["T-2"]["mean_gross_pbps"],
            d2["T-1"]["mean_gross_pbps"],
            sp["pre_statement_Tm1_1500_to_S_minus_10"]["mean_gross_pbps"],
            sp["statement_S_minus_10_to_T_1500"]["mean_gross_pbps"],
            d2["T+1"]["mean_gross_pbps"],
            d2["T+2"]["mean_gross_pbps"],
        ]
        shift = -width / 2 if idx_w == 0 else width / 2
        ax2.bar(x_pos + shift, vals, width=width, color=colors[w], alpha=0.85, label=w.capitalize())
    ax2.axhline(0.0, color="#444444", linewidth=0.8)
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(bar_labels, fontsize=8.0)
    ax2.set_ylabel("Mean ZN gross return (price bps)")
    ax2.set_title("B. Daily & statement-day decomposition")
    ax2.legend(loc="upper right", frameon=True, fontsize=8.5)
    fig.tight_layout()
    fig1_path = OUT_DIR / "fig1_event_study_profile.png"
    fig.savefig(fig1_path, dpi=160)
    plt.close(fig)
    return fig1_path.name


def _plot_cumulative_pnl(
    primary_h1: pd.DataFrame,
    primary_h2: pd.DataFrame,
    colors: dict[str, str],
) -> str:
    """Plot Figure 2: cumulative net P&L by window for H1 and H2 (restarted at 0)."""
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 6.4), sharey="row")
    for col_i, w in enumerate(("development", "validation")):
        sub1 = primary_h1.loc[primary_h1["window"] == w].sort_values("date")
        ax_top = axes[0, col_i]
        dates1 = pd.to_datetime(sub1["date"])
        net1 = sub1["net_pbps"].to_numpy(dtype=np.float64)
        ax_top.axhline(0.0, color="#444444", linewidth=0.8, linestyle="--")
        ax_top.plot(dates1, np.cumsum(net1), color=colors[w], linewidth=2.0, label="All meetings")
        ax_top.plot(
            dates1,
            np.cumsum(np.where(~sub1["month_end_overlap"], net1, 0.0)),
            color="#2e8b57",
            linewidth=1.4,
            linestyle="-.",
            label="Non-EOM only",
        )
        ax_top.plot(
            dates1,
            np.cumsum(np.where(sub1["month_end_overlap"], net1, 0.0)),
            color="#d9822b",
            linewidth=1.4,
            linestyle=":",
            label="EOM overlap",
        )
        ax_top.set_title(f"H1 ZN cumulative net P&L - {w.capitalize()} (n={len(sub1)})")
        if col_i == 0:
            ax_top.set_ylabel("Cumulative net P&L (price bps)")
            ax_top.legend(loc="upper right", frameon=True, fontsize=8)
        else:
            ax_top.legend(loc="upper left", frameon=True, fontsize=8)
        ax_top.xaxis.set_major_locator(mdates.YearLocator())
        ax_top.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

        sub2 = primary_h2.loc[(primary_h2["window"] == w) & primary_h2["traded"]].sort_values(
            "date"
        )
        ax_bot = axes[1, col_i]
        cum2 = np.cumsum(sub2["net_pbps"].to_numpy(dtype=np.float64))
        ax_bot.axhline(0.0, color="#444444", linewidth=0.8, linestyle="--")
        ax_bot.plot(
            pd.to_datetime(sub2["date"]), cum2, color=colors[w], linewidth=2.0, marker="o", ms=3.5
        )
        fades = sub2.loc[sub2["regime"] == -1]
        if len(fades) > 0:
            ax_bot.scatter(
                pd.to_datetime(fades["date"]),
                cum2[sub2["regime"].to_numpy() == -1],
                color="#000000",
                zorder=5,
                s=22,
                label="Fade regime trade",
            )
            ax_bot.legend(loc="lower left", frameon=True, fontsize=8)
        ax_bot.set_title(
            f"H2 ZN press-conf cumulative net P&L - {w.capitalize()} (traded={len(sub2)})"
        )
        if col_i == 0:
            ax_bot.set_ylabel("Cumulative net P&L (price bps)")
        ax_bot.xaxis.set_major_locator(mdates.YearLocator())
        ax_bot.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    fig.tight_layout()
    fig2_path = OUT_DIR / "fig2_cumulative_pnl.png"
    fig.savefig(fig2_path, dpi=160)
    plt.close(fig)
    return fig2_path.name


def make_figures(
    decomposition: dict[str, Any],
    primary_h1: pd.DataFrame,
    primary_h2: pd.DataFrame,
) -> list[str]:
    """Generate the two explanatory figures (event-study profile and cumulative net P&L)."""
    plt.rcParams.update(
        {
            "font.size": 9.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
        }
    )
    colors = {"development": "#1f4e79", "validation": "#c0504d"}
    return [
        _plot_event_study_profile(decomposition, colors),
        _plot_cumulative_pnl(primary_h1, primary_h2, colors),
    ]


def main() -> int:
    """Run the complete FOMC-1 study and write ``results.json`` and PNG figures."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inputs = load_study_inputs()

    # H1 Primary (ZN, 15:00 T-2 to 15:00 T+1)
    primary_h1, h1_primary_excl = evaluate_h1_single_root(inputs, "ZN", -2, 1, "15:00")
    h1_dev_df = primary_h1.loc[primary_h1["window"] == "development"].copy()
    h1_val_df = primary_h1.loc[primary_h1["window"] == "validation"].copy()
    h1_dev_summ = summarize_h1_trades(h1_dev_df)
    h1_val_summ = summarize_h1_trades(h1_val_df)

    # Month-end overlap breakdown
    overlap_out: dict[str, Any] = {}
    for w_name, sub_df in (("development", h1_dev_df), ("validation", h1_val_df)):
        ov = sub_df.loc[sub_df["month_end_overlap"]]
        nov = sub_df.loc[~sub_df["month_end_overlap"]]
        ov_s = summarize_h1_trades(ov)
        nov_s = summarize_h1_trades(nov)
        overlap_out[w_name] = {
            "overlapping": {
                "n": ov_s["n_events"],
                "mean_net_pbps": ov_s["mean_net_pbps"],
                "mean_net_bp": ov_s["mean_net_bp"],
                "nw_t": ov_s["nw_t"],
                "mean_gross_pbps": ov_s["mean_gross_pbps"],
                "hit_rate": ov_s["hit_rate"],
                "median_net_pbps": ov_s["median_net_pbps"],
            },
            "non_overlapping": {
                "n": nov_s["n_events"],
                "mean_net_pbps": nov_s["mean_net_pbps"],
                "mean_net_bp": nov_s["mean_net_bp"],
                "nw_t": nov_s["nw_t"],
                "mean_gross_pbps": nov_s["mean_gross_pbps"],
                "hit_rate": nov_s["hit_rate"],
                "median_net_pbps": nov_s["median_net_pbps"],
            },
        }

    h1_decomp = compute_h1_decomposition(inputs)
    h1_placebo, placebo_missing = compute_h1_placebo(inputs)
    h1_secondary, h1_conditioners, h1_dsr_best, hf3_excl = compute_h1_secondary_and_conditioners(
        inputs, h1_dev_df
    )
    h1_robustness = compute_h1_robustness(inputs, primary_h1)
    h1_kc = evaluate_h1_kill_criteria(
        h1_dev_summ, h1_val_summ, h1_placebo, overlap_out["development"]
    )

    # H2 Primary (ZN, P to P+60, trailing 8-meeting regime, min 6)
    primary_h2, h2_primary_excl = evaluate_h2_cell(
        inputs, "ZN", "regime", 60, lookback=H2_DEFAULT_LOOKBACK, min_obs=H2_DEFAULT_MIN_OBS
    )
    h2_dev_df = primary_h2.loc[primary_h2["window"] == "development"].copy()
    h2_val_df = primary_h2.loc[primary_h2["window"] == "validation"].copy()
    h2_dev_summ = summarize_h2_trades(h2_dev_df)
    h2_val_summ = summarize_h2_trades(h2_val_df)
    h2_corrs = compute_h2_correlations(primary_h2)
    h2_secondary, h2_dsr_best = compute_h2_secondary(inputs)
    h2_kc = evaluate_h2_kill_criteria(h2_dev_summ, h2_val_summ)

    # H2 unconditional follow and fade diagnostics (both windows)
    h2_uncond: dict[str, Any] = {}
    for rule_name in ("always_follow", "always_fade"):
        u_df, _ = evaluate_h2_cell(inputs, "ZN", rule_name, 60)
        h2_uncond[rule_name] = {
            w: summarize_h2_trades(u_df.loc[u_df["window"] == w])
            for w in ("development", "validation")
        }

    # Exploratory variants
    exploratory = compute_exploratory_variants(inputs)

    # Mandatory causal self-checks
    self_checks = run_causal_self_checks(inputs, primary_h1, primary_h2)

    # Figures
    fig_names = make_figures(h1_decomp, primary_h1, primary_h2)

    # Build complete excluded events audit (no raw prices)
    excluded_events: dict[str, Any] = {
        "unscheduled_fomc_events_excluded_from_all_trades": [
            {
                "date": e.date.isoformat(),
                "window": e.window,
                "statement_et": e.statement_et,
                "press_conference_et": e.press_conference_et,
                "reason": "unscheduled_action_not_known_in_advance",
            }
            for e in inputs.events_unsched
        ],
        "h1_primary_scheduled_excluded": h1_primary_excl,
        "h2_primary_scheduled_excluded": h2_primary_excl,
        "h2_warmup_press_conferences_not_traded": [
            {
                "date": row.date.isoformat(),
                "window": row.window,
                "reason": f"warmup_fewer_than_{H2_DEFAULT_MIN_OBS}_prior_press_conferences",
            }
            for row in primary_h2.loc[~primary_h2["traded"]].itertuples(index=False)
        ],
        "h1_hf3_zt_trend_excluded": hf3_excl,
        "h1_placebo_missing_3d_holds": placebo_missing,
    }

    n_variants_breakdown = {
        "h1_secondary_family": len(h1_secondary) + len(h1_conditioners),  # 35 + 4 = 39
        "h2_secondary_family": len(h2_secondary),  # 47
        "exploratory_variants": len(exploratory),  # 4
    }
    n_variants_total = sum(n_variants_breakdown.values())

    results: dict[str, Any] = {
        "study": "FOMC-1",
        "researcher": "gemini",
        "extract_span": inputs.manifest["span"],
        "windows": {k: [v[0].isoformat(), v[1].isoformat()] for k, v in inputs.windows.items()},
        "h1": {
            "primary": {
                "development": h1_dev_summ,
                "validation": h1_val_summ,
            },
            "decomposition": h1_decomp,
            "placebo": h1_placebo,
            "month_end_overlap": overlap_out,
            "secondary": h1_secondary,
            "conditioners": h1_conditioners,
            "robustness": h1_robustness,
            "kill_criteria": h1_kc,
            "deflated_sharpe_best": h1_dsr_best,
        },
        "h2": {
            "primary": {
                "development": h2_dev_summ,
                "validation": h2_val_summ,
            },
            "unconditional_diagnostics": h2_uncond,
            "correlation_by_year": h2_corrs["by_year"],
            "correlation_subperiods": h2_corrs["subperiods"],
            "secondary": h2_secondary,
            "deflated_sharpe_best": h2_dsr_best,
            "kill_criteria": h2_kc,
        },
        "exploratory": exploratory,
        "n_variants_evaluated": n_variants_total,
        "n_variants_breakdown": n_variants_breakdown,
        "excluded_events": excluded_events,
        "self_checks": self_checks,
        "data_audit": inputs.data_audit,
        "figures": fig_names,
    }

    out_path = OUT_DIR / "results.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    LOG.info(
        "Wrote %s | H1 dev=%.2f (t=%.3f) val=%.2f (t=%.3f) | "
        "H2 dev=%.2f (t=%.3f) val=%.2f (t=%.3f)",
        out_path.name,
        h1_dev_summ["mean_net_pbps"],
        h1_dev_summ["nw_t"],
        h1_val_summ["mean_net_pbps"],
        h1_val_summ["nw_t"],
        h2_dev_summ["mean_net_pbps"],
        h2_dev_summ["nw_t"],
        h2_val_summ["mean_net_pbps"],
        h2_val_summ["nw_t"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
