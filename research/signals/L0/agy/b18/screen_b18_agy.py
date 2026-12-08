"""Independent L0 batch 18 screen for CRES-1 H1 (long10) and C0 placebo.

Implements from scratch (blind to ``src/ustalpha/cashrv/`` and any other screener):
- Strict development-window data loading (``2018-01-02 .. 2020-12-31``, hard seal before 2021).
- Daily Nelson-Siegel-Svensson (NSS) yield curve fit on eligible non-OTR cash Treasuries.
- Causal 60-survey-day rolling residual surprise ``s``.
- T+1 settlement cash accounting (dirty price change, semiannual coupons, SOFR/EFFR actual/360
  financing on entry dirty price) with central-difference entry DV01.
- 15:30 New York CME futures hedge accounting with front-contract roll handling and GSW-based
  entry DV01 via ``ustalpha.risk.dv01``.
- ``desk-v1`` cost model at USD 3k DV01 per order via ``ustalpha.eval.desk_cost`` (parameters are
  never logged, printed, or written to disk).
"""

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

RUN_ID: Final = "gemini-r0-20261208"
COST_ID: Final = "desk-v1"
CANDIDATE_H1: Final = "CRES-1/H1/long10"
CANDIDATE_PLACEBO: Final = "ENG-1/C0/placebo"

DECISION_DV01_K: Final = 3.0
USD_PER_BP_UNIT: Final = 3000.0
DAYS_PER_YEAR: Final = 365.25
FINANCING_BASIS: Final = 360.0
TRADING_DAYS_PER_YEAR: Final = 252.0

MIN_MATURITY_YEARS: Final = 1.5
MAX_MATURITY_YEARS: Final = 30.0
TAU1_GRID: Final = (0.5, 1.0, 2.0, 3.0, 5.0)
TAU2_GRID: Final = (5.0, 8.0, 12.0, 20.0)
TAU_PAIRS: Final[tuple[tuple[float, float], ...]] = tuple(
    (t1, t2) for t1 in TAU1_GRID for t2 in TAU2_GRID if t2 > t1
)

LOOKBACK_DAYS: Final = 60
MIN_LOOKBACK_DAYS: Final = 40
HOLD_SESSIONS: Final = 10
S_THRESHOLD: Final = 2.0
NW_LAG: Final = 10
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

_FRONT_1530_SQL: Final = """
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
  AND (
      (hour(timezone('America/New_York', ts)) = 14
       AND minute(timezone('America/New_York', ts)) >= 30)
      OR (hour(timezone('America/New_York', ts)) = 15
          AND minute(timezone('America/New_York', ts)) <= 29)
  )
GROUP BY session_date
ORDER BY session_date
"""

_ALL_1530_SQL: Final = """
SELECT session_date,
       instrument_id,
       arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1
  AND session_date BETWEEN $d0 AND $d1
  AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
  AND (
      (hour(timezone('America/New_York', ts_event)) = 14
       AND minute(timezone('America/New_York', ts_event)) >= 30)
      OR (hour(timezone('America/New_York', ts_event)) = 15
          AND minute(timezone('America/New_York', ts_event)) <= 29)
  )
GROUP BY session_date, instrument_id
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class NSSFit:
    """Best grid Nelson-Siegel-Svensson fit for one survey date."""

    tau1: float
    tau2: float
    beta: tuple[float, float, float, float]
    sse: float
    n_bonds: int


@dataclass(frozen=True, slots=True, kw_only=True)
class EntrySpec:
    """One scheduled hedged cash-bond trade."""

    decision_idx: int
    entry_idx: int
    exit_idx: int
    cusip: str
    hedge_bucket: str
    cash_bucket: str
    entry_s: float
    entry_r_bp: float
    entry_rem_years: float


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeRecord:
    """Complete trade-level P&L, carry, hedge, and cost accounting (units: yield bp)."""

    decision_date: date
    entry_date: date
    exit_date: date
    cusip: str
    hedge_bucket: str
    cash_bucket: str
    entry_s: float
    entry_r_bp: float
    entry_rem_years: float
    entry_dv01_100: float
    entry_fut_dv01_bp: float
    entry_dirty_px: float
    cash_price_bp: float
    cash_coupon_bp: float
    cash_fin_bp: float
    cash_gross_bp: float
    fut_gross_bp: float
    gross_bp: float
    rt_bp: float
    roll_cost_bp: float
    cost_bp: float
    net_bp: float
    n_rolls: int
    financed_days: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SimulationResult:
    """Reconciled daily mark-to-market series and trade ledger."""

    daily: pd.DataFrame
    trades: pd.DataFrame
    reconcile_gross_err_bp: float
    reconcile_cost_err_bp: float
    reconcile_net_err_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class GateEvaluation:
    """The five pre-registered L0 cash-lane gates on development."""

    gate1_nw_t_ge_2: bool
    gate2_power_t_ge_245: bool
    gate3_sign_and_year_share: bool
    gate4_gross_ge_3x_rt: bool
    gate5_delay_positive_net: bool
    passed_all: bool
    nw_t_daily_net: float
    power_projected_val_t: float
    positive_years: int
    max_year_share: float
    gross_over_rt: float
    gross_over_total_cost: float
    delay_mean_daily_net_bp: float
    delay_mean_trade_net_bp: float


# ---------------------------------------------------------------------------------------------
# Guards and bucket mappings
# ---------------------------------------------------------------------------------------------


def assert_dev_date(day: date, label: str = "date") -> None:
    """Raise ``ValueError`` if ``day`` is on or after 2021-01-01."""
    if day >= SEAL_START:
        msg = f"{label} {day.isoformat()} is >= {SEAL_START.isoformat()} (outside dev window)"
        raise ValueError(msg)


def hedge_bucket_for_maturity(rem_years: float) -> str:
    """Map remaining maturity (years) to its pre-registered CME futures hedge bucket."""
    if not math.isfinite(rem_years) or not (MIN_MATURITY_YEARS <= rem_years <= MAX_MATURITY_YEARS):
        msg = (
            f"remaining maturity {rem_years} is outside "
            f"[{MIN_MATURITY_YEARS}, {MAX_MATURITY_YEARS}]"
        )
        raise ValueError(msg)
    for lo, hi, root in HEDGE_BOUNDS:
        if root == "UB" and lo <= rem_years <= hi:
            return root
        if lo <= rem_years < hi:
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


# ---------------------------------------------------------------------------------------------
# Nelson-Siegel-Svensson curve fit and causal surprise
# ---------------------------------------------------------------------------------------------


def nss_design_matrix(maturities: FloatArray, tau1: float, tau2: float) -> FloatArray:
    """Design matrix ``[1, L1(m; tau1), L2(m; tau1), L2(m; tau2)]`` for NSS yields."""
    m = np.asarray(maturities, dtype=np.float64)
    if (m <= 0).any() or not np.isfinite(m).all():
        msg = "NSS maturities must be strictly positive and finite"
        raise ValueError(msg)
    x1 = m / tau1
    x2 = m / tau2
    e1 = np.exp(-x1)
    e2 = np.exp(-x2)
    l1_1 = -np.expm1(-x1) / x1
    l2_1 = l1_1 - e1
    l1_2 = -np.expm1(-x2) / x2
    l2_2 = l1_2 - e2
    return np.column_stack([np.ones_like(m), l1_1, l2_1, l2_2])


def fit_nss_day(maturities: FloatArray, yields_pct: FloatArray) -> tuple[NSSFit, FloatArray]:
    """Fit grid-search NSS by OLS in yield (percent); returns ``(NSSFit, fitted_yield_pct)``."""
    m = np.asarray(maturities, dtype=np.float64)
    y = np.asarray(yields_pct, dtype=np.float64)
    if len(m) != len(y) or len(m) < 4:
        msg = f"NSS fit requires at least 4 matched bonds, got {len(m)} and {len(y)}"
        raise ValueError(msg)
    best_fit: NSSFit | None = None
    best_pred: FloatArray | None = None
    for tau1, tau2 in TAU_PAIRS:
        design = nss_design_matrix(m, tau1, tau2)
        beta, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
        pred = design @ beta
        resid = y - pred
        sse = float(resid @ resid)
        if best_fit is None or sse < best_fit.sse:
            best_fit = NSSFit(
                tau1=tau1,
                tau2=tau2,
                beta=(float(beta[0]), float(beta[1]), float(beta[2]), float(beta[3])),
                sse=sse,
                n_bonds=len(m),
            )
            best_pred = pred
    if best_fit is None or best_pred is None:
        msg = "NSS grid search produced no fit"
        raise RuntimeError(msg)
    return best_fit, best_pred


def compute_causal_surprise(
    panel: pd.DataFrame,
    *,
    lookback: int = LOOKBACK_DAYS,
    min_obs: int = MIN_LOOKBACK_DAYS,
) -> pd.DataFrame:
    """Compute strictly causal surprise ``s`` from prior survey-day residuals per CUSIP.

    Args:
        panel: DataFrame with ``date``, ``cusip``, and ``resid_bp`` (observed minus fitted, bp).
        lookback: Maximum number of prior survey days in the rolling baseline.
        min_obs: Minimum prior finite observations required to produce a finite ``s``.

    Returns:
        Copy of ``panel`` sorted by ``(cusip, date)`` with ``resid_mean_bp``, ``resid_sd_bp``,
        ``prior_count``, and ``surprise_s`` computed strictly from dates ``< t``.
    """
    ordered = panel.sort_values(["cusip", "date"], kind="mergesort").reset_index(drop=True)
    grouped = ordered.groupby("cusip", sort=False)["resid_bp"]
    shifted = grouped.shift(1)
    # Group rolling over the strictly shifted series so day t never enters its own mean/sd.
    rolling = shifted.groupby(ordered["cusip"], sort=False).rolling(
        window=lookback, min_periods=min_obs
    )
    prior_mean = rolling.mean().reset_index(level=0, drop=True)
    prior_sd = rolling.std(ddof=1).reset_index(level=0, drop=True)
    prior_count = (
        shifted.groupby(ordered["cusip"], sort=False)
        .rolling(window=lookback, min_periods=0)
        .count()
        .reset_index(level=0, drop=True)
        .astype("int64")
    )
    valid_sd = prior_sd.gt(1e-12)
    surprise = ((ordered["resid_bp"] - prior_mean) / prior_sd).where(valid_sd)
    return ordered.assign(
        resid_mean_bp=prior_mean,
        resid_sd_bp=prior_sd,
        prior_count=prior_count,
        surprise_s=surprise,
    )


# ---------------------------------------------------------------------------------------------
# Bond math: accrued interest, coupons, DV01, and overnight financing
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


def cash_dv01_per_100(
    yield_pct: FloatArray,
    coupon_pct: FloatArray,
    maturity: NDArray[np.datetime64],
    settle: NDArray[np.datetime64],
    *,
    bump_pct: float = 0.01,
) -> FloatArray:
    """Central-difference DV01 (price points per 100 par per 1 bp of yield)."""
    px_down = cash.price_from_yield(yield_pct - bump_pct, coupon_pct, maturity, settle)
    px_up = cash.price_from_yield(yield_pct + bump_pct, coupon_pct, maturity, settle)
    dv01 = (px_down - px_up) / (2.0 * bump_pct * 100.0)
    return np.asarray(dv01, dtype=np.float64)


def build_overnight_rate_lookup(
    rates_df: pd.DataFrame,
    start: date,
    end: date,
) -> dict[date, float]:
    """Map every calendar night ``k`` in ``[start, end]`` to SOFR (>=2018-04-02) or EFFR (percent).

    Non-business days (weekends and holidays) carry forward the immediately preceding published
    overnight rate, matching standard US Treasury repo actual/360 financing conventions.
    """
    assert_dev_date(end, "overnight rate lookup end")
    df = rates_df.copy()
    df["d"] = pd.to_datetime(df["date"]).dt.date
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
    last_rate: float | None = None
    # Seed last_rate from the most recent EFFR strictly before start if needed.
    prior_effr = [d for d in effr_map if d <= start]
    if prior_effr:
        last_rate = effr_map[max(prior_effr)]
    cur = start
    while cur <= end:
        candidate = sofr_map.get(cur) if cur >= SOFR_EFFECTIVE_START else effr_map.get(cur)
        if candidate is not None and math.isfinite(candidate):
            last_rate = candidate
        if last_rate is None:
            msg = f"no overnight financing rate available on or before {cur.isoformat()}"
            raise ValueError(msg)
        lookup[cur] = last_rate
        cur += timedelta(days=1)
    return lookup


def financing_cost_per_100(
    start_settle: date,
    end_settle: date,
    entry_dirty_px: float,
    rate_lookup: Mapping[date, float],
) -> tuple[float, int]:
    """Actual/360 financing cost per 100 par over calendar nights ``[start_settle, end_settle)``."""
    if end_settle < start_settle:
        msg = f"end_settle {end_settle} precedes start_settle {start_settle}"
        raise ValueError(msg)
    total_rate_sum = 0.0
    n_nights = 0
    cur = start_settle
    while cur < end_settle:
        if cur not in rate_lookup:
            msg = f"missing overnight financing rate for calendar night {cur.isoformat()}"
            raise KeyError(msg)
        total_rate_sum += rate_lookup[cur]
        n_nights += 1
        cur += timedelta(days=1)
    cost = entry_dirty_px * (total_rate_sum / 100.0) / FINANCING_BASIS
    return cost, n_nights


# ---------------------------------------------------------------------------------------------
# Data loading (hard <= 2020-12-31 seal on every source)
# ---------------------------------------------------------------------------------------------


def load_gsw_dev(
    path: Path = GSW_PATH,
    *,
    max_date: date = DEV_END,
) -> tuple[pd.DataFrame, date]:
    """Read GSW par curve rows strictly with ``DATE <= max_date`` (never parses 2021+ rows)."""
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
    if not rows:
        msg = f"no GSW rows <= {max_iso} in {path}"
        raise ValueError(msg)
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


def _build_single_root_marks(
    root: str,
    front_raw: pd.DataFrame,
    others_raw: pd.DataFrame,
    common_dates: Sequence[date],
    gsw_dev: pd.DataFrame,
) -> pd.DataFrame:
    """Assemble roll-aware 15:30 marks and GSW entry DV01 for one futures root."""
    f = front_raw.loc[front_raw["d"].isin(common_dates)].sort_values("d").reset_index(drop=True)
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
            nxt = other_map.get((common_dates[i], int(inst_ids[i + 1])))
            if nxt is None or not math.isfinite(nxt):
                msg = f"{root}: missing next-contract 15:30 mark on roll {common_dates[i]}"
                raise ValueError(msg)
            next_px[i] = nxt
    for i in range(1, n):
        prev_px[i] = next_px[i - 1] if roll_out[i - 1] else mark_px[i - 1]
    dv01_bp = futures_dv01_bp_series(root, common_dates, curve=gsw_dev).to_numpy(dtype=np.float64)
    return pd.DataFrame(
        {
            "date": list(common_dates),
            "instrument_id": inst_ids,
            "symbol": f["symbol"].astype("str").to_numpy(),
            "mark_px": mark_px,
            "roll_out": roll_out,
            "next_px": next_px,
            "prev_px": prev_px,
            "dv01_bp": dv01_bp,
        }
    )


def build_futures_1530_marks(
    roots: Sequence[str],
    fed_dates: Sequence[date],
    gsw_dev: pd.DataFrame,
    *,
    data_dir: Path = DATA_DIR,
    start: date = DEV_START,
    end: date = DEV_END,
) -> tuple[dict[str, pd.DataFrame], list[date], date]:
    """Load 15:30 New York futures marks (last 1m bar in 14:30-15:29 ET) and roll prices.

    Returns:
        ``(marks_by_root, marked_dates, last_date_read)`` where ``marked_dates`` are the
        FedInvest dates on which all requested roots have a valid 14:30-15:29 ET mark.
    """
    assert_dev_date(end, "futures marks end")
    panel_version = store.latest_version("rates_1m", data_dir)
    if panel_version is None:
        msg = f"no rates_1m panel under {data_dir}"
        raise FileNotFoundError(msg)

    fed_set = set(fed_dates)
    raw_front: dict[str, pd.DataFrame] = {}
    raw_others: dict[str, pd.DataFrame] = {}
    last_seen = start
    params = {"y0": start.year, "y1": end.year, "d0": start, "d1": end}

    with connect_utc() as con:
        for root in roots:
            panel_dir = data_dir / "panels" / "rates_1m" / panel_version / f"root={root}"
            norm_dir = data_dir / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
            front = con.execute(
                _FRONT_1530_SQL, {**params, "path": str(panel_dir / "**" / "*.parquet")}
            ).df()
            others = con.execute(
                _ALL_1530_SQL, {**params, "path": str(norm_dir / "**" / "*.parquet")}
            ).df()
            front["d"] = pd.to_datetime(front["session_date"]).dt.date
            if not front.empty:
                root_max = max(front["d"])
                assert_dev_date(root_max, f"{root} rates_1m max date")
                last_seen = max(last_seen, root_max)
            if int(front["n_contracts"].max()) > 1:
                msg = f"{root}: multiple front contracts in 14:30-15:29 ET on one session"
                raise ValueError(msg)
            front = front.loc[front["d"].isin(fed_set)].reset_index(drop=True)
            others["d"] = pd.to_datetime(others["session_date"]).dt.date
            if not others.empty:
                assert_dev_date(max(others["d"]), f"{root} norm_ohlcv max date")
            raw_front[root] = front
            raw_others[root] = others

    common_dates = sorted(set.intersection(*(set(df["d"]) for df in raw_front.values())))
    if not common_dates:
        msg = "no joint marked sessions across FedInvest and futures roots"
        raise ValueError(msg)

    marks_by_root = {
        root: _build_single_root_marks(
            root, raw_front[root], raw_others[root], common_dates, gsw_dev
        )
        for root in roots
    }
    return marks_by_root, common_dates, last_seen


def build_eligible_cash_panel(
    px_df: pd.DataFrame,
    auctions_dev: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[date]]:
    """Filter eligible non-OTR fixed-coupon notes/bonds, fit daily NSS, and compute causal ``s``.

    Returns:
        ``(scored_panel, nss_fits_df, all_survey_dates)``
    """
    max_px_day = pd.Timestamp(px_df["date"].max()).date()
    assert_dev_date(max_px_day, "FedInvest max date")
    if not auctions_dev.empty:
        max_auc = pd.Timestamp(auctions_dev["auction_date"].max()).date()
        assert_dev_date(max_auc, "auctions max date")

    all_survey_dates = sorted(px_df["date"].dt.date.unique())
    survey_ts = [pd.Timestamp(d) for d in all_survey_dates]

    # Build the set of (date, cusip) pairs that are on-the-run across active nominal tenors.
    otr_pairs: set[tuple[date, str]] = set()
    for term in OTR_TENORS:
        panel = cash.on_the_run_panel(survey_ts, term, kind="note", auction_table=auctions_dev)
        for ts_val, cusip_val in zip(panel["date"], panel["cusip"], strict=True):
            if pd.notna(cusip_val):
                otr_pairs.add((pd.Timestamp(ts_val).date(), str(cusip_val)))

    nb = px_df.loc[
        px_df["security_type"].isin(["note", "bond"])
        & px_df["coupon_pct"].gt(0)
        & px_df["buy_px"].gt(0)
        & px_df["buy_px"].notna()
    ].copy()
    nb["d"] = nb["date"].dt.date
    nb["rem_years_dec"] = (nb["maturity"] - nb["date"]).dt.days / DAYS_PER_YEAR
    nb = nb.loc[
        nb["rem_years_dec"].ge(MIN_MATURITY_YEARS) & nb["rem_years_dec"].le(MAX_MATURITY_YEARS)
    ].copy()

    is_otr = [
        (d_val, str(c_val)) in otr_pairs for d_val, c_val in zip(nb["d"], nb["cusip"], strict=True)
    ]
    elig = nb.loc[~np.array(is_otr, dtype=bool)].copy().reset_index(drop=True)

    settle = cash.settlement_date(elig["date"], elig["security_type"])
    elig["settle_date"] = settle.dt.date
    elig["rem_years_settle"] = (elig["maturity"] - settle).dt.days / DAYS_PER_YEAR

    settle_np = settle.to_numpy(dtype="datetime64[D]")
    mat_np = elig["maturity"].to_numpy(dtype="datetime64[D]")
    cpn_np = elig["coupon_pct"].to_numpy(dtype=np.float64)

    buy_y = cash.yield_from_price(
        elig["buy_px"].to_numpy(dtype=np.float64), cpn_np, mat_np, settle_np
    )
    eod_y = cash.yield_from_price(
        elig["eod_px"].to_numpy(dtype=np.float64), cpn_np, mat_np, settle_np
    )
    accrued, n_rem = accrued_and_coupons_remaining(settle_np, mat_np, cpn_np)
    eod_dv01 = cash_dv01_per_100(eod_y, cpn_np, mat_np, settle_np)

    elig = elig.assign(
        buy_yield_pct=buy_y,
        eod_yield_pct=eod_y,
        accrued_100=accrued,
        dirty_eod_px=elig["eod_px"].to_numpy(dtype=np.float64) + accrued,
        n_coupons_rem=n_rem,
        eod_dv01_100=eod_dv01,
        hedge_bucket=[hedge_bucket_for_maturity(v) for v in elig["rem_years_dec"]],
        cash_bucket=[cash_cost_bucket_for_maturity(v) for v in elig["rem_years_dec"]],
    )

    # Fit daily NSS curve on buy_yield_pct across all eligible bonds for each survey date.
    fitted_arr = np.full(len(elig), np.nan, dtype=np.float64)
    fit_rows: list[dict[str, Any]] = []
    for day_val, idx in elig.groupby("d", sort=True).groups.items():
        pos = np.asarray(idx, dtype=np.int64)
        fit, pred = fit_nss_day(
            elig["rem_years_settle"].to_numpy(dtype=np.float64)[pos],
            elig["buy_yield_pct"].to_numpy(dtype=np.float64)[pos],
        )
        fitted_arr[pos] = pred
        fit_rows.append(
            {
                "date": day_val,
                "tau1": fit.tau1,
                "tau2": fit.tau2,
                "rmse_bp": 100.0 * math.sqrt(fit.sse / fit.n_bonds),
                "n_bonds": fit.n_bonds,
            }
        )

    elig = elig.assign(
        fitted_yield_pct=fitted_arr,
        resid_bp=100.0 * (elig["buy_yield_pct"].to_numpy(dtype=np.float64) - fitted_arr),
    )
    scored = compute_causal_surprise(elig, lookback=LOOKBACK_DAYS, min_obs=MIN_LOOKBACK_DAYS)
    return scored, pd.DataFrame(fit_rows), all_survey_dates


# ---------------------------------------------------------------------------------------------
# Signal selection (C1 H1, Delay Check, C0 Placebo)
# ---------------------------------------------------------------------------------------------


def select_cres1_h1_entries(
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    *,
    hold_sessions: int = HOLD_SESSIONS,
    threshold: float = S_THRESHOLD,
) -> list[EntrySpec]:
    """Select C1 H1 (``CRES-1/H1/long10``) entries on marked survey dates.

    In each hedge bucket on each marked day ``i`` (with ``i + hold_sessions < len(marked_dates)``),
    pick the single eligible bond with the largest finite ``surprise_s`` (ties broken by ascending
    CUSIP). Buy if ``surprise_s >= threshold`` and that CUSIP is not currently held (a trade
    entered at ``i0`` exiting at ``i0 + hold_sessions`` blocks re-entry on ``i0 .. i0 + hold``).
    """
    n_days = len(marked_dates)
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = scored.loc[scored["d"].isin(day_to_idx) & scored["surprise_s"].notna()].copy()
    by_day_bucket: dict[tuple[int, str], pd.DataFrame] = {}
    for key, grp in sub.groupby(["d", "hedge_bucket"], sort=False):
        d_val, bucket = key
        if isinstance(d_val, date):
            by_day_bucket[(day_to_idx[d_val], str(bucket))] = grp

    entries: list[EntrySpec] = []
    # Map cusip -> exit_idx of currently held trade (held through exit_idx inclusive).
    held_until: dict[str, int] = {}
    for i in range(n_days - hold_sessions):
        for bucket in HEDGE_BUCKETS:
            day_grp = by_day_bucket.get((i, bucket))
            if day_grp is None or day_grp.empty:
                continue
            top = day_grp.sort_values(
                ["surprise_s", "cusip"], ascending=[False, True], kind="mergesort"
            ).iloc[0]
            s_val = float(top["surprise_s"])
            if s_val < threshold:
                continue
            cusip = str(top["cusip"])
            if held_until.get(cusip, -1) >= i:
                continue
            exit_idx = i + hold_sessions
            held_until[cusip] = exit_idx
            entries.append(
                EntrySpec(
                    decision_idx=i,
                    entry_idx=i,
                    exit_idx=exit_idx,
                    cusip=cusip,
                    hedge_bucket=bucket,
                    cash_bucket=str(top["cash_bucket"]),
                    entry_s=s_val,
                    entry_r_bp=float(top["resid_bp"]),
                    entry_rem_years=float(top["rem_years_dec"]),
                )
            )
    return entries


def shift_entries_by_delay(
    entries: Sequence[EntrySpec],
    bond_lookup: Mapping[tuple[int, str], Mapping[str, Any]],
    n_marked_days: int,
    *,
    delay: int = 1,
) -> list[EntrySpec]:
    """Shift each entry and exit by ``delay`` marked sessions (keeping decision-day buckets)."""
    delayed: list[EntrySpec] = []
    for spec in entries:
        new_entry = spec.entry_idx + delay
        new_exit = spec.exit_idx + delay
        if new_exit >= n_marked_days:
            continue
        row = bond_lookup.get((new_entry, spec.cusip))
        if row is None:
            continue
        delayed.append(
            EntrySpec(
                decision_idx=spec.decision_idx,
                entry_idx=new_entry,
                exit_idx=new_exit,
                cusip=spec.cusip,
                hedge_bucket=spec.hedge_bucket,
                cash_bucket=spec.cash_bucket,
                entry_s=spec.entry_s,
                entry_r_bp=spec.entry_r_bp,
                entry_rem_years=float(row["rem_years_dec"]),
            )
        )
    return delayed


def select_placebo_entries(
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
    *,
    hold_sessions: int = HOLD_SESSIONS,
    seed: int = PLACEBO_SEED,
) -> list[EntrySpec]:
    """C0 check 2 placebo: one random eligible bond per bucket per marked day (fixed seed)."""
    rng = np.random.default_rng(seed)
    n_days = len(marked_dates)
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = scored.loc[scored["d"].isin(day_to_idx)].copy()
    by_day_bucket: dict[tuple[int, str], pd.DataFrame] = {}
    for key, grp in sub.groupby(["d", "hedge_bucket"], sort=False):
        d_val, bucket = key
        if isinstance(d_val, date):
            by_day_bucket[(day_to_idx[d_val], str(bucket))] = grp.sort_values(
                "cusip", kind="mergesort"
            ).reset_index(drop=True)

    entries: list[EntrySpec] = []
    for i in range(n_days - hold_sessions):
        for bucket in HEDGE_BUCKETS:
            day_grp = by_day_bucket.get((i, bucket))
            if day_grp is None or day_grp.empty:
                continue
            pick = int(rng.integers(0, len(day_grp)))
            row = day_grp.iloc[pick]
            s_val = float(row["surprise_s"]) if pd.notna(row["surprise_s"]) else float("nan")
            entries.append(
                EntrySpec(
                    decision_idx=i,
                    entry_idx=i,
                    exit_idx=i + hold_sessions,
                    cusip=str(row["cusip"]),
                    hedge_bucket=bucket,
                    cash_bucket=str(row["cash_bucket"]),
                    entry_s=s_val,
                    entry_r_bp=float(row["resid_bp"]),
                    entry_rem_years=float(row["rem_years_dec"]),
                )
            )
    return entries


# ---------------------------------------------------------------------------------------------
# Reconciled daily MTM + trade-level simulation engine
# ---------------------------------------------------------------------------------------------


def build_bond_eod_lookup(
    px_df: pd.DataFrame,
    marked_dates: Sequence[date],
) -> dict[tuple[int, str], dict[str, Any]]:
    """Index EOD pricing, settlement, accrued, coupons, and DV01 for all notes/bonds >= 1.0y.

    Uses the full FedInvest note/bond table (not just the >= 1.5y entry-eligible subset) so a bond
    entered just above 1.5 years remaining maturity can be marked and exited cleanly even if its
    remaining maturity rolls below 1.5 years during the hold.
    """
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    d_col = px_df["date"].dt.date
    rem_y = (px_df["maturity"] - px_df["date"]).dt.days / DAYS_PER_YEAR
    sub = px_df.loc[
        d_col.isin(day_to_idx)
        & px_df["security_type"].isin(["note", "bond"])
        & px_df["coupon_pct"].gt(0)
        & px_df["eod_px"].gt(0)
        & px_df["eod_px"].notna()
        & rem_y.ge(1.0)
    ].copy()
    sub["d"] = sub["date"].dt.date
    sub["rem_years_dec"] = (sub["maturity"] - sub["date"]).dt.days / DAYS_PER_YEAR
    settle = cash.settlement_date(sub["date"], sub["security_type"])
    sub["settle_date"] = settle.dt.date
    settle_np = settle.to_numpy(dtype="datetime64[D]")
    mat_np = sub["maturity"].to_numpy(dtype="datetime64[D]")
    cpn_np = sub["coupon_pct"].to_numpy(dtype=np.float64)
    eod_px_np = sub["eod_px"].to_numpy(dtype=np.float64)
    eod_y = cash.yield_from_price(eod_px_np, cpn_np, mat_np, settle_np)
    accrued, n_rem = accrued_and_coupons_remaining(settle_np, mat_np, cpn_np)
    eod_dv01 = cash_dv01_per_100(eod_y, cpn_np, mat_np, settle_np)

    out: dict[tuple[int, str], dict[str, Any]] = {}
    for d_val, cusip, settle_d, cpn, dirty, n_c, dv01, rem_val in zip(
        sub["d"].tolist(),
        sub["cusip"].astype("str").tolist(),
        sub["settle_date"].tolist(),
        cpn_np.tolist(),
        (eod_px_np + accrued).tolist(),
        n_rem.tolist(),
        eod_dv01.tolist(),
        sub["rem_years_dec"].astype(float).tolist(),
        strict=True,
    ):
        out[(day_to_idx[d_val], cusip)] = {
            "settle_date": settle_d,
            "coupon_pct": cpn,
            "dirty_eod_px": dirty,
            "n_coupons_rem": n_c,
            "eod_dv01_100": dv01,
            "rem_years_dec": rem_val,
        }
    return out


def build_resid_lookup(
    scored: pd.DataFrame,
    marked_dates: Sequence[date],
) -> dict[tuple[int, str], float]:
    """Index NSS curve residual ``resid_bp`` by ``(day_idx, cusip)`` for decay diagnostics."""
    day_to_idx = {d: i for i, d in enumerate(marked_dates)}
    sub = scored.loc[scored["d"].isin(day_to_idx)]
    return {
        (day_to_idx[d_val], cusip): resid
        for d_val, cusip, resid in zip(
            sub["d"].tolist(),
            sub["cusip"].astype("str").tolist(),
            sub["resid_bp"].astype(float).tolist(),
            strict=True,
        )
    }


def load_order_costs_at_decision_size(
    models: Mapping[str, desk_cost.DeskCost] | None = None,
) -> dict[str, float]:
    """Return one-order desk-v1 cost in yield bp at USD 3k DV01 per instrument (in memory only)."""
    table = desk_cost.load() if models is None else models
    names = (*HEDGE_BUCKETS, *(name for _, name in CASH_COST_BUCKETS))
    return {name: table[name].order_cost_bp(DECISION_DV01_K) for name in names}


@dataclass(slots=True, kw_only=True)
class _DailyBuffers:
    """Mutable daily accumulators for trade simulation."""

    cash_gross: FloatArray
    fut_gross: FloatArray
    cost: FloatArray
    open_trades: IntArray
    entries: IntArray
    rolls: IntArray


def _step_cash_and_fut_bp(
    b_prev: Mapping[str, Any],
    b_curr: Mapping[str, Any],
    *,
    cusip: str,
    day: date,
    coupon_pct: float,
    entry_dirty: float,
    dv01_100: float,
    fut_px_diff: float,
    fut_dv01_entry: float,
    hedge_bucket: str,
    rate_lookup: Mapping[date, float],
) -> tuple[float, float, float, float, int]:
    """Compute one session's cash price, coupon, financing, and short-futures P&L (bp)."""
    dirty_chg = float(b_curr["dirty_eod_px"]) - float(b_prev["dirty_eod_px"])
    n_cpn_paid = int(b_prev["n_coupons_rem"]) - int(b_curr["n_coupons_rem"])
    if n_cpn_paid < 0:
        msg = f"negative coupon count change for {cusip} on {day}"
        raise ValueError(msg)
    if not math.isfinite(fut_px_diff):
        msg = f"missing futures mark diff for {hedge_bucket} on {day}"
        raise ValueError(msg)
    fin_cash, step_nights = financing_cost_per_100(
        b_prev["settle_date"], b_curr["settle_date"], entry_dirty, rate_lookup
    )
    return (
        dirty_chg / dv01_100,
        (n_cpn_paid * coupon_pct / 2.0) / dv01_100,
        -fin_cash / dv01_100,
        -100.0 * fut_px_diff / fut_dv01_entry,
        step_nights,
    )


def _simulate_single_trade(
    spec: EntrySpec,
    *,
    marked_dates: Sequence[date],
    bond_lookup: Mapping[tuple[int, str], Mapping[str, Any]],
    fut_arrays: Mapping[str, tuple[FloatArray, FloatArray, NDArray[np.bool_], FloatArray]],
    rate_lookup: Mapping[date, float],
    order_cost_bp: Mapping[str, float],
    buf: _DailyBuffers,
) -> TradeRecord:
    """Simulate one hedged trade, updating daily buffers in place and returning ``TradeRecord``."""
    e0, e1 = spec.entry_idx, spec.exit_idx
    if e0 < 0 or e1 >= len(marked_dates) or e1 <= e0:
        msg = f"invalid trade indices entry={e0}, exit={e1} for n_days={len(marked_dates)}"
        raise ValueError(msg)
    b_entry = bond_lookup[(e0, spec.cusip)]
    dv01_100 = float(b_entry["eod_dv01_100"])
    entry_dirty = float(b_entry["dirty_eod_px"])
    coupon_pct = float(b_entry["coupon_pct"])
    mark_px, prev_px, roll_out, fut_dv01_arr = fut_arrays[spec.hedge_bucket]
    fut_dv01_entry = float(fut_dv01_arr[e0])

    c_cash = float(order_cost_bp[spec.cash_bucket])
    c_fut = float(order_cost_bp[spec.hedge_bucket])
    rt_bp = 2.0 * (c_cash + c_fut)
    buf.cost[e0] += c_cash + c_fut
    buf.cost[e1] += c_cash + c_fut
    buf.entries[e0] += 1

    cash_price_sum = cash_coupon_sum = cash_fin_sum = fut_gross_sum = roll_cost_sum = 0.0
    n_rolls = financed_days = 0

    for d_idx in range(e0 + 1, e1 + 1):
        p_bp, c_bp, f_bp, fut_bp, nights = _step_cash_and_fut_bp(
            bond_lookup[(d_idx - 1, spec.cusip)],
            bond_lookup[(d_idx, spec.cusip)],
            cusip=spec.cusip,
            day=marked_dates[d_idx],
            coupon_pct=coupon_pct,
            entry_dirty=entry_dirty,
            dv01_100=dv01_100,
            fut_px_diff=float(mark_px[d_idx] - prev_px[d_idx]),
            fut_dv01_entry=fut_dv01_entry,
            hedge_bucket=spec.hedge_bucket,
            rate_lookup=rate_lookup,
        )
        buf.cash_gross[d_idx] += p_bp + c_bp + f_bp
        buf.fut_gross[d_idx] += fut_bp
        buf.open_trades[d_idx] += 1
        cash_price_sum += p_bp
        cash_coupon_sum += c_bp
        cash_fin_sum += f_bp
        fut_gross_sum += fut_bp
        financed_days += nights
        if d_idx < e1 and roll_out[d_idx]:
            roll_fee = 2.0 * c_fut
            buf.cost[d_idx] += roll_fee
            buf.rolls[d_idx] += 1
            roll_cost_sum += roll_fee
            n_rolls += 1

    cash_gross_bp = cash_price_sum + cash_coupon_sum + cash_fin_sum
    gross_bp = cash_gross_bp + fut_gross_sum
    total_cost_bp = rt_bp + roll_cost_sum
    return TradeRecord(
        decision_date=marked_dates[spec.decision_idx],
        entry_date=marked_dates[e0],
        exit_date=marked_dates[e1],
        cusip=spec.cusip,
        hedge_bucket=spec.hedge_bucket,
        cash_bucket=spec.cash_bucket,
        entry_s=spec.entry_s,
        entry_r_bp=spec.entry_r_bp,
        entry_rem_years=spec.entry_rem_years,
        entry_dv01_100=dv01_100,
        entry_fut_dv01_bp=fut_dv01_entry,
        entry_dirty_px=entry_dirty,
        cash_price_bp=cash_price_sum,
        cash_coupon_bp=cash_coupon_sum,
        cash_fin_bp=cash_fin_sum,
        cash_gross_bp=cash_gross_bp,
        fut_gross_bp=fut_gross_sum,
        gross_bp=gross_bp,
        rt_bp=rt_bp,
        roll_cost_bp=roll_cost_sum,
        cost_bp=total_cost_bp,
        net_bp=gross_bp - total_cost_bp,
        n_rolls=n_rolls,
        financed_days=financed_days,
    )


def simulate_trades(
    entries: Sequence[EntrySpec],
    marked_dates: Sequence[date],
    *,
    bond_lookup: Mapping[tuple[int, str], Mapping[str, Any]],
    fut_marks: Mapping[str, pd.DataFrame],
    rate_lookup: Mapping[date, float],
    order_cost_bp: Mapping[str, float],
) -> SimulationResult:
    """Simulate hedged cash-bond trades with exact daily-to-trade P&L reconciliation.

    All P&L and costs are in yield bp per unit DV01 (USD 3k DV01 per trade). Daily P&L sums
    over all open positions each marked session; costs are booked on execution sessions.
    """
    n_days = len(marked_dates)
    buf = _DailyBuffers(
        cash_gross=np.zeros(n_days, dtype=np.float64),
        fut_gross=np.zeros(n_days, dtype=np.float64),
        cost=np.zeros(n_days, dtype=np.float64),
        open_trades=np.zeros(n_days, dtype=np.int64),
        entries=np.zeros(n_days, dtype=np.int64),
        rolls=np.zeros(n_days, dtype=np.int64),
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
    records = [
        _simulate_single_trade(
            spec,
            marked_dates=marked_dates,
            bond_lookup=bond_lookup,
            fut_arrays=fut_arrays,
            rate_lookup=rate_lookup,
            order_cost_bp=order_cost_bp,
            buf=buf,
        )
        for spec in entries
    ]

    daily_gross = buf.cash_gross + buf.fut_gross
    daily_net = daily_gross - buf.cost
    daily_df = pd.DataFrame(
        {
            "date": list(marked_dates),
            "cash_gross_bp": buf.cash_gross,
            "fut_gross_bp": buf.fut_gross,
            "gross_bp": daily_gross,
            "cost_bp": buf.cost,
            "net_bp": daily_net,
            "net_usd": daily_net * USD_PER_BP_UNIT,
            "open_trades": buf.open_trades,
            "new_entries": buf.entries,
            "hedge_rolls": buf.rolls,
        }
    )
    trades_df = pd.DataFrame([asdict(r) for r in records])
    t_gross = float(trades_df["gross_bp"].sum()) if len(trades_df) else 0.0
    t_cost = float(trades_df["cost_bp"].sum()) if len(trades_df) else 0.0
    t_net = float(trades_df["net_bp"].sum()) if len(trades_df) else 0.0
    gross_err = abs(float(daily_gross.sum()) - t_gross)
    cost_err = abs(float(buf.cost.sum()) - t_cost)
    net_err = abs(float(daily_net.sum()) - t_net)
    if max(gross_err, cost_err, net_err) > 1e-7:
        msg = f"daily/trade reconciliation error: gross={gross_err}, cost={cost_err}, net={net_err}"
        raise RuntimeError(msg)
    return SimulationResult(
        daily=daily_df,
        trades=trades_df,
        reconcile_gross_err_bp=gross_err,
        reconcile_cost_err_bp=cost_err,
        reconcile_net_err_bp=net_err,
    )


# ---------------------------------------------------------------------------------------------
# Statistics, gates, residual decay path, and reporting helpers
# ---------------------------------------------------------------------------------------------


def newey_west_se(values: Sequence[float] | FloatArray | pd.Series, lag: int = NW_LAG) -> float:
    """Newey-West (Bartlett) standard error of the sample mean with fixed ``lag``."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - float(v.mean())
    lrv = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        weight = 1.0 - k / (lag + 1.0)
        lrv += 2.0 * weight * float(e[k:] @ e[:-k]) / n
    return math.sqrt(lrv / n) if lrv > 0.0 else math.nan


def newey_west_t(values: Sequence[float] | FloatArray | pd.Series, lag: int = NW_LAG) -> float:
    """Newey-West (Bartlett) t-statistic of the sample mean with fixed ``lag``."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    se = newey_west_se(v, lag=lag)
    if not math.isfinite(se) or se <= 0.0:
        return math.nan
    return float(v.mean()) / se


def annualised_sharpe(daily_series: FloatArray | pd.Series) -> float:
    """Annualised Sharpe ratio (sqrt(252) * mean / sd, ddof=1)."""
    v = np.asarray(daily_series, dtype=np.float64)
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return math.nan
    sd = float(v.std(ddof=1))
    return math.sqrt(TRADING_DAYS_PER_YEAR) * float(v.mean()) / sd if sd > 0.0 else math.nan


def summarise_by_year(sim: SimulationResult) -> list[dict[str, Any]]:
    """Annual P&L and statistics for 2018, 2019, and 2020."""
    daily = sim.daily
    trades = sim.trades
    years = pd.Series([d.year for d in daily["date"]], index=daily.index)
    trade_years = (
        pd.Series([d.year for d in trades["entry_date"]], index=trades.index)
        if len(trades)
        else pd.Series(dtype="int64")
    )
    total_net = float(daily["net_bp"].sum())
    rows: list[dict[str, Any]] = []
    for yr in (2018, 2019, 2020):
        d_yr = daily.loc[years.eq(yr)]
        t_yr = trades.loc[trade_years.eq(yr)] if len(trades) else trades
        net_sum = float(d_yr["net_bp"].sum())
        share = net_sum / total_net if total_net > 0.0 else float("nan")
        rows.append(
            {
                "year": yr,
                "sessions": len(d_yr),
                "active_sessions": int(d_yr["open_trades"].gt(0).sum()),
                "trades": len(t_yr),
                "gross_sum_bp": float(d_yr["gross_bp"].sum()),
                "cost_sum_bp": float(d_yr["cost_bp"].sum()),
                "net_sum_bp": net_sum,
                "mean_daily_net_bp": float(d_yr["net_bp"].mean()),
                "net_bp_per_trade": float(t_yr["net_bp"].mean()) if len(t_yr) else 0.0,
                "nw_t_net": newey_west_t(d_yr["net_bp"], lag=NW_LAG),
                "sharpe_annual": annualised_sharpe(d_yr["net_bp"]),
                "net_usd": net_sum * USD_PER_BP_UNIT,
                "share_of_total_net": share,
                "positive": net_sum > 0.0,
            }
        )
    return rows


def summarise_by_bucket(sim: SimulationResult) -> list[dict[str, Any]]:
    """Per-bucket trade statistics (cash leg, hedge leg, gross, round trip, net)."""
    trades = sim.trades
    rows: list[dict[str, Any]] = []
    for bucket in HEDGE_BUCKETS:
        t_b = trades.loc[trades["hedge_bucket"].eq(bucket)] if len(trades) else trades
        n = len(t_b)
        gross_mean = float(t_b["gross_bp"].mean()) if n else 0.0
        rt_mean = float(t_b["rt_bp"].mean()) if n else 0.0
        cost_mean = float(t_b["cost_bp"].mean()) if n else 0.0
        net_mean = float(t_b["net_bp"].mean()) if n else 0.0
        rows.append(
            {
                "bucket": bucket,
                "trades": n,
                "rolls": int(t_b["n_rolls"].sum()) if n else 0,
                "cash_gross_bp": float(t_b["cash_gross_bp"].mean()) if n else 0.0,
                "cash_price_bp": float(t_b["cash_price_bp"].mean()) if n else 0.0,
                "cash_coupon_bp": float(t_b["cash_coupon_bp"].mean()) if n else 0.0,
                "cash_fin_bp": float(t_b["cash_fin_bp"].mean()) if n else 0.0,
                "fut_gross_bp": float(t_b["fut_gross_bp"].mean()) if n else 0.0,
                "gross_bp_per_trade": gross_mean,
                "rt_bp_per_trade": rt_mean,
                "cost_bp_per_trade": cost_mean,
                "net_bp_per_trade": net_mean,
                "net_sum_bp": float(t_b["net_bp"].sum()) if n else 0.0,
                "hit_rate": float(t_b["net_bp"].gt(0).mean()) if n else 0.0,
                "gross_over_rt": gross_mean / rt_mean if rt_mean > 0.0 else 0.0,
            }
        )
    return rows


def evaluate_gates(
    h1_sim: SimulationResult,
    delay_sim: SimulationResult,
    by_year: Sequence[Mapping[str, Any]],
) -> GateEvaluation:
    """Evaluate all five pre-registered L0 cash-lane gates on development."""
    nw_t = newey_west_t(h1_sim.daily["net_bp"], lag=NW_LAG)
    power_t = nw_t * math.sqrt(2.0 / 3.0)
    pos_years = sum(1 for y in by_year if bool(y["positive"]))
    total_net = float(h1_sim.daily["net_bp"].sum())
    max_share = (
        max(float(y["net_sum_bp"]) / total_net for y in by_year)
        if total_net > 0.0
        else float("inf")
    )
    gross_trade = float(h1_sim.trades["gross_bp"].mean()) if len(h1_sim.trades) else 0.0
    rt_trade = float(h1_sim.trades["rt_bp"].mean()) if len(h1_sim.trades) else float("nan")
    cost_trade = float(h1_sim.trades["cost_bp"].mean()) if len(h1_sim.trades) else float("nan")
    gross_over_rt = gross_trade / rt_trade if rt_trade > 0.0 else 0.0
    gross_over_total = gross_trade / cost_trade if cost_trade > 0.0 else 0.0

    delay_daily_net = float(delay_sim.daily["net_bp"].mean())
    delay_trade_net = float(delay_sim.trades["net_bp"].mean()) if len(delay_sim.trades) else 0.0

    g1 = bool(math.isfinite(nw_t) and nw_t >= 2.0)
    g2 = bool(math.isfinite(power_t) and power_t >= 2.0)
    g3 = bool(total_net > 0.0 and pos_years >= 2 and max_share <= 0.60)
    g4 = bool(math.isfinite(gross_over_rt) and gross_over_rt >= 3.0)
    g5 = bool(delay_daily_net > 0.0 and delay_trade_net > 0.0)
    return GateEvaluation(
        gate1_nw_t_ge_2=g1,
        gate2_power_t_ge_245=g2,
        gate3_sign_and_year_share=g3,
        gate4_gross_ge_3x_rt=g4,
        gate5_delay_positive_net=g5,
        passed_all=bool(g1 and g2 and g3 and g4 and g5),
        nw_t_daily_net=nw_t,
        power_projected_val_t=power_t,
        positive_years=pos_years,
        max_year_share=max_share if math.isfinite(max_share) else 0.0,
        gross_over_rt=gross_over_rt,
        gross_over_total_cost=gross_over_total,
        delay_mean_daily_net_bp=delay_daily_net,
        delay_mean_trade_net_bp=delay_trade_net,
    )


def compute_residual_decay_path(
    entries: Sequence[EntrySpec],
    resid_lookup: Mapping[tuple[int, str], float],
    n_marked_days: int,
    *,
    max_horizon: int = DECAY_MAX_HORIZON,
) -> list[dict[str, Any]]:
    """Mean NSS curve residual ``r`` (bp) and entry change over sessions ``0 .. max_horizon``."""
    rows: list[dict[str, Any]] = []
    for h in range(max_horizon + 1):
        vals: list[float] = []
        diffs: list[float] = []
        for spec in entries:
            idx = spec.entry_idx + h
            if idx >= n_marked_days:
                continue
            r_now = resid_lookup.get((idx, spec.cusip))
            if r_now is not None and math.isfinite(r_now):
                vals.append(r_now)
                diffs.append(r_now - spec.entry_r_bp)
        arr = np.asarray(vals, dtype=np.float64)
        d_arr = np.asarray(diffs, dtype=np.float64)
        n = len(arr)
        rows.append(
            {
                "horizon_sessions": h,
                "n_trades": n,
                "mean_resid_bp": float(arr.mean()) if n else 0.0,
                "se_resid_bp": float(arr.std(ddof=1) / math.sqrt(n)) if n > 1 else 0.0,
                "median_resid_bp": float(np.median(arr)) if n else 0.0,
                "mean_change_from_entry_bp": float(d_arr.mean()) if n else 0.0,
            }
        )
    return rows


def compute_concentration(sim: SimulationResult) -> dict[str, float]:
    """Concentration metrics required by PROCESS 2c: best day, top 5 days, ex-top-1% trades."""
    daily_net = sim.daily["net_bp"].to_numpy(dtype=np.float64)
    total = float(daily_net.sum())
    ordered_days = np.sort(daily_net)[::-1]
    best_day_share = float(ordered_days[0] / total) if total > 0.0 else 0.0
    top5_day_share = float(ordered_days[:5].sum() / total) if total > 0.0 else 0.0
    mean_ex_top5_days = float(ordered_days[5:].mean()) if len(ordered_days) > 5 else 0.0

    trade_net = sim.trades["net_bp"].to_numpy(dtype=np.float64)
    k_drop = max(1, math.ceil(0.01 * len(trade_net))) if len(trade_net) else 0
    ex_top1pct = np.sort(trade_net)[:-k_drop] if k_drop and len(trade_net) > k_drop else trade_net
    mean_ex_top1pct_trade = float(ex_top1pct.mean()) if len(ex_top1pct) else 0.0
    return {
        "best_day_share": best_day_share,
        "top5_day_share": top5_day_share,
        "mean_daily_net_ex_top5_days_bp": mean_ex_top5_days,
        "mean_trade_net_ex_top1pct_bp": mean_ex_top1pct_trade,
    }


def compute_level_exposure(
    h1_sim: SimulationResult,
    fut_marks: Mapping[str, pd.DataFrame],
) -> dict[str, float]:
    """Regress daily H1 net P&L on ZN daily yield change (level) and ZB-ZT slope change (bp)."""
    zn = fut_marks["ZN"]
    zt = fut_marks["ZT"]
    zb = fut_marks["ZB"]
    dy_zn = -100.0 * (zn["mark_px"] - zn["prev_px"]) / zn["dv01_bp"].shift(1)
    dy_zt = -100.0 * (zt["mark_px"] - zt["prev_px"]) / zt["dv01_bp"].shift(1)
    dy_zb = -100.0 * (zb["mark_px"] - zb["prev_px"]) / zb["dv01_bp"].shift(1)
    d_slope = dy_zb - dy_zt

    y = h1_sim.daily["net_bp"].to_numpy(dtype=np.float64)
    x1 = dy_zn.to_numpy(dtype=np.float64)
    x2 = d_slope.to_numpy(dtype=np.float64)
    ok = np.isfinite(y) & np.isfinite(x1) & np.isfinite(x2)
    design = np.column_stack([np.ones(int(ok.sum())), x1[ok], x2[ok]])
    coef, _, _, _ = np.linalg.lstsq(design, y[ok], rcond=None)
    resid = y[ok] - (coef[1] * x1[ok] + coef[2] * x2[ok])
    # Also compute univariate level-only residual.
    d1 = np.column_stack([np.ones(int(ok.sum())), x1[ok]])
    c1, _, _, _ = np.linalg.lstsq(d1, y[ok], rcond=None)
    level_resid = y[ok] - c1[1] * x1[ok]
    corr_level = float(np.corrcoef(y[ok], x1[ok])[0, 1])
    return {
        "beta_zn_level": float(c1[1]),
        "corr_zn_level": corr_level,
        "beta_zn_joint": float(coef[1]),
        "beta_zb_minus_zt_slope": float(coef[2]),
        "level_resid_mean_daily_bp": float(level_resid.mean()),
        "level_resid_nw_t": newey_west_t(level_resid, lag=NW_LAG),
        "level_slope_resid_nw_t": newey_west_t(resid, lag=NW_LAG),
    }


def script_sha256(path: Path) -> str:
    """SHA-256 hex digest of ``path``."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_trial_rows(
    h1_sim: SimulationResult,
    delay_sim: SimulationResult,
    placebo_sim: SimulationResult,
    gates: GateEvaluation,
    by_year: Sequence[Mapping[str, Any]],
    *,
    code_digest: str,
) -> list[dict[str, Any]]:
    """Build ``trials.jsonl`` rows with zero null values (PROCESS section 2c & 5)."""
    n_days = len(h1_sim.daily)
    n_trades = len(h1_sim.trades)
    n_delay_trades = len(delay_sim.trades)
    n_plac = len(placebo_sim.trades)
    n_plac_days = len(placebo_sim.daily)

    def make_row(
        candidate_id: str,
        metric: str,
        value: float | bool,
        *,
        unit: str,
        n_obs: int,
        note: str,
    ) -> dict[str, Any]:
        val = float(value)
        if not math.isfinite(val):
            msg = f"non-finite trial metric {candidate_id} {metric}={val}"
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

    h1_note = "C1 H1 CRES-1/H1/long10 independent second screen, dev 2018-01-02..2020-12-31"
    pl_note = "C0 check 2 random-bond placebo (seed 20261208), dev 2018-01-02..2020-12-31"

    h1_specs: list[tuple[str, float | bool, str, int]] = [
        ("trades", n_trades, "count", n_trades),
        ("gross_bp_per_trade", float(h1_sim.trades["gross_bp"].mean()), "bp", n_trades),
        ("net_bp_per_trade", float(h1_sim.trades["net_bp"].mean()), "bp", n_trades),
        ("round_trip_bp_per_trade", float(h1_sim.trades["rt_bp"].mean()), "bp", n_trades),
        ("cost_bp_per_trade", float(h1_sim.trades["cost_bp"].mean()), "bp", n_trades),
        ("gross_over_round_trip", gates.gross_over_rt, "ratio", n_trades),
        ("gross_mean_daily", float(h1_sim.daily["gross_bp"].mean()), "bp", n_days),
        ("mean_daily_net", float(h1_sim.daily["net_bp"].mean()), "bp", n_days),
        ("gross_daily_nw_t", newey_west_t(h1_sim.daily["gross_bp"], lag=NW_LAG), "t", n_days),
        ("daily_net_nw_t", gates.nw_t_daily_net, "t", n_days),
        ("sharpe_annual", annualised_sharpe(h1_sim.daily["net_bp"]), "ratio", n_days),
        ("gross_sharpe_annual", annualised_sharpe(h1_sim.daily["gross_bp"]), "ratio", n_days),
        ("usd_per_day", float(h1_sim.daily["net_usd"].mean()), "USD", n_days),
        ("power_projected_val_t", gates.power_projected_val_t, "t", n_days),
        ("max_year_share", gates.max_year_share, "share", n_days),
        ("delay1_mean_daily_net", gates.delay_mean_daily_net_bp, "bp", len(delay_sim.daily)),
        ("delay1_net_bp_per_trade", gates.delay_mean_trade_net_bp, "bp", n_delay_trades),
        ("gate1_nw_t", gates.gate1_nw_t_ge_2, "pass", n_days),
        ("gate2_power", gates.gate2_power_t_ge_245, "pass", n_days),
        ("gate3_sign_year_share", gates.gate3_sign_and_year_share, "pass", n_days),
        ("gate4_gross_3x_rt", gates.gate4_gross_ge_3x_rt, "pass", n_trades),
        ("gate5_delay_net_pos", gates.gate5_delay_positive_net, "pass", len(delay_sim.daily)),
        ("rule_all_pass", gates.passed_all, "pass", n_days),
    ]
    for y in by_year:
        yr = int(y["year"])
        h1_specs.append(
            (f"year_{yr}_mean_daily_net", float(y["mean_daily_net_bp"]), "bp", int(y["sessions"]))
        )
        h1_specs.append(
            (f"year_{yr}_net_bp_per_trade", float(y["net_bp_per_trade"]), "bp", int(y["trades"]))
        )

    rows = [
        make_row(CANDIDATE_H1, m, v, unit=u, n_obs=n_obs, note=h1_note)
        for m, v, u, n_obs in h1_specs
    ]

    plac_gross = float(placebo_sim.trades["gross_bp"].mean())
    plac_se_iid = float(placebo_sim.trades["gross_bp"].std(ddof=1) / math.sqrt(n_plac))
    plac_t_iid = plac_gross / plac_se_iid if plac_se_iid > 0.0 else 0.0
    plac_t_nw_daily = newey_west_t(placebo_sim.daily["gross_bp"], lag=NW_LAG)
    plac_net = float(placebo_sim.trades["net_bp"].mean())
    plac_rt = float(placebo_sim.trades["rt_bp"].mean())
    plac_pass = abs(plac_t_nw_daily) <= 2.0 and abs(plac_t_iid) <= 2.0

    pl_specs: list[tuple[str, float | bool, str, int]] = [
        ("trades", n_plac, "count", n_plac),
        ("gross_bp_per_trade", plac_gross, "bp", n_plac),
        ("gross_se_iid_bp", plac_se_iid, "bp", n_plac),
        ("gross_t_iid", plac_t_iid, "t", n_plac),
        ("gross_daily_nw_t", plac_t_nw_daily, "t", n_plac_days),
        ("net_bp_per_trade", plac_net, "bp", n_plac),
        ("round_trip_bp_per_trade", plac_rt, "bp", n_plac),
        ("placebo_pass", plac_pass, "pass", n_plac),
    ]
    rows.extend(
        make_row(CANDIDATE_PLACEBO, m, v, unit=u, n_obs=n_obs, note=pl_note)
        for m, v, u, n_obs in pl_specs
    )
    for r in rows:
        if any(v is None for v in r.values()):
            msg = f"null value found in trial row: {r}"
            raise ValueError(msg)
    return rows


# ---------------------------------------------------------------------------------------------
# Aggregate figures (at most two; never raw prices)
# ---------------------------------------------------------------------------------------------


def _plot_cumulative_figure(
    h1_sim: SimulationResult,
    delay_sim: SimulationResult,
    path: Path,
) -> None:
    """Plot cumulative hedged gross/net, delay +1d net, and cash vs futures legs."""
    dates = pd.to_datetime(h1_sim.daily["date"])
    fig, axes = plt.subplots(2, 1, figsize=(10.0, 6.8), sharex=True, height_ratios=[2.0, 1.2])
    axes[0].plot(
        dates, h1_sim.daily["gross_bp"].cumsum(), label="H1 Gross", color="#1f77b4", lw=1.6
    )
    axes[0].plot(
        dates,
        h1_sim.daily["net_bp"].cumsum(),
        label="H1 Net (desk-v1, 3k)",
        color="#0b5394",
        lw=2.0,
    )
    axes[0].plot(
        dates,
        delay_sim.daily["net_bp"].cumsum(),
        label="Delay +1d Net (Gate 5)",
        color="#d95f02",
        lw=1.4,
        ls="--",
    )
    axes[0].axhline(0.0, color="#666666", lw=0.8, ls=":")
    axes[0].set_ylabel("Cumulative P&L (yield bp)")
    axes[0].set_title("CRES-1/H1/long10 Cumulative P&L (Development 2018-2020, 3k DV01)")
    axes[0].legend(loc="best", frameon=False)
    axes[0].grid(alpha=0.25)

    axes[1].plot(
        dates,
        h1_sim.daily["cash_gross_bp"].cumsum(),
        label="Cash leg gross",
        color="#2ca02c",
        lw=1.4,
    )
    axes[1].plot(
        dates, h1_sim.daily["fut_gross_bp"].cumsum(), label="Futures hedge", color="#9467bd", lw=1.4
    )
    axes[1].axhline(0.0, color="#666666", lw=0.8, ls=":")
    axes[1].set_ylabel("Leg Cum. Gross (bp)")
    axes[1].set_xlabel("Session Date (NY trading day)")
    axes[1].legend(loc="best", frameon=False)
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_decay_and_buckets_figure(
    decay_rows: Sequence[Mapping[str, Any]],
    by_bucket: Sequence[Mapping[str, Any]],
    path: Path,
) -> None:
    """Plot NSS residual decay path (h=0..20) and per-bucket mean trade P&L."""
    horizons = np.array([int(r["horizon_sessions"]) for r in decay_rows], dtype=np.int64)
    means = np.array([float(r["mean_resid_bp"]) for r in decay_rows], dtype=np.float64)
    ses = np.array([float(r["se_resid_bp"]) for r in decay_rows], dtype=np.float64)

    fig, axes2 = plt.subplots(1, 2, figsize=(11.5, 4.4))
    axes2[0].plot(horizons, means, marker="o", ms=3.5, color="#0b5394", lw=1.8, label="Mean r (bp)")
    axes2[0].fill_between(
        horizons,
        means - 1.96 * ses,
        means + 1.96 * ses,
        color="#0b5394",
        alpha=0.18,
        label="95% CI",
    )
    axes2[0].axvline(HOLD_SESSIONS, color="#d95f02", ls="--", lw=1.2, label="Exit (h=10)")
    axes2[0].axhline(0.0, color="#666666", lw=0.8, ls=":")
    axes2[0].set_title("NSS Residual Decay After H1 Entry")
    axes2[0].set_xlabel("Marked Sessions After Entry (h)")
    axes2[0].set_ylabel("Mean NSS Residual r (bp, +=cheap)")
    axes2[0].legend(loc="best", frameon=False)
    axes2[0].grid(alpha=0.25)

    buckets = [str(r["bucket"]) for r in by_bucket]
    x = np.arange(len(buckets))
    w = 0.36
    gross_b = [float(r["gross_bp_per_trade"]) for r in by_bucket]
    net_b = [float(r["net_bp_per_trade"]) for r in by_bucket]
    axes2[1].bar(x - w / 2, gross_b, width=w, label="Gross / trade", color="#6baed6")
    axes2[1].bar(x + w / 2, net_b, width=w, label="Net / trade", color="#08519c")
    axes2[1].axhline(0.0, color="#666666", lw=0.8, ls=":")
    axes2[1].set_xticks(x, buckets)
    axes2[1].set_title("CRES-1/H1/long10 Mean P&L by Hedge Bucket")
    axes2[1].set_xlabel("Hedge Bucket")
    axes2[1].set_ylabel("Mean P&L per Trade (yield bp)")
    axes2[1].legend(loc="best", frameon=False)
    axes2[1].grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_figures(
    h1_sim: SimulationResult,
    delay_sim: SimulationResult,
    decay_rows: Sequence[Mapping[str, Any]],
    by_bucket: Sequence[Mapping[str, Any]],
    out_dir: Path,
) -> list[str]:
    """Write at most two aggregate diagnostic PNG figures (no raw prices)."""
    fig1_path = out_dir / "fig1_cumulative_net_bp.png"
    fig2_path = out_dir / "fig2_residual_decay_and_buckets.png"
    _plot_cumulative_figure(h1_sim, delay_sim, fig1_path)
    _plot_decay_and_buckets_figure(decay_rows, by_bucket, fig2_path)
    return [fig1_path.name, fig2_path.name]


# ---------------------------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------------------------


def _json_clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _json_clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_json_clean(v) for v in obj]
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, float | np.floating):
        return float(obj) if math.isfinite(float(obj)) else 0.0
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    return obj


def run_screen(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    """Execute the full development-window screen and write outputs to ``out_dir``."""
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load every dataset strictly <= 2020-12-31.
    px_df = cash.prices(start=DEV_START, end=DEV_END)
    last_cash_date = pd.Timestamp(px_df["date"].max()).date()
    assert_dev_date(last_cash_date, "FedInvest prices")

    auc_raw = cash.auctions()
    auctions_dev = auc_raw.loc[auc_raw["auction_date"].le(pd.Timestamp(DEV_END))].reset_index(
        drop=True
    )
    last_auc_date = pd.Timestamp(auctions_dev["auction_date"].max()).date()
    assert_dev_date(last_auc_date, "Treasury auctions")

    rr_df = funding.reference_rates(["SOFR", "EFFR"], start=date(2017, 12, 20), end=DEV_END)
    last_rr_date = pd.Timestamp(rr_df["date"].max()).date()
    assert_dev_date(last_rr_date, "NY Fed reference rates")
    rate_lookup = build_overnight_rate_lookup(rr_df, start=DEV_START, end=DEV_END)

    gsw_dev, last_gsw_date = load_gsw_dev(max_date=DEV_END)
    scored, nss_fits, all_survey_dates = build_eligible_cash_panel(px_df, auctions_dev)
    fut_marks, marked_dates, last_fut_date = build_futures_1530_marks(
        HEDGE_BUCKETS, all_survey_dates, gsw_dev, start=DEV_START, end=DEV_END
    )
    skipped_dates = sorted(set(all_survey_dates) - set(marked_dates))
    bond_lookup = build_bond_eod_lookup(px_df, marked_dates)
    resid_lookup = build_resid_lookup(scored, marked_dates)
    order_costs = load_order_costs_at_decision_size()

    # 2. C0 Placebo (check 2).
    placebo_entries = select_placebo_entries(scored, marked_dates)
    placebo_sim = simulate_trades(
        placebo_entries,
        marked_dates,
        bond_lookup=bond_lookup,
        fut_marks=fut_marks,
        rate_lookup=rate_lookup,
        order_cost_bp=order_costs,
    )
    n_plac = len(placebo_sim.trades)
    plac_gross = float(placebo_sim.trades["gross_bp"].mean())
    plac_se_iid = float(placebo_sim.trades["gross_bp"].std(ddof=1) / math.sqrt(n_plac))
    plac_t_iid = plac_gross / plac_se_iid
    plac_t_nw_daily = newey_west_t(placebo_sim.daily["gross_bp"], lag=NW_LAG)
    placebo_summary = {
        "seed": PLACEBO_SEED,
        "trades": n_plac,
        "gross_bp_per_trade": plac_gross,
        "gross_se_iid_bp": plac_se_iid,
        "gross_t_iid": plac_t_iid,
        "gross_daily_mean_bp": float(placebo_sim.daily["gross_bp"].mean()),
        "gross_daily_nw_t": plac_t_nw_daily,
        "rt_bp_per_trade": float(placebo_sim.trades["rt_bp"].mean()),
        "cost_bp_per_trade": float(placebo_sim.trades["cost_bp"].mean()),
        "net_bp_per_trade": float(placebo_sim.trades["net_bp"].mean()),
        "cash_gross_bp_per_trade": float(placebo_sim.trades["cash_gross_bp"].mean()),
        "fut_gross_bp_per_trade": float(placebo_sim.trades["fut_gross_bp"].mean()),
        "reconcile_net_err_bp": placebo_sim.reconcile_net_err_bp,
        "passed_within_2se_iid": abs(plac_t_iid) <= 2.0,
        "passed_within_2se_nw": abs(plac_t_nw_daily) <= 2.0,
    }

    # 3. C1 H1 (CRES-1/H1/long10) and Delay +1 check.
    h1_entries = select_cres1_h1_entries(scored, marked_dates)
    h1_sim = simulate_trades(
        h1_entries,
        marked_dates,
        bond_lookup=bond_lookup,
        fut_marks=fut_marks,
        rate_lookup=rate_lookup,
        order_cost_bp=order_costs,
    )
    delay_entries = shift_entries_by_delay(h1_entries, bond_lookup, len(marked_dates), delay=1)
    delay_sim = simulate_trades(
        delay_entries,
        marked_dates,
        bond_lookup=bond_lookup,
        fut_marks=fut_marks,
        rate_lookup=rate_lookup,
        order_cost_bp=order_costs,
    )

    by_year = summarise_by_year(h1_sim)
    by_bucket = summarise_by_bucket(h1_sim)
    gates = evaluate_gates(h1_sim, delay_sim, by_year)
    decay_rows = compute_residual_decay_path(h1_entries, resid_lookup, len(marked_dates))
    concentration = compute_concentration(h1_sim)
    exposure = compute_level_exposure(h1_sim, fut_marks)

    # Diagnostic threshold sensitivities (reported as diagnostics only, no gate).
    threshold_diag: list[dict[str, Any]] = []
    for thr in (1.5, 2.0, 2.5):
        e_thr = select_cres1_h1_entries(scored, marked_dates, threshold=thr)
        s_thr = simulate_trades(
            e_thr,
            marked_dates,
            bond_lookup=bond_lookup,
            fut_marks=fut_marks,
            rate_lookup=rate_lookup,
            order_cost_bp=order_costs,
        )
        threshold_diag.append(
            {
                "threshold_s": thr,
                "trades": len(s_thr.trades),
                "gross_bp_per_trade": float(s_thr.trades["gross_bp"].mean()),
                "net_bp_per_trade": float(s_thr.trades["net_bp"].mean()),
                "mean_daily_net_bp": float(s_thr.daily["net_bp"].mean()),
                "daily_net_nw_t": newey_west_t(s_thr.daily["net_bp"], lag=NW_LAG),
                "sharpe_annual": annualised_sharpe(s_thr.daily["net_bp"]),
            }
        )

    figures = plot_figures(h1_sim, delay_sim, decay_rows, by_bucket, out_dir)
    digest = script_sha256(Path(__file__).resolve())
    trial_rows = build_trial_rows(
        h1_sim, delay_sim, placebo_sim, gates, by_year, code_digest=digest
    )

    # Pre-return 4-order hedged round trip table (combined only; never raw desk_v1 params).
    rt_schedule = [
        {
            "hedge_bucket": root,
            "cash_bucket": cb,
            "round_trip_4order_bp": 2.0 * (order_costs[root] + order_costs[cb]),
        }
        for root, cb in (
            ("ZT", "UST2YR"),
            ("ZT", "UST3YR"),
            ("ZF", "UST3YR"),
            ("ZF", "UST5YR"),
            ("ZF", "UST7YR"),
            ("ZN", "UST7YR"),
            ("TN", "UST10YR"),
            ("ZB", "UST10YR"),
            ("ZB", "UST20YR"),
            ("UB", "UST20YR"),
            ("UB", "UST30YR"),
        )
    ]

    results: dict[str, Any] = _json_clean(
        {
            "run_id": RUN_ID,
            "cost_id": COST_ID,
            "candidate_id": CANDIDATE_H1,
            "code_sha256": digest,
            "window": {"start": DEV_START, "end": DEV_END, "sample": "development"},
            "last_dates_read": {
                "fedinvest_cash_prices": last_cash_date,
                "treasury_auctions": last_auc_date,
                "nyfed_reference_rates": last_rr_date,
                "cme_rates_1m_and_ohlcv": last_fut_date,
                "gsw_par_curve": last_gsw_date,
            },
            "calendar": {
                "survey_dates": len(all_survey_dates),
                "marked_joint_sessions": len(marked_dates),
                "skipped_unmarked_dates": skipped_dates,
                "first_h1_entry_date": h1_sim.trades["entry_date"].min(),
                "last_h1_entry_date": h1_sim.trades["entry_date"].max(),
                "last_h1_exit_date": h1_sim.trades["exit_date"].max(),
            },
            "nss_curve_fit": {
                "days_fitted": len(nss_fits),
                "mean_bonds_per_day": float(nss_fits["n_bonds"].mean()),
                "mean_rmse_bp": float(nss_fits["rmse_bp"].mean()),
                "median_rmse_bp": float(nss_fits["rmse_bp"].median()),
                "max_rmse_bp": float(nss_fits["rmse_bp"].max()),
            },
            "round_trip_schedule_3k_dv01": rt_schedule,
            "c0_placebo": placebo_summary,
            "h1_summary": {
                "trades": len(h1_sim.trades),
                "total_rolls": int(h1_sim.trades["n_rolls"].sum()),
                "sessions": len(h1_sim.daily),
                "active_sessions": int(h1_sim.daily["open_trades"].gt(0).sum()),
                "mean_open_trades": float(h1_sim.daily["open_trades"].mean()),
                "max_open_trades": int(h1_sim.daily["open_trades"].max()),
                "gross_bp_per_trade": float(h1_sim.trades["gross_bp"].mean()),
                "net_bp_per_trade": float(h1_sim.trades["net_bp"].mean()),
                "rt_bp_per_trade": float(h1_sim.trades["rt_bp"].mean()),
                "cost_bp_per_trade": float(h1_sim.trades["cost_bp"].mean()),
                "cash_gross_bp_per_trade": float(h1_sim.trades["cash_gross_bp"].mean()),
                "cash_price_bp_per_trade": float(h1_sim.trades["cash_price_bp"].mean()),
                "cash_coupon_bp_per_trade": float(h1_sim.trades["cash_coupon_bp"].mean()),
                "cash_fin_bp_per_trade": float(h1_sim.trades["cash_fin_bp"].mean()),
                "fut_gross_bp_per_trade": float(h1_sim.trades["fut_gross_bp"].mean()),
                "hit_rate_net": float(h1_sim.trades["net_bp"].gt(0).mean()),
                "gross_sum_bp": float(h1_sim.daily["gross_bp"].sum()),
                "cost_sum_bp": float(h1_sim.daily["cost_bp"].sum()),
                "net_sum_bp": float(h1_sim.daily["net_bp"].sum()),
                "net_sum_usd": float(h1_sim.daily["net_usd"].sum()),
                "mean_daily_gross_bp": float(h1_sim.daily["gross_bp"].mean()),
                "mean_daily_net_bp": float(h1_sim.daily["net_bp"].mean()),
                "sd_daily_net_bp": float(h1_sim.daily["net_bp"].std(ddof=1)),
                "daily_gross_nw_t": newey_west_t(h1_sim.daily["gross_bp"], lag=NW_LAG),
                "daily_net_nw_t": gates.nw_t_daily_net,
                "sharpe_annual_gross": annualised_sharpe(h1_sim.daily["gross_bp"]),
                "sharpe_annual_net": annualised_sharpe(h1_sim.daily["net_bp"]),
                "usd_per_day_net": float(h1_sim.daily["net_usd"].mean()),
                "reconcile_gross_err_bp": h1_sim.reconcile_gross_err_bp,
                "reconcile_cost_err_bp": h1_sim.reconcile_cost_err_bp,
                "reconcile_net_err_bp": h1_sim.reconcile_net_err_bp,
            },
            "delay1_summary": {
                "trades": len(delay_sim.trades),
                "gross_bp_per_trade": float(delay_sim.trades["gross_bp"].mean()),
                "net_bp_per_trade": float(delay_sim.trades["net_bp"].mean()),
                "mean_daily_net_bp": float(delay_sim.daily["net_bp"].mean()),
                "daily_net_nw_t": newey_west_t(delay_sim.daily["net_bp"], lag=NW_LAG),
                "sharpe_annual_net": annualised_sharpe(delay_sim.daily["net_bp"]),
            },
            "gates": asdict(gates),
            "by_year": by_year,
            "by_bucket": by_bucket,
            "concentration": concentration,
            "exposure": exposure,
            "threshold_diagnostics": threshold_diag,
            "residual_decay_path": decay_rows,
            "figures": figures,
        }
    )

    (out_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    (out_dir / "trials.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in trial_rows), encoding="utf-8"
    )
    return results


if __name__ == "__main__":
    summary = run_screen()
    print(
        f"Completed {summary['candidate_id']} ({summary['run_id']}): "
        f"trades={summary['h1_summary']['trades']}, "
        f"daily_net_nw_t={summary['h1_summary']['daily_net_nw_t']:.3f}, "
        f"passed_all={summary['gates']['passed_all']}"
    )
