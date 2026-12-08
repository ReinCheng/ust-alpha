"""Independent L0 batch 18b & 18c screen for CRES-1 (H1b futures-bracket & H1c cash-hedge).

Implements from scratch (blind to ``src/ustalpha/cashrv/`` and ``research/signals/L0/codex/``):
- Hard development-window data seal (``2018-01-02 .. 2020-12-31``; zero 2021+ rows read).
- D0 data hygiene checks (snapshot_time_profile for 2018 OTR & 2018-2020 off-the-run buckets,
  11:30 stale-quote share, cross-source EOD/BUY spikes and yield_outliers).
- C0 engine checks (item 1 per-bucket CTD-nearest cash-vs-future correlation/slope; item 4
  random-bond placebo with daily floored NW t, exact cost reconciliation, and 4-year holdout MDE).
- Causal universe (13:00 ET), OTR + when-issued + 1st OFR exclusion, 11:30 stale-quote filter,
  SIFMA early-close calendar, and bond-market business-day settlement.
- GSW-style NSS discount function fit directly to dirty buy_px with 1/(mod_dur)^2 weights
  renormalized equally across the six hedge buckets and ``tau2 >= 2 * tau1``.
- 18b H1 (``CRES-1/H1b/long10``): two-future duration-bracketing hedge with desk-v1 fitted-range
  guard and single-future fallback.
- 18c H1 (``CRES-1/H1c/cashhedge10``): two-cash fair-bond duration-bracketing hedge with SOMA
  securities-lending specials above 5 bp on short cash legs.
- Five pre-registered development gates (floored SE, regime splits, gross/RT, +1d delay + day-1
  share guard, and off-the-run / March-April 2020 cost stress) plus gross-DV01-capped book.
"""

import argparse
import csv
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

import matplotlib as mpl
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pandas.tseries.holiday import GoodFriday

from ustalpha.config import DATA_DIR
from ustalpha.data import cash, funding, store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import GSW_PATH
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series

mpl.use("Agg")
import matplotlib.pyplot as plt

type FloatArray = NDArray[np.float64]
type IntArray = NDArray[np.int64]

DEV_START: Final = date(2018, 1, 2)
DEV_END: Final = date(2020, 12, 31)
SEAL_START: Final = date(2021, 1, 1)
SOFR_EFFECTIVE_START: Final = date(2018, 4, 2)
MAR_APR_2020_START: Final = date(2020, 3, 1)
MAR_APR_2020_END: Final = date(2020, 4, 30)

RUN_ID: Final = "gemini-r1-20261208"
COST_ID: Final = "desk-v1"
CANDIDATE_PLACEBO: Final = "ENG-1/C0/placebo"
CANDIDATE_H1B: Final = "CRES-1/H1b/long10"
CANDIDATE_H1C: Final = "CRES-1/H1c/cashhedge10"

DECISION_DV01_K: Final = 3.0
USD_PER_BP_UNIT: Final = 3000.0
DAYS_PER_YEAR: Final = 365.25
FINANCING_BASIS: Final = 360.0
TRADING_DAYS_PER_YEAR: Final = 252.0
HOLDOUT_YEARS: Final = 4.0

MIN_MATURITY_YEARS: Final = 1.5
MAX_MATURITY_YEARS: Final = 30.0
TAU1_GRID: Final = (0.5, 1.0, 2.0, 3.0, 5.0)
TAU2_GRID: Final = (5.0, 8.0, 12.0, 20.0)
TAU_PAIRS: Final[tuple[tuple[float, float], ...]] = tuple(
    (t1, t2) for t1 in TAU1_GRID for t2 in TAU2_GRID if t2 >= 2.0 * t1
)

LOOKBACK_DAYS: Final = 60
MIN_LOOKBACK_DAYS: Final = 40
HOLD_SESSIONS: Final = 10
S_THRESHOLD: Final = 2.0
FAIR_S_LIMIT: Final = 1.0
CASH_HEDGE_MAX_MAT_GAP: Final = 3.0
SPIKE_LIMIT_BP: Final = 10.0
EXIT_SPIKE_MAX_DELAY: Final = 3
STALE_FUT_MOVE_BP: Final = 2.0
SOMA_FEE_FLOOR_BP: Final = 5.0
CAPPED_MAX_OPEN_PER_BUCKET: Final = 6
PLACEBO_SEED: Final = 20261208
DECAY_MAX_HORIZON: Final = 20

HEDGE_BUCKETS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
HEDGE_BOUNDS: Final[tuple[tuple[float, float, str], ...]] = (
    (1.5, 3.5, "ZT"),
    (3.5, 6.5, "ZF"),
    (6.5, 8.5, "ZN"),
    (8.5, 12.0, "TN"),
    (12.0, 22.0, "ZB"),
    (22.0, 30.0, "UB"),
)
CTD_GRADE_MONTHS: Final[dict[str, tuple[int, int]]] = {
    "ZT": (21, 24),
    "ZF": (50, 63),
    "ZN": (78, 96),
    "TN": (113, 120),
    "ZB": (180, 300),
    "UB": (300, 360),
}
CASH_COST_BUCKETS: Final[tuple[tuple[float, str], ...]] = (
    (2.0, "UST2YR"),
    (3.0, "UST3YR"),
    (5.0, "UST5YR"),
    (7.0, "UST7YR"),
    (10.0, "UST10YR"),
    (20.0, "UST20YR"),
    (30.0, "UST30YR"),
)
OTR_TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
GSW_PAR_COLUMNS: Final = tuple(f"SVENPY{year:02d}" for year in range(1, 31))
OUT_DIR: Final = Path(__file__).resolve().parent

# SIFMA US bond-market 14:00 ET early-close dates (cash closes before 15:30 ET) in 2018-2020:
# Maundy Thursday, Friday before Memorial Day, pre-Independence-Day weekday, Black Friday,
# Christmas Eve, New Year's Eve. Deterministic calendar known in advance.
SIFMA_EARLY_CLOSE_DATES: Final[frozenset[date]] = frozenset(
    {
        # 2018
        date(2018, 3, 29),
        date(2018, 5, 25),
        date(2018, 7, 3),
        date(2018, 11, 23),
        date(2018, 12, 24),
        date(2018, 12, 31),
        # 2019
        date(2019, 4, 18),
        date(2019, 5, 24),
        date(2019, 7, 3),
        date(2019, 11, 29),
        date(2019, 12, 24),
        date(2019, 12, 31),
        # 2020
        date(2020, 4, 9),
        date(2020, 5, 22),
        date(2020, 7, 2),
        date(2020, 11, 27),
        date(2020, 12, 24),
        date(2020, 12, 31),
    }
)

_FRONT_WINDOW_SQL: Final = """
SELECT session_date,
       arg_max(instrument_id, ts) AS instrument_id,
       arg_max(symbol, ts) AS symbol,
       arg_max(close, ts) AS mark_px,
       max(ts) AS mark_ts,
       count(DISTINCT instrument_id) AS n_contracts
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1
  AND session_date BETWEEN $d0 AND $d1
  AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
  AND hour(timezone('America/New_York', ts)) = $hr
  AND minute(timezone('America/New_York', ts)) <= 29
GROUP BY session_date
ORDER BY session_date
"""

_ALL_WINDOW_SQL: Final = """
SELECT session_date,
       instrument_id,
       arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1
  AND session_date BETWEEN $d0 AND $d1
  AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
  AND hour(timezone('America/New_York', ts_event)) = $hr
  AND minute(timezone('America/New_York', ts_event)) <= 29
GROUP BY session_date, instrument_id
"""

_FUTURES_1M_SQL: Final = """
SELECT ts, instrument_id, close
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1
  AND session_date BETWEEN $d0 AND $d1
ORDER BY ts
"""


# ---------------------------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class NSSPriceFit:
    """Best GSW-style dirty-price NSS fit for one survey date."""

    tau1: float
    tau2: float
    beta: tuple[float, float, float, float]
    weighted_sse: float
    rmse_bp: float
    n_bonds: int


@dataclass(frozen=True, slots=True, kw_only=True)
class HedgeLegSpec:
    """One hedge leg (futures root or cash CUSIP) with DV01 weight."""

    instrument: str  # futures root (18b) or cash CUSIP (18c)
    cost_bucket: str  # futures root (18b) or cash cost bucket UST*YR (18c)
    weight: float  # share of B's 3k DV01 (weights sum to 1.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeIntent:
    """Causal 13:00 ET trade intent (invariant to entry-day and future eod_px)."""

    decision_idx: int
    entry_idx: int
    sched_exit_idx: int
    cusip: str
    hedge_bucket: str
    cash_bucket: str
    entry_s: float
    entry_r_bp: float
    entry_rem_years: float
    entry_mod_dur_buy: float
    hedge_kind: str  # "futures" or "cash"
    hedge_legs: tuple[HedgeLegSpec, ...]
    used_fallback: bool
    fallback_reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class BondDayQuote:
    """Precomputed EOD and BUY valuation state for one (day_idx, cusip)."""

    settle_date: date
    coupon_pct: float
    clean_eod_px: float
    accrued_100: float
    dirty_eod_px: float
    n_coupons_rem: int
    eod_dv01_100: float
    eod_mod_dur: float
    rem_years_dec: float
    eod_buy_diff_bp: float
    is_spike: bool
    survey_half_spread_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeResult:
    """Complete trade-level P&L, carry, hedge, specials, and cost accounting (bp)."""

    decision_date: date
    entry_date: date
    sched_exit_date: date
    exit_date: date
    exit_delay_sessions: int
    cusip: str
    hedge_bucket: str
    cash_bucket: str
    hedge_kind: str
    n_hedge_legs: int
    used_fallback: bool
    fallback_reason: str
    entry_s: float
    entry_r_bp: float
    entry_rem_years: float
    entry_dv01_100: float
    cash_gross_bp: float
    hedge_gross_bp: float
    specials_bp: float
    had_special_short: bool
    gross_bp: float
    session1_gross_bp: float
    rt_bp: float
    roll_cost_bp: float
    cost_bp: float
    stress_cost_bp: float
    net_bp: float
    stress_net_bp: float
    n_rolls: int
    financed_days: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SimulationResult:
    """Reconciled daily MTM series and trade ledger."""

    daily: pd.DataFrame
    trades: pd.DataFrame
    skipped_entry_spike: int
    reconcile_gross_err_bp: float
    reconcile_cost_err_bp: float
    reconcile_net_err_bp: float
    reconcile_stress_net_err_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class FlooredTStats:
    """Daily mean with SE = max(iid, NW lag 10, NW lag 21)."""

    n_days: int
    mean_bp: float
    sd_bp: float
    se_iid_bp: float
    se_nw10_bp: float
    se_nw21_bp: float
    se_floor_bp: float
    t_floored: float
    t_nw10: float
    t_nw21: float
    sharpe_annual: float


@dataclass(frozen=True, slots=True, kw_only=True)
class GateEvaluation:
    """The five pre-registered 18b/18c development gates."""

    gate1_net_t_ge_2: bool
    gate2_regime: bool
    gate3_gross_ge_3x_rt: bool
    gate4_delay_and_day1: bool
    gate5_cost_stress_pos: bool
    passed_all: bool
    t_net_floored: float
    capped_t_net_floored: float
    net_2018_2019_bp: float
    net_2020_bp: float
    net_ex_mar_apr_2020_bp: float
    gross_over_rt: float
    gross_over_total_cost: float
    delay1_gross_trade_bp: float
    delay1_gross_daily_bp: float
    session1_gross_share: float
    stress_mean_daily_net_bp: float
    stress_mean_trade_net_bp: float


# ---------------------------------------------------------------------------------------------
# Guards, bond-market calendar, and bucket mappings
# ---------------------------------------------------------------------------------------------


def assert_dev_date(day: date, label: str = "date") -> None:
    """Raise ``ValueError`` if ``day`` is on or after 2021-01-01."""
    if day >= SEAL_START:
        msg = f"{label} {day.isoformat()} is >= {SEAL_START.isoformat()} (outside dev window)"
        raise ValueError(msg)


def build_bond_next_business_day_map(start: date, end: date) -> dict[date, date]:
    """Map each date in ``[start, end]`` to the next federal-minus-Good-Friday business day.

    Uses the exact bond-market holiday calendar audited in ``research/data_reports/fedinvest.md``
    (``FEDERAL_BUSINESS_DAY`` minus ``GoodFriday``). Pure calendar math; reads zero market data.
    """
    pad_end = end + timedelta(days=14)
    fed_days = pd.date_range(start, pad_end, freq=funding.FEDERAL_BUSINESS_DAY)
    good_fridays = pd.DatetimeIndex(GoodFriday.dates(start, pad_end))
    bdays = [ts.date() for ts in fed_days.difference(good_fridays)]
    out: dict[date, date] = {}
    ptr = 0
    cur = start
    while cur <= end:
        while ptr < len(bdays) and bdays[ptr] <= cur:
            ptr += 1
        if ptr >= len(bdays):
            msg = f"bond business-day calendar exhausted at {cur.isoformat()}"
            raise ValueError(msg)
        out[cur] = bdays[ptr]
        cur += timedelta(days=1)
    return out


def is_early_close(day: date) -> bool:
    """True on SIFMA cash early-close days (cash closes before 15:30 ET)."""
    return day in SIFMA_EARLY_CLOSE_DATES


def hedge_bucket_for_maturity(rem_years: float) -> str:
    """Map remaining maturity (years) to its CME futures hedge bucket."""
    if not math.isfinite(rem_years) or not (MIN_MATURITY_YEARS <= rem_years <= MAX_MATURITY_YEARS):
        msg = f"remaining maturity {rem_years} outside [{MIN_MATURITY_YEARS}, {MAX_MATURITY_YEARS}]"
        raise ValueError(msg)
    for lo, hi, root in HEDGE_BOUNDS:
        if (root == "UB" and lo <= rem_years <= hi) or (lo <= rem_years < hi):
            return root
    msg = f"unmapped remaining maturity {rem_years}"
    raise ValueError(msg)


def cash_cost_bucket_for_maturity(rem_years: float) -> str:
    """Map remaining maturity (years) to nearest desk cash bucket (ties break longer)."""
    if not math.isfinite(rem_years) or rem_years <= 0:
        msg = f"remaining maturity must be positive, got {rem_years}"
        raise ValueError(msg)
    best_name = CASH_COST_BUCKETS[0][1]
    best_dist = float("inf")
    for tenor, name in CASH_COST_BUCKETS:
        dist = abs(rem_years - tenor)
        if dist <= best_dist + 1e-12:
            best_dist = dist
            best_name = name
    return best_name


def in_mar_apr_2020(day: date) -> bool:
    """True when ``day`` falls in March-April 2020 (2020-03-01 .. 2020-04-30)."""
    return MAR_APR_2020_START <= day <= MAR_APR_2020_END


# ---------------------------------------------------------------------------------------------
# Bond math: accrued, coupons, cash-flow schedule, DV01, modified duration, financing
# ---------------------------------------------------------------------------------------------


def accrued_and_coupons_remaining(
    settle: NDArray[np.datetime64],
    maturity: NDArray[np.datetime64],
    coupon_pct: FloatArray,
) -> tuple[FloatArray, IntArray]:
    """Accrued interest per 100 par and semiannual coupons remaining at ``settle``."""
    prev_cpn, next_cpn, n_rem = cash.coupon_period(settle, maturity)
    period_days = (next_cpn - prev_cpn).astype(np.float64)
    elapsed_days = (settle.astype("datetime64[D]") - prev_cpn).astype(np.float64)
    accrued = (coupon_pct / 2.0) * (elapsed_days / period_days)
    return np.asarray(accrued, dtype=np.float64), np.asarray(n_rem, dtype=np.int64)


def cash_dv01_and_mod_dur(
    yield_pct: FloatArray,
    coupon_pct: FloatArray,
    maturity: NDArray[np.datetime64],
    settle: NDArray[np.datetime64],
    dirty_px: FloatArray,
    *,
    bump_pct: float = 0.01,
) -> tuple[FloatArray, FloatArray]:
    """Central 1-bp numerical DV01 per 100 par and modified duration (years).

    ``DV01_100 = (dirty(y - 1bp) - dirty(y + 1bp)) / 2`` equals ``(clean(y - 1bp) - clean(y + 1bp))
    / 2`` because accrued interest does not depend on yield. Modified duration is
    ``10_000 * DV01_100 / dirty_px``.
    """
    px_down = cash.price_from_yield(yield_pct - bump_pct, coupon_pct, maturity, settle)
    px_up = cash.price_from_yield(yield_pct + bump_pct, coupon_pct, maturity, settle)
    dv01 = np.asarray((px_down - px_up) / (2.0 * bump_pct * 100.0), dtype=np.float64)
    mod_dur = np.asarray(10_000.0 * dv01 / dirty_px, dtype=np.float64)
    return dv01, mod_dur


def _month_end_day(year: int, month: int) -> int:
    """Last calendar day of ``(year, month)``."""
    nxt = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return (nxt - timedelta(days=1)).day


def _semiannual_coupon_dates_after(settle_d: date, mat_d: date) -> list[date]:
    """Semiannual coupon payment dates strictly after ``settle_d`` up to ``mat_d``."""
    is_eom = mat_d.day == _month_end_day(mat_d.year, mat_d.month)
    mat_idx = mat_d.year * 12 + (mat_d.month - 1)
    dates_rev: list[date] = []
    step = 0
    while True:
        m_idx = mat_idx - 6 * step
        yr, mo0 = divmod(m_idx, 12)
        mo = mo0 + 1
        last = _month_end_day(yr, mo)
        day = last if is_eom else min(mat_d.day, last)
        cpn_d = date(yr, mo, day)
        if cpn_d <= settle_d:
            break
        dates_rev.append(cpn_d)
        step += 1
    dates_rev.reverse()
    return dates_rev


def build_cashflow_schedule(
    settle_d: date,
    maturities: Sequence[date],
    coupons_pct: Sequence[float],
) -> tuple[IntArray, FloatArray, FloatArray]:
    """Flatten all semiannual cash flows for one day's bond cross-section.

    Returns:
        ``(bond_idx, t_years, cf_per_100)`` where ``t_years = (cf_date - settle_d).days / 365.25``.
    """
    b_idx: list[int] = []
    t_vals: list[float] = []
    cf_vals: list[float] = []
    for i, (mat_d, cpn) in enumerate(zip(maturities, coupons_pct, strict=True)):
        pay_dates = _semiannual_coupon_dates_after(settle_d, mat_d)
        half_c = cpn / 2.0
        n_cf = len(pay_dates)
        for k, pay_d in enumerate(pay_dates):
            b_idx.append(i)
            t_vals.append((pay_d - settle_d).days / DAYS_PER_YEAR)
            cf_vals.append(half_c + (100.0 if k == n_cf - 1 else 0.0))
    return (
        np.asarray(b_idx, dtype=np.int64),
        np.asarray(t_vals, dtype=np.float64),
        np.asarray(cf_vals, dtype=np.float64),
    )


# ---------------------------------------------------------------------------------------------
# GSW-style NSS discount function fit to dirty prices and causal surprise
# ---------------------------------------------------------------------------------------------


def nss_design_matrix(times: FloatArray, tau1: float, tau2: float) -> FloatArray:
    """NSS continuous zero-yield basis ``[1, L1(t; tau1), L2(t; tau1), L2(t; tau2)]``."""
    t = np.asarray(times, dtype=np.float64)
    if (t <= 0).any() or not np.isfinite(t).all():
        msg = "NSS times must be strictly positive and finite"
        raise ValueError(msg)
    x1 = t / tau1
    x2 = t / tau2
    e1 = np.exp(-x1)
    e2 = np.exp(-x2)
    l1_1 = -np.expm1(-x1) / x1
    l2_1 = l1_1 - e1
    l1_2 = -np.expm1(-x2) / x2
    l2_2 = l1_2 - e2
    return np.column_stack([np.ones_like(t), l1_1, l2_1, l2_2])


def compute_equal_bucket_weights(
    mod_dur: FloatArray,
    buckets: Sequence[str],
) -> FloatArray:
    """Compute ``1 / mod_dur^2`` weights renormalized so each active hedge bucket has equal mass."""
    d = np.asarray(mod_dur, dtype=np.float64)
    raw = 1.0 / (d * d)
    b_arr = np.asarray(buckets, dtype=object)
    active = sorted(set(buckets))
    w = np.zeros_like(raw)
    n_buckets = len(active)
    for b in active:
        mask = b_arr == b
        total = float(raw[mask].sum())
        if total <= 0.0 or not math.isfinite(total):
            msg = f"invalid bucket weight sum for {b}"
            raise ValueError(msg)
        w[mask] = raw[mask] / (total * n_buckets)
    return w


def _eval_dirty_prices_and_jacobian(
    beta: FloatArray,
    *,
    x_cf: FloatArray,
    t_cf: FloatArray,
    cf_amt: FloatArray,
    bond_idx: IntArray,
    n_bonds: int,
) -> tuple[FloatArray, FloatArray]:
    """Evaluate model dirty prices and exact 4-column analytical Jacobian wrt ``beta``."""
    z = np.clip(x_cf @ beta, -0.5, 1.0)
    disc = np.exp(-t_cf * z)
    pv = cf_amt * disc
    p_hat = np.bincount(bond_idx, weights=pv, minlength=n_bonds).astype(np.float64)
    neg_pv_t = -(pv * t_cf)
    jac = np.empty((n_bonds, 4), dtype=np.float64)
    for j in range(4):
        jac[:, j] = np.bincount(bond_idx, weights=neg_pv_t * x_cf[:, j], minlength=n_bonds)
    return p_hat, jac


def _solve_nss_prices_for_taus(
    tau1: float,
    tau2: float,
    *,
    p_obs: FloatArray,
    weights: FloatArray,
    rem_years: FloatArray,
    y_cont_init: FloatArray,
    bond_idx: IntArray,
    t_cf: FloatArray,
    cf_amt: FloatArray,
) -> tuple[FloatArray, FloatArray, float]:
    """Damped Gauss-Newton NLLS for GSW dirty-price fit at fixed ``(tau1, tau2)``."""
    n_bonds = len(p_obs)
    # Warm-start solely from this day's weighted OLS on continuous buy yields (causal, no state).
    x_bond = nss_design_matrix(rem_years, tau1, tau2)
    sw = np.sqrt(weights)
    beta, _, _, _ = np.linalg.lstsq(x_bond * sw[:, None], y_cont_init * sw, rcond=None)
    beta = np.asarray(beta, dtype=np.float64)

    x_cf = nss_design_matrix(t_cf, tau1, tau2)
    p_hat, jac = _eval_dirty_prices_and_jacobian(
        beta, x_cf=x_cf, t_cf=t_cf, cf_amt=cf_amt, bond_idx=bond_idx, n_bonds=n_bonds
    )
    err = p_hat - p_obs
    sse = float(weights @ (err * err))
    lam = 1e-8

    for _ in range(30):
        jw = jac * weights[:, None]
        hess = jac.T @ jw
        grad = jw.T @ err
        diag = np.maximum(np.diag(hess), 1e-12)
        step = np.linalg.solve(hess + lam * np.diag(diag), -grad)
        cand_beta = beta + step
        cand_p, cand_j = _eval_dirty_prices_and_jacobian(
            cand_beta, x_cf=x_cf, t_cf=t_cf, cf_amt=cf_amt, bond_idx=bond_idx, n_bonds=n_bonds
        )
        cand_err = cand_p - p_obs
        cand_sse = float(weights @ (cand_err * cand_err))
        if cand_sse <= sse:
            beta, p_hat, jac, err, sse = cand_beta, cand_p, cand_j, cand_err, cand_sse
            lam = max(lam * 0.1, 1e-12)
            if float(np.max(np.abs(step))) < 1e-11:
                break
        else:
            lam = min(lam * 10.0, 1e6)
            if lam >= 1e6:
                break
    return beta, p_hat, sse


def fit_gsw_nss_day(
    *,
    settle_d: date,
    maturities: Sequence[date],
    coupons_pct: Sequence[float],
    dirty_buy_px: FloatArray,
    buy_yield_pct: FloatArray,
    buy_dv01_100: FloatArray,
    buy_mod_dur: FloatArray,
    buckets: Sequence[str],
    rem_years_settle: FloatArray,
) -> tuple[NSSPriceFit, FloatArray, FloatArray]:
    """Fit GSW-style NSS discount function to dirty ``buy_px`` across all 17 valid tau pairs.

    Returns:
        ``(best_fit, fitted_dirty_px, resid_bp)`` where
        ``resid_bp = (fitted_dirty_px - observed_dirty_px) / buy_dv01_100`` (positive = cheap).
    """
    n_bonds = len(dirty_buy_px)
    if n_bonds < 4:
        msg = f"GSW NSS fit needs >= 4 bonds, got {n_bonds}"
        raise ValueError(msg)
    weights = compute_equal_bucket_weights(buy_mod_dur, buckets)
    y_cont = 2.0 * np.log1p(np.maximum(buy_yield_pct / 200.0, -0.49))
    bond_idx, t_cf, cf_amt = build_cashflow_schedule(settle_d, maturities, coupons_pct)

    best_fit: NSSPriceFit | None = None
    best_p_hat: FloatArray | None = None
    for tau1, tau2 in TAU_PAIRS:
        beta, p_hat, w_sse = _solve_nss_prices_for_taus(
            tau1,
            tau2,
            p_obs=dirty_buy_px,
            weights=weights,
            rem_years=rem_years_settle,
            y_cont_init=y_cont,
            bond_idx=bond_idx,
            t_cf=t_cf,
            cf_amt=cf_amt,
        )
        if best_fit is None or w_sse < best_fit.weighted_sse:
            resid_bp = (p_hat - dirty_buy_px) / buy_dv01_100
            best_fit = NSSPriceFit(
                tau1=tau1,
                tau2=tau2,
                beta=(float(beta[0]), float(beta[1]), float(beta[2]), float(beta[3])),
                weighted_sse=w_sse,
                rmse_bp=float(np.sqrt(np.mean(resid_bp * resid_bp))),
                n_bonds=n_bonds,
            )
            best_p_hat = p_hat
    if best_fit is None or best_p_hat is None:
        msg = "GSW NSS grid search failed"
        raise RuntimeError(msg)
    final_resid = (best_p_hat - dirty_buy_px) / buy_dv01_100
    return best_fit, best_p_hat, final_resid


def compute_causal_surprise_calendar(
    elig_panel: pd.DataFrame,
    all_survey_dates: Sequence[date],
    *,
    lookback: int = LOOKBACK_DAYS,
    min_obs: int = MIN_LOOKBACK_DAYS,
) -> pd.DataFrame:
    """Compute causal surprise ``s`` over each CUSIP's eligible days in prior ``lookback`` days.

    Uses strictly prior survey days ``d_idx - lookback .. d_idx - 1`` (where ``d_idx`` is the
    position in ``all_survey_dates``), counting only days on which the CUSIP was eligible.
    """
    day_pos = {d: i for i, d in enumerate(all_survey_dates)}
    ordered = elig_panel.sort_values(["cusip", "d"], kind="mergesort").reset_index(drop=True)
    n = len(ordered)
    prior_mean = np.full(n, np.nan, dtype=np.float64)
    prior_sd = np.full(n, np.nan, dtype=np.float64)
    prior_cnt = np.zeros(n, dtype=np.int64)
    surprise = np.full(n, np.nan, dtype=np.float64)

    d_indices = np.fromiter((day_pos[d] for d in ordered["d"]), dtype=np.int64, count=n)
    resids = ordered["resid_bp"].to_numpy(dtype=np.float64)

    for grp_idx in ordered.groupby("cusip", sort=False).indices.values():
        pos = np.asarray(grp_idx, dtype=np.int64)
        ds = d_indices[pos]
        rs = resids[pos]
        left = 0
        for k in range(len(pos)):
            cur_d = ds[k]
            lo_d = cur_d - lookback
            while left < k and ds[left] < lo_d:
                left += 1
            window = rs[left:k]
            finite = window[np.isfinite(window)]
            cnt = len(finite)
            out_i = pos[k]
            prior_cnt[out_i] = cnt
            if cnt >= min_obs:
                mu = float(finite.mean())
                sd = float(finite.std(ddof=1))
                prior_mean[out_i] = mu
                prior_sd[out_i] = sd
                if sd > 1e-12 and math.isfinite(rs[k]):
                    surprise[out_i] = (rs[k] - mu) / sd

    return ordered.assign(
        resid_mean_bp=prior_mean,
        resid_sd_bp=prior_sd,
        prior_count=prior_cnt,
        surprise_s=surprise,
    )


# ---------------------------------------------------------------------------------------------
# Futures synthetic CTD modified duration (exact GSW specification from ustalpha.risk.dv01)
# ---------------------------------------------------------------------------------------------


def _par_columns(maturity_months: float) -> tuple[str, str, float]:
    years, frac = divmod(maturity_months / 12.0, 1.0)
    lo = int(years)
    hi = lo + int(frac > 0.0)
    return f"SVENPY{lo:02d}", f"SVENPY{hi:02d}", frac


def _synthetic_mod_dur(
    coupon: FloatArray, maturity_months: IntArray, ytm: FloatArray
) -> FloatArray:
    """Semiannual modified duration (years) for synthetic par CTD bond."""
    n_steps = (int(maturity_months.max()) + 5) // 6
    months_back = 6 * np.arange(n_steps)
    months_to_pay = maturity_months[:, None] - months_back
    periods = np.maximum(months_to_pay, 0) / 6.0
    cf = np.where(months_to_pay > 0, coupon[:, None] / 2.0, 0.0)
    cf[:, 0] += 1.0
    base = 1.0 + ytm[:, None] / 2.0
    pv = cf * base ** (-periods)
    dur = (pv * periods).sum(axis=1) / (2.0 * base[:, 0] * pv.sum(axis=1))
    return np.asarray(dur, dtype=np.float64)


def futures_ctd_mod_dur_series(
    root: str,
    session_dates: Sequence[date],
    *,
    curve: pd.DataFrame,
) -> FloatArray:
    """Causal synthetic CTD modified duration (years) using prior GSW curve (matches dv01.py)."""
    short_m, long_m = CTD_GRADE_MONTHS[root]
    mid_m = (short_m + long_m) / 2.0
    tenors = [_par_columns(m) for m in (short_m, mid_m, long_m)]
    cols = sorted({c for lo, hi, _ in tenors for c in (lo, hi)})
    days = pd.DatetimeIndex(pd.to_datetime(pd.Index(session_dates), utc=True))
    src = curve.set_index("date").loc[:, cols].dropna(how="all").sort_index()
    ix = src.index.searchsorted(days, side="left") - 1
    if (ix < 0).any():
        msg = f"no prior GSW curve for {root} on {days[ix < 0][0].date()}"
        raise ValueError(msg)
    known = src.iloc[ix]
    short_y, mid_y, long_y = [
        (known[lo].to_numpy(float) * (1.0 - frac) + known[hi].to_numpy(float) * frac) / 100.0
        for lo, hi, frac in tenors
    ]
    use_long = mid_y > 0.06
    mat_m = np.where(use_long, long_m, short_m).astype(np.int64)
    ytm = np.where(use_long, long_y, short_y)
    cpn = np.maximum(ytm, 0.0)
    return _synthetic_mod_dur(cpn, mat_m, ytm)


# ---------------------------------------------------------------------------------------------
# Data loading (strict <= 2020-12-31 seal on every source)
# ---------------------------------------------------------------------------------------------


def load_gsw_dev(path: Path = GSW_PATH, *, max_date: date = DEV_END) -> tuple[pd.DataFrame, date]:
    """Stream GSW CSV strictly stopping at ``DATE <= max_date`` (never parses 2021+ rows)."""
    assert_dev_date(max_date, "GSW max_date")
    max_iso = max_date.isoformat()
    rows: list[list[str]] = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = next((r for r in reader if r and r[0].strip().upper() == "DATE"), None)
        if header is None:
            msg = f"GSW CSV missing DATE header: {path}"
            raise ValueError(msg)
        cols = [c.strip().upper() for c in header]
        needed = ("DATE", *GSW_PAR_COLUMNS)
        idx = [cols.index(c) for c in needed]
        for raw in reader:
            if not raw:
                continue
            d_str = raw[idx[0]].strip()
            if not d_str or d_str > max_iso:
                continue
            rows.append([raw[i].strip() for i in idx])
    frame = pd.DataFrame(rows, columns=list(needed))
    dates = pd.to_datetime(frame["DATE"], format="%Y-%m-%d", utc=True)
    numeric = {
        col: pd.to_numeric(frame[col].replace({"NA": None, "": None}), errors="raise").astype(
            "float64"
        )
        for col in GSW_PAR_COLUMNS
    }
    out = pd.DataFrame({"date": dates, **numeric}).sort_values("date", ignore_index=True)
    last_read = out["date"].max().date()
    assert_dev_date(last_read, "GSW last_read")
    return out, last_read


def load_auctions_dev(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, date]:
    """Load Treasury auctions filtered via PyArrow strictly to ``auction_date <= 2020-12-31``."""
    path = data_dir / "cash" / "securities" / "auctions.parquet"
    df = pd.read_parquet(path, filters=[("auction_date", "<=", pd.Timestamp(DEV_END))])
    last_read = pd.Timestamp(df["auction_date"].max()).date()
    assert_dev_date(last_read, "auctions last_read")
    return df.reset_index(drop=True), last_read


def load_rates_dev(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, date]:
    """Load NY Fed reference rates strictly from partitions ``year=2017..2020``."""
    root = data_dir / "funding" / "nyfed_rates"
    parts = [pd.read_parquet(root / f"year={yr}" / "part.parquet") for yr in range(2017, 2021)]
    df = pd.concat(parts, ignore_index=True)
    df = df.loc[
        df["rate_type"].isin(["SOFR", "EFFR"])
        & df["date"].ge(pd.Timestamp("2017-12-20", tz="UTC"))
        & df["date"].le(pd.Timestamp(DEV_END, tz="UTC"))
    ].reset_index(drop=True)
    last_read = df["date"].max().date()
    assert_dev_date(last_read, "nyfed_rates last_read")
    return df, last_read


def load_seclending_dev(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, date]:
    """Load SOMA securities lending details strictly from partitions ``year=2018..2020``."""
    root = data_dir / "funding" / "nyfed_seclending" / "details"
    parts = [pd.read_parquet(root / f"year={yr}" / "part.parquet") for yr in range(2018, 2021)]
    df = pd.concat(parts, ignore_index=True)
    df = df.loc[
        df["operation_type"].eq("Securities Lending")
        & ~df["operation_id"].str.endswith(" 99")
        & df["operation_date"].le(pd.Timestamp(DEV_END, tz="UTC"))
    ].reset_index(drop=True)
    last_read = df["operation_date"].max().date()
    assert_dev_date(last_read, "seclending last_read")
    return df, last_read


def build_overnight_rate_lookup(
    rates_df: pd.DataFrame, start: date, end: date
) -> dict[date, float]:
    """Map every calendar night ``k`` in ``[start, end]`` to SOFR (>=2018-04-02) or EFFR (%)."""
    assert_dev_date(end, "overnight rate end")
    df = rates_df.assign(d=pd.to_datetime(rates_df["date"]).dt.date)
    if not df.empty:
        assert_dev_date(max(df["d"]), "reference_rates max date")
    sofr_map = dict(
        zip(
            df.loc[df["rate_type"].eq("SOFR"), "d"],
            df.loc[df["rate_type"].eq("SOFR"), "rate_pct"].astype(float),
            strict=True,
        )
    )
    effr_map = dict(
        zip(
            df.loc[df["rate_type"].eq("EFFR"), "d"],
            df.loc[df["rate_type"].eq("EFFR"), "rate_pct"].astype(float),
            strict=True,
        )
    )
    lookup: dict[date, float] = {}
    prior_effr = [d for d in effr_map if d <= start]
    last_rate: float | None = effr_map[max(prior_effr)] if prior_effr else None
    cur = start
    pad_end = end + timedelta(days=7)
    while cur <= pad_end:
        cand = (
            (sofr_map.get(cur) if cur >= SOFR_EFFECTIVE_START else effr_map.get(cur))
            if cur <= end
            else None
        )
        if cand is not None and math.isfinite(cand):
            last_rate = cand
        if last_rate is None:
            msg = f"no overnight rate available on or before {cur.isoformat()}"
            raise ValueError(msg)
        lookup[cur] = last_rate
        cur += timedelta(days=1)
    return lookup


def build_soma_specials_lookup(
    seclending_df: pd.DataFrame,
    start: date,
    end: date,
    *,
    fee_floor_bp: float = SOMA_FEE_FLOOR_BP,
) -> tuple[dict[tuple[date, str], float], dict[date, date]]:
    """Build causal SOMA specials above ``fee_floor_bp`` (bp/yr) per ``(op_date, cusip)``.

    Also maps every calendar night ``k`` in ``[start, end]`` to the latest lending operation date
    ``<= k`` so weekend/holiday nights carry forward the prior business day's lending specialness.
    Every row is checked to have ``available_at`` on or before ``operation_date`` (NY calendar).
    """
    assert_dev_date(end, "seclending lookup end")
    if seclending_df.empty:
        return {}, {}
    df = seclending_df.copy()
    op_d = pd.to_datetime(df["operation_date"]).dt.date
    avail_d = df["available_at"].dt.tz_convert("America/New_York").dt.date
    # Strictly causal: ignore any row published strictly after the operation date it applies to.
    valid = (avail_d <= op_d) & df["par_accepted_usd"].gt(0) & df["wavg_fee_bp"].gt(fee_floor_bp)
    sub = df.loc[valid].assign(op_d=op_d.loc[valid])
    specials: dict[tuple[date, str], float] = {}
    for d_val, cusip, fee in zip(
        sub["op_d"].tolist(),
        sub["cusip"].astype("str").tolist(),
        sub["wavg_fee_bp"].astype(float).tolist(),
        strict=True,
    ):
        excess = max(0.0, fee - fee_floor_bp)
        key = (d_val, cusip)
        specials[key] = max(specials.get(key, 0.0), excess)

    all_op_dates = sorted(set(op_d.tolist()))
    night_to_op: dict[date, date] = {}
    last_op: date | None = None
    ptr = 0
    cur = start
    while cur <= end:
        while ptr < len(all_op_dates) and all_op_dates[ptr] <= cur:
            last_op = all_op_dates[ptr]
            ptr += 1
        if last_op is not None:
            night_to_op[cur] = last_op
        cur += timedelta(days=1)
    return specials, night_to_op


def financing_cost_per_100(
    start_settle: date,
    end_settle: date,
    entry_dirty_px: float,
    rate_lookup: Mapping[date, float],
) -> tuple[float, int]:
    """Actual/360 GC financing per 100 par over calendar nights ``[start_settle, end_settle)``."""
    if end_settle < start_settle:
        msg = f"end_settle {end_settle} precedes start_settle {start_settle}"
        raise ValueError(msg)
    rate_sum = 0.0
    n_nights = 0
    cur = start_settle
    while cur < end_settle:
        rate_sum += rate_lookup[cur]
        n_nights += 1
        cur += timedelta(days=1)
    return entry_dirty_px * (rate_sum / 100.0) / FINANCING_BASIS, n_nights


def short_specials_cost_per_100(
    start_settle: date,
    end_settle: date,
    *,
    cusip: str,
    entry_dirty_px: float,
    specials_lookup: Mapping[tuple[date, str], float],
    night_to_op: Mapping[date, date],
) -> tuple[float, bool]:
    """Actual/360 SOMA specials charge (>5 bp fee) per 100 par for a short cash leg."""
    spec_bp_sum = 0.0
    had_special = False
    cur = start_settle
    while cur < end_settle:
        op_d = night_to_op.get(cur)
        if op_d is not None:
            sp = specials_lookup.get((op_d, cusip), 0.0)
            if sp > 0.0:
                spec_bp_sum += sp
                had_special = True
        cur += timedelta(days=1)
    return entry_dirty_px * (spec_bp_sum / 10_000.0) / FINANCING_BASIS, had_special


def _build_single_root_marks(
    root: str,
    front_raw: pd.DataFrame,
    others_raw: pd.DataFrame,
    target_dates: Sequence[date],
    gsw_dev: pd.DataFrame,
) -> pd.DataFrame:
    """Assemble roll-aware marks, same-contract previous marks, DV01, and CTD mod_dur."""
    f = front_raw.loc[front_raw["d"].isin(target_dates)].sort_values("d").reset_index(drop=True)
    other_map = dict(
        zip(
            zip(others_raw["d"], others_raw["instrument_id"].astype(np.int64), strict=True),
            others_raw["px"].astype(float),
            strict=True,
        )
    )
    inst_ids = f["instrument_id"].astype(np.int64).to_numpy()
    mark_px = f["mark_px"].astype(float).to_numpy()
    n = len(f)
    roll_out = np.zeros(n, dtype=bool)
    next_px = np.full(n, np.nan, dtype=np.float64)
    prev_px = np.full(n, np.nan, dtype=np.float64)
    for i in range(n - 1):
        if inst_ids[i + 1] != inst_ids[i]:
            roll_out[i] = True
            nxt = other_map.get((target_dates[i], int(inst_ids[i + 1])))
            if nxt is None or not math.isfinite(nxt):
                msg = f"{root}: missing next-contract mark on roll {target_dates[i]}"
                raise ValueError(msg)
            next_px[i] = nxt
    for i in range(1, n):
        prev_px[i] = next_px[i - 1] if roll_out[i - 1] else mark_px[i - 1]
    dv01_bp = futures_dv01_bp_series(root, target_dates, curve=gsw_dev).to_numpy(dtype=np.float64)
    ctd_dur = futures_ctd_mod_dur_series(root, target_dates, curve=gsw_dev)
    return pd.DataFrame(
        {
            "date": list(target_dates),
            "instrument_id": inst_ids,
            "symbol": f["symbol"].astype("str").to_numpy(),
            "mark_px": mark_px,
            "roll_out": roll_out,
            "next_px": next_px,
            "prev_px": prev_px,
            "dv01_bp": dv01_bp,
            "ctd_mod_dur": ctd_dur,
        }
    )


def build_futures_marks_at_hour(
    roots: Sequence[str],
    fed_dates: Sequence[date],
    gsw_dev: pd.DataFrame,
    *,
    hour_et: int,
    data_dir: Path = DATA_DIR,
    start: date = DEV_START,
    end: date = DEV_END,
) -> tuple[dict[str, pd.DataFrame], list[date], date]:
    """Load roll-aware futures marks using last 1m bar in ``[hour_et:00, hour_et:29]`` ET."""
    assert_dev_date(end, "futures marks end")
    panel_ver = store.latest_version("rates_1m", data_dir)
    if panel_ver is None:
        msg = f"no rates_1m panel under {data_dir}"
        raise FileNotFoundError(msg)

    fed_set = set(fed_dates)
    raw_front: dict[str, pd.DataFrame] = {}
    raw_others: dict[str, pd.DataFrame] = {}
    last_seen = start
    params = {"y0": start.year, "y1": end.year, "d0": start, "d1": end, "hr": hour_et}

    with connect_utc() as con:
        for root in roots:
            panel_dir = data_dir / "panels" / "rates_1m" / panel_ver / f"root={root}"
            norm_dir = data_dir / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
            front = con.execute(
                _FRONT_WINDOW_SQL, {**params, "path": str(panel_dir / "**" / "*.parquet")}
            ).df()
            others = con.execute(
                _ALL_WINDOW_SQL, {**params, "path": str(norm_dir / "**" / "*.parquet")}
            ).df()
            front["d"] = pd.to_datetime(front["session_date"]).dt.date
            if not front.empty:
                root_max = max(front["d"])
                assert_dev_date(root_max, f"{root} rates_1m max date")
                last_seen = max(last_seen, root_max)
            if int(front["n_contracts"].max()) > 1:
                msg = f"{root}: multiple front contracts in {hour_et}:00-{hour_et}:29 ET"
                raise ValueError(msg)
            front = front.loc[front["d"].isin(fed_set)].reset_index(drop=True)
            others["d"] = pd.to_datetime(others["session_date"]).dt.date
            if not others.empty:
                assert_dev_date(max(others["d"]), f"{root} norm_ohlcv max date")
            raw_front[root] = front
            raw_others[root] = others

    common = sorted(set.intersection(*(set(df["d"]) for df in raw_front.values())))
    marks = {
        root: _build_single_root_marks(root, raw_front[root], raw_others[root], common, gsw_dev)
        for root in roots
    }
    return marks, common, last_seen


def build_futures_1130_moves_bp(
    marks_1130: Mapping[str, pd.DataFrame],
    all_survey_dates: Sequence[date],
) -> dict[tuple[date, str], float]:
    """Same-contract futures yield move in bp between consecutive survey-day 11:30 ET marks.

    Returns ``(date, root) -> abs_move_bp`` only when both day ``t`` and the immediately preceding
    FedInvest survey day ``t-1`` have 11:30 marks (returns NaN if either degraded day is missing).
    """
    prev_survey = {
        all_survey_dates[i]: all_survey_dates[i - 1] for i in range(1, len(all_survey_dates))
    }
    out: dict[tuple[date, str], float] = {}
    for root, df in marks_1130.items():
        dates_list = df["date"].tolist()
        px_arr = df["mark_px"].to_numpy(dtype=np.float64)
        prev_arr = df["prev_px"].to_numpy(dtype=np.float64)
        dv01_arr = df["dv01_bp"].to_numpy(dtype=np.float64)
        for i in range(1, len(dates_list)):
            d_cur = dates_list[i]
            if prev_survey.get(d_cur) != dates_list[i - 1]:
                continue
            dy = -100.0 * (px_arr[i] - prev_arr[i]) / dv01_arr[i - 1]
            if math.isfinite(dy):
                out[(d_cur, root)] = abs(float(dy))
    return out


# ---------------------------------------------------------------------------------------------
# OTR + WI + 1st OFR exclusion and causal eligible panel
# ---------------------------------------------------------------------------------------------


def build_excluded_otr_and_first_ofr_pairs(
    survey_dates: Sequence[date],
    auctions_dev: pd.DataFrame,
) -> set[tuple[date, str]]:
    """Build excluded ``(date, cusip)`` pairs: OTR by auction date, WI, and 1st OFR (GSW rule).

    For each nominal tenor ``{2, 3, 5, 7, 10, 20 (from 2020-05), 30}`` on day ``t``:
    exclude the union of (a) the 2 most recently auctioned new issues with ``auction_date <= t``
    and (b) the 2 most recently issued new issues with ``issue_date <= t``.
    """
    if not auctions_dev.empty:
        assert_dev_date(pd.Timestamp(auctions_dev["auction_date"].max()).date(), "auctions max")
    base = auctions_dev.loc[
        auctions_dev["security_type"].isin(["note", "bond"])
        & ~auctions_dev["reopening"]
        & ~auctions_dev["cash_management_bill"]
    ].copy()
    base["auc_d"] = pd.to_datetime(base["auction_date"]).dt.date
    iss_col = base["original_issue_date"].fillna(base["issue_date"])
    base["iss_d"] = pd.to_datetime(iss_col).dt.date

    excluded: set[tuple[date, str]] = set()
    for term in OTR_TENORS:
        sub = base.loc[base["term_years"].round(0).eq(term)].copy()
        if term == 20:
            sub = sub.loc[sub["auc_d"] >= date(2020, 5, 1)]
        if sub.empty:
            continue
        by_auc = (
            sub.sort_values(["auc_d", "cusip"])
            .drop_duplicates("cusip", keep="first")
            .reset_index(drop=True)
        )
        by_iss = (
            sub.dropna(subset=["iss_d"])
            .sort_values(["iss_d", "cusip"])
            .drop_duplicates("cusip", keep="first")
            .reset_index(drop=True)
        )
        auc_dates = by_auc["auc_d"].tolist()
        auc_cusips = by_auc["cusip"].astype("str").tolist()
        iss_dates = by_iss["iss_d"].tolist()
        iss_cusips = by_iss["cusip"].astype("str").tolist()

        pa = 0
        pi = 0
        for d in survey_dates:
            while pa < len(auc_dates) and auc_dates[pa] <= d:
                pa += 1
            while pi < len(iss_dates) and iss_dates[pi] <= d:
                pi += 1
            for k in range(max(0, pa - 2), pa):
                excluded.add((d, auc_cusips[k]))
            for k in range(max(0, pi - 2), pi):
                excluded.add((d, iss_cusips[k]))
    return excluded


def build_base_cash_universe(
    px_df: pd.DataFrame,
    auctions_dev: pd.DataFrame,
    next_bday: Mapping[date, date],
    fut_1130_move_bp: Mapping[tuple[date, str], float],
) -> tuple[pd.DataFrame, pd.DataFrame, list[date], dict[str, Any]]:
    """Build causal eligible universe (excluding OTR/WI/1st OFR and stale quotes) + D0.2/D0.3 stats.

    Uses strictly data available by 13:00 ET for eligibility (``eod_px`` is never consulted for
    eligibility or curve fitting). Returns ``(pre_stale_df, elig_df, all_survey_dates, diag)``.
    """
    assert_dev_date(pd.Timestamp(px_df["date"].max()).date(), "FedInvest max date")
    all_survey_dates = sorted(px_df["date"].dt.date.unique())
    excluded = build_excluded_otr_and_first_ofr_pairs(all_survey_dates, auctions_dev)

    nb = px_df.loc[
        px_df["security_type"].isin(["note", "bond"])
        & px_df["coupon_pct"].gt(0)
        & px_df["call_date"].isna()
        & px_df["buy_px"].gt(0)
        & px_df["buy_px"].notna()
    ].copy()
    nb["d"] = nb["date"].dt.date
    nb["mat_d"] = nb["maturity"].dt.date
    nb["rem_years_dec"] = (nb["maturity"] - nb["date"]).dt.days / DAYS_PER_YEAR

    # Compute previous survey-day buy_px across ALL note/bond rows before maturity/OTR filtering
    # so a bond entering >=1.5y or rolling off 1st OFR still knows its exact prior survey buy_px.
    day_pos = {d: i for i, d in enumerate(all_survey_dates)}
    nb["day_pos"] = nb["d"].map(day_pos).astype("int64")
    nb = nb.sort_values(["cusip", "day_pos"], kind="mergesort").reset_index(drop=True)
    prev_pos = nb.groupby("cusip", sort=False)["day_pos"].shift(1)
    prev_buy = nb.groupby("cusip", sort=False)["buy_px"].shift(1)
    nb["prev_buy_px"] = prev_buy.where(nb["day_pos"].sub(prev_pos).eq(1))

    # Apply 1.5-30y remaining maturity and OTR/WI/1st OFR exclusion.
    in_mat = nb["rem_years_dec"].ge(MIN_MATURITY_YEARS) & nb["rem_years_dec"].le(MAX_MATURITY_YEARS)
    nb = nb.loc[in_mat].copy()
    is_excl = np.fromiter(
        ((d, str(c)) in excluded for d, c in zip(nb["d"], nb["cusip"], strict=True)),
        dtype=bool,
        count=len(nb),
    )
    pre_stale = nb.loc[~is_excl].copy().reset_index(drop=True)
    pre_stale["hedge_bucket"] = [hedge_bucket_for_maturity(v) for v in pre_stale["rem_years_dec"]]
    pre_stale["cash_bucket"] = [
        cash_cost_bucket_for_maturity(v) for v in pre_stale["rem_years_dec"]
    ]
    pre_stale["settle_date"] = [next_bday[d] for d in pre_stale["d"]]

    # Stale-quote indicator (strictly <= 13:00 ET: today's 11:30 buy_px vs yesterday's + 11:30 fut).
    fut_move = np.fromiter(
        (
            fut_1130_move_bp.get((d, b), math.nan)
            for d, b in zip(pre_stale["d"], pre_stale["hedge_bucket"], strict=True)
        ),
        dtype=np.float64,
        count=len(pre_stale),
    )
    has_prev = pre_stale["prev_buy_px"].notna().to_numpy(dtype=bool)
    unchanged = has_prev & (
        pre_stale["buy_px"].to_numpy(dtype=np.float64)
        == pre_stale["prev_buy_px"].to_numpy(dtype=np.float64)
    )
    big_fut = np.isfinite(fut_move) & (fut_move >= STALE_FUT_MOVE_BP)
    is_stale = unchanged & big_fut
    pre_stale = pre_stale.assign(
        fut_1130_move_bp=fut_move,
        buy_unchanged=unchanged,
        fut_ge_2bp=big_fut,
        is_stale=is_stale,
    )

    # Buy-side settlement valuation (never touches eod_px).
    settle_np = np.array(pre_stale["settle_date"].tolist(), dtype="datetime64[D]")
    mat_np = pre_stale["maturity"].to_numpy(dtype="datetime64[D]")
    cpn_np = pre_stale["coupon_pct"].to_numpy(dtype=np.float64)
    buy_np = pre_stale["buy_px"].to_numpy(dtype=np.float64)
    buy_y = cash.yield_from_price(buy_np, cpn_np, mat_np, settle_np)
    accrued, _ = accrued_and_coupons_remaining(settle_np, mat_np, cpn_np)
    dirty_buy = buy_np + accrued
    buy_dv01, buy_mod_dur = cash_dv01_and_mod_dur(buy_y, cpn_np, mat_np, settle_np, dirty_buy)
    rem_settle = (mat_np - settle_np).astype(np.float64) / DAYS_PER_YEAR

    pre_stale = pre_stale.assign(
        buy_yield_pct=buy_y,
        buy_accrued_100=accrued,
        dirty_buy_px=dirty_buy,
        buy_dv01_100=buy_dv01,
        buy_mod_dur=buy_mod_dur,
        rem_years_settle=rem_settle,
    )
    elig = pre_stale.loc[~pre_stale["is_stale"]].copy().reset_index(drop=True)
    diag = {
        "n_pre_stale_rows": len(pre_stale),
        "n_stale_excluded": int(is_stale.sum()),
        "stale_share_overall": float(is_stale.mean()) if len(pre_stale) else 0.0,
        "n_elig_rows": len(elig),
    }
    return pre_stale, elig, all_survey_dates, diag


def fit_curve_and_score_panel(
    elig: pd.DataFrame,
    all_survey_dates: Sequence[date],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit daily GSW NSS dirty-price curve on ``elig`` and compute causal 60-day surprise ``s``."""
    n = len(elig)
    fitted_dirty = np.full(n, np.nan, dtype=np.float64)
    resid_bp = np.full(n, np.nan, dtype=np.float64)
    fit_rows: list[dict[str, Any]] = []

    mat_list = elig["mat_d"].tolist()
    cpn_arr = elig["coupon_pct"].to_numpy(dtype=np.float64)
    dirty_arr = elig["dirty_buy_px"].to_numpy(dtype=np.float64)
    buy_y_arr = elig["buy_yield_pct"].to_numpy(dtype=np.float64)
    dv01_arr = elig["buy_dv01_100"].to_numpy(dtype=np.float64)
    dur_arr = elig["buy_mod_dur"].to_numpy(dtype=np.float64)
    bucket_list = elig["hedge_bucket"].tolist()
    rem_s_arr = elig["rem_years_settle"].to_numpy(dtype=np.float64)
    settle_list = elig["settle_date"].tolist()

    prev_taus: tuple[float, float] | None = None
    for day_val, idx in elig.groupby("d", sort=True).groups.items():
        pos = np.asarray(idx, dtype=np.int64)
        settle_d = settle_list[int(pos[0])]
        fit, p_hat, r_bp = fit_gsw_nss_day(
            settle_d=settle_d,
            maturities=[mat_list[i] for i in pos],
            coupons_pct=[float(cpn_arr[i]) for i in pos],
            dirty_buy_px=dirty_arr[pos],
            buy_yield_pct=buy_y_arr[pos],
            buy_dv01_100=dv01_arr[pos],
            buy_mod_dur=dur_arr[pos],
            buckets=[bucket_list[i] for i in pos],
            rem_years_settle=rem_s_arr[pos],
        )
        fitted_dirty[pos] = p_hat
        resid_bp[pos] = r_bp
        cur_taus = (fit.tau1, fit.tau2)
        tau_changed = prev_taus is not None and cur_taus != prev_taus
        prev_taus = cur_taus
        fit_rows.append(
            {
                "date": day_val,
                "tau1": fit.tau1,
                "tau2": fit.tau2,
                "tau_changed": tau_changed,
                "rmse_bp": fit.rmse_bp,
                "n_bonds": fit.n_bonds,
            }
        )

    with_resid = elig.assign(fitted_dirty_buy_px=fitted_dirty, resid_bp=resid_bp)
    scored = compute_causal_surprise_calendar(with_resid, all_survey_dates)
    return scored, pd.DataFrame(fit_rows)


def build_bond_eod_lookup(
    px_df: pd.DataFrame,
    marked_dates: Sequence[date],
    next_bday: Mapping[date, date],
) -> dict[tuple[int, str], BondDayQuote]:
    """Index EOD valuation, spike status, and survey half-spread for all notes/bonds >= 1.0y."""
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    d_col = px_df["date"].dt.date
    rem_y = (px_df["maturity"] - px_df["date"]).dt.days / DAYS_PER_YEAR
    sub = px_df.loc[
        d_col.isin(day_to_idx)
        & px_df["security_type"].isin(["note", "bond"])
        & px_df["coupon_pct"].gt(0)
        & px_df["call_date"].isna()
        & px_df["eod_px"].gt(0)
        & px_df["eod_px"].notna()
        & rem_y.ge(1.0)
    ].copy()
    sub["d"] = sub["date"].dt.date
    sub["rem_years_dec"] = (sub["maturity"] - sub["date"]).dt.days / DAYS_PER_YEAR
    sub["settle_date"] = [next_bday[d] for d in sub["d"]]

    settle_np = np.array(sub["settle_date"].tolist(), dtype="datetime64[D]")
    mat_np = sub["maturity"].to_numpy(dtype="datetime64[D]")
    cpn_np = sub["coupon_pct"].to_numpy(dtype=np.float64)
    eod_px_np = sub["eod_px"].to_numpy(dtype=np.float64)
    buy_px_np = sub["buy_px"].to_numpy(dtype=np.float64)
    sell_px_np = sub["sell_px"].to_numpy(dtype=np.float64)

    eod_y = cash.yield_from_price(eod_px_np, cpn_np, mat_np, settle_np)
    buy_y = cash.yield_from_price(buy_px_np, cpn_np, mat_np, settle_np)
    sell_y = cash.yield_from_price(sell_px_np, cpn_np, mat_np, settle_np)
    accrued, n_rem = accrued_and_coupons_remaining(settle_np, mat_np, cpn_np)
    dirty_eod = eod_px_np + accrued
    eod_dv01, eod_dur = cash_dv01_and_mod_dur(eod_y, cpn_np, mat_np, settle_np, dirty_eod)
    diff_bp = np.abs(eod_y - buy_y) * 100.0
    half_spread_bp = np.where(
        np.isfinite(sell_y) & np.isfinite(buy_y),
        np.maximum(0.0, (sell_y - buy_y) * 100.0),
        0.0,
    )

    out: dict[tuple[int, str], BondDayQuote] = {}
    for idx_i, (d_val, cusip) in enumerate(
        zip(sub["d"].tolist(), sub["cusip"].astype("str").tolist(), strict=True)
    ):
        diff_val = float(diff_bp[idx_i])
        spike = (not math.isfinite(diff_val)) or (diff_val > SPIKE_LIMIT_BP)
        out[(day_to_idx[d_val], cusip)] = BondDayQuote(
            settle_date=sub["settle_date"].iloc[idx_i],
            coupon_pct=float(cpn_np[idx_i]),
            clean_eod_px=float(eod_px_np[idx_i]),
            accrued_100=float(accrued[idx_i]),
            dirty_eod_px=float(dirty_eod[idx_i]),
            n_coupons_rem=int(n_rem[idx_i]),
            eod_dv01_100=float(eod_dv01[idx_i]),
            eod_mod_dur=float(eod_dur[idx_i]),
            rem_years_dec=float(sub["rem_years_dec"].iloc[idx_i]),
            eod_buy_diff_bp=diff_val if math.isfinite(diff_val) else float("inf"),
            is_spike=spike,
            survey_half_spread_bp=float(half_spread_bp[idx_i]),
        )
    return out


# ---------------------------------------------------------------------------------------------
# D0 Data Checks (items 1, 2, and 3)
# ---------------------------------------------------------------------------------------------


def _pooled_snapshot_profile(
    cash_df: pd.DataFrame,
    futures_df: pd.DataFrame,
    *,
    min_days: int = 50,
) -> pd.DataFrame:
    """Pooled multi-CUSIP snapshot_time_profile across all eligible bonds in a bucket-year."""
    c = cash_df.sort_values(["cusip", "date"]).dropna(subset=["yield_pct"]).copy()
    same = c["cusip"].eq(c["cusip"].shift(1))
    changes = pd.DataFrame(
        {
            "date": c["date"],
            "prev": c["date"].shift(1),
            "dy": c["yield_pct"].diff(),
        }
    ).loc[same]
    # Average daily yield change across all same-CUSIP eligible bonds on each date pair.
    agg = changes.groupby(["date", "prev"], as_index=False)["dy"].mean()
    if len(agg) < min_days:
        return pd.DataFrame(columns=["time_et", "n_days", "corr", "r2"])
    local = (futures_df["ts"] + pd.Timedelta(minutes=1)).dt.tz_convert(cash.EASTERN)
    bars = pd.DataFrame(
        {
            "date": local.dt.tz_localize(None).dt.normalize().astype("datetime64[ns]"),
            "minute": local.dt.hour * 60 + local.dt.minute,
            "close": futures_df["close"].to_numpy(),
            "contract": futures_df["instrument_id"].astype("int64").to_numpy(),
        }
    )
    close = bars.pivot_table(index="date", columns="minute", values="close", aggfunc="last")
    contract = bars.pivot_table(index="date", columns="minute", values="contract", aggfunc="last")
    c_now = close.reindex(agg["date"]).to_numpy()
    c_prev = close.reindex(agg["prev"]).to_numpy()
    same_c = contract.reindex(agg["date"]).to_numpy() == contract.reindex(agg["prev"]).to_numpy()
    df_arr = np.where(same_c, c_now - c_prev, np.nan)
    dy = agg["dy"].to_numpy()[:, None]
    ok = np.isfinite(df_arr) & np.isfinite(dy)
    n = ok.sum(axis=0)
    x = np.where(ok, df_arr, 0.0)
    y = np.where(ok, dy, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        mx, my = x.sum(axis=0) / n, y.sum(axis=0) / n
        cov = (x * y).sum(axis=0) / n - mx * my
        vx = (x * x).sum(axis=0) / n - mx**2
        vy = (y * y).sum(axis=0) / n - my**2
        corr = cov / np.sqrt(vx * vy)
    minutes = close.columns.to_numpy()
    out = pd.DataFrame(
        {
            "time_et": [f"{m // 60:02d}:{m % 60:02d}" for m in minutes],
            "n_days": n,
            "corr": corr,
            "r2": corr**2,
        }
    )
    return out.loc[out["n_days"].ge(min_days)].reset_index(drop=True)


def _profile_summary(prof: pd.DataFrame) -> dict[str, Any]:
    """Extract peak time, R2, and 15:00/15:30/16:00 anchors from a snapshot_time_profile."""
    if prof.empty:
        return {"n_days": 0, "peak_time_et": "", "peak_r2": 0.0, "in_1500_1600": True}
    best = prof.iloc[int(prof["r2"].to_numpy(dtype=np.float64).argmax())]
    by_t = dict(zip(prof["time_et"], prof["r2"].astype(float), strict=True))
    peak_t = str(best["time_et"])
    return {
        "n_days": int(best["n_days"]),
        "peak_time_et": peak_t,
        "peak_r2": float(best["r2"]),
        "r2_1500": float(by_t.get("15:00", 0.0)),
        "r2_1530": float(by_t.get("15:30", 0.0)),
        "r2_1600": float(by_t.get("16:00", 0.0)),
        "in_1500_1600": "15:00" <= peak_t <= "16:00",
    }


def _d0_otr_2018_profiles(
    nb_all: pd.DataFrame,
    auctions_dev: pd.DataFrame,
    fut_1m: Mapping[str, pd.DataFrame],
) -> list[dict[str, Any]]:
    """D0.1a: 2018 OTR snapshot_time_profile for 2y/ZT, 5y/ZF, 10y/ZN, 30y/ZB."""
    dates_2018 = sorted(nb_all.loc[nb_all["date"].dt.year.eq(2018), "date"].unique())
    rows: list[dict[str, Any]] = []
    for tenor, root in ((2, "ZT"), (5, "ZF"), (10, "ZN"), (30, "ZB")):
        otr_panel = cash.on_the_run_panel(
            dates_2018, tenor, kind="note", auction_table=auctions_dev
        )
        merged = otr_panel.merge(
            nb_all.loc[:, ["date", "cusip", "buy_yield_pct", "eod_yield_pct"]],
            on=["date", "cusip"],
            how="inner",
        )
        fut_y = fut_1m[root]
        fut_2018 = fut_y.loc[fut_y["ts"].dt.year.eq(2018)]
        buy_df = merged.rename(columns={"buy_yield_pct": "yield_pct"})[
            ["date", "cusip", "yield_pct"]
        ]
        eod_df = merged.rename(columns={"eod_yield_pct": "yield_pct"})[
            ["date", "cusip", "yield_pct"]
        ]
        buy_p = _profile_summary(cash.snapshot_time_profile(buy_df, fut_2018))
        eod_p = _profile_summary(cash.snapshot_time_profile(eod_df, fut_2018))
        rows.append(
            {
                "year": 2018,
                "tenor": tenor,
                "root": root,
                "buy_peak_et": buy_p["peak_time_et"],
                "buy_r2": buy_p["peak_r2"],
                "eod_peak_et": eod_p["peak_time_et"],
                "eod_r2": eod_p["peak_r2"],
                "eod_n_days": eod_p["n_days"],
                "eod_in_1500_1600": eod_p["in_1500_1600"],
            }
        )
    return rows


def _d0_ofr_bucket_profiles(
    elig_y: pd.DataFrame,
    fut_1m: Mapping[str, pd.DataFrame],
) -> tuple[list[dict[str, Any]], bool]:
    """D0.1b: off-the-run eligible snapshot_time_profile per bucket-year (2018-2020)."""
    ofr_rows: list[dict[str, Any]] = []
    all_in_window = True
    for yr in (2018, 2019, 2020):
        for bucket in HEDGE_BUCKETS:
            target_y = CTD_GRADE_MONTHS[bucket][0] / 12.0
            sub = elig_y.loc[elig_y["year"].eq(yr) & elig_y["hedge_bucket"].eq(bucket)].copy()
            fut_yr = fut_1m[bucket]
            fut_yr = fut_yr.loc[fut_yr["ts"].dt.year.eq(yr)]
            eod_sub = sub.rename(columns={"eod_yield_pct": "yield_pct"})[
                ["date", "cusip", "yield_pct"]
            ]
            buy_sub = sub.rename(columns={"buy_yield_pct": "yield_pct"})[
                ["date", "cusip", "yield_pct"]
            ]
            pooled_eod = _profile_summary(_pooled_snapshot_profile(eod_sub, fut_yr))
            pooled_buy = _profile_summary(_pooled_snapshot_profile(buy_sub, fut_yr))
            sub["dist_ctd"] = (sub["rem_years_dec"] - target_y).abs()
            nearest = sub.sort_values(["date", "dist_ctd", "cusip"]).drop_duplicates(
                "date", keep="first"
            )
            single_eod = _profile_summary(
                cash.snapshot_time_profile(
                    nearest.rename(columns={"eod_yield_pct": "yield_pct"})[
                        ["date", "cusip", "yield_pct"]
                    ],
                    fut_yr,
                )
            )
            gate_ok = bool(pooled_eod["in_1500_1600"]) and (
                single_eod["n_days"] < 50 or bool(single_eod["in_1500_1600"])
            )
            if not gate_ok:
                all_in_window = False
            ofr_rows.append(
                {
                    "year": yr,
                    "bucket": bucket,
                    "pooled_buy_peak_et": pooled_buy["peak_time_et"],
                    "pooled_buy_r2": pooled_buy["peak_r2"],
                    "pooled_eod_peak_et": pooled_eod["peak_time_et"],
                    "pooled_eod_r2": pooled_eod["peak_r2"],
                    "pooled_eod_n_days": pooled_eod["n_days"],
                    "single_eod_peak_et": single_eod["peak_time_et"],
                    "single_eod_r2": single_eod["peak_r2"],
                    "single_eod_n_days": single_eod["n_days"],
                    "eod_in_1500_1600": gate_ok,
                }
            )
    return ofr_rows, all_in_window


def run_d0_checks(
    px_df: pd.DataFrame,
    auctions_dev: pd.DataFrame,
    pre_stale: pd.DataFrame,
    next_bday: Mapping[date, date],
    *,
    data_dir: Path = DATA_DIR,
) -> dict[str, Any]:
    """Execute D0 items 1, 2, and 3 on development 2018-2020 (counts/distributions only)."""
    panel_ver = store.latest_version("rates_1m", data_dir)
    if panel_ver is None:
        msg = f"no rates_1m panel under {data_dir}"
        raise FileNotFoundError(msg)

    fut_1m: dict[str, pd.DataFrame] = {}
    with connect_utc() as con:
        for root in HEDGE_BUCKETS:
            p = str(
                data_dir / "panels" / "rates_1m" / panel_ver / f"root={root}" / "**" / "*.parquet"
            )
            df = con.execute(
                _FUTURES_1M_SQL,
                {"path": p, "y0": 2018, "y1": 2020, "d0": DEV_START, "d1": DEV_END},
            ).df()
            df["ts"] = pd.to_datetime(df["ts"], utc=True)
            fut_1m[root] = df

    nb_all = px_df.loc[
        px_df["security_type"].isin(["note", "bond"]) & px_df["coupon_pct"].gt(0)
    ].copy()
    nb_all["d"] = nb_all["date"].dt.date
    nb_all["settle_d"] = [next_bday[d] for d in nb_all["d"]]
    settle_np = np.array(nb_all["settle_d"].tolist(), dtype="datetime64[D]")
    mat_np = nb_all["maturity"].to_numpy(dtype="datetime64[D]")
    cpn_np = nb_all["coupon_pct"].to_numpy(dtype=np.float64)
    nb_all["buy_yield_pct"] = cash.yield_from_price(
        nb_all["buy_px"].to_numpy(dtype=np.float64), cpn_np, mat_np, settle_np
    )
    nb_all["eod_yield_pct"] = cash.yield_from_price(
        nb_all["eod_px"].to_numpy(dtype=np.float64), cpn_np, mat_np, settle_np
    )

    otr_2018_rows = _d0_otr_2018_profiles(nb_all, auctions_dev, fut_1m)
    elig_y = pre_stale.merge(
        nb_all.loc[:, ["date", "cusip", "eod_yield_pct"]], on=["date", "cusip"], how="left"
    )
    elig_y["year"] = elig_y["date"].dt.year
    ofr_rows, all_eod_in_window = _d0_ofr_bucket_profiles(elig_y, fut_1m)
    d0_item1_pass = all_eod_in_window and all(bool(r["eod_in_1500_1600"]) for r in otr_2018_rows)

    ps = pre_stale.assign(year=pre_stale["date"].dt.year)
    stale_rows = [
        {
            "year": yr,
            "bucket": bucket,
            "bond_days": len(s),
            "fut_ge_2bp_bond_days": int(s["fut_ge_2bp"].sum()),
            "stale_bond_days": int(s["is_stale"].sum()),
            "stale_share_all": float(s["is_stale"].mean()) if len(s) else 0.0,
            "stale_share_cond_fut_ge_2bp": (
                float(s["is_stale"].sum() / s["fut_ge_2bp"].sum())
                if int(s["fut_ge_2bp"].sum())
                else 0.0
            ),
        }
        for yr in (2018, 2019, 2020)
        for bucket in HEDGE_BUCKETS
        for s in (ps.loc[ps["year"].eq(yr) & ps["hedge_bucket"].eq(bucket)],)
    ]

    diff_bp = (elig_y["eod_yield_pct"] - elig_y["buy_yield_pct"]).abs() * 100.0
    fin_diff = diff_bp[np.isfinite(diff_bp)].to_numpy(dtype=np.float64)
    d0_item3 = {
        "eligible_bond_days": len(elig_y),
        "buy_yield_outliers_25bp": len(cash.yield_outliers(elig_y, "buy_yield_pct", 25.0)),
        "eod_yield_outliers_25bp": len(cash.yield_outliers(elig_y, "eod_yield_pct", 25.0)),
        "abs_eod_minus_buy_gt_10bp_count": int((fin_diff > SPIKE_LIMIT_BP).sum()),
        "abs_eod_minus_buy_gt_10bp_share": float((fin_diff > SPIKE_LIMIT_BP).mean()),
        "abs_eod_minus_buy_quantiles_bp": {
            "p50": float(np.quantile(fin_diff, 0.50)),
            "p90": float(np.quantile(fin_diff, 0.90)),
            "p95": float(np.quantile(fin_diff, 0.95)),
            "p99": float(np.quantile(fin_diff, 0.99)),
            "p999": float(np.quantile(fin_diff, 0.999)),
            "max": float(np.max(fin_diff)),
        },
    }
    return {
        "d0_item1_pass": d0_item1_pass,
        "d0_item1_otr_2018": otr_2018_rows,
        "d0_item1_ofr_buckets": ofr_rows,
        "d0_item2_staleness": stale_rows,
        "d0_item2_overall_stale_share": float(ps["is_stale"].mean()) if len(ps) else 0.0,
        "d0_item3_spikes": d0_item3,
    }


# ---------------------------------------------------------------------------------------------
# C0 Item 1: Per-bucket CTD-nearest cash vs. bucket future scale check
# ---------------------------------------------------------------------------------------------


def run_c0_item1_hedge_scale(
    elig_panel: pd.DataFrame,
    marked_dates: Sequence[date],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    fut_marks: Mapping[str, pd.DataFrame],
    rate_lookup: Mapping[date, float],
) -> dict[str, Any]:
    """C0.1: per bucket, nearest-CTD eligible bond hedged with bucket future (corr & beta)."""
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = elig_panel.loc[elig_panel["d"].isin(day_to_idx)].copy()
    sub["day_idx"] = sub["d"].map(day_to_idx).astype("int64")

    rows: list[dict[str, Any]] = []
    all_pass = True
    for bucket in HEDGE_BUCKETS:
        target_y = CTD_GRADE_MONTHS[bucket][0] / 12.0
        b_df = sub.loc[sub["hedge_bucket"].eq(bucket)].copy()
        b_df["dist"] = (b_df["rem_years_dec"] - target_y).abs()
        picked = (
            b_df.sort_values(["day_idx", "dist", "cusip"])
            .drop_duplicates("day_idx", keep="first")
            .set_index("day_idx")["cusip"]
            .to_dict()
        )
        fm = fut_marks[bucket]
        mark_px = fm["mark_px"].to_numpy(dtype=np.float64)
        prev_px = fm["prev_px"].to_numpy(dtype=np.float64)
        dv01_f = fm["dv01_bp"].to_numpy(dtype=np.float64)

        cash_rets: list[float] = []
        fut_rets: list[float] = []
        for i in range(1, len(marked_dates)):
            if is_early_close(marked_dates[i]) or is_early_close(marked_dates[i - 1]):
                continue
            c_prev = picked.get(i - 1)
            if c_prev is None:
                continue
            q0 = bond_lookup.get((i - 1, str(c_prev)))
            q1 = bond_lookup.get((i, str(c_prev)))
            if q0 is None or q1 is None or q0.is_spike or q1.is_spike:
                continue
            dfut = mark_px[i] - prev_px[i]
            if not math.isfinite(dfut):
                continue
            n_cpn = q0.n_coupons_rem - q1.n_coupons_rem
            fin, _ = financing_cost_per_100(
                q0.settle_date, q1.settle_date, q0.dirty_eod_px, rate_lookup
            )
            c_bp = (q1.dirty_eod_px - q0.dirty_eod_px + n_cpn * q0.coupon_pct / 2.0 - fin) / (
                q0.eod_dv01_100
            )
            # Long future return in yield bp (positive when yields fall, same sign as long cash).
            f_bp = 100.0 * dfut / dv01_f[i - 1]
            cash_rets.append(float(c_bp))
            fut_rets.append(float(f_bp))

        x = np.asarray(fut_rets, dtype=np.float64)
        y = np.asarray(cash_rets, dtype=np.float64)
        corr = float(np.corrcoef(x, y)[0, 1]) if len(x) > 2 else math.nan
        # Regression slope of cash return on long-future return (target ~ 1.0).
        xc = x - x.mean()
        yc = y - y.mean()
        slope = float((xc @ yc) / (xc @ xc)) if float(xc @ xc) > 0 else math.nan
        passed = bool(math.isfinite(corr) and corr >= 0.90 and 0.85 <= slope <= 1.15)
        if not passed:
            all_pass = False
        rows.append(
            {
                "bucket": bucket,
                "target_ctd_years": target_y,
                "n_days": len(x),
                "corr": corr,
                "slope_cash_on_fut": slope,
                "passed": passed,
            }
        )
    return {"passed_all": all_pass, "by_bucket": rows}


# ---------------------------------------------------------------------------------------------
# Desk-v1 fitted range guard (NEVER logs or prints parameters)
# ---------------------------------------------------------------------------------------------


def desk_order_cost_in_range(
    models: Mapping[str, desk_cost.DeskCost],
    instrument: str,
    dv01_k: float,
) -> float | None:
    """Return ``order_cost_bp(dv01_k)`` if ``dv01_k`` lies inside ``[dv01_min_k, dv01_max_k]``."""
    m = models[instrument]
    if dv01_k < m.dv01_min_k or dv01_k > m.dv01_max_k:
        return None
    return float(m.order_cost_bp(dv01_k))


def pre_return_round_trip_table(
    models: Mapping[str, desk_cost.DeskCost],
) -> list[dict[str, Any]]:
    """Public 3k-DV01 4-order round-trip table (futures single-hedge & cash-vs-cash same-bucket)."""
    combos: tuple[tuple[str, str, str], ...] = (
        ("ZT", "UST2YR", "[1.5, 2.5)"),
        ("ZT", "UST3YR", "[2.5, 3.5)"),
        ("ZF", "UST3YR", "[3.5, 4.0)"),
        ("ZF", "UST5YR", "[4.0, 6.0)"),
        ("ZF", "UST7YR", "[6.0, 6.5)"),
        ("ZN", "UST7YR", "[6.5, 8.5)"),
        ("TN", "UST10YR", "[8.5, 12.0)"),
        ("ZB", "UST10YR", "[12.0, 15.0)"),
        ("ZB", "UST20YR", "[15.0, 22.0)"),
        ("UB", "UST20YR", "[22.0, 25.0)"),
        ("UB", "UST30YR", "[25.0, 30.0]"),
    )
    rows: list[dict[str, Any]] = []
    for fut_root, cash_b, rng in combos:
        c_cash = models[cash_b].order_cost_bp(DECISION_DV01_K)
        c_fut = models[fut_root].order_cost_bp(DECISION_DV01_K)
        rows.append(
            {
                "hedge_bucket": fut_root,
                "cash_bucket": cash_b,
                "maturity_range": rng,
                "futures_4order_rt_bp": 2.0 * (c_cash + c_fut),
                "cash_same_bucket_4order_rt_bp": 4.0 * c_cash,
            }
        )
    return rows


# ---------------------------------------------------------------------------------------------
# Hedge construction (18b two-future bracket & 18c two-cash fair-bond bracket)
# ---------------------------------------------------------------------------------------------


def build_futures_bracket_hedge(
    *,
    bucket: str,
    bond_mod_dur: float,
    day_idx: int,
    fut_ctd_durs: Mapping[str, FloatArray],
    desk_models: Mapping[str, desk_cost.DeskCost],
) -> tuple[tuple[HedgeLegSpec, ...], bool, str]:
    """Construct 18b two-future bracketing hedge matching DV01 and modified duration."""
    b_pos = HEDGE_BUCKETS.index(bucket)
    d_self = float(fut_ctd_durs[bucket][day_idx])

    # Choose adjacent neighbor on the side of bond_mod_dur.
    if bond_mod_dur < d_self:
        if b_pos == 0:
            return (
                (HedgeLegSpec(instrument=bucket, cost_bucket=bucket, weight=1.0),),
                True,
                ("outer_short_edge"),
            )
        r_lo, r_hi = HEDGE_BUCKETS[b_pos - 1], bucket
    elif bond_mod_dur > d_self:
        if b_pos == len(HEDGE_BUCKETS) - 1:
            return (
                (HedgeLegSpec(instrument=bucket, cost_bucket=bucket, weight=1.0),),
                True,
                ("outer_long_edge"),
            )
        r_lo, r_hi = bucket, HEDGE_BUCKETS[b_pos + 1]
    else:
        return (
            (HedgeLegSpec(instrument=bucket, cost_bucket=bucket, weight=1.0),),
            True,
            ("exact_ctd_match"),
        )

    d_lo = float(fut_ctd_durs[r_lo][day_idx])
    d_hi = float(fut_ctd_durs[r_hi][day_idx])
    if not (d_lo < bond_mod_dur < d_hi):
        return (
            (HedgeLegSpec(instrument=bucket, cost_bucket=bucket, weight=1.0),),
            True,
            ("duration_not_bracketed"),
        )

    w_hi = (bond_mod_dur - d_lo) / (d_hi - d_lo)
    w_lo = 1.0 - w_hi
    k_lo = DECISION_DV01_K * w_lo
    k_hi = DECISION_DV01_K * w_hi
    if (
        desk_order_cost_in_range(desk_models, r_lo, k_lo) is None
        or desk_order_cost_in_range(desk_models, r_hi, k_hi) is None
    ):
        return (
            (HedgeLegSpec(instrument=bucket, cost_bucket=bucket, weight=1.0),),
            True,
            ("outside_desk_fitted_range"),
        )
    return (
        (
            HedgeLegSpec(instrument=r_lo, cost_bucket=r_lo, weight=w_lo),
            HedgeLegSpec(instrument=r_hi, cost_bucket=r_hi, weight=w_hi),
        ),
        False,
        "",
    )


def build_cash_bracket_hedge(
    *,
    bought_cusip: str,
    bond_rem_years: float,
    bond_mod_dur: float,
    day_elig: pd.DataFrame,
    excluded_longs: set[str],
    desk_models: Mapping[str, desk_cost.DeskCost],
) -> tuple[tuple[HedgeLegSpec, ...], bool, str] | None:
    """Construct 18c two-cash fair-bond bracketing hedge (``|s| < 1.0``, within 3y)."""
    fair = day_elig.loc[
        day_elig["surprise_s"].notna()
        & day_elig["surprise_s"].abs().lt(FAIR_S_LIMIT)
        & day_elig["cusip"].ne(bought_cusip)
        & ~day_elig["cusip"].isin(excluded_longs)
    ]
    if fair.empty:
        return None

    rem = fair["rem_years_dec"].to_numpy(dtype=np.float64)
    shorter_mask = (rem < bond_rem_years) & ((bond_rem_years - rem) <= CASH_HEDGE_MAX_MAT_GAP)
    longer_mask = (rem > bond_rem_years) & ((rem - bond_rem_years) <= CASH_HEDGE_MAX_MAT_GAP)

    def _single_nearest(reason: str) -> tuple[tuple[HedgeLegSpec, ...], bool, str]:
        f_copy = fair.assign(dist=(fair["rem_years_dec"] - bond_rem_years).abs())
        best = f_copy.sort_values(["dist", "cusip"], kind="mergesort").iloc[0]
        return (
            (
                HedgeLegSpec(
                    instrument=str(best["cusip"]),
                    cost_bucket=str(best["cash_bucket"]),
                    weight=1.0,
                ),
            ),
            True,
            reason,
        )

    if not shorter_mask.any() or not longer_mask.any():
        return _single_nearest("missing_side_within_3y")

    short_df = fair.loc[shorter_mask].assign(dist=bond_rem_years - rem[shorter_mask])
    long_df = fair.loc[longer_mask].assign(dist=rem[longer_mask] - bond_rem_years)
    leg_l = short_df.sort_values(["dist", "cusip"], kind="mergesort").iloc[0]
    leg_h = long_df.sort_values(["dist", "cusip"], kind="mergesort").iloc[0]

    d_l = float(leg_l["buy_mod_dur"])
    d_h = float(leg_h["buy_mod_dur"])
    if not (d_l < bond_mod_dur < d_h):
        return _single_nearest("duration_not_bracketed")

    w_h = (bond_mod_dur - d_l) / (d_h - d_l)
    w_l = 1.0 - w_h
    c_l = str(leg_l["cash_bucket"])
    c_h = str(leg_h["cash_bucket"])
    if (
        desk_order_cost_in_range(desk_models, c_l, DECISION_DV01_K * w_l) is None
        or desk_order_cost_in_range(desk_models, c_h, DECISION_DV01_K * w_h) is None
    ):
        return _single_nearest("outside_desk_fitted_range")
    return (
        (
            HedgeLegSpec(instrument=str(leg_l["cusip"]), cost_bucket=c_l, weight=w_l),
            HedgeLegSpec(instrument=str(leg_h["cusip"]), cost_bucket=c_h, weight=w_h),
        ),
        False,
        "",
    )


# ---------------------------------------------------------------------------------------------
# Scheduled exit calendar & trade selection (18b H1, 18c H1, C0 Placebo, Delay +1d)
# ---------------------------------------------------------------------------------------------


def compute_scheduled_exit_idx(
    entry_idx: int,
    marked_dates: Sequence[date],
    *,
    hold_sessions: int = HOLD_SESSIONS,
) -> int | None:
    """Scheduled exit index ``entry_idx + hold_sessions``, shifted past any early-close day."""
    idx = entry_idx + hold_sessions
    while idx < len(marked_dates) and is_early_close(marked_dates[idx]):
        idx += 1
    return idx if idx < len(marked_dates) else None


def resolve_actual_exit_idx(
    sched_exit_idx: int,
    cusips: Sequence[str],
    marked_dates: Sequence[date],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
) -> int:
    """Resolve exit session under 18b spike rule (up to 3 full sessions after scheduled exit)."""
    n_days = len(marked_dates)

    def _all_pass(d_i: int) -> bool:
        for c in cusips:
            q = bond_lookup.get((d_i, c))
            if q is None or q.is_spike:
                return False
        return True

    if _all_pass(sched_exit_idx):
        return sched_exit_idx

    # Try up to EXIT_SPIKE_MAX_DELAY subsequent full sessions (bounded by window end).
    cur = sched_exit_idx
    tried = 0
    last_full = sched_exit_idx
    while tried < EXIT_SPIKE_MAX_DELAY:
        cur += 1
        while cur < n_days and is_early_close(marked_dates[cur]):
            cur += 1
        if cur >= n_days:
            break
        last_full = cur
        tried += 1
        if _all_pass(cur):
            return cur
    return last_full


def _pick_day_long_candidates(
    day_idx: int,
    by_day_bucket: Mapping[tuple[int, str], pd.DataFrame],
    held_cusips: set[str],
    open_per_bucket: Mapping[str, int],
    *,
    threshold: float,
    max_open_per_bucket: int | None,
) -> list[tuple[str, pd.Series]]:
    """Select at most one unheld bond with ``s >= threshold`` per hedge bucket on ``day_idx``."""
    picks: list[tuple[str, pd.Series]] = []
    picked_today: set[str] = set()
    for bucket in HEDGE_BUCKETS:
        if max_open_per_bucket is not None and open_per_bucket[bucket] >= max_open_per_bucket:
            continue
        grp = by_day_bucket.get((day_idx, bucket))
        if grp is None or grp.empty:
            continue
        cands = grp.loc[grp["surprise_s"].ge(threshold)].sort_values(
            ["surprise_s", "cusip"], ascending=[False, True], kind="mergesort"
        )
        for _, row in cands.iterrows():
            cusip = str(row["cusip"])
            if cusip not in held_cusips and cusip not in picked_today:
                picks.append((bucket, row))
                picked_today.add(cusip)
                break
    return picks


def _build_hedge_for_pick(
    *,
    hedge_kind: str,
    single_futures_hedge: bool,
    bucket: str,
    cusip: str,
    rem_y: float,
    mod_dur: float,
    day_idx: int,
    day_elig: pd.DataFrame,
    all_longs: set[str],
    fut_ctd_durs: Mapping[str, FloatArray],
    desk_models: Mapping[str, desk_cost.DeskCost],
) -> tuple[tuple[HedgeLegSpec, ...], bool, str] | None:
    """Dispatch futures-bracket, single-future, or cash-bracket hedge construction."""
    if hedge_kind == "futures":
        if single_futures_hedge:
            return (HedgeLegSpec(instrument=bucket, cost_bucket=bucket, weight=1.0),), False, ""
        return build_futures_bracket_hedge(
            bucket=bucket,
            bond_mod_dur=mod_dur,
            day_idx=day_idx,
            fut_ctd_durs=fut_ctd_durs,
            desk_models=desk_models,
        )
    return build_cash_bracket_hedge(
        bought_cusip=cusip,
        bond_rem_years=rem_y,
        bond_mod_dur=mod_dur,
        day_elig=day_elig,
        excluded_longs=all_longs,
        desk_models=desk_models,
    )


def select_cres1_intents(
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    *,
    hedge_kind: str,
    fut_ctd_durs: Mapping[str, FloatArray],
    desk_models: Mapping[str, desk_cost.DeskCost],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote] | None = None,
    hold_sessions: int = HOLD_SESSIONS,
    threshold: float = S_THRESHOLD,
    max_open_per_bucket: int | None = None,
    single_futures_hedge: bool = False,
) -> list[TradeIntent]:
    """Select causal 13:00 ET trade intents for 18b H1 or 18c H1.

    When ``bond_lookup`` is passed, only prior days' execution/exit outcomes (public by 13:00 ET
    the next day) update held-position state. Day ``i``'s own ``eod_px`` never affects day ``i``'s
    trade intents.
    """
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = scored.loc[scored["d"].isin(day_to_idx)].copy()
    by_day: dict[int, pd.DataFrame] = {}
    by_day_bucket: dict[tuple[int, str], pd.DataFrame] = {}
    for d_val, grp in sub.groupby("d", sort=False):
        if isinstance(d_val, date):
            d_i = day_to_idx[d_val]
            by_day[d_i] = grp
            for b_val, b_grp in grp.groupby("hedge_bucket", sort=False):
                by_day_bucket[(d_i, str(b_val))] = b_grp

    intents: list[TradeIntent] = []
    active_trades: list[tuple[str, str, int]] = []

    for i, day in enumerate(marked_dates):
        if is_early_close(day):
            continue
        sched_exit = compute_scheduled_exit_idx(i, marked_dates, hold_sessions=hold_sessions)
        if sched_exit is None:
            continue
        active_trades = [t for t in active_trades if t[2] >= i]
        held_cusips = {t[0] for t in active_trades}
        open_per_bucket = {b: sum(1 for t in active_trades if t[1] == b) for b in HEDGE_BUCKETS}

        day_picks = _pick_day_long_candidates(
            i,
            by_day_bucket,
            held_cusips,
            open_per_bucket,
            threshold=threshold,
            max_open_per_bucket=max_open_per_bucket,
        )
        all_longs = held_cusips | {str(row["cusip"]) for _, row in day_picks}
        day_elig = by_day.get(i, pd.DataFrame())
        for bucket, row in day_picks:
            cusip = str(row["cusip"])
            rem_y = float(row["rem_years_dec"])
            mod_dur = float(row["buy_mod_dur"])
            built = _build_hedge_for_pick(
                hedge_kind=hedge_kind,
                single_futures_hedge=single_futures_hedge,
                bucket=bucket,
                cusip=cusip,
                rem_y=rem_y,
                mod_dur=mod_dur,
                day_idx=i,
                day_elig=day_elig,
                all_longs=all_longs,
                fut_ctd_durs=fut_ctd_durs,
                desk_models=desk_models,
            )
            if built is None:
                continue
            legs, used_fb, fb_reason = built
            intents.append(
                TradeIntent(
                    decision_idx=i,
                    entry_idx=i,
                    sched_exit_idx=sched_exit,
                    cusip=cusip,
                    hedge_bucket=bucket,
                    cash_bucket=str(row["cash_bucket"]),
                    entry_s=float(row["surprise_s"]),
                    entry_r_bp=float(row["resid_bp"]),
                    entry_rem_years=rem_y,
                    entry_mod_dur_buy=mod_dur,
                    hedge_kind=hedge_kind,
                    hedge_legs=legs,
                    used_fallback=used_fb,
                    fallback_reason=fb_reason,
                )
            )
            if bond_lookup is None:
                active_trades.append((cusip, bucket, sched_exit))
            else:
                cash_legs = [cusip, *(lg.instrument for lg in legs if hedge_kind == "cash")]
                entry_ok = all(
                    (q := bond_lookup.get((i, c))) is not None and not q.is_spike for c in cash_legs
                )
                if entry_ok:
                    act_exit = resolve_actual_exit_idx(
                        sched_exit, cash_legs, marked_dates, bond_lookup
                    )
                    active_trades.append((cusip, bucket, act_exit))
    return intents


def select_placebo_intents(
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    *,
    fut_ctd_durs: Mapping[str, FloatArray],
    desk_models: Mapping[str, desk_cost.DeskCost],
    hold_sessions: int = HOLD_SESSIONS,
    seed: int = PLACEBO_SEED,
) -> list[TradeIntent]:
    """C0.4 placebo: one random eligible bond per bucket per full day (seed 20261208)."""
    rng = np.random.default_rng(seed)
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = scored.loc[scored["d"].isin(day_to_idx)].copy()
    by_day_bucket: dict[tuple[int, str], pd.DataFrame] = {}
    for (d_val, bucket), grp in sub.groupby(["d", "hedge_bucket"], sort=False):
        if isinstance(d_val, date):
            by_day_bucket[(day_to_idx[d_val], str(bucket))] = grp.sort_values(
                "cusip", kind="mergesort"
            ).reset_index(drop=True)

    intents: list[TradeIntent] = []
    for i, day in enumerate(marked_dates):
        if is_early_close(day):
            continue
        sched_exit = compute_scheduled_exit_idx(i, marked_dates, hold_sessions=hold_sessions)
        if sched_exit is None:
            continue
        for bucket in HEDGE_BUCKETS:
            day_grp = by_day_bucket.get((i, bucket))
            if day_grp is None or day_grp.empty:
                continue
            pick = int(rng.integers(0, len(day_grp)))
            row = day_grp.iloc[pick]
            mod_dur = float(row["buy_mod_dur"])
            legs, used_fb, fb_reason = build_futures_bracket_hedge(
                bucket=bucket,
                bond_mod_dur=mod_dur,
                day_idx=i,
                fut_ctd_durs=fut_ctd_durs,
                desk_models=desk_models,
            )
            s_val = float(row["surprise_s"]) if pd.notna(row["surprise_s"]) else float("nan")
            intents.append(
                TradeIntent(
                    decision_idx=i,
                    entry_idx=i,
                    sched_exit_idx=sched_exit,
                    cusip=str(row["cusip"]),
                    hedge_bucket=bucket,
                    cash_bucket=str(row["cash_bucket"]),
                    entry_s=s_val,
                    entry_r_bp=float(row["resid_bp"]),
                    entry_rem_years=float(row["rem_years_dec"]),
                    entry_mod_dur_buy=mod_dur,
                    hedge_kind="futures",
                    hedge_legs=legs,
                    used_fallback=used_fb,
                    fallback_reason=fb_reason,
                )
            )
    return intents


def shift_intents_plus_one_session(
    intents: Sequence[TradeIntent],
    marked_dates: Sequence[date],
    *,
    hold_sessions: int = HOLD_SESSIONS,
) -> list[TradeIntent]:
    """Shift trade list +1 full marked session (Gate 4 delay check)."""
    n_days = len(marked_dates)
    shifted: list[TradeIntent] = []
    for spec in intents:
        new_e0 = spec.entry_idx + 1
        while new_e0 < n_days and is_early_close(marked_dates[new_e0]):
            new_e0 += 1
        if new_e0 >= n_days:
            continue
        new_exit = compute_scheduled_exit_idx(new_e0, marked_dates, hold_sessions=hold_sessions)
        if new_exit is None:
            continue
        shifted.append(
            TradeIntent(
                decision_idx=spec.decision_idx,
                entry_idx=new_e0,
                sched_exit_idx=new_exit,
                cusip=spec.cusip,
                hedge_bucket=spec.hedge_bucket,
                cash_bucket=spec.cash_bucket,
                entry_s=spec.entry_s,
                entry_r_bp=spec.entry_r_bp,
                entry_rem_years=spec.entry_rem_years,
                entry_mod_dur_buy=spec.entry_mod_dur_buy,
                hedge_kind=spec.hedge_kind,
                hedge_legs=spec.hedge_legs,
                used_fallback=spec.used_fallback,
                fallback_reason=spec.fallback_reason,
            )
        )
    return shifted


# ---------------------------------------------------------------------------------------------
# Reconciled daily MTM + trade-level simulation engine (18b futures & 18c cash hedges)
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class _DailyAccum:
    """Daily mark-to-market accumulators across all open trades."""

    cash_gross: FloatArray
    hedge_gross: FloatArray
    specials: FloatArray
    cost: FloatArray
    stress_cost: FloatArray
    open_trades: IntArray
    new_entries: IntArray
    hedge_rolls: IntArray


def _cash_leg_daily_path(
    cusip: str,
    e0: int,
    e1: int,
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    rate_lookup: Mapping[date, float],
    *,
    skip_mtm: NDArray[np.bool_] | None = None,
    specials_lookup: Mapping[tuple[date, str], float] | None = None,
    night_to_op: Mapping[date, date] | None = None,
) -> tuple[FloatArray, FloatArray, bool, int]:
    """Daily long cash-bond return path (bp) from ``e0`` to ``e1`` with joint-trade spike spanning.

    Returns ``(daily_gc_gross_bp, daily_specials_bp, had_special, financed_nights)`` of length
    ``e1 - e0``. On intermediate days where ``skip_mtm[k]`` is True, defers the MTM update so
    the next clean session spans the exact price change, coupons, and calendar-night financing
    jointly with the hedge leg (exact telescoping sum to ``< 1e-12``).
    """
    q0 = bond_lookup[(e0, cusip)]
    dv01_100 = q0.eod_dv01_100
    entry_dirty = q0.dirty_eod_px
    cpn = q0.coupon_pct
    steps = e1 - e0
    gc_ret = np.zeros(steps, dtype=np.float64)
    spec_ret = np.zeros(steps, dtype=np.float64)
    had_spec = False
    nights_total = 0

    prev_dirty_mark = q0.dirty_eod_px
    prev_settle = q0.settle_date
    prev_n_rem = q0.n_coupons_rem

    for k, d_idx in enumerate(range(e0 + 1, e1 + 1)):
        q = bond_lookup.get((d_idx, cusip))
        if q is None:
            msg = f"missing EOD quote for {cusip} at day_idx={d_idx}"
            raise KeyError(msg)
        if skip_mtm is not None and bool(skip_mtm[k]):
            continue
        cur_dirty_mark = q.dirty_eod_px
        n_cpn_paid = prev_n_rem - q.n_coupons_rem
        if n_cpn_paid < 0:
            msg = f"negative coupon step for {cusip} at day_idx={d_idx}"
            raise ValueError(msg)
        fin_cash, nights = financing_cost_per_100(
            prev_settle, q.settle_date, entry_dirty, rate_lookup
        )
        gc_ret[k] = (cur_dirty_mark - prev_dirty_mark + n_cpn_paid * cpn / 2.0 - fin_cash) / (
            dv01_100
        )
        nights_total += nights
        if specials_lookup is not None and night_to_op is not None:
            sp_cash, h_sp = short_specials_cost_per_100(
                prev_settle,
                q.settle_date,
                cusip=cusip,
                entry_dirty_px=entry_dirty,
                specials_lookup=specials_lookup,
                night_to_op=night_to_op,
            )
            spec_ret[k] = sp_cash / dv01_100
            had_spec = had_spec or h_sp
        prev_dirty_mark = cur_dirty_mark
        prev_settle = q.settle_date
        prev_n_rem = q.n_coupons_rem

    return gc_ret, spec_ret, had_spec, nights_total


def _cash_order_stress_cost(
    base_cost_bp: float,
    day: date,
    half_spread_bp: float,
) -> float:
    """Gate 5 stressed cash order cost: ``max(m * desk_v1, survey_half_spread_bp)``."""
    mult = 2.0 if in_mar_apr_2020(day) else 1.0
    return max(mult * base_cost_bp, half_spread_bp)


@dataclass(frozen=True, slots=True, kw_only=True)
class _HedgeOutcome:
    """Accumulated hedge leg paths and costs for one trade."""

    hedge_gc: FloatArray
    hedge_spec: FloatArray
    had_special: bool
    entry_cost: float
    exit_cost: float
    entry_stress: float
    exit_stress: float
    roll_cost_sum: float
    roll_stress_sum: float
    n_rolls: int


def _accumulate_hedge_legs(
    spec: TradeIntent,
    e0: int,
    e1: int,
    *,
    skip_mtm: NDArray[np.bool_],
    marked_dates: Sequence[date],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    fut_arrays: Mapping[str, tuple[FloatArray, FloatArray, NDArray[np.bool_], FloatArray]],
    rate_lookup: Mapping[date, float],
    specials_lookup: Mapping[tuple[date, str], float],
    night_to_op: Mapping[date, date],
    desk_models: Mapping[str, desk_cost.DeskCost],
    acc: _DailyAccum,
) -> _HedgeOutcome:
    """Evaluate all futures or cash hedge legs for one trade (joint-trade spike spanning)."""
    d0, d1 = marked_dates[e0], marked_dates[e1]
    steps = e1 - e0
    hedge_gc = np.zeros(steps, dtype=np.float64)
    hedge_spec = np.zeros(steps, dtype=np.float64)
    had_special = False
    entry_cost = exit_cost = entry_stress = exit_stress = roll_cost_sum = roll_stress_sum = 0.0
    n_rolls = 0

    for leg in spec.hedge_legs:
        w = leg.weight
        k_leg = DECISION_DV01_K * w
        leg_one_raw = desk_models[leg.cost_bucket].order_cost_bp(k_leg)
        leg_one_bp = w * leg_one_raw
        entry_cost += leg_one_bp
        exit_cost += leg_one_bp

        if spec.hedge_kind == "futures":
            entry_stress += (2.0 if in_mar_apr_2020(d0) else 1.0) * leg_one_bp
            exit_stress += (2.0 if in_mar_apr_2020(d1) else 1.0) * leg_one_bp
            mark_px, prev_px, roll_out, fut_dv01 = fut_arrays[leg.instrument]
            dv01_e0 = float(fut_dv01[e0])
            pending_fut = 0.0
            for k, d_idx in enumerate(range(e0 + 1, e1 + 1)):
                pending_fut += -w * 100.0 * float(mark_px[d_idx] - prev_px[d_idx]) / dv01_e0
                if not bool(skip_mtm[k]):
                    hedge_gc[k] += pending_fut
                    pending_fut = 0.0
                if d_idx < e1 and roll_out[d_idx]:
                    r_fee = 2.0 * leg_one_bp
                    m_r = 2.0 if in_mar_apr_2020(marked_dates[d_idx]) else 1.0
                    acc.cost[d_idx] += r_fee
                    acc.stress_cost[d_idx] += m_r * r_fee
                    acc.hedge_rolls[d_idx] += 1
                    roll_cost_sum += r_fee
                    roll_stress_sum += m_r * r_fee
                    n_rolls += 1
        else:
            lq0, lq1 = bond_lookup[(e0, leg.instrument)], bond_lookup[(e1, leg.instrument)]
            entry_stress += w * _cash_order_stress_cost(leg_one_raw, d0, lq0.survey_half_spread_bp)
            exit_stress += w * _cash_order_stress_cost(leg_one_raw, d1, lq1.survey_half_spread_bp)
            l_gc, l_sp, l_had, _ = _cash_leg_daily_path(
                leg.instrument,
                e0,
                e1,
                bond_lookup,
                rate_lookup,
                skip_mtm=skip_mtm,
                specials_lookup=specials_lookup,
                night_to_op=night_to_op,
            )
            hedge_gc += -w * l_gc
            hedge_spec += -w * l_sp
            had_special = had_special or l_had

    return _HedgeOutcome(
        hedge_gc=hedge_gc,
        hedge_spec=hedge_spec,
        had_special=had_special,
        entry_cost=entry_cost,
        exit_cost=exit_cost,
        entry_stress=entry_stress,
        exit_stress=exit_stress,
        roll_cost_sum=roll_cost_sum,
        roll_stress_sum=roll_stress_sum,
        n_rolls=n_rolls,
    )


def _simulate_single_intent(
    spec: TradeIntent,
    *,
    marked_dates: Sequence[date],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    fut_arrays: Mapping[str, tuple[FloatArray, FloatArray, NDArray[np.bool_], FloatArray]],
    rate_lookup: Mapping[date, float],
    specials_lookup: Mapping[tuple[date, str], float],
    night_to_op: Mapping[date, date],
    desk_models: Mapping[str, desk_cost.DeskCost],
    acc: _DailyAccum,
) -> TradeResult | None:
    """Simulate one 18b or 18c trade; returns None if entry fails the 10 bp spike check."""
    e0 = spec.entry_idx
    cash_cusips = [
        spec.cusip,
        *(lg.instrument for lg in spec.hedge_legs if spec.hedge_kind == "cash"),
    ]
    for c in cash_cusips:
        q = bond_lookup.get((e0, c))
        if q is None or q.is_spike:
            return None

    e1 = resolve_actual_exit_idx(spec.sched_exit_idx, cash_cusips, marked_dates, bond_lookup)
    d0, d1 = marked_dates[e0], marked_dates[e1]
    # Joint-trade intermediate spike mask: if any cash leg fails the 10 bp check on an intermediate
    # session (< e1), span both cash and hedge MTM together to the next clean session (PROCESS 2b).
    skip_mtm = np.array(
        [
            d_idx < e1 and any(bond_lookup[(d_idx, c)].is_spike for c in cash_cusips)
            for d_idx in range(e0 + 1, e1 + 1)
        ],
        dtype=bool,
    )

    b_gc, _, _, fin_days = _cash_leg_daily_path(
        spec.cusip, e0, e1, bond_lookup, rate_lookup, skip_mtm=skip_mtm
    )
    b_cost_one = desk_models[spec.cash_bucket].order_cost_bp(DECISION_DV01_K)
    b_q0, b_q1 = bond_lookup[(e0, spec.cusip)], bond_lookup[(e1, spec.cusip)]
    h = _accumulate_hedge_legs(
        spec,
        e0,
        e1,
        skip_mtm=skip_mtm,
        marked_dates=marked_dates,
        bond_lookup=bond_lookup,
        fut_arrays=fut_arrays,
        rate_lookup=rate_lookup,
        specials_lookup=specials_lookup,
        night_to_op=night_to_op,
        desk_models=desk_models,
        acc=acc,
    )
    entry_cost = b_cost_one + h.entry_cost
    exit_cost = b_cost_one + h.exit_cost
    entry_stress = (
        _cash_order_stress_cost(b_cost_one, d0, b_q0.survey_half_spread_bp) + h.entry_stress
    )
    exit_stress = (
        _cash_order_stress_cost(b_cost_one, d1, b_q1.survey_half_spread_bp) + h.exit_stress
    )

    acc.cost[e0] += entry_cost
    acc.cost[e1] += exit_cost
    acc.stress_cost[e0] += entry_stress
    acc.stress_cost[e1] += exit_stress
    acc.new_entries[e0] += 1
    sl = slice(e0 + 1, e1 + 1)
    hedge_tot = h.hedge_gc + h.hedge_spec
    acc.cash_gross[sl] += b_gc
    acc.hedge_gross[sl] += hedge_tot
    acc.specials[sl] += h.hedge_spec
    acc.open_trades[sl] += 1

    cash_sum = float(b_gc.sum())
    hedge_sum = float(hedge_tot.sum())
    gross_sum = cash_sum + hedge_sum
    rt_bp = entry_cost + exit_cost
    total_cost = rt_bp + h.roll_cost_sum
    stress_total = entry_stress + exit_stress + h.roll_stress_sum
    return TradeResult(
        decision_date=marked_dates[spec.decision_idx],
        entry_date=d0,
        sched_exit_date=marked_dates[spec.sched_exit_idx],
        exit_date=d1,
        exit_delay_sessions=e1 - spec.sched_exit_idx,
        cusip=spec.cusip,
        hedge_bucket=spec.hedge_bucket,
        cash_bucket=spec.cash_bucket,
        hedge_kind=spec.hedge_kind,
        n_hedge_legs=len(spec.hedge_legs),
        used_fallback=spec.used_fallback,
        fallback_reason=spec.fallback_reason,
        entry_s=spec.entry_s,
        entry_r_bp=spec.entry_r_bp,
        entry_rem_years=spec.entry_rem_years,
        entry_dv01_100=b_q0.eod_dv01_100,
        cash_gross_bp=cash_sum,
        hedge_gross_bp=hedge_sum,
        specials_bp=float(h.hedge_spec.sum()),
        had_special_short=h.had_special,
        gross_bp=gross_sum,
        session1_gross_bp=float(b_gc[0] + hedge_tot[0]),
        rt_bp=rt_bp,
        roll_cost_bp=h.roll_cost_sum,
        cost_bp=total_cost,
        stress_cost_bp=stress_total,
        net_bp=gross_sum - total_cost,
        stress_net_bp=gross_sum - stress_total,
        n_rolls=h.n_rolls,
        financed_days=fin_days,
    )


def simulate_intents(
    intents: Sequence[TradeIntent],
    marked_dates: Sequence[date],
    *,
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    fut_marks: Mapping[str, pd.DataFrame],
    rate_lookup: Mapping[date, float],
    specials_lookup: Mapping[tuple[date, str], float],
    night_to_op: Mapping[date, date],
    desk_models: Mapping[str, desk_cost.DeskCost],
) -> SimulationResult:
    """Simulate trades with exact daily-to-trade P&L conservation (error < 1e-9 bp)."""
    n_days = len(marked_dates)
    acc = _DailyAccum(
        cash_gross=np.zeros(n_days, dtype=np.float64),
        hedge_gross=np.zeros(n_days, dtype=np.float64),
        specials=np.zeros(n_days, dtype=np.float64),
        cost=np.zeros(n_days, dtype=np.float64),
        stress_cost=np.zeros(n_days, dtype=np.float64),
        open_trades=np.zeros(n_days, dtype=np.int64),
        new_entries=np.zeros(n_days, dtype=np.int64),
        hedge_rolls=np.zeros(n_days, dtype=np.int64),
    )
    fut_arrays = {
        root: (
            df["mark_px"].to_numpy(dtype=np.float64),
            df["prev_px"].to_numpy(dtype=np.float64),
            df["roll_out"].to_numpy(dtype=bool),
            df["dv01_bp"].to_numpy(dtype=np.float64),
        )
        for root, df in fut_marks.items()
    }
    records: list[TradeResult] = []
    skipped = 0
    for spec in intents:
        res = _simulate_single_intent(
            spec,
            marked_dates=marked_dates,
            bond_lookup=bond_lookup,
            fut_arrays=fut_arrays,
            rate_lookup=rate_lookup,
            specials_lookup=specials_lookup,
            night_to_op=night_to_op,
            desk_models=desk_models,
            acc=acc,
        )
        if res is None:
            skipped += 1
        else:
            records.append(res)

    daily_gross = acc.cash_gross + acc.hedge_gross
    daily_net = daily_gross - acc.cost
    daily_stress_net = daily_gross - acc.stress_cost
    daily_df = pd.DataFrame(
        {
            "date": list(marked_dates),
            "cash_gross_bp": acc.cash_gross,
            "hedge_gross_bp": acc.hedge_gross,
            "specials_bp": acc.specials,
            "gross_bp": daily_gross,
            "cost_bp": acc.cost,
            "stress_cost_bp": acc.stress_cost,
            "net_bp": daily_net,
            "stress_net_bp": daily_stress_net,
            "net_usd": daily_net * USD_PER_BP_UNIT,
            "open_trades": acc.open_trades,
            "new_entries": acc.new_entries,
            "hedge_rolls": acc.hedge_rolls,
        }
    )
    trades_df = pd.DataFrame([asdict(r) for r in records])
    t_gross = float(trades_df["gross_bp"].sum()) if len(trades_df) else 0.0
    t_cost = float(trades_df["cost_bp"].sum()) if len(trades_df) else 0.0
    t_net = float(trades_df["net_bp"].sum()) if len(trades_df) else 0.0
    t_snet = float(trades_df["stress_net_bp"].sum()) if len(trades_df) else 0.0

    g_err = abs(float(daily_gross.sum()) - t_gross)
    c_err = abs(float(acc.cost.sum()) - t_cost)
    n_err = abs(float(daily_net.sum()) - t_net)
    sn_err = abs(float(daily_stress_net.sum()) - t_snet)
    if max(g_err, c_err, n_err, sn_err) > 1e-9:
        msg = f"daily/trade conservation error: {g_err}, {c_err}, {n_err}, {sn_err}"
        raise RuntimeError(msg)
    return SimulationResult(
        daily=daily_df,
        trades=trades_df,
        skipped_entry_spike=skipped,
        reconcile_gross_err_bp=g_err,
        reconcile_cost_err_bp=c_err,
        reconcile_net_err_bp=n_err,
        reconcile_stress_net_err_bp=sn_err,
    )


# ---------------------------------------------------------------------------------------------
# Statistics, floored SE, gates, PCA exposure, decay, and reporting
# ---------------------------------------------------------------------------------------------


def newey_west_se(values: Sequence[float] | FloatArray | pd.Series, lag: int) -> float:
    """Bartlett Newey-West standard error of the sample mean with fixed ``lag``."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - float(v.mean())
    lrv = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        lrv += 2.0 * (1.0 - k / (lag + 1.0)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(lrv / n) if lrv > 0.0 else math.nan


def floored_t_stats(values: Sequence[float] | FloatArray | pd.Series) -> FlooredTStats:
    """Compute daily mean with ``SE = max(iid SE, NW lag 10, NW lag 21)`` (18b Gate 1)."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return FlooredTStats(
            n_days=n,
            mean_bp=0.0,
            sd_bp=0.0,
            se_iid_bp=math.nan,
            se_nw10_bp=math.nan,
            se_nw21_bp=math.nan,
            se_floor_bp=math.nan,
            t_floored=math.nan,
            t_nw10=math.nan,
            t_nw21=math.nan,
            sharpe_annual=math.nan,
        )
    mu = float(v.mean())
    sd = float(v.std(ddof=1))
    se_iid = sd / math.sqrt(n)
    se10 = newey_west_se(v, lag=10)
    se21 = newey_west_se(v, lag=21)
    se_floor = max(x for x in (se_iid, se10, se21) if math.isfinite(x))
    return FlooredTStats(
        n_days=n,
        mean_bp=mu,
        sd_bp=sd,
        se_iid_bp=se_iid,
        se_nw10_bp=se10,
        se_nw21_bp=se21,
        se_floor_bp=se_floor,
        t_floored=mu / se_floor if se_floor > 0 else math.nan,
        t_nw10=mu / se10 if math.isfinite(se10) and se10 > 0 else math.nan,
        t_nw21=mu / se21 if math.isfinite(se21) and se21 > 0 else math.nan,
        sharpe_annual=math.sqrt(TRADING_DAYS_PER_YEAR) * mu / sd if sd > 0 else math.nan,
    )


def evaluate_18b_gates(
    sim: SimulationResult,
    capped_sim: SimulationResult,
    delay_sim: SimulationResult,
) -> GateEvaluation:
    """Evaluate all five 18b/18c development gates."""
    net_stats = floored_t_stats(sim.daily["net_bp"])
    cap_stats = floored_t_stats(capped_sim.daily["net_bp"])

    dates_s = sim.daily["date"]
    years_s = pd.Series([d.year for d in dates_s], index=sim.daily.index)
    is_ma20 = pd.Series([in_mar_apr_2020(d) for d in dates_s], index=sim.daily.index)

    net_1819 = float(sim.daily.loc[years_s.isin([2018, 2019]), "net_bp"].sum())
    net_2020 = float(sim.daily.loc[years_s.eq(2020), "net_bp"].sum())
    net_ex_ma20 = float(sim.daily.loc[~is_ma20, "net_bp"].sum())

    n_tr = len(sim.trades)
    gross_tr = float(sim.trades["gross_bp"].mean()) if n_tr else 0.0
    rt_tr = float(sim.trades["rt_bp"].mean()) if n_tr else math.nan
    cost_tr = float(sim.trades["cost_bp"].mean()) if n_tr else math.nan
    g_over_rt = gross_tr / rt_tr if math.isfinite(rt_tr) and rt_tr > 0 else 0.0
    g_over_tot = gross_tr / cost_tr if math.isfinite(cost_tr) and cost_tr > 0 else 0.0

    del_tr_g = float(delay_sim.trades["gross_bp"].mean()) if len(delay_sim.trades) else 0.0
    del_day_g = float(delay_sim.daily["gross_bp"].mean())
    s1_mean = float(sim.trades["session1_gross_bp"].mean()) if n_tr else 0.0
    s1_share = s1_mean / gross_tr if gross_tr > 0 else float("inf")

    stress_day_net = float(sim.daily["stress_net_bp"].mean())
    stress_tr_net = float(sim.trades["stress_net_bp"].mean()) if n_tr else 0.0

    g1 = bool(
        net_stats.mean_bp > 0.0
        and math.isfinite(net_stats.t_floored)
        and net_stats.t_floored >= 2.0
    )
    g2 = bool(net_1819 > 0.0 and net_2020 > 0.0 and net_ex_ma20 > 0.0)
    g3 = bool(math.isfinite(g_over_rt) and g_over_rt >= 3.0)
    g4 = bool(del_tr_g > 0.0 and del_day_g > 0.0 and math.isfinite(s1_share) and s1_share <= 0.50)
    g5 = bool(stress_day_net > 0.0 and stress_tr_net > 0.0)
    return GateEvaluation(
        gate1_net_t_ge_2=g1,
        gate2_regime=g2,
        gate3_gross_ge_3x_rt=g3,
        gate4_delay_and_day1=g4,
        gate5_cost_stress_pos=g5,
        passed_all=bool(g1 and g2 and g3 and g4 and g5),
        t_net_floored=net_stats.t_floored,
        capped_t_net_floored=cap_stats.t_floored,
        net_2018_2019_bp=net_1819,
        net_2020_bp=net_2020,
        net_ex_mar_apr_2020_bp=net_ex_ma20,
        gross_over_rt=g_over_rt,
        gross_over_total_cost=g_over_tot,
        delay1_gross_trade_bp=del_tr_g,
        delay1_gross_daily_bp=del_day_g,
        session1_gross_share=s1_share if math.isfinite(s1_share) else 0.0,
        stress_mean_daily_net_bp=stress_day_net,
        stress_mean_trade_net_bp=stress_tr_net,
    )


def summarise_by_year(sim: SimulationResult) -> list[dict[str, Any]]:
    """By-year summary (2018, 2019, 2020) including floored NW t and stressed net."""
    daily = sim.daily
    trades = sim.trades
    years = pd.Series([d.year for d in daily["date"]], index=daily.index)
    t_years = (
        pd.Series([d.year for d in trades["entry_date"]], index=trades.index)
        if len(trades)
        else pd.Series(dtype="int64")
    )
    tot_net = float(daily["net_bp"].sum())
    rows: list[dict[str, Any]] = []
    for yr in (2018, 2019, 2020):
        d_yr = daily.loc[years.eq(yr)]
        t_yr = trades.loc[t_years.eq(yr)] if len(trades) else trades
        st = floored_t_stats(d_yr["net_bp"])
        nsum = float(d_yr["net_bp"].sum())
        rows.append(
            {
                "year": yr,
                "sessions": len(d_yr),
                "active_sessions": int(d_yr["open_trades"].gt(0).sum()),
                "trades": len(t_yr),
                "gross_sum_bp": float(d_yr["gross_bp"].sum()),
                "cost_sum_bp": float(d_yr["cost_bp"].sum()),
                "net_sum_bp": nsum,
                "stress_net_sum_bp": float(d_yr["stress_net_bp"].sum()),
                "mean_daily_net_bp": st.mean_bp,
                "net_bp_per_trade": float(t_yr["net_bp"].mean()) if len(t_yr) else 0.0,
                "t_floored_net": st.t_floored,
                "sharpe_annual": st.sharpe_annual,
                "share_of_total_net": nsum / tot_net if tot_net > 0 else 0.0,
            }
        )
    return rows


def summarise_by_bucket(sim: SimulationResult) -> list[dict[str, Any]]:
    """Per-bucket trade summary (gross, cash/hedge legs, specials, RT, stressed net, fallbacks)."""
    trades = sim.trades
    rows: list[dict[str, Any]] = []
    for b in HEDGE_BUCKETS:
        tb = trades.loc[trades["hedge_bucket"].eq(b)] if len(trades) else trades
        n = len(tb)
        g_m = float(tb["gross_bp"].mean()) if n else 0.0
        rt_m = float(tb["rt_bp"].mean()) if n else 0.0
        rows.append(
            {
                "bucket": b,
                "trades": n,
                "fallbacks": int(tb["used_fallback"].sum()) if n else 0,
                "rolls": int(tb["n_rolls"].sum()) if n else 0,
                "special_short_share": float(tb["had_special_short"].mean()) if n else 0.0,
                "cash_gross_bp": float(tb["cash_gross_bp"].mean()) if n else 0.0,
                "hedge_gross_bp": float(tb["hedge_gross_bp"].mean()) if n else 0.0,
                "specials_bp": float(tb["specials_bp"].mean()) if n else 0.0,
                "gross_bp_per_trade": g_m,
                "session1_gross_bp": float(tb["session1_gross_bp"].mean()) if n else 0.0,
                "rt_bp_per_trade": rt_m,
                "cost_bp_per_trade": float(tb["cost_bp"].mean()) if n else 0.0,
                "stress_cost_bp_per_trade": float(tb["stress_cost_bp"].mean()) if n else 0.0,
                "net_bp_per_trade": float(tb["net_bp"].mean()) if n else 0.0,
                "stress_net_bp_per_trade": float(tb["stress_net_bp"].mean()) if n else 0.0,
                "net_sum_bp": float(tb["net_bp"].sum()) if n else 0.0,
                "hit_rate": float(tb["net_bp"].gt(0).mean()) if n else 0.0,
                "gross_over_rt": g_m / rt_m if rt_m > 0 else 0.0,
            }
        )
    return rows


def compute_concentration(sim: SimulationResult) -> dict[str, float]:
    """Concentration diagnostics: best day, top 5 days, ex-Mar-Apr 2020, ex-top-1% trades."""
    d_net = sim.daily["net_bp"].to_numpy(dtype=np.float64)
    tot = float(d_net.sum())
    desc = np.sort(d_net)[::-1]
    is_ma = np.array([in_mar_apr_2020(d) for d in sim.daily["date"]], dtype=bool)
    ma_sum = float(d_net[is_ma].sum())
    t_net = sim.trades["net_bp"].to_numpy(dtype=np.float64) if len(sim.trades) else np.array([])
    k_drop = max(1, math.ceil(0.01 * len(t_net))) if len(t_net) else 0
    ex1 = np.sort(t_net)[:-k_drop] if k_drop and len(t_net) > k_drop else t_net
    return {
        "best_day_bp": float(desc[0]) if len(desc) else 0.0,
        "worst_day_bp": float(desc[-1]) if len(desc) else 0.0,
        "best_day_share": float(desc[0] / tot) if tot > 0 else 0.0,
        "top5_day_share": float(desc[:5].sum() / tot) if tot > 0 else 0.0,
        "mar_apr_2020_share": float(ma_sum / tot) if tot > 0 else 0.0,
        "mean_daily_net_ex_top5_bp": float(desc[5:].mean()) if len(desc) > 5 else 0.0,
        "mean_trade_net_ex_top1pct_bp": float(ex1.mean()) if len(ex1) else 0.0,
    }


def compute_pca_and_basis_exposure(
    sim: SimulationResult,
    fut_marks: Mapping[str, pd.DataFrame],
    basis_proxy: FloatArray,
) -> dict[str, float]:
    """Regress daily net P&L on dev futures PCA1 (level), PCA2 (slope), and cash-futures basis."""
    dy_cols = []
    for root in HEDGE_BUCKETS:
        fm = fut_marks[root]
        dy = -100.0 * (fm["mark_px"] - fm["prev_px"]) / fm["dv01_bp"].shift(1)
        dy_cols.append(dy.to_numpy(dtype=np.float64))
    mat = np.column_stack(dy_cols)
    y = sim.daily["net_bp"].to_numpy(dtype=np.float64)
    ok = np.isfinite(y) & np.all(np.isfinite(mat), axis=1)
    x_sub = mat[ok]
    x_c = x_sub - x_sub.mean(axis=0, keepdims=True)
    _, _, vt = np.linalg.svd(x_c, full_matrices=False)
    # Orient PCA1 positive with average yield rise (level) and PCA2 positive with UB - ZT (slope).
    v1 = vt[0] if vt[0].sum() >= 0 else -vt[0]
    v2 = vt[1] if (vt[1, -1] - vt[1, 0]) >= 0 else -vt[1]
    pc1 = x_c @ v1
    pc2 = x_c @ v2
    y_ok = y[ok]
    design = np.column_stack([np.ones(len(y_ok)), pc1, pc2])
    coef, _, _, _ = np.linalg.lstsq(design, y_ok, rcond=None)
    resid = y_ok - (coef[1] * pc1 + coef[2] * pc2)
    r_st = floored_t_stats(resid)

    ok_b = np.isfinite(y) & np.isfinite(basis_proxy)
    corr_basis = float(np.corrcoef(y[ok_b], basis_proxy[ok_b])[0, 1]) if ok_b.sum() > 5 else 0.0
    return {
        "beta_pca1_level": float(coef[1]),
        "beta_pca2_slope": float(coef[2]),
        "corr_pca1": float(np.corrcoef(y_ok, pc1)[0, 1]),
        "corr_pca2": float(np.corrcoef(y_ok, pc2)[0, 1]),
        "pca_resid_mean_daily_bp": r_st.mean_bp,
        "pca_resid_t_floored": r_st.t_floored,
        "corr_basis_proxy": corr_basis,
    }


def build_basis_proxy_series(
    elig_panel: pd.DataFrame,
    marked_dates: Sequence[date],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    fut_marks: Mapping[str, pd.DataFrame],
    rate_lookup: Mapping[date, float],
) -> FloatArray:
    """Daily mean of eligible bonds' cash return minus their bucket future's return (18c diag)."""
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = elig_panel.loc[elig_panel["d"].isin(day_to_idx), ["d", "cusip", "hedge_bucket"]]
    by_day: dict[int, list[tuple[str, str]]] = {}
    for d_val, c_val, b_val in zip(
        sub["d"].tolist(),
        sub["cusip"].astype("str").tolist(),
        sub["hedge_bucket"].astype("str").tolist(),
        strict=True,
    ):
        by_day.setdefault(day_to_idx[d_val], []).append((c_val, b_val))

    fut_ret: dict[str, FloatArray] = {}
    for root in HEDGE_BUCKETS:
        fm = fut_marks[root]
        r = 100.0 * (fm["mark_px"] - fm["prev_px"]) / fm["dv01_bp"].shift(1)
        fut_ret[root] = r.to_numpy(dtype=np.float64)

    out = np.full(len(marked_dates), np.nan, dtype=np.float64)
    for i in range(1, len(marked_dates)):
        vals: list[float] = []
        for cusip, bucket in by_day.get(i - 1, ()):
            q0 = bond_lookup.get((i - 1, cusip))
            q1 = bond_lookup.get((i, cusip))
            fr = fut_ret[bucket][i]
            if q0 is None or q1 is None or q0.is_spike or q1.is_spike or not math.isfinite(fr):
                continue
            n_cpn = q0.n_coupons_rem - q1.n_coupons_rem
            fin, _ = financing_cost_per_100(
                q0.settle_date, q1.settle_date, q0.dirty_eod_px, rate_lookup
            )
            c_bp = (q1.dirty_eod_px - q0.dirty_eod_px + n_cpn * q0.coupon_pct / 2.0 - fin) / (
                q0.eod_dv01_100
            )
            vals.append(float(c_bp - fr))
        if vals:
            out[i] = float(np.mean(vals))
    return out


def compute_residual_decay(
    trades: pd.DataFrame,
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    *,
    max_horizon: int = DECAY_MAX_HORIZON,
) -> list[dict[str, Any]]:
    """Mean GSW curve residual ``r`` (bp) over sessions ``0 .. max_horizon`` after entry."""
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = scored.loc[scored["d"].isin(day_to_idx)]
    resid_map = {
        (day_to_idx[d], str(c)): float(r)
        for d, c, r in zip(sub["d"], sub["cusip"], sub["resid_bp"], strict=True)
    }
    n_days = len(marked_dates)
    entries = [
        (day_to_idx[d], str(c), float(r0))
        for d, c, r0 in zip(
            trades["entry_date"], trades["cusip"], trades["entry_r_bp"], strict=True
        )
    ]
    rows: list[dict[str, Any]] = []
    for h in range(max_horizon + 1):
        vals: list[float] = []
        chgs: list[float] = []
        for e0, cusip, r0 in entries:
            if e0 + h >= n_days:
                continue
            rn = resid_map.get((e0 + h, cusip))
            if rn is not None and math.isfinite(rn):
                vals.append(rn)
                chgs.append(rn - r0)
        arr = np.asarray(vals, dtype=np.float64)
        d_arr = np.asarray(chgs, dtype=np.float64)
        n = len(arr)
        rows.append(
            {
                "horizon": h,
                "n": n,
                "mean_resid_bp": float(arr.mean()) if n else 0.0,
                "se_bp": float(arr.std(ddof=1) / math.sqrt(n)) if n > 1 else 0.0,
                "mean_change_bp": float(d_arr.mean()) if n else 0.0,
            }
        )
    return rows


# ---------------------------------------------------------------------------------------------
# Trials JSONL (no null values) & Aggregate Figures (<= 2 figures, never raw prices)
# ---------------------------------------------------------------------------------------------


def script_sha256(path: Path) -> str:
    """SHA-256 hex digest of ``path``."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _trial_row(
    candidate_id: str,
    metric: str,
    value: float | bool,
    *,
    unit: str,
    n_obs: int,
    code_digest: str,
    note: str,
) -> dict[str, Any]:
    val = float(value)
    if not math.isfinite(val):
        msg = f"non-finite trial value for {candidate_id}.{metric}: {val}"
        raise ValueError(msg)
    return {
        "candidate_id": candidate_id,
        "run_id": RUN_ID,
        "sample": "development",
        "metric": metric,
        "value": val,
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": COST_ID,
        "code": code_digest,
        "status": "ok",
        "note": note,
    }


def build_h1_trial_rows(
    candidate_id: str,
    sim: SimulationResult,
    capped_sim: SimulationResult,
    gates: GateEvaluation,
    by_year: Sequence[Mapping[str, Any]],
    *,
    code_digest: str,
    note: str,
) -> list[dict[str, Any]]:
    """Structured trials.jsonl rows for one H1 card (zero null values)."""
    n_days = len(sim.daily)
    n_tr = len(sim.trades)
    st_net = floored_t_stats(sim.daily["net_bp"])
    st_gross = floored_t_stats(sim.daily["gross_bp"])
    st_cap = floored_t_stats(capped_sim.daily["net_bp"])
    specs: list[tuple[str, float | bool, str, int]] = [
        ("trades", n_tr, "count", n_tr),
        ("gross_bp_per_trade", float(sim.trades["gross_bp"].mean()), "bp", n_tr),
        ("net_bp_per_trade", float(sim.trades["net_bp"].mean()), "bp", n_tr),
        ("round_trip_bp_per_trade", float(sim.trades["rt_bp"].mean()), "bp", n_tr),
        ("cost_bp_per_trade", float(sim.trades["cost_bp"].mean()), "bp", n_tr),
        ("stress_net_bp_per_trade", gates.stress_mean_trade_net_bp, "bp", n_tr),
        ("gross_over_round_trip", gates.gross_over_rt, "ratio", n_tr),
        ("gross_mean_daily", st_gross.mean_bp, "bp", n_days),
        ("mean_daily_net", st_net.mean_bp, "bp", n_days),
        ("gross_daily_t_floored", st_gross.t_floored, "t", n_days),
        ("daily_net_t_floored", st_net.t_floored, "t", n_days),
        ("daily_net_nw10_t", st_net.t_nw10, "t", n_days),
        ("daily_net_nw21_t", st_net.t_nw21, "t", n_days),
        ("capped_mean_daily_net", st_cap.mean_bp, "bp", n_days),
        ("capped_daily_net_t_floored", st_cap.t_floored, "t", n_days),
        ("sharpe_annual", st_net.sharpe_annual, "ratio", n_days),
        ("gross_sharpe_annual", st_gross.sharpe_annual, "ratio", n_days),
        ("usd_per_day", float(sim.daily["net_usd"].mean()), "USD", n_days),
        ("delay1_gross_bp_per_trade", gates.delay1_gross_trade_bp, "bp", n_tr),
        ("session1_gross_share", gates.session1_gross_share, "share", n_tr),
        ("stress_mean_daily_net", gates.stress_mean_daily_net_bp, "bp", n_days),
        ("gate1_net_t_ge_2", gates.gate1_net_t_ge_2, "pass", n_days),
        ("gate2_regime", gates.gate2_regime, "pass", n_days),
        ("gate3_gross_ge_3x_rt", gates.gate3_gross_ge_3x_rt, "pass", n_tr),
        ("gate4_delay_and_day1", gates.gate4_delay_and_day1, "pass", n_days),
        ("gate5_cost_stress_pos", gates.gate5_cost_stress_pos, "pass", n_days),
        ("rule_all_pass", gates.passed_all, "pass", n_days),
    ]
    rows = [
        _trial_row(candidate_id, m, v, unit=u, n_obs=n, code_digest=code_digest, note=note)
        for m, v, u, n in specs
    ]
    for y in by_year:
        yr = int(y["year"])
        rows.append(
            _trial_row(
                candidate_id,
                f"year_{yr}_mean_daily_net",
                float(y["mean_daily_net_bp"]),
                unit="bp",
                n_obs=int(y["sessions"]),
                code_digest=code_digest,
                note=note,
            )
        )
        rows.append(
            _trial_row(
                candidate_id,
                f"year_{yr}_net_bp_per_trade",
                float(y["net_bp_per_trade"]),
                unit="bp",
                n_obs=int(y["trades"]),
                code_digest=code_digest,
                note=note,
            )
        )
    return rows


def build_placebo_trial_rows(
    placebo_sim: SimulationResult,
    holdout_mde_bp: float,
    *,
    code_digest: str,
) -> list[dict[str, Any]]:
    """Structured trials.jsonl rows for C0.4 random-bond placebo."""
    n_days = len(placebo_sim.daily)
    n_tr = len(placebo_sim.trades)
    st_g = floored_t_stats(placebo_sim.daily["gross_bp"])
    st_n = floored_t_stats(placebo_sim.daily["net_bp"])
    note = "18b C0.4 random-bond placebo (seed 20261208, bracket hedge), dev 2018-01-02..2020-12-31"
    specs: list[tuple[str, float | bool, str, int]] = [
        ("trades", n_tr, "count", n_tr),
        ("gross_bp_per_trade", float(placebo_sim.trades["gross_bp"].mean()), "bp", n_tr),
        ("net_bp_per_trade", float(placebo_sim.trades["net_bp"].mean()), "bp", n_tr),
        ("cost_bp_per_trade", float(placebo_sim.trades["cost_bp"].mean()), "bp", n_tr),
        ("gross_mean_daily", st_g.mean_bp, "bp", n_days),
        ("gross_daily_t_floored", st_g.t_floored, "t", n_days),
        ("mean_daily_net", st_n.mean_bp, "bp", n_days),
        ("holdout_4y_mde_daily_bp", holdout_mde_bp, "bp", n_days),
        ("placebo_abs_t_lt_2", abs(st_g.t_floored) < 2.0, "pass", n_days),
    ]
    return [
        _trial_row(CANDIDATE_PLACEBO, m, v, unit=u, n_obs=n, code_digest=code_digest, note=note)
        for m, v, u, n in specs
    ]


def _save_fig1_cum_net(h1b_sim: SimulationResult, h1c_sim: SimulationResult, out_dir: Path) -> str:
    """Save aggregate cumulative net P&L and rolling volatility comparison figure."""
    dates_b = pd.to_datetime(h1b_sim.daily["date"])
    name = "fig1_h1b_vs_h1c_cum_net.png"
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.5, 6.8), sharex=True, height_ratios=[2.2, 1.0])
    ax1.plot(dates_b, h1b_sim.daily["net_bp"].cumsum(), lw=1.7, label="18b H1 (Futures bracket)")
    ax1.plot(dates_b, h1c_sim.daily["net_bp"].cumsum(), lw=1.7, label="18c H1 (Cash bracket)")
    ax1.plot(
        dates_b,
        h1b_sim.daily["stress_net_bp"].cumsum(),
        lw=1.1,
        ls="--",
        alpha=0.8,
        label="18b H1 (Cost stress)",
    )
    ax1.plot(
        dates_b,
        h1c_sim.daily["stress_net_bp"].cumsum(),
        lw=1.1,
        ls="--",
        alpha=0.8,
        label="18c H1 (Cost stress)",
    )
    ax1.axhline(0.0, color="black", lw=0.8, alpha=0.6)
    ax1.set_title("CRES-1 Development Cumulative Net P&L: 18b Futures Hedge vs. 18c Cash Hedge")
    ax1.set_ylabel("Cumulative Net P&L (bp of yield)")
    ax1.grid(True, alpha=0.25)
    ax1.legend(loc="upper left", frameon=True)
    ax2.plot(
        dates_b, h1b_sim.daily["net_bp"].rolling(21).std(), lw=1.3, label="18b H1 21d rolling SD"
    )
    ax2.plot(
        dates_b, h1c_sim.daily["net_bp"].rolling(21).std(), lw=1.3, label="18c H1 21d rolling SD"
    )
    ax2.set_ylabel("21d Daily SD (bp)")
    ax2.set_xlabel("Date (UTC/NY marked session)")
    ax2.grid(True, alpha=0.25)
    ax2.legend(loc="upper left", frameon=True)
    fig.tight_layout()
    fig.savefig(out_dir / name, dpi=150)
    plt.close(fig)
    return name


def _save_fig2_buckets_and_decay(
    h1b_buckets: Sequence[Mapping[str, Any]],
    h1c_buckets: Sequence[Mapping[str, Any]],
    decay_rows: Sequence[Mapping[str, Any]],
    out_dir: Path,
) -> str:
    """Save aggregate by-bucket net/trade and post-entry GSW residual decay figure."""
    name = "fig2_buckets_and_decay.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.4))
    x = np.arange(len(HEDGE_BUCKETS))
    w = 0.36
    ax1.bar(
        x - w / 2, [float(r["net_bp_per_trade"]) for r in h1b_buckets], width=w, label="18b H1 Net"
    )
    ax1.bar(
        x + w / 2, [float(r["net_bp_per_trade"]) for r in h1c_buckets], width=w, label="18c H1 Net"
    )
    ax1.axhline(0.0, color="black", lw=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(list(HEDGE_BUCKETS))
    ax1.set_ylabel("Mean Net P&L per Trade (bp)")
    ax1.set_title("Mean Net per Trade by Hedge Bucket")
    ax1.grid(True, axis="y", alpha=0.25)
    ax1.legend(frameon=True)
    h_arr = np.array([int(r["horizon"]) for r in decay_rows])
    m_arr = np.array([float(r["mean_resid_bp"]) for r in decay_rows])
    s_arr = np.array([float(r["se_bp"]) for r in decay_rows])
    ax2.plot(h_arr, m_arr, marker="o", ms=4, lw=1.6, label="Bought bond mean GSW residual")
    ax2.fill_between(h_arr, m_arr - 1.96 * s_arr, m_arr + 1.96 * s_arr, alpha=0.2)
    ax2.axvline(HOLD_SESSIONS, color="firebrick", ls="--", lw=1.0, label="Scheduled exit (h=10)")
    ax2.axhline(0.0, color="black", lw=0.8)
    ax2.set_xlabel("Marked Sessions After Entry (h)")
    ax2.set_ylabel("Mean GSW Residual r (bp; + = cheap)")
    ax2.set_title("Post-Entry GSW Residual Decay Path")
    ax2.grid(True, alpha=0.25)
    ax2.legend(frameon=True)
    fig.tight_layout()
    fig.savefig(out_dir / name, dpi=150)
    plt.close(fig)
    return name


def save_aggregate_figures(
    *,
    h1b_sim: SimulationResult,
    h1c_sim: SimulationResult,
    h1b_buckets: Sequence[Mapping[str, Any]],
    h1c_buckets: Sequence[Mapping[str, Any]],
    decay_rows: Sequence[Mapping[str, Any]],
    out_dir: Path,
) -> tuple[str, str]:
    """Generate at most two aggregate diagnostic PNG figures (never raw vendor prices)."""
    return (
        _save_fig1_cum_net(h1b_sim, h1c_sim, out_dir),
        _save_fig2_buckets_and_decay(h1b_buckets, h1c_buckets, decay_rows, out_dir),
    )


def _summarise_card_result(
    *,
    sim: SimulationResult,
    capped_sim: SimulationResult,
    delay_sim: SimulationResult,
    gates: GateEvaluation,
    by_year: Sequence[Mapping[str, Any]],
    by_bucket: Sequence[Mapping[str, Any]],
    conc: Mapping[str, float],
    exposure: Mapping[str, float],
    tau_change_share: float,
) -> dict[str, Any]:
    """Assemble JSON-safe aggregate summary dictionary for one H1 card."""
    st_net = floored_t_stats(sim.daily["net_bp"])
    st_gross = floored_t_stats(sim.daily["gross_bp"])
    st_cap = floored_t_stats(capped_sim.daily["net_bp"])
    tr = sim.trades
    fb_counts = tr["fallback_reason"].value_counts().to_dict() if len(tr) else {}
    return {
        "trades": len(tr),
        "skipped_entry_spike": sim.skipped_entry_spike,
        "delayed_exits": int(tr["exit_delay_sessions"].gt(0).sum()) if len(tr) else 0,
        "mean_open_trades": float(sim.daily["open_trades"].mean()),
        "max_open_trades": int(sim.daily["open_trades"].max()),
        "n_rolls": int(tr["n_rolls"].sum()) if len(tr) else 0,
        "fallback_trades": int(tr["used_fallback"].sum()) if len(tr) else 0,
        "fallback_reasons": {str(k): int(v) for k, v in fb_counts.items() if str(k)},
        "special_short_trade_share": float(tr["had_special_short"].mean()) if len(tr) else 0.0,
        "mean_specials_bp_per_trade": float(tr["specials_bp"].mean()) if len(tr) else 0.0,
        "tau_change_entry_share": tau_change_share,
        "gross_bp_per_trade": float(tr["gross_bp"].mean()) if len(tr) else 0.0,
        "net_bp_per_trade": float(tr["net_bp"].mean()) if len(tr) else 0.0,
        "rt_bp_per_trade": float(tr["rt_bp"].mean()) if len(tr) else 0.0,
        "cost_bp_per_trade": float(tr["cost_bp"].mean()) if len(tr) else 0.0,
        "stress_cost_bp_per_trade": float(tr["stress_cost_bp"].mean()) if len(tr) else 0.0,
        "stress_net_bp_per_trade": float(tr["stress_net_bp"].mean()) if len(tr) else 0.0,
        "hit_rate": float(tr["net_bp"].gt(0).mean()) if len(tr) else 0.0,
        "gross_sum_bp": float(sim.daily["gross_bp"].sum()),
        "cost_sum_bp": float(sim.daily["cost_bp"].sum()),
        "net_sum_bp": float(sim.daily["net_bp"].sum()),
        "stress_net_sum_bp": float(sim.daily["stress_net_bp"].sum()),
        "net_usd_total": float(sim.daily["net_usd"].sum()),
        "net_usd_per_day": float(sim.daily["net_usd"].mean()),
        "daily_gross": asdict(st_gross),
        "daily_net": asdict(st_net),
        "capped_book": {
            "trades": len(capped_sim.trades),
            "max_open_trades": int(capped_sim.daily["open_trades"].max()),
            "net_sum_bp": float(capped_sim.daily["net_bp"].sum()),
            "daily_net": asdict(st_cap),
        },
        "delay_plus_1d": {
            "trades": len(delay_sim.trades),
            "gross_bp_per_trade": float(delay_sim.trades["gross_bp"].mean())
            if len(delay_sim.trades)
            else 0.0,
            "net_bp_per_trade": float(delay_sim.trades["net_bp"].mean())
            if len(delay_sim.trades)
            else 0.0,
            "daily_gross_mean_bp": float(delay_sim.daily["gross_bp"].mean()),
            "daily_net_mean_bp": float(delay_sim.daily["net_bp"].mean()),
        },
        "reconcile_err_bp": {
            "gross": sim.reconcile_gross_err_bp,
            "cost": sim.reconcile_cost_err_bp,
            "net": sim.reconcile_net_err_bp,
            "stress_net": sim.reconcile_stress_net_err_bp,
        },
        "gates": asdict(gates),
        "by_year": list(by_year),
        "by_bucket": list(by_bucket),
        "concentration": dict(conc),
        "exposure": dict(exposure),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class _CardBundle:
    """Simulated outputs and summaries for one H1 card."""

    sim: SimulationResult
    capped_sim: SimulationResult
    summary: dict[str, Any]
    by_year: list[dict[str, Any]]
    by_bucket: list[dict[str, Any]]
    gates: GateEvaluation


def _run_h1_card(
    *,
    hedge_kind: str,
    single_fut: bool,
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    fut_ctd_durs: Mapping[str, FloatArray],
    desk_models: Mapping[str, desk_cost.DeskCost],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    marks_1530: Mapping[str, pd.DataFrame],
    rate_lookup: Mapping[date, float],
    specials_lookup: Mapping[tuple[date, str], float],
    night_to_op: Mapping[date, date],
    basis_proxy: FloatArray,
    tau_change_map: Mapping[date, bool],
) -> _CardBundle:
    """Run main, capped, and +1d delay simulations plus gates/diagnostics for one H1 card."""
    sim_kw: dict[str, Any] = {
        "bond_lookup": bond_lookup,
        "fut_marks": marks_1530,
        "rate_lookup": rate_lookup,
        "specials_lookup": specials_lookup,
        "night_to_op": night_to_op,
        "desk_models": desk_models,
    }
    intents = select_cres1_intents(
        scored,
        marked_dates,
        hedge_kind=hedge_kind,
        fut_ctd_durs=fut_ctd_durs,
        desk_models=desk_models,
        bond_lookup=bond_lookup,
        single_futures_hedge=single_fut,
    )
    sim = simulate_intents(intents, marked_dates, **sim_kw)
    cap_intents = select_cres1_intents(
        scored,
        marked_dates,
        hedge_kind=hedge_kind,
        fut_ctd_durs=fut_ctd_durs,
        desk_models=desk_models,
        bond_lookup=bond_lookup,
        max_open_per_bucket=CAPPED_MAX_OPEN_PER_BUCKET,
        single_futures_hedge=single_fut,
    )
    cap_sim = simulate_intents(cap_intents, marked_dates, **sim_kw)
    exec_keys = set(zip(sim.trades["decision_date"], sim.trades["cusip"], strict=True))
    exec_intents = [sp for sp in intents if (marked_dates[sp.decision_idx], sp.cusip) in exec_keys]
    del_sim = simulate_intents(
        shift_intents_plus_one_session(exec_intents, marked_dates), marked_dates, **sim_kw
    )
    gates = evaluate_18b_gates(sim, cap_sim, del_sim)
    by_yr = summarise_by_year(sim)
    by_bkt = summarise_by_bucket(sim)
    conc = compute_concentration(sim)
    exp = compute_pca_and_basis_exposure(sim, marks_1530, basis_proxy)
    tau_sh = (
        float(np.mean([bool(tau_change_map.get(d, False)) for d in sim.trades["entry_date"]]))
        if len(sim.trades)
        else 0.0
    )
    summary = _summarise_card_result(
        sim=sim,
        capped_sim=cap_sim,
        delay_sim=del_sim,
        gates=gates,
        by_year=by_yr,
        by_bucket=by_bkt,
        conc=conc,
        exposure=exp,
        tau_change_share=tau_sh,
    )
    return _CardBundle(
        sim=sim, capped_sim=cap_sim, summary=summary, by_year=by_yr, by_bucket=by_bkt, gates=gates
    )


def _compute_h1_correlations(
    h1b_sim: SimulationResult,
    h1c_sim: SimulationResult,
    h1b_single_sim: SimulationResult,
    marks_1530: Mapping[str, pd.DataFrame],
) -> dict[str, Any]:
    """Correlations between 18b H1 and 18c H1 daily series (full, joint active, top 5% vol)."""
    b_net = h1b_sim.daily["net_bp"].to_numpy(dtype=np.float64)
    c_net = h1c_sim.daily["net_bp"].to_numpy(dtype=np.float64)
    joint = ((h1b_sim.daily["open_trades"] > 0) & (h1c_sim.daily["open_trades"] > 0)).to_numpy()
    zn = marks_1530["ZN"]
    zn_abs = (
        (-100.0 * (zn["mark_px"] - zn["prev_px"]) / zn["dv01_bp"].shift(1))
        .abs()
        .to_numpy(dtype=np.float64)
    )
    top5 = np.isfinite(zn_abs) & (zn_abs >= float(np.nanquantile(zn_abs, 0.95)))
    return {
        "full_sample_net": float(np.corrcoef(b_net, c_net)[0, 1]),
        "full_sample_gross": float(
            np.corrcoef(
                h1b_sim.daily["gross_bp"].to_numpy(dtype=np.float64),
                h1c_sim.daily["gross_bp"].to_numpy(dtype=np.float64),
            )[0, 1]
        ),
        "joint_active_days": int(joint.sum()),
        "joint_active_net": float(np.corrcoef(b_net[joint], c_net[joint])[0, 1]),
        "top5pct_vol_days": int(top5.sum()),
        "top5pct_vol_net": float(np.corrcoef(b_net[top5], c_net[top5])[0, 1]),
        "h1b_vs_single_future_net": float(
            np.corrcoef(b_net, h1b_single_sim.daily["net_bp"].to_numpy(dtype=np.float64))[0, 1]
        ),
    }


def _evaluate_c0_placebo(
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    *,
    fut_ctd_durs: Mapping[str, FloatArray],
    desk_models: Mapping[str, desk_cost.DeskCost],
    bond_lookup: Mapping[tuple[int, str], BondDayQuote],
    marks_1530: Mapping[str, pd.DataFrame],
    rate_lookup: Mapping[date, float],
    specials_lookup: Mapping[tuple[date, str], float],
    night_to_op: Mapping[date, date],
) -> tuple[SimulationResult, dict[str, Any], float]:
    """Run C0 item 4 placebo and compute pre-return 4-year holdout MDE."""
    intents = select_placebo_intents(
        scored, marked_dates, fut_ctd_durs=fut_ctd_durs, desk_models=desk_models
    )
    sim = simulate_intents(
        intents,
        marked_dates,
        bond_lookup=bond_lookup,
        fut_marks=marks_1530,
        rate_lookup=rate_lookup,
        specials_lookup=specials_lookup,
        night_to_op=night_to_op,
        desk_models=desk_models,
    )
    pl_g = floored_t_stats(sim.daily["gross_bp"])
    pl_n = floored_t_stats(sim.daily["net_bp"])
    c_err = abs(
        float((sim.trades["gross_bp"] - sim.trades["net_bp"]).mean())
        - float(sim.trades["cost_bp"].mean())
    )
    mde_net = 2.0 * pl_n.sd_bp / math.sqrt(HOLDOUT_YEARS * TRADING_DAYS_PER_YEAR)
    mde_gross = 2.0 * pl_g.sd_bp / math.sqrt(HOLDOUT_YEARS * TRADING_DAYS_PER_YEAR)
    summary = {
        "trades": len(sim.trades),
        "skipped_entry_spike": sim.skipped_entry_spike,
        "gross_bp_per_trade": float(sim.trades["gross_bp"].mean()),
        "net_bp_per_trade": float(sim.trades["net_bp"].mean()),
        "rt_bp_per_trade": float(sim.trades["rt_bp"].mean()),
        "cost_bp_per_trade": float(sim.trades["cost_bp"].mean()),
        "gross_minus_net_vs_cost_err_bp": c_err,
        "daily_gross": asdict(pl_g),
        "daily_net": asdict(pl_n),
        "holdout_4y_mde_daily_net_bp": mde_net,
        "holdout_4y_mde_daily_gross_bp": mde_gross,
        "passed_abs_t_lt_2": abs(pl_g.t_floored) < 2.0,
        "passed_exact_cost": c_err < 1e-12,
        "by_bucket": summarise_by_bucket(sim),
    }
    return sim, summary, mde_net


def _write_trials_jsonl(rows: Sequence[Mapping[str, Any]], path: Path) -> None:
    """Write ``trials.jsonl`` asserting zero null values."""
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            if any(v is None for v in row.values()):
                msg = f"null value in trials.jsonl row: {row}"
                raise ValueError(msg)
            fh.write(json.dumps(dict(row), sort_keys=False) + "\n")


def run_screen(stage: str = "all", *, out_dir: Path = OUT_DIR) -> dict[str, Any]:
    """Run D0, C0, 18b H1, and 18c H1 in strict staged order on dev 2018-01-02..2020-12-31."""
    px_df = cash.prices(start=DEV_START, end=DEV_END)
    last_fed = pd.Timestamp(px_df["date"].max()).date()
    assert_dev_date(last_fed, "FedInvest last_read")
    auctions_dev, last_auc = load_auctions_dev()
    rates_dev, last_rates = load_rates_dev()
    seclending_dev, last_sl = load_seclending_dev()
    gsw_dev, last_gsw = load_gsw_dev()

    all_survey_dates = sorted(px_df["date"].dt.date.unique())
    next_bday = build_bond_next_business_day_map(DEV_START, DEV_END)
    rate_lookup = build_overnight_rate_lookup(rates_dev, DEV_START, DEV_END)
    specials_lookup, night_to_op = build_soma_specials_lookup(seclending_dev, DEV_START, DEV_END)
    marks_1530, marked_dates, last_f15 = build_futures_marks_at_hour(
        HEDGE_BUCKETS, all_survey_dates, gsw_dev, hour_et=15
    )
    marks_1130, _, last_f11 = build_futures_marks_at_hour(
        HEDGE_BUCKETS, all_survey_dates, gsw_dev, hour_et=11
    )
    pre_stale, elig, all_survey_dates, univ_diag = build_base_cash_universe(
        px_df, auctions_dev, next_bday, build_futures_1130_moves_bp(marks_1130, all_survey_dates)
    )
    desk_models = desk_cost.load()
    rt_table = pre_return_round_trip_table(desk_models)
    data_audit = {
        "fedinvest_last_date_read": last_fed.isoformat(),
        "auctions_last_date_read": last_auc.isoformat(),
        "nyfed_rates_last_date_read": last_rates.isoformat(),
        "nyfed_seclending_last_date_read": last_sl.isoformat(),
        "futures_1m_last_date_read": max(last_f15, last_f11).isoformat(),
        "gsw_last_date_read": last_gsw.isoformat(),
        "n_survey_dates": len(all_survey_dates),
        "n_marked_sessions": len(marked_dates),
        "n_early_close_in_marked": sum(1 for d in marked_dates if is_early_close(d)),
        "universe_diag": univ_diag,
    }

    d0 = run_d0_checks(px_df, auctions_dev, pre_stale, next_bday)
    if stage == "d0":
        return {"data_audit": data_audit, "pre_return_rt_table": rt_table, "d0": d0}
    if not d0["d0_item1_pass"]:
        msg = "D0 item 1 failed: EOD snapshot peak outside 15:00-16:00 ET"
        raise RuntimeError(msg)

    scored, fit_df = fit_curve_and_score_panel(elig, all_survey_dates)
    bond_lookup = build_bond_eod_lookup(px_df, marked_dates, next_bday)
    fut_ctd_durs = {
        r: marks_1530[r]["ctd_mod_dur"].to_numpy(dtype=np.float64) for r in HEDGE_BUCKETS
    }
    c0_item1 = run_c0_item1_hedge_scale(elig, marked_dates, bond_lookup, marks_1530, rate_lookup)
    placebo_sim, c0_item4, mde_net = _evaluate_c0_placebo(
        scored,
        marked_dates,
        fut_ctd_durs=fut_ctd_durs,
        desk_models=desk_models,
        bond_lookup=bond_lookup,
        marks_1530=marks_1530,
        rate_lookup=rate_lookup,
        specials_lookup=specials_lookup,
        night_to_op=night_to_op,
    )
    if stage == "c0":
        return {
            "data_audit": data_audit,
            "pre_return_rt_table": rt_table,
            "d0": d0,
            "c0_item1": c0_item1,
            "c0_item4": c0_item4,
        }
    c0_ok = (
        c0_item1["passed_all"] and c0_item4["passed_abs_t_lt_2"] and c0_item4["passed_exact_cost"]
    )
    if not c0_ok:
        msg = "C0 engine check failed; refusing to screen H1"
        raise RuntimeError(msg)

    card_kw: dict[str, Any] = {
        "scored": scored,
        "marked_dates": marked_dates,
        "fut_ctd_durs": fut_ctd_durs,
        "desk_models": desk_models,
        "bond_lookup": bond_lookup,
        "marks_1530": marks_1530,
        "rate_lookup": rate_lookup,
        "specials_lookup": specials_lookup,
        "night_to_op": night_to_op,
        "basis_proxy": build_basis_proxy_series(
            elig, marked_dates, bond_lookup, marks_1530, rate_lookup
        ),
        "tau_change_map": dict(zip(fit_df["date"], fit_df["tau_changed"], strict=True)),
    }
    h1b = _run_h1_card(hedge_kind="futures", single_fut=False, **card_kw)
    h1b_single = _run_h1_card(hedge_kind="futures", single_fut=True, **card_kw)
    h1c = _run_h1_card(hedge_kind="cash", single_fut=False, **card_kw)
    decay_h1b = compute_residual_decay(h1b.sim.trades, scored, marked_dates)
    decay_h1c = compute_residual_decay(h1c.sim.trades, scored, marked_dates)

    out_dir.mkdir(parents=True, exist_ok=True)
    fig1, fig2 = save_aggregate_figures(
        h1b_sim=h1b.sim,
        h1c_sim=h1c.sim,
        h1b_buckets=h1b.by_bucket,
        h1c_buckets=h1c.by_bucket,
        decay_rows=decay_h1c,
        out_dir=out_dir,
    )
    code_digest = script_sha256(Path(__file__).resolve())
    trial_rows = [
        *build_placebo_trial_rows(placebo_sim, mde_net, code_digest=code_digest),
        *build_h1_trial_rows(
            CANDIDATE_H1B,
            h1b.sim,
            h1b.capped_sim,
            h1b.gates,
            h1b.by_year,
            code_digest=code_digest,
            note="18b H1 CRES-1/H1b/long10 independent screen, dev 2018-01-02..2020-12-31",
        ),
        *build_h1_trial_rows(
            CANDIDATE_H1C,
            h1c.sim,
            h1c.capped_sim,
            h1c.gates,
            h1c.by_year,
            code_digest=code_digest,
            note="18c H1 CRES-1/H1c/cashhedge10 independent screen, dev 2018-01-02..2020-12-31",
        ),
    ]
    _write_trials_jsonl(trial_rows, out_dir / "trials.jsonl")

    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_digest,
        "data_audit": data_audit,
        "pre_return_rt_table": rt_table,
        "nss_fit_summary": {
            "days_fitted": len(fit_df),
            "mean_bonds_per_day": float(fit_df["n_bonds"].mean()),
            "mean_rmse_bp": float(fit_df["rmse_bp"].mean()),
            "median_rmse_bp": float(fit_df["rmse_bp"].median()),
            "max_rmse_bp": float(fit_df["rmse_bp"].max()),
            "tau_change_day_share": float(fit_df["tau_changed"].mean()),
        },
        "d0": d0,
        "c0_item1": c0_item1,
        "c0_item4": c0_item4,
        "h1b_futures_bracket": h1b.summary,
        "h1b_single_future_diag": {
            "trades": h1b_single.summary["trades"],
            "net_bp_per_trade": h1b_single.summary["net_bp_per_trade"],
            "daily_net": h1b_single.summary["daily_net"],
            "exposure": h1b_single.summary["exposure"],
        },
        "h1c_cash_bracket": h1c.summary,
        "corr_h1b_h1c": _compute_h1_correlations(h1b.sim, h1c.sim, h1b_single.sim, marks_1530),
        "residual_decay_h1b": decay_h1b,
        "residual_decay_h1c": decay_h1c,
        "figures": [fig1, fig2],
    }
    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def main() -> None:
    """CLI entrypoint supporting ``--stage d0 | c0 | all``."""
    parser = argparse.ArgumentParser(description="Independent L0 batch 18b & 18c screen")
    parser.add_argument("--stage", choices=("d0", "c0", "all"), default="all")
    args = parser.parse_args()
    res = run_screen(stage=args.stage)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
