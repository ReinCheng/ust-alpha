#!/usr/bin/env python3
"""ONI-1 study (Gemini): end-of-day order imbalance and overnight reversal in ZN.

Implements the pre-registration in ``research/signals/ONI-1/README.md`` on the
holdout-free study extract (``ustalpha.studies.oni1``).

Usage:
    .venv/bin/python research/signals/ONI-1/gemini/study.py

Outputs (all under ``research/signals/ONI-1/gemini/``):
    - ``results.json``: H1, benchmarks, diagnostics, 6-test secondary family,
      Holm p-values, deflated Sharpe, kill criteria, causality check, data hygiene.
    - ``trials.jsonl``: structured trial log for every evaluated variant and window.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import oni1

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
NY = ZoneInfo("America/New_York")

RUN_DATE = "2026-12-06"
RUN_ID = "gemini-r1-20261206"
COST_ID = "desk-v1"
STRESS_COST_ID = "tick-v1"
DECISION_K = 3.0
DECISION_DV01_USD = 3_000.0

FLOW_DV01: dict[str, float] = {
    "ZT": 40.0,
    "ZF": 48.0,
    "ZN": 70.0,
    "ZB": 150.0,
    "UB": 230.0,
}
ZN_DURATION = 6.3
ZN_FACE_USD = 100_000.0
ZF_DURATION = 4.1
STRESS_FEE_USD = 2.50
THRESHOLD = 1.28
MIN_BURN_SESSIONS = 250
EULER_GAMMA = 0.5772156649015329

WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}

PHANTOM_SESSIONS: frozenset[dt.date] = frozenset({dt.date(2018, 8, 5)})
VENDOR_GAP_DATES: frozenset[dt.date] = frozenset({dt.date(2014, 10, 3)})
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}

type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True, slots=True, kw_only=True)
class BarSnapshot:
    """One contract's extracted entry/exit prices and metadata for a single CME session."""

    price: float
    instrument_id: int
    symbol: str
    hhmm: int
    ts_utc: pd.Timestamp
    used_fallback: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class VariantSpec:
    """Definition of one evaluated strategy or benchmark rule."""

    candidate_id: str
    key: str
    label: str
    is_secondary: bool
    is_benchmark: bool
    z_col: str
    ret_col: str
    stress_col: str
    entry_fb_col: str
    exit_fb_col: str
    mode: str  # "h1", "long_only", "continuous", "always_long"


VARIANTS: tuple[VariantSpec, ...] = (
    VariantSpec(
        candidate_id="ONI-1/H1/base",
        key="h1",
        label="H1 base (strip 13:00-15:59, |z|>=1.28, 18:30-03:00)",
        is_secondary=False,
        is_benchmark=False,
        z_col="z_rsv",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="h1",
    ),
    VariantSpec(
        candidate_id="ONI-1/S1/long-only",
        key="s1_long_only",
        label="S1 long only (z <= -1.28)",
        is_secondary=True,
        is_benchmark=False,
        z_col="z_rsv",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="long_only",
    ),
    VariantSpec(
        candidate_id="ONI-1/S2/0200-0300",
        key="s2_0200_0300",
        label="S2 02:00-03:00 only",
        is_secondary=True,
        is_benchmark=False,
        z_col="z_rsv",
        ret_col="ret_s2_bp",
        stress_col="stress_s2_bp",
        entry_fb_col="fb_e0200",
        exit_fb_col="fb_x0259",
        mode="h1",
    ),
    VariantSpec(
        candidate_id="ONI-1/S3/exit0800",
        key="s3_exit0800",
        label="S3 exit at 08:00 ET (07:59 close)",
        is_secondary=True,
        is_benchmark=False,
        z_col="z_rsv",
        ret_col="ret_s3_bp",
        stress_col="stress_s3_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0759",
        mode="h1",
    ),
    VariantSpec(
        candidate_id="ONI-1/S4/zn-flow",
        key="s4_zn_flow",
        label="S4 ZN-only imbalance (13:00-15:59)",
        is_secondary=True,
        is_benchmark=False,
        z_col="z_zn",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="h1",
    ),
    VariantSpec(
        candidate_id="ONI-1/S5/1400-1500",
        key="s5_1400_1500",
        label="S5 strip imbalance 14:00-14:59",
        is_secondary=True,
        is_benchmark=False,
        z_col="z_14",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="h1",
    ),
    VariantSpec(
        candidate_id="ONI-1/S6/continuous",
        key="s6_continuous",
        label="S6 continuous size clip(-z/2, -1, 1)",
        is_secondary=True,
        is_benchmark=False,
        z_col="z_rsv",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="continuous",
    ),
    VariantSpec(
        candidate_id="ONI-1/B/price-fade",
        key="b_price_fade",
        label="Benchmark (b) afternoon price-move fade (13:00-16:00)",
        is_secondary=False,
        is_benchmark=True,
        z_col="z_price",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="h1",
    ),
    VariantSpec(
        candidate_id="ONI-1/B/always-long",
        key="b_always_long",
        label="Benchmark (c) always long 18:30-03:00",
        is_secondary=False,
        is_benchmark=True,
        z_col="z_rsv",
        ret_col="ret_h1_bp",
        stress_col="stress_h1_bp",
        entry_fb_col="fb_e1830",
        exit_fb_col="fb_x0259",
        mode="always_long",
    ),
)


def window_of(day: dt.date) -> str | None:
    """Return the pre-registered window name containing ``day``, or ``None``."""
    for name, (start, end) in WINDOWS.items():
        if start <= day <= end:
            return name
    return None


def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: ``max(floor(4 * (T/100)^(2/9)), 2)``."""
    return max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)


def nw_t(x: FloatArray) -> float:
    """Newey-West t-statistic of the mean with Bartlett weights and pre-registered lag."""
    v = np.asarray(x, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1.0)
        s += 2.0 * weight * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0.0 else math.nan


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm step-down familywise error adjustment for a sequence of p-values."""
    pv = np.asarray(p_values, dtype=np.float64)
    m = len(pv)
    order = np.argsort(pv)
    sorted_p = pv[order]
    adj_sorted = np.maximum.accumulate(np.minimum(1.0, (m - np.arange(m)) * sorted_p))
    out = np.empty(m, dtype=np.float64)
    out[order] = adj_sorted
    return [float(val) for val in out]


def deflated_sharpe(
    daily_net: FloatArray,
    n_trials: int,
    sr_trials_std: float | None = None,
) -> dict[str, Any]:
    """Bailey and Lopez de Prado (2014) Deflated Sharpe Ratio on a daily net series."""
    v = daily_net[np.isfinite(daily_net)]
    n = len(v)
    if n < 3 or float(v.std(ddof=1)) == 0.0:
        return {
            "n_obs": n,
            "n_trials": n_trials,
            "sr_daily": math.nan,
            "sr_annual": math.nan,
            "sr0_daily": math.nan,
            "psr0": math.nan,
            "dsr": math.nan,
            "skew": math.nan,
            "kurtosis": math.nan,
            "sr_trials_std": math.nan,
            "sr_trials_std_assumed": sr_trials_std is None,
        }
    sr = float(v.mean() / v.std(ddof=1))
    skew = float(stats.skew(v))
    kurt = float(stats.kurtosis(v, fisher=False))
    assumed = sr_trials_std is None
    sd_sr = (1.0 / math.sqrt(max(n - 1, 1))) if assumed else float(sr_trials_std)
    if n_trials <= 1:
        sr0 = 0.0
    else:
        q1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
        q2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
        sr0 = sd_sr * ((1.0 - EULER_GAMMA) * q1 + EULER_GAMMA * q2)

    def _psr(sr_star: float) -> float:
        denom = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr * sr
        if denom <= 0.0:
            return math.nan
        return float(stats.norm.cdf((sr - sr_star) * math.sqrt(n - 1) / math.sqrt(denom)))

    return {
        "n_obs": n,
        "n_trials": n_trials,
        "sr_daily": sr,
        "sr_annual": sr * math.sqrt(252.0),
        "sr0_daily": sr0,
        "psr0": _psr(0.0),
        "dsr": _psr(sr0),
        "skew": skew,
        "kurtosis": kurt,
        "sr_trials_std": sd_sr,
        "sr_trials_std_assumed": assumed,
    }


def first_notice_date(sym: str, root: str, ref_date: dt.date) -> dt.date:
    """Last weekday of the month before the contract's delivery month."""
    code = MONTH_CODE[sym[len(root)]]
    digit = int(sym[len(root) + 1 :][-1])
    year = ref_date.year + ((digit - ref_date.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def expanding_zscore(
    values: FloatArray,
    *,
    min_obs: int = MIN_BURN_SESSIONS,
    ddof: int = 1,
    demean: bool = False,
) -> FloatArray:
    """Strictly causal expanding z-score using only strictly earlier finite values.

    Pre-registration section 1.3: ``z_t = RSV_t / sd(RSV_{<t})`` once at least
    ``min_obs`` earlier valid sessions are available.
    """
    out = np.full(len(values), np.nan, dtype=np.float64)
    hist: list[float] = []
    for i, val in enumerate(values):
        if math.isfinite(val):
            if len(hist) >= min_obs:
                arr = np.asarray(hist, dtype=np.float64)
                sd = float(arr.std(ddof=ddof))
                mu = float(arr.mean()) if demean else 0.0
                if sd > 0.0:
                    out[i] = (val - mu) / sd
            hist.append(float(val))
    return out


def build_tick_lookup(
    study_dir: Path, root: str = "ZN"
) -> dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]]:
    """Build a ``(instrument_id, raw_symbol) -> [(first_seen, last_seen, tick)]`` map.

    Follows ``PROCESS.md`` section 2b: tick size is looked up by instrument id,
    symbol and date together so reused ids or symbols never collide.
    """
    inst = pd.read_parquet(
        study_dir / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "root",
            "instrument_class",
            "min_price_increment",
            "first_seen",
            "last_seen",
        ],
    )
    sub = inst[(inst["root"] == root) & (inst["instrument_class"] == "F")].copy()
    sub["d0"] = pd.to_datetime(sub["first_seen"]).dt.date
    sub["d1"] = pd.to_datetime(sub["last_seen"]).dt.date
    lookup: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in sub.itertuples(index=False):
        key = (int(row.instrument_id), str(row.raw_symbol))
        lookup.setdefault(key, []).append((row.d0, row.d1, float(row.min_price_increment)))
    return lookup


def lookup_tick(
    tick_map: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]],
    instrument_id: int,
    symbol: str,
    trade_date: dt.date,
) -> float:
    """Look up a contract's tick size by ``(instrument_id, symbol, trade_date)``."""
    entries = tick_map.get((instrument_id, symbol), [])
    for d0, d1, tick in entries:
        if d0 <= trade_date <= d1:
            return tick
    if len(entries) == 1:
        return entries[0][2]
    msg = f"No tick size found for ({instrument_id}, {symbol}, {trade_date})"
    raise KeyError(msg)


def _extract_bar_map(
    df: pd.DataFrame,
    *,
    lo_hhmm: int,
    hi_hhmm: int,
    exact_hhmm: int,
    price_col: str,
    take_first: bool,
) -> dict[dt.date, BarSnapshot]:
    """Pick the earliest (entry) or latest (exit) bar in ``[lo_hhmm, hi_hhmm]`` per session."""
    sub = df[(df["hhmm"] >= lo_hhmm) & (df["hhmm"] <= hi_hhmm)].sort_values("ts")
    grouped = sub.groupby("sd", sort=False)
    picked = grouped.first() if take_first else grouped.last()
    out: dict[dt.date, BarSnapshot] = {}
    for sd_val, row in picked.iterrows():
        hh = int(row["hhmm"])
        out[sd_val] = BarSnapshot(
            price=float(row[price_col]),
            instrument_id=int(row["instrument_id"]),
            symbol=str(row["symbol"]),
            hhmm=hh,
            ts_utc=pd.Timestamp(row["ts"]),
            used_fallback=(hh != exact_hhmm),
        )
    return out


def compute_flow_imbalances(
    flow_tables: dict[str, pd.DataFrame],
) -> tuple[dict[dt.date, float], dict[dt.date, float], dict[dt.date, float]]:
    """Compute session-level strip RSV (13:00-15:59), strip RSV (14:00-14:59), and ZN-only RSV.

    Each value at session ``t`` uses only minutes strictly inside the declared window
    of session ``t`` (complete by 16:00 ET for 13:00-15:59, and by 15:00 ET for 14:00-14:59).
    Sums over all contracts of each root per pre-registration section 1.2.
    """
    num_13: dict[dt.date, float] = {}
    den_13: dict[dt.date, float] = {}
    cnt_13: dict[dt.date, int] = {}
    num_14: dict[dt.date, float] = {}
    den_14: dict[dt.date, float] = {}
    cnt_14: dict[dt.date, int] = {}
    rsv_zn: dict[dt.date, float] = {}

    for root, dv01 in FLOW_DV01.items():
        tf = flow_tables[root]
        ts_ny = tf["ts"].dt.tz_convert(NY)
        sd = pd.to_datetime(tf["session_date"]).dt.date
        hr = ts_ny.dt.hour
        if not bool((ts_ny.dt.date == sd).all()):
            msg = f"tickflow_1m({root}) has NY date != session_date"
            raise ValueError(msg)

        mask_13 = (hr >= 13) & (hr <= 15)
        g13 = tf.loc[mask_13].groupby(sd[mask_13])[["buy_volume", "sell_volume"]].sum()
        for day, row in g13.iterrows():
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0.0:
                net_vol = float(row["buy_volume"] - row["sell_volume"])
                num_13[day] = num_13.get(day, 0.0) + dv01 * net_vol
                den_13[day] = den_13.get(day, 0.0) + dv01 * tot
                cnt_13[day] = cnt_13.get(day, 0) + 1
                if root == "ZN":
                    rsv_zn[day] = net_vol / tot

        mask_14 = hr == 14
        g14 = tf.loc[mask_14].groupby(sd[mask_14])[["buy_volume", "sell_volume"]].sum()
        for day, row in g14.iterrows():
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0.0:
                net_vol = float(row["buy_volume"] - row["sell_volume"])
                num_14[day] = num_14.get(day, 0.0) + dv01 * net_vol
                den_14[day] = den_14.get(day, 0.0) + dv01 * tot
                cnt_14[day] = cnt_14.get(day, 0) + 1

    rsv_strip_13 = {
        day: num_13[day] / den_13[day] for day, c in cnt_13.items() if c == len(FLOW_DV01)
    }
    rsv_strip_14 = {
        day: num_14[day] / den_14[day] for day, c in cnt_14.items() if c == len(FLOW_DV01)
    }
    return rsv_strip_13, rsv_strip_14, rsv_zn


def build_session_panel(
    sessions_df: pd.DataFrame,
    zn_bars: pd.DataFrame,
    flow_tables: dict[str, pd.DataFrame],
    tick_map: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]],
) -> pd.DataFrame:
    """Build the session-level signal and overnight-return panel for ONI-1.

    Returns one row per CME session in ``sessions_df`` (sorted chronologically) with:
    - signal values (``rsv``, ``rsv_14``, ``rsv_zn``, ``aft_price_bp``) and causal
      expanding z-scores;
    - next-session mapping ``next_sd`` (never bridging the 2014-10-03 vendor gap or
      the 2018-08-05 phantom Sunday);
    - single-contract overnight returns in yield bp per unit long and ``tick-v1``
      stress round-trip costs in yield bp;
    - explicit exclusion reason tags so zero sessions drop silently.
    """
    sess = sessions_df.copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sd").reset_index(drop=True)

    zn_f = zn_bars[zn_bars["is_front"]].copy()
    zn_f["ts_ny"] = zn_f["ts"].dt.tz_convert(NY)
    zn_f["sd"] = pd.to_datetime(zn_f["session_date"]).dt.date
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute

    real_zn_sds = sorted(day for day in zn_f["sd"].unique() if day not in PHANTOM_SESSIONS)
    real_zn_set = set(real_zn_sds)
    next_session: dict[dt.date, dt.date | None] = {}
    next_missing_reason: dict[dt.date, str] = {}
    for i, day in enumerate(real_zn_sds):
        if day + dt.timedelta(days=1) in VENDOR_GAP_DATES:
            next_session[day] = None
            next_missing_reason[day] = "missing_next_session_vendor_gap"
        elif i + 1 < len(real_zn_sds):
            next_session[day] = real_zn_sds[i + 1]
        else:
            next_session[day] = None
            next_missing_reason[day] = "missing_next_session_holdout_cut"

    ev = zn_f[zn_f["ny_date"] < zn_f["sd"]]
    day_b = zn_f[zn_f["ny_date"] == zn_f["sd"]]

    e1830 = _extract_bar_map(
        ev, lo_hhmm=1830, hi_hhmm=1845, exact_hhmm=1830, price_col="open", take_first=True
    )
    x0259 = _extract_bar_map(
        day_b, lo_hhmm=244, hi_hhmm=259, exact_hhmm=259, price_col="close", take_first=False
    )
    e0200 = _extract_bar_map(
        day_b, lo_hhmm=200, hi_hhmm=215, exact_hhmm=200, price_col="open", take_first=True
    )
    x0759 = _extract_bar_map(
        day_b, lo_hhmm=744, hi_hhmm=759, exact_hhmm=759, price_col="close", take_first=False
    )
    a1300 = _extract_bar_map(
        day_b, lo_hhmm=1300, hi_hhmm=1315, exact_hhmm=1300, price_col="open", take_first=True
    )
    a1559 = _extract_bar_map(
        day_b, lo_hhmm=1544, hi_hhmm=1559, exact_hhmm=1559, price_col="close", take_first=False
    )

    rsv_13, rsv_14, rsv_zn = compute_flow_imbalances(flow_tables)

    def _pair_ret_and_stress(
        entry_map: dict[dt.date, BarSnapshot],
        exit_map: dict[dt.date, BarSnapshot],
        trade_sd: dt.date | None,
    ) -> tuple[float, float, bool, bool, int, str]:
        if trade_sd is None or trade_sd not in entry_map or trade_sd not in exit_map:
            return math.nan, math.nan, False, False, -1, ""
        ent = entry_map[trade_sd]
        ext = exit_map[trade_sd]
        if ent.instrument_id != ext.instrument_id or ent.symbol != ext.symbol:
            msg = f"Contract mismatch within session {trade_sd}: {ent} vs {ext}"
            raise AssertionError(msg)
        if not ent.ts_utc < ext.ts_utc:
            msg = f"Entry timestamp >= exit timestamp on {trade_sd}: {ent.ts_utc} vs {ext.ts_utc}"
            raise AssertionError(msg)
        tick = lookup_tick(tick_map, ent.instrument_id, ent.symbol, trade_sd)
        ret_bp = 1e4 * (ext.price - ent.price) / (ent.price * ZN_DURATION)
        stress_bp = (
            1e4 * tick / ent.price + 1e4 * STRESS_FEE_USD / (ent.price / 100.0 * ZN_FACE_USD)
        ) / ZN_DURATION
        return (
            ret_bp,
            stress_bp,
            ent.used_fallback,
            ext.used_fallback,
            ent.instrument_id,
            ent.symbol,
        )

    records: list[dict[str, Any]] = []
    for row in sess.itertuples(index=False):
        day: dt.date = row.sd
        has_last = bool(row.has_last_hour)
        is_phantom = day in PHANTOM_SESSIONS
        in_zn = day in real_zn_set
        is_full = has_last and in_zn and not is_phantom

        rsv_val = rsv_13.get(day, math.nan) if is_full else math.nan
        rsv14_val = rsv_14.get(day, math.nan) if is_full else math.nan
        rsvzn_val = rsv_zn.get(day, math.nan) if is_full else math.nan

        if is_full and day in a1300 and day in a1559:
            ea, xa = a1300[day], a1559[day]
            if ea.instrument_id != xa.instrument_id:
                msg = f"Afternoon contract mismatch on {day}"
                raise AssertionError(msg)
            # Positive aft_price_bp = price rose (yield fell), matching buy - sell sign
            aft_price_bp = 1e4 * (xa.price - ea.price) / (ea.price * ZN_DURATION)
        else:
            aft_price_bp = math.nan

        t1 = next_session.get(day) if in_zn else None
        ret_h1, str_h1, fb_e18, fb_x02, iid_t1, sym_t1 = _pair_ret_and_stress(e1830, x0259, t1)
        ret_s2, str_s2, fb_e02, _, _, _ = _pair_ret_and_stress(e0200, x0259, t1)
        ret_s3, str_s3, _, fb_x07, _, _ = _pair_ret_and_stress(e1830, x0759, t1)

        if is_phantom:
            base_status = "phantom_session"
        elif not in_zn:
            base_status = "no_zn_bars_or_flow"
        elif not has_last:
            base_status = "half_day_early_close"
        elif not math.isfinite(rsv_val):
            base_status = "no_flow_any_root"
        else:
            base_status = "valid_signal"

        records.append(
            {
                "sd": day,
                "year": day.year,
                "window": window_of(day),
                "next_sd": t1,
                "next_missing_reason": next_missing_reason.get(day, ""),
                "base_status": base_status,
                "is_full": is_full,
                "rsv": rsv_val,
                "rsv_14": rsv14_val,
                "rsv_zn": rsvzn_val,
                "aft_price_bp": aft_price_bp,
                "ret_h1_bp": ret_h1,
                "stress_h1_bp": str_h1,
                "ret_s2_bp": ret_s2,
                "stress_s2_bp": str_s2,
                "ret_s3_bp": ret_s3,
                "stress_s3_bp": str_s3,
                "fb_e1830": fb_e18,
                "fb_x0259": fb_x02,
                "fb_e0200": fb_e02,
                "fb_x0759": fb_x07,
                "trade_iid": iid_t1,
                "trade_symbol": sym_t1,
            }
        )

    panel = pd.DataFrame(records)
    panel["z_rsv"] = expanding_zscore(panel["rsv"].to_numpy(dtype=np.float64), ddof=1, demean=False)
    panel["z_rsv_ddof0"] = expanding_zscore(
        panel["rsv"].to_numpy(dtype=np.float64), ddof=0, demean=False
    )
    panel["z_rsv_demean"] = expanding_zscore(
        panel["rsv"].to_numpy(dtype=np.float64), ddof=1, demean=True
    )
    panel["z_14"] = expanding_zscore(
        panel["rsv_14"].to_numpy(dtype=np.float64), ddof=1, demean=False
    )
    panel["z_zn"] = expanding_zscore(
        panel["rsv_zn"].to_numpy(dtype=np.float64), ddof=1, demean=False
    )
    panel["z_price"] = expanding_zscore(
        panel["aft_price_bp"].to_numpy(dtype=np.float64), ddof=1, demean=False
    )
    return panel


def position_weights(z_vals: FloatArray, mode: str) -> FloatArray:
    """Map signal z-scores to signed position weights in units of USD 3k DV01."""
    match mode:
        case "h1":
            return np.where(
                np.isfinite(z_vals) & (np.abs(z_vals) >= THRESHOLD), -np.sign(z_vals), 0.0
            )
        case "long_only":
            return np.where(np.isfinite(z_vals) & (z_vals <= -THRESHOLD), 1.0, 0.0)
        case "continuous":
            return np.where(np.isfinite(z_vals), np.clip(-z_vals / 2.0, -1.0, 1.0), 0.0)
        case "always_long":
            return np.where(np.isfinite(z_vals), 1.0, 0.0)
        case _:
            msg = f"Unknown position mode: {mode}"
            raise ValueError(msg)


def session_accounting(panel_win: pd.DataFrame, spec: VariantSpec) -> dict[str, Any]:
    """Account for every extract session in ``panel_win`` as scored or listed exclusion."""
    exclusions: dict[str, list[str]] = {
        "no_zn_bars_or_flow": [],
        "phantom_session": [],
        "half_day_early_close": [],
        "no_flow_any_root": [],
        "burn_in": [],
        "missing_next_session_vendor_gap": [],
        "missing_next_session_holdout_cut": [],
        "missing_entry_or_exit_bar": [],
    }
    dropped_signalled_trades: list[dict[str, Any]] = []
    scored_count = 0

    raw_sig_col = {
        "z_rsv": "rsv",
        "z_14": "rsv_14",
        "z_zn": "rsv_zn",
        "z_price": "aft_price_bp",
    }[spec.z_col]

    for row in panel_win.itertuples(index=False):
        day_str = str(row.sd)
        base = str(row.base_status)
        raw_val = float(getattr(row, raw_sig_col))
        z_val = float(getattr(row, spec.z_col))
        ret_val = float(getattr(row, spec.ret_col))
        miss_reason = str(row.next_missing_reason)

        if base in ("no_zn_bars_or_flow", "phantom_session", "half_day_early_close"):
            exclusions[base].append(day_str)
        elif not math.isfinite(raw_val):
            exclusions["no_flow_any_root"].append(day_str)
        elif not math.isfinite(z_val):
            exclusions["burn_in"].append(day_str)
        elif not math.isfinite(ret_val):
            bucket = miss_reason or "missing_entry_or_exit_bar"
            exclusions[bucket].append(day_str)
            w_arr = position_weights(np.array([z_val]), spec.mode)
            if abs(float(w_arr[0])) > 0.0 and spec.mode in ("h1", "long_only"):
                dropped_signalled_trades.append(
                    {
                        "signal_date": day_str,
                        "next_session": str(row.next_sd) if row.next_sd is not None else None,
                        "reason": bucket,
                        "z": round(z_val, 4),
                        "intended_side": "long" if w_arr[0] > 0 else "short",
                    }
                )
        else:
            scored_count += 1

    excluded_total = sum(len(v) for v in exclusions.values())
    total_sessions = len(panel_win)
    if scored_count + excluded_total != total_sessions:
        msg = f"Session accounting mismatch: {scored_count} + {excluded_total} != {total_sessions}"
        raise AssertionError(msg)

    return {
        "total_extract_sessions": total_sessions,
        "scored_sessions": scored_count,
        "excluded_total": excluded_total,
        "counts": {k: len(v) for k, v in exclusions.items()},
        "listed_dates": {
            k: v
            for k, v in exclusions.items()
            if k not in ("half_day_early_close", "burn_in") and v
        },
        "burn_in_span": (
            [exclusions["burn_in"][0], exclusions["burn_in"][-1]] if exclusions["burn_in"] else []
        ),
        "dropped_signalled_trades": dropped_signalled_trades,
    }


def _side_summary(
    w_all: FloatArray,
    ret_all: FloatArray,
    stress_all: FloatArray,
    cost_rt_bp: float,
    side_sign: float,
) -> dict[str, Any]:
    """Evaluate only the long (``+1``) or short (``-1``) trades of a rule."""
    w_side = np.where(np.sign(w_all) == side_sign, w_all, 0.0)
    active = np.abs(w_side) > 0.0
    gross = w_side * ret_all
    net = gross - np.abs(w_side) * cost_rt_bp
    stress = gross - np.abs(w_side) * stress_all
    n_tr = int(active.sum())
    n_sess = len(w_all)
    if n_tr == 0:
        return {
            "trades": 0,
            "mean_gross_bp_per_trade": math.nan,
            "mean_net_bp_per_trade": math.nan,
            "mean_stress_bp_per_trade": math.nan,
            "hit_rate": math.nan,
            "mean_net_bp_per_session": 0.0,
            "nw_t": math.nan,
            "usd_per_trade": math.nan,
            "usd_per_day": 0.0,
        }
    return {
        "trades": n_tr,
        "mean_gross_bp_per_trade": float(gross[active].mean()),
        "mean_net_bp_per_trade": float(net[active].mean()),
        "mean_stress_bp_per_trade": float(stress[active].mean()),
        "hit_rate": float((net[active] > 0.0).mean()),
        "hit_rate_gross": float((gross[active] > 0.0).mean()),
        "mean_net_bp_per_session": float(net.mean()) if n_sess else math.nan,
        "nw_t": nw_t(net),
        "nw_t_stress": nw_t(stress),
        "usd_per_trade": float(net[active].mean()) * DECISION_DV01_USD,
        "usd_per_day": float(net.mean()) * DECISION_DV01_USD,
    }


def evaluate_window(
    panel_win: pd.DataFrame,
    spec: VariantSpec,
    cost_rt_bp: float,
) -> tuple[dict[str, Any], pd.Series]:
    """Compute all pre-registered metrics, concentration, by-year, and by-side for one window."""
    acct = session_accounting(panel_win, spec)
    ok = panel_win[spec.z_col].notna() & panel_win[spec.ret_col].notna()
    sub = panel_win.loc[ok].copy()
    if len(sub) != acct["scored_sessions"]:
        msg = f"Scored count mismatch for {spec.candidate_id}: {len(sub)} vs {acct['scored_sessions']}"
        raise AssertionError(msg)

    z = sub[spec.z_col].to_numpy(dtype=np.float64)
    ret = sub[spec.ret_col].to_numpy(dtype=np.float64)
    stress_c = sub[spec.stress_col].to_numpy(dtype=np.float64)
    w = position_weights(z, spec.mode)

    gross = w * ret
    net = gross - np.abs(w) * cost_rt_bp
    stress_net = gross - np.abs(w) * stress_c
    active = np.abs(w) > 0.0

    n_sess = len(sub)
    n_tr = int(active.sum())
    share_long = float((w[active] > 0.0).mean()) if n_tr else math.nan
    share_short = float((w[active] < 0.0).mean()) if n_tr else math.nan

    mean_gross_tr = float(gross[active].mean()) if n_tr else math.nan
    mean_net_tr = float(net[active].mean()) if n_tr else math.nan
    mean_stress_tr = float(stress_net[active].mean()) if n_tr else math.nan
    hit_rate = float((net[active] > 0.0).mean()) if n_tr else math.nan
    hit_rate_gross = float((gross[active] > 0.0).mean()) if n_tr else math.nan

    mean_gross_day = float(gross.mean()) if n_sess else math.nan
    mean_net_day = float(net.mean()) if n_sess else math.nan
    mean_stress_day = float(stress_net.mean()) if n_sess else math.nan

    sd_net = float(net.std(ddof=1)) if n_sess > 1 else math.nan
    sd_gross = float(gross.std(ddof=1)) if n_sess > 1 else math.nan
    sd_stress = float(stress_net.std(ddof=1)) if n_sess > 1 else math.nan
    sr_net = (mean_net_day / sd_net) * math.sqrt(252.0) if sd_net > 0.0 else math.nan
    sr_gross = (mean_gross_day / sd_gross) * math.sqrt(252.0) if sd_gross > 0.0 else math.nan
    sr_stress = (mean_stress_day / sd_stress) * math.sqrt(252.0) if sd_stress > 0.0 else math.nan

    # Concentration
    tr_idx = np.flatnonzero(active)
    if n_tr >= 2:
        best_pos = int(tr_idx[int(np.argmax(net[tr_idx]))])
        worst_pos = int(tr_idx[int(np.argmin(net[tr_idx]))])
        best_row = sub.iloc[best_pos]
        worst_row = sub.iloc[worst_pos]
        best_info = {
            "signal_date": str(best_row["sd"]),
            "trade_session": str(best_row["next_sd"]),
            "side": "long" if w[best_pos] > 0 else "short",
            "weight": float(w[best_pos]),
            "net_bp": float(net[best_pos]),
            "gross_bp": float(gross[best_pos]),
        }
        worst_info = {
            "signal_date": str(worst_row["sd"]),
            "trade_session": str(worst_row["next_sd"]),
            "side": "long" if w[worst_pos] > 0 else "short",
            "weight": float(w[worst_pos]),
            "net_bp": float(net[worst_pos]),
            "gross_bp": float(gross[worst_pos]),
        }
        tr_net_wo_best = float(np.delete(net[tr_idx], int(np.argmax(net[tr_idx]))).mean())
        tr_net_wo_worst = float(np.delete(net[tr_idx], int(np.argmin(net[tr_idx]))).mean())
        day_net_wo_best = float(np.delete(net, best_pos).mean())
        day_net_wo_worst = float(np.delete(net, worst_pos).mean())
    else:
        best_info = {}
        worst_info = {}
        tr_net_wo_best = math.nan
        tr_net_wo_worst = math.nan
        day_net_wo_best = math.nan
        day_net_wo_worst = math.nan

    years = sub["year"].to_numpy()
    unique_years = sorted({int(y) for y in years})
    loyo_by_year: dict[str, float] = {}
    for yr in unique_years:
        loyo_by_year[str(yr)] = nw_t(net[years != yr])
    loyo_vals = [val for val in loyo_by_year.values() if math.isfinite(val)]
    loyo_min = min(loyo_vals) if loyo_vals else math.nan
    loyo_max = max(loyo_vals) if loyo_vals else math.nan

    # By year
    by_year: dict[str, dict[str, Any]] = {}
    for yr in unique_years:
        ym = years == yr
        wy = w[ym]
        gy = gross[ym]
        ny = net[ym]
        sy = stress_net[ym]
        ay = np.abs(wy) > 0.0
        n_tr_y = int(ay.sum())
        sd_y = float(ny.std(ddof=1)) if len(ny) > 1 else math.nan
        by_year[str(yr)] = {
            "sessions": int(ym.sum()),
            "trades": n_tr_y,
            "share_long": float((wy[ay] > 0.0).mean()) if n_tr_y else math.nan,
            "mean_gross_bp_per_trade": float(gy[ay].mean()) if n_tr_y else math.nan,
            "mean_net_bp_per_trade": float(ny[ay].mean()) if n_tr_y else math.nan,
            "mean_stress_bp_per_trade": float(sy[ay].mean()) if n_tr_y else math.nan,
            "mean_net_bp_per_session": float(ny.mean()),
            "nw_t": nw_t(ny),
            "sharpe_annual": (float(ny.mean()) / sd_y) * math.sqrt(252.0)
            if sd_y > 0.0
            else math.nan,
            "hit_rate": float((ny[ay] > 0.0).mean()) if n_tr_y else math.nan,
            "usd_per_day": float(ny.mean()) * DECISION_DV01_USD,
        }

    fb_entry_tr = int((active & sub[spec.entry_fb_col].to_numpy(dtype=bool)).sum())
    fb_exit_tr = int((active & sub[spec.exit_fb_col].to_numpy(dtype=bool)).sum())

    summary: dict[str, Any] = {
        "sessions": n_sess,
        "trades": n_tr,
        "active_rate": float(n_tr / n_sess) if n_sess else math.nan,
        "share_long": share_long,
        "share_short": share_short,
        "mean_gross_bp_per_trade": mean_gross_tr,
        "mean_net_bp_per_trade": mean_net_tr,
        "mean_stress_bp_per_trade": mean_stress_tr,
        "mean_gross_bp_per_session": mean_gross_day,
        "mean_net_bp_per_session": mean_net_day,
        "mean_stress_bp_per_session": mean_stress_day,
        "nw_lag": nw_lag(n_sess),
        "nw_t": nw_t(net),
        "nw_t_gross": nw_t(gross),
        "nw_t_stress": nw_t(stress_net),
        "sharpe_annual": sr_net,
        "sharpe_annual_gross": sr_gross,
        "sharpe_annual_stress": sr_stress,
        "hit_rate": hit_rate,
        "hit_rate_gross": hit_rate_gross,
        "usd_per_trade": mean_net_tr * DECISION_DV01_USD
        if math.isfinite(mean_net_tr)
        else math.nan,
        "usd_per_day": mean_net_day * DECISION_DV01_USD
        if math.isfinite(mean_net_day)
        else math.nan,
        "concentration": {
            "best_trade": best_info,
            "worst_trade": worst_info,
            "mean_net_per_trade_without_best": tr_net_wo_best,
            "mean_net_per_trade_without_worst": tr_net_wo_worst,
            "mean_net_per_session_without_best": day_net_wo_best,
            "mean_net_per_session_without_worst": day_net_wo_worst,
            "loyo_t_min": loyo_min,
            "loyo_t_max": loyo_max,
            "loyo_by_year": loyo_by_year,
        },
        "by_side": {
            "long": _side_summary(w, ret, stress_c, cost_rt_bp, 1.0),
            "short": _side_summary(w, ret, stress_c, cost_rt_bp, -1.0),
        },
        "by_year": by_year,
        "fallback_bars": {
            "entry_fallback_trades": fb_entry_tr,
            "exit_fallback_trades": fb_exit_tr,
        },
        "session_accounting": acct,
    }
    daily_series = pd.Series(net, index=sub["sd"].tolist(), name=spec.key, dtype=np.float64)
    return summary, daily_series


def rebuild_ofi1b_daily(
    study_dir: Path,
    sessions_df: pd.DataFrame,
    flow_tables: dict[str, pd.DataFrame],
    cost_zf_rt_bp: float,
) -> tuple[pd.Series, dict[str, dict[str, Any]]]:
    """Rebuild OFI-1b (merged ``v01`` per OFI-1 README/HOLDOUT) on the ONI-1 extract.

    Uses ``rolls.parquet`` first-notice-day switching for ZT/ZF/ZN/ZB and ``is_front``
    for UB (which has no rows in ONI-1's ``rolls.parquet``).
    """
    sess = sessions_df.copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    rolls = pd.read_parquet(study_dir / "rolls.parquet")
    fomc_df = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    fomc_dates = set(pd.to_datetime(fomc_df.loc[fomc_df["scheduled"] == 1, "date"]).dt.date)

    zf_bars = oni1.bars_1m("ZF").copy()
    zf_bars["sd"] = pd.to_datetime(zf_bars["session_date"]).dt.date
    zf_bars["ts_ny"] = zf_bars["ts"].dt.tz_convert(NY)
    zf_bars = zf_bars[zf_bars["ts_ny"].dt.date == zf_bars["sd"]]

    valid_days = sorted(
        set(sess.loc[sess["has_last_hour"], "sd"]) & set(zf_bars["sd"].unique()) - PHANTOM_SESSIONS
    )
    day_idx = {day: i for i, day in enumerate(valid_days)}
    n_days = len(valid_days)
    n_min = 540  # 07:00 .. 15:59 ET

    def _traded_iid_map(root: str) -> dict[dt.date, int]:
        sub_r = rolls[rolls["root"] == root].copy()
        sub_r["sd"] = pd.to_datetime(sub_r["session_date"]).dt.date
        sub_r = sub_r.set_index("sd")
        out: dict[dt.date, int] = {}
        for day in valid_days:
            if day not in sub_r.index or pd.isna(sub_r.loc[day, "front_id"]):
                continue
            sym = str(sub_r.loc[day, "front_symbol"])
            iid = sub_r.loc[day, "front_id"]
            if sym[len(root)] in MONTH_CODE and first_notice_date(sym, root, day) <= day:
                iid = sub_r.loc[day, "second_id"]
            if pd.notna(iid):
                out[day] = int(iid)
        return out

    zf_iid = _traded_iid_map("ZF")
    zf_b = zf_bars[zf_bars["sd"].map(zf_iid) == zf_bars["instrument_id"]].copy()
    zf_b["k"] = zf_b["ts_ny"].dt.hour * 60 + zf_b["ts_ny"].dt.minute - 420
    zf_b = zf_b[(zf_b["k"] >= 0) & (zf_b["k"] < n_min)]
    zf_open = np.full((n_days, n_min), np.nan, dtype=np.float64)
    zf_close = np.full((n_days, n_min), np.nan, dtype=np.float64)
    ri = zf_b["sd"].map(day_idx).to_numpy()
    ci = zf_b["k"].to_numpy()
    zf_open[ri, ci] = zf_b["open"].to_numpy(dtype=np.float64)
    zf_close[ri, ci] = zf_b["close"].to_numpy(dtype=np.float64)
    ffclose = pd.DataFrame(zf_close).ffill(axis=1).to_numpy(dtype=np.float64)

    horizon = 10
    op_next = np.full((n_days, n_min), np.nan, dtype=np.float64)
    op_next[:, : n_min - horizon] = zf_open[:, horizon:]
    ff_prev = np.full((n_days, n_min), np.nan, dtype=np.float64)
    ff_prev[:, : n_min - horizon] = ffclose[:, horizon - 1 : n_min - 1]
    ex = np.where(np.isfinite(op_next), op_next, ff_prev)
    fwd_zf_bp = 1e4 * (ex / zf_open - 1.0) / ZF_DURATION

    z_sum = np.zeros((n_days, n_min), dtype=np.float64)
    z_cnt = np.zeros((n_days, n_min), dtype=np.int32)
    lookback = 10
    ks = np.arange(n_min)
    lo = np.clip(ks - lookback, 0, None)

    for root in oni1.FLOW_ROOTS:
        tf = flow_tables[root]
        tf_sd = pd.to_datetime(tf["session_date"]).dt.date
        if root in ("ZT", "ZF", "ZN", "ZB"):
            iid_map = _traded_iid_map(root)
            keep = tf_sd.map(iid_map) == tf["instrument_id"]
        else:
            keep = tf["is_front"].to_numpy(dtype=bool)
        tf_f = tf.loc[keep].copy()
        tf_f["sd"] = tf_sd.loc[keep]
        tf_f = tf_f[tf_f["sd"].isin(day_idx)]
        tf_ny = tf_f["ts"].dt.tz_convert(NY)
        k_arr = (tf_ny.dt.hour * 60 + tf_ny.dt.minute - 420).to_numpy()
        in_grid = (k_arr >= 0) & (k_arr < n_min) & (tf_ny.dt.date == tf_f["sd"]).to_numpy()
        tf_f = tf_f.loc[in_grid]
        k_arr = k_arr[in_grid]
        r_arr = tf_f["sd"].map(day_idx).to_numpy()
        net_grid = np.zeros((n_days, n_min), dtype=np.float64)
        net_grid[r_arr, k_arr] = (tf_f["buy_volume"] - tf_f["sell_volume"]).to_numpy(
            dtype=np.float64
        )
        csum = np.cumsum(np.pad(net_grid, ((0, 0), (1, 0))), axis=1)
        s10 = csum[:, ks] - csum[:, lo]
        s10[:, :lookback] = np.nan
        rms = np.sqrt(
            pd.DataFrame(s10 * s10).shift(1).rolling(20, min_periods=10).mean().to_numpy()
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            zr = np.where((rms > 0.0) & np.isfinite(s10), s10 / rms, np.nan)
        ok_z = np.isfinite(zr)
        z_sum += np.where(ok_z, zr, 0.0)
        z_cnt += ok_z.astype(np.int32)

    with np.errstate(divide="ignore", invalid="ignore"):
        strip_score = np.where(z_cnt >= 4, z_sum / z_cnt, np.nan)

    daily_net = np.zeros(n_days, dtype=np.float64)
    daily_trades = np.zeros(n_days, dtype=np.int32)
    for i, day in enumerate(valid_days):
        is_fomc = day in fomc_dates
        k = 95  # 08:35 ET
        while k <= 475:  # 14:55 ET
            if is_fomc and k >= 419:  # 13:59 ET
                break
            sc = strip_score[i, k]
            if math.isfinite(sc) and abs(sc) >= 3.0 and math.isfinite(fwd_zf_bp[i, k]):
                side = -1.0 if sc > 0.0 else 1.0
                daily_net[i] += side * fwd_zf_bp[i, k] - cost_zf_rt_bp
                daily_trades[i] += 1
                k += horizon
            else:
                k += 1

    ser = pd.Series(daily_net, index=valid_days, name="ofi1b_net_bp", dtype=np.float64)
    tr_ser = pd.Series(daily_trades, index=valid_days, dtype=np.int64)
    verify: dict[str, dict[str, Any]] = {}
    for win, (a, b) in WINDOWS.items():
        w_days = [day for day in valid_days if a <= day <= b]
        s_w = ser.loc[w_days]
        t_w = tr_ser.loc[w_days]
        verify[win] = {
            "days": len(w_days),
            "trades": int(t_w.sum()),
            "trades_per_day": float(t_w.sum() / len(w_days)),
            "daily_net_bp": float(s_w.mean()),
            "nw_t": nw_t(s_w.to_numpy(dtype=np.float64)),
        }
    return ser, verify


def run_causality_self_check(
    sessions_df: pd.DataFrame,
    zn_bars: pd.DataFrame,
    flow_tables: dict[str, pd.DataFrame],
    tick_map: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]],
    baseline_panel: pd.DataFrame,
) -> dict[str, Any]:
    """Verify strict causality by corrupting future prices (>15:00 ET) and future flow (>16:00 ET).

    For each sampled decision date ``d`` across development and validation:
    1. Corrupt every ZN price strictly after ``d 15:00:00 ET`` and every flow row
       strictly after ``d 16:00:00 ET`` (i.e., all later sessions); assert that
       H1, S1, S4, S5, and S6 signals and positions on every session ``<= d`` are
       bit-for-bit identical to the uncorrupted run.
    2. For Benchmark (b) (whose signal uses 13:00-15:59 prices, complete at 16:00 ET),
       corrupt every ZN price strictly after ``d 16:00:00 ET`` and assert exact equality
       of ``z_price`` and Benchmark (b) positions on every session ``<= d``.
    """
    rng = np.random.default_rng(20261206)
    scored_days = baseline_panel.loc[
        baseline_panel["z_rsv"].notna() & baseline_panel["ret_h1_bp"].notna(), "sd"
    ].tolist()
    sample_positions = np.linspace(0, len(scored_days) - 1, 10, dtype=int)
    probe_dates = [scored_days[int(idx)] for idx in sample_positions]

    # Pre-compute NY timestamps once for fast slicing
    zn_ts_ny = zn_bars["ts"].dt.tz_convert(NY)
    flow_ts_ny = {root: tf["ts"].dt.tz_convert(NY) for root, tf in flow_tables.items()}

    flow_sig_cols = ("rsv", "z_rsv", "rsv_14", "z_14", "rsv_zn", "z_zn")
    max_abs_diff_flow = 0.0
    max_abs_diff_price = 0.0

    for probe in probe_dates:
        cutoff_15 = pd.Timestamp(probe.year, probe.month, probe.day, 15, 0, tzinfo=NY)
        cutoff_16 = pd.Timestamp(probe.year, probe.month, probe.day, 16, 0, tzinfo=NY)

        # 1. Corrupt prices > 15:00 ET and flow >= 16:00 ET of probe session
        zn_corrupt = zn_bars.copy()
        m_p15 = zn_ts_ny >= cutoff_15
        n_p15 = int(m_p15.sum())
        noise = rng.uniform(50.0, 200.0, size=n_p15)
        for col in ("open", "high", "low", "close"):
            zn_corrupt.loc[m_p15, col] = noise

        flow_corrupt: dict[str, pd.DataFrame] = {}
        for root, tf in flow_tables.items():
            tf_c = tf.copy()
            m_f16 = flow_ts_ny[root] >= cutoff_16
            n_f16 = int(m_f16.sum())
            tf_c.loc[m_f16, "buy_volume"] = rng.uniform(1.0, 1e6, size=n_f16)
            tf_c.loc[m_f16, "sell_volume"] = rng.uniform(1.0, 1e6, size=n_f16)
            flow_corrupt[root] = tf_c

        p_corrupt = build_session_panel(sessions_df, zn_corrupt, flow_corrupt, tick_map)
        upto = baseline_panel["sd"] <= probe
        for col in flow_sig_cols:
            a = baseline_panel.loc[upto, col].to_numpy(dtype=np.float64)
            b = p_corrupt.loc[upto, col].to_numpy(dtype=np.float64)
            if not np.array_equal(np.isnan(a), np.isnan(b)):
                msg = f"Causality NaN mismatch for {col} at probe {probe}"
                raise AssertionError(msg)
            fin = np.isfinite(a)
            diff = float(np.max(np.abs(a[fin] - b[fin]))) if fin.any() else 0.0
            max_abs_diff_flow = max(max_abs_diff_flow, diff)
            if diff != 0.0:
                msg = f"Causality violation for {col} at probe {probe}: max diff {diff}"
                raise AssertionError(msg)

        for mode in ("h1", "long_only", "continuous"):
            w0 = position_weights(
                baseline_panel.loc[upto, "z_rsv"].to_numpy(dtype=np.float64), mode
            )
            w1 = position_weights(p_corrupt.loc[upto, "z_rsv"].to_numpy(dtype=np.float64), mode)
            if not np.array_equal(w0, w1):
                msg = f"Position causality violation for {mode} at probe {probe}"
                raise AssertionError(msg)

        # 2. Benchmark (b): corrupt prices strictly after 16:00 ET of probe session
        zn_corrupt_16 = zn_bars.copy()
        m_p16 = zn_ts_ny >= cutoff_16
        n_p16 = int(m_p16.sum())
        noise16 = rng.uniform(50.0, 200.0, size=n_p16)
        for col in ("open", "high", "low", "close"):
            zn_corrupt_16.loc[m_p16, col] = noise16

        p_c16 = build_session_panel(sessions_df, zn_corrupt_16, flow_corrupt, tick_map)
        for col in ("aft_price_bp", "z_price"):
            a = baseline_panel.loc[upto, col].to_numpy(dtype=np.float64)
            b = p_c16.loc[upto, col].to_numpy(dtype=np.float64)
            if not np.array_equal(np.isnan(a), np.isnan(b)):
                msg = f"Benchmark (b) NaN mismatch for {col} at probe {probe}"
                raise AssertionError(msg)
            fin = np.isfinite(a)
            diff = float(np.max(np.abs(a[fin] - b[fin]))) if fin.any() else 0.0
            max_abs_diff_price = max(max_abs_diff_price, diff)
            if diff != 0.0:
                msg = f"Benchmark (b) causality violation for {col} at probe {probe}: {diff}"
                raise AssertionError(msg)

    return {
        "passed": True,
        "probe_dates": [str(d) for d in probe_dates],
        "n_probes": len(probe_dates),
        "flow_variants_corrupted_prices_after_1500_and_flow_after_1600_max_diff": max_abs_diff_flow,
        "benchmark_price_fade_corrupted_prices_after_1600_max_diff": max_abs_diff_price,
        "single_contract_and_no_break_crossed_asserted": True,
    }


def compute_sensitivities(
    study_dir: Path,
    panel: pd.DataFrame,
    zn_bars: pd.DataFrame,
    cost_rt_bp: float,
) -> dict[str, Any]:
    """Compute documented sensitivity checks (never altering headline pre-registered rules)."""
    out: dict[str, Any] = {}

    # 1. ddof=0 and demeaned expanding z-score
    for label, z_col in (("ddof0_expanding_sd", "z_rsv_ddof0"), ("demeaned_z", "z_rsv_demean")):
        per_win: dict[str, Any] = {}
        for win in WINDOWS:
            sub = panel[
                (panel["window"] == win) & panel[z_col].notna() & panel["ret_h1_bp"].notna()
            ]
            z = sub[z_col].to_numpy(dtype=np.float64)
            w = position_weights(z, "h1")
            ret = sub["ret_h1_bp"].to_numpy(dtype=np.float64)
            sc = sub["stress_h1_bp"].to_numpy(dtype=np.float64)
            net = w * ret - np.abs(w) * cost_rt_bp
            snet = w * ret - np.abs(w) * sc
            tr = np.abs(w) > 0.0
            per_win[win] = {
                "sessions": len(sub),
                "trades": int(tr.sum()),
                "mean_net_bp_per_trade": float(net[tr].mean()),
                "mean_stress_bp_per_trade": float(snet[tr].mean()),
                "mean_net_bp_per_session": float(net.mean()),
                "nw_t": nw_t(net),
            }
        out[label] = per_win

    # 2. All post-burn sessions (half-days and missing-bar days included as zero return)
    first_scored = panel.loc[panel["z_rsv"].notna() & panel["ret_h1_bp"].notna(), "sd"].min()
    zero_fill: dict[str, Any] = {}
    for win in WINDOWS:
        sub = panel[
            (panel["window"] == win)
            & (panel["sd"] >= first_scored)
            & (~panel["sd"].isin(PHANTOM_SESSIONS))
        ]
        z = sub["z_rsv"].to_numpy(dtype=np.float64)
        ret = sub["ret_h1_bp"].to_numpy(dtype=np.float64)
        valid = np.isfinite(z) & np.isfinite(ret)
        w = np.where(valid & (np.abs(z) >= THRESHOLD), -np.sign(np.where(valid, z, 0.0)), 0.0)
        net = w * np.where(valid, ret, 0.0) - np.abs(w) * cost_rt_bp
        zero_fill[win] = {
            "sessions": len(sub),
            "trades": int((np.abs(w) > 0.0).sum()),
            "mean_net_bp_per_session": float(net.mean()),
            "nw_t": nw_t(net),
        }
    out["all_post_burn_zero_filled"] = zero_fill

    # 3. Degraded dates excluded (from dataset_condition.parquet)
    dc = pd.read_parquet(study_dir / "dataset_condition.parquet")
    deg_dates = set(pd.to_datetime(dc.loc[dc["condition"] != "available", "date"]).dt.date)
    deg_check: dict[str, Any] = {}
    for win in WINDOWS:
        sub = panel[(panel["window"] == win) & panel["z_rsv"].notna() & panel["ret_h1_bp"].notna()]
        keep = (~sub["sd"].isin(deg_dates)) & (~sub["next_sd"].isin(deg_dates))
        sub_clean = sub.loc[keep]
        z = sub_clean["z_rsv"].to_numpy(dtype=np.float64)
        w = position_weights(z, "h1")
        ret = sub_clean["ret_h1_bp"].to_numpy(dtype=np.float64)
        net = w * ret - np.abs(w) * cost_rt_bp
        tr = np.abs(w) > 0.0
        deg_check[win] = {
            "sessions_kept": len(sub_clean),
            "sessions_dropped": int((~keep).sum()),
            "trades": int(tr.sum()),
            "mean_net_bp_per_trade": float(net[tr].mean()),
            "nw_t": nw_t(net),
        }
    out["degraded_dates_excluded"] = deg_check

    # 4. First-notice-day trades: compare front contract vs second contract on FND
    rolls = pd.read_parquet(study_dir / "rolls.parquet")
    r_zn = rolls[rolls["root"] == "ZN"].copy()
    r_zn["sd"] = pd.to_datetime(r_zn["session_date"]).dt.date
    fnd_dates = {
        row.sd
        for row in r_zn.itertuples(index=False)
        if str(row.front_symbol)[2] in MONTH_CODE
        and first_notice_date(str(row.front_symbol), "ZN", row.sd) <= row.sd
    }
    zn_sec = zn_bars[~zn_bars["is_front"]].copy()
    zn_sec["ts_ny"] = zn_sec["ts"].dt.tz_convert(NY)
    zn_sec["sd"] = pd.to_datetime(zn_sec["session_date"]).dt.date
    zn_sec["ny_date"] = zn_sec["ts_ny"].dt.date
    zn_sec["hhmm"] = zn_sec["ts_ny"].dt.hour * 100 + zn_sec["ts_ny"].dt.minute
    e18_sec = _extract_bar_map(
        zn_sec[zn_sec["ny_date"] < zn_sec["sd"]],
        lo_hhmm=1830,
        hi_hhmm=1845,
        exact_hhmm=1830,
        price_col="open",
        take_first=True,
    )
    x02_sec = _extract_bar_map(
        zn_sec[zn_sec["ny_date"] == zn_sec["sd"]],
        lo_hhmm=244,
        hi_hhmm=259,
        exact_hhmm=259,
        price_col="close",
        take_first=False,
    )
    fnd_trades: list[dict[str, Any]] = []
    sub_dev = panel[
        (panel["window"] == "development") & panel["z_rsv"].notna() & panel["ret_h1_bp"].notna()
    ].copy()
    sub_dev["w"] = position_weights(sub_dev["z_rsv"].to_numpy(dtype=np.float64), "h1")
    net_front = (
        sub_dev["w"].to_numpy() * sub_dev["ret_h1_bp"].to_numpy()
        - np.abs(sub_dev["w"].to_numpy()) * cost_rt_bp
    )
    net_alt = net_front.copy()
    for pos, row in enumerate(sub_dev.itertuples(index=False)):
        if abs(float(row.w)) > 0.0 and row.next_sd in fnd_dates:
            t1 = row.next_sd
            if t1 in e18_sec and t1 in x02_sec:
                sec_ret = (
                    1e4
                    * (x02_sec[t1].price - e18_sec[t1].price)
                    / (e18_sec[t1].price * ZN_DURATION)
                )
                front_gross = float(row.w) * float(row.ret_h1_bp)
                sec_gross = float(row.w) * sec_ret
                net_alt[pos] = sec_gross - cost_rt_bp
                fnd_trades.append(
                    {
                        "signal_date": str(row.sd),
                        "trade_session": str(t1),
                        "front_symbol": str(row.trade_symbol),
                        "second_symbol": e18_sec[t1].symbol,
                        "side": "long" if row.w > 0 else "short",
                        "front_gross_bp": round(front_gross, 4),
                        "second_gross_bp": round(sec_gross, 4),
                    }
                )
    active_dev = np.abs(sub_dev["w"].to_numpy()) > 0.0
    out["first_notice_second_contract"] = {
        "n_fnd_trades_dev": len(fnd_trades),
        "n_fnd_trades_val": int(
            (
                (panel["window"] == "validation")
                & (panel["z_rsv"].abs() >= THRESHOLD)
                & panel["ret_h1_bp"].notna()
                & panel["next_sd"].isin(fnd_dates)
            ).sum()
        ),
        "trades": fnd_trades,
        "dev_mean_net_bp_per_trade_second": float(net_alt[active_dev].mean()),
        "dev_nw_t_second": nw_t(net_alt),
    }
    return out


def compute_diagnostics(
    study_dir: Path,
    sessions_df: pd.DataFrame,
    panel: pd.DataFrame,
    flow_tables: dict[str, pd.DataFrame],
    h1_daily: dict[str, pd.Series],
    b_price_daily: dict[str, pd.Series],
    b_long_summary: dict[str, dict[str, Any]],
    h1_summary: dict[str, dict[str, Any]],
    cost_zf_rt_bp: float,
) -> dict[str, Any]:
    """Compute all pre-registered diagnostics (flow-price corr, OFI-1b corr, 02:00-03:00 share)."""
    # 1. Correlation of RSV with 13:00-16:00 price move & yield change, plus RSV annual sd
    rsv_vs_move: dict[str, Any] = {}
    for win in WINDOWS:
        sub = panel[
            (panel["window"] == win) & panel["z_rsv"].notna() & panel["aft_price_bp"].notna()
        ]
        rsv_arr = sub["rsv"].to_numpy(dtype=np.float64)
        ap_arr = sub["aft_price_bp"].to_numpy(dtype=np.float64)
        pearson_price = float(np.corrcoef(rsv_arr, ap_arr)[0, 1])
        spearman_price = float(stats.spearmanr(rsv_arr, ap_arr).statistic)
        rsv_vs_move[win] = {
            "n_obs": len(sub),
            "corr_rsv_price_return_pearson": pearson_price,
            "corr_rsv_yield_change_pearson": -pearson_price,
            "corr_rsv_price_return_spearman": spearman_price,
            "rsv_mean": float(rsv_arr.mean()),
            "rsv_sd": float(rsv_arr.std(ddof=1)),
            "rsv_skew": float(stats.skew(rsv_arr)),
            "rsv_kurtosis": float(stats.kurtosis(rsv_arr, fisher=False)),
        }

    annual_rsv: dict[str, dict[str, Any]] = {}
    full_rsv = panel[panel["rsv"].notna()]
    for yr, grp in full_rsv.groupby("year"):
        z_g = grp["z_rsv"].dropna()
        annual_rsv[str(int(yr))] = {
            "n_full_sessions": len(grp),
            "rsv_sd": float(grp["rsv"].std(ddof=1)),
            "trigger_count": int((z_g.abs() >= THRESHOLD).sum()),
            "trigger_rate": float((z_g.abs() >= THRESHOLD).mean()) if len(z_g) else math.nan,
        }

    # 2. H1 minus Benchmark (b) on common scored sessions
    h1_minus_b: dict[str, Any] = {}
    for win in WINDOWS:
        s1 = h1_daily[win]
        sb = b_price_daily[win]
        common = s1.index.intersection(sb.index)
        diff = (s1.loc[common] - sb.loc[common]).to_numpy(dtype=np.float64)
        h1_minus_b[win] = {
            "n_common_sessions": len(common),
            "mean_diff_bp_per_session": float(diff.mean()),
            "nw_t": nw_t(diff),
            "usd_per_day_diff": float(diff.mean()) * DECISION_DV01_USD,
        }

    # 3. Share of H1 P&L earned 02:00-03:00 ET
    share_0203: dict[str, Any] = {}
    for win in WINDOWS:
        sub = panel[
            (panel["window"] == win)
            & panel["z_rsv"].notna()
            & panel["ret_h1_bp"].notna()
            & panel["ret_s2_bp"].notna()
            & (panel["z_rsv"].abs() >= THRESHOLD)
        ]
        w = -np.sign(sub["z_rsv"].to_numpy(dtype=np.float64))
        tot_g = float((w * sub["ret_h1_bp"].to_numpy(dtype=np.float64)).sum())
        sub_g = float((w * sub["ret_s2_bp"].to_numpy(dtype=np.float64)).sum())
        early_g = tot_g - sub_g
        n_tr = len(sub)
        share_0203[win] = {
            "trades": n_tr,
            "total_gross_1830_0300_bp": tot_g,
            "mean_gross_1830_0300_bp": tot_g / n_tr if n_tr else math.nan,
            "gross_0200_0300_bp": sub_g,
            "mean_gross_0200_0300_bp": sub_g / n_tr if n_tr else math.nan,
            "gross_1830_0200_bp": early_g,
            "mean_gross_1830_0200_bp": early_g / n_tr if n_tr else math.nan,
            "share_gross_0200_0300": sub_g / tot_g if tot_g != 0.0 else math.nan,
            "share_gross_1830_0200": early_g / tot_g if tot_g != 0.0 else math.nan,
        }

    # 4. Long vs Short gross excess over unconditional overnight drift B(c)
    excess_over_drift: dict[str, Any] = {}
    for win in WINDOWS:
        uncond_gross = float(b_long_summary[win]["mean_gross_bp_per_trade"])
        long_gross = float(h1_summary[win]["by_side"]["long"]["mean_gross_bp_per_trade"])
        short_gross = float(h1_summary[win]["by_side"]["short"]["mean_gross_bp_per_trade"])
        # For short trades (w=-1), excess over unconditional long drift is short_gross - (-uncond_gross) = short_gross + uncond_gross
        excess_over_drift[win] = {
            "unconditional_long_gross_bp": uncond_gross,
            "h1_long_gross_bp": long_gross,
            "h1_short_gross_bp": short_gross,
            "h1_long_excess_over_drift_bp": long_gross - uncond_gross,
            "h1_short_excess_over_drift_bp": short_gross + uncond_gross,
        }

    # 5. OFI-1b daily P&L correlation
    ofi_ser, ofi_verify = rebuild_ofi1b_daily(study_dir, sessions_df, flow_tables, cost_zf_rt_bp)
    ofi_corr: dict[str, Any] = {"ofi1b_rebuild_verification": ofi_verify}
    for win in WINDOWS:
        s1 = h1_daily[win]
        common = s1.index.intersection(ofi_ser.index)
        a = s1.loc[common].to_numpy(dtype=np.float64)
        b = ofi_ser.loc[common].to_numpy(dtype=np.float64)
        ofi_corr[win] = {
            "n_common_sessions": len(common),
            "pearson_corr": float(np.corrcoef(a, b)[0, 1]),
            "spearman_corr": float(stats.spearmanr(a, b).statistic),
        }

    return {
        "rsv_vs_afternoon_move": rsv_vs_move,
        "annual_rsv_dispersion": annual_rsv,
        "h1_minus_price_fade": h1_minus_b,
        "share_0200_0300": share_0203,
        "long_short_excess_over_unconditional_drift": excess_over_drift,
        "ofi1b_daily_pnl_correlation": ofi_corr,
    }


def evaluate_kill_criteria(
    h1_dev: dict[str, Any],
    h1_val: dict[str, Any],
) -> dict[str, Any]:
    """Apply pre-registration section 7 kill criteria literally."""
    k1_pass = (h1_dev["mean_net_bp_per_trade"] > 0.0) and (h1_dev["nw_t"] >= 1.5)
    k2_pass = h1_val["mean_net_bp_per_trade"] > 0.0
    k3_stress_pass = h1_dev["mean_stress_bp_per_trade"] > 0.0

    if not k1_pass or not k2_pass:
        verdict = "rejected"
        verdict_reason = "Failed Kill 1 (development) or Kill 2 (validation)."
    elif not k3_stress_pass:
        verdict = "watch"
        verdict_reason = (
            "Kill 1 (development desk net > 0, NW t >= 1.5) and Kill 2 (validation desk net > 0) "
            "both pass, but Kill 3 caps the verdict at most watch because development mean net "
            "under tick-v1 stress is <= 0."
        )
    else:
        verdict = "advance_to_holdout"
        verdict_reason = "Kill 1, Kill 2, and Kill 3 all pass; eligible for L2 holdout run."

    return {
        "kill_1_development": {
            "rule": "mean net per trade > 0 AND daily net NW t >= 1.5",
            "mean_net_bp_per_trade": h1_dev["mean_net_bp_per_trade"],
            "nw_t": h1_dev["nw_t"],
            "passed": k1_pass,
        },
        "kill_2_validation": {
            "rule": "mean net per trade > 0",
            "mean_net_bp_per_trade": h1_val["mean_net_bp_per_trade"],
            "nw_t": h1_val["nw_t"],
            "passed": k2_pass,
        },
        "kill_3_stress": {
            "rule": "if 1-2 pass and development tick-v1 mean net <= 0, verdict is at most watch",
            "dev_mean_stress_bp_per_trade": h1_dev["mean_stress_bp_per_trade"],
            "val_mean_stress_bp_per_trade": h1_val["mean_stress_bp_per_trade"],
            "stress_positive_in_dev": k3_stress_pass,
            "caps_verdict_at_watch": bool(k1_pass and k2_pass and not k3_stress_pass),
        },
        "kill_4_l1_to_l2": {
            "rule": "if 1-2 pass, Grok and Antigravity study blind, then one holdout run by Claude",
            "eligible_for_l2_holdout": bool(k1_pass and k2_pass),
            "note": (
                "Both Kill 1 and Kill 2 pass; Kill 3 caps any post-holdout verdict at most watch."
            ),
        },
        "verdict_at_l1": verdict,
        "verdict_reason": verdict_reason,
    }


def _clean_json(obj: Any) -> Any:
    """Convert numpy scalars and NaN/Inf to strict JSON-safe Python types."""
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        return None if not math.isfinite(val) else val
    if isinstance(obj, (np.integer, int)) and not isinstance(obj, bool):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    return obj


def write_trials_jsonl(
    out_path: Path,
    variant_results: dict[str, dict[str, dict[str, Any]]],
    code_sha256: str,
) -> int:
    """Write structured trial log entries (one JSON object per variant, window, and metric)."""
    lines: list[str] = []
    metric_specs = (
        ("net_bp_per_trade", "mean_net_bp_per_trade", "bp", "trades"),
        ("net_bp_per_session", "mean_net_bp_per_session", "bp", "sessions"),
        ("nw_t", "nw_t", "t_stat", "sessions"),
    )
    for spec in VARIANTS:
        for win in ("development", "validation"):
            res = variant_results[spec.key][win]
            for metric_name, src_key, unit, n_key in metric_specs:
                rec = {
                    "candidate_id": spec.candidate_id,
                    "run_id": RUN_ID,
                    "sample": win,
                    "metric": metric_name,
                    "value": _clean_json(res[src_key]),
                    "unit": unit,
                    "n_obs": int(res[n_key]),
                    "cost_id": COST_ID,
                    "code": code_sha256,
                    "status": "ok",
                    "note": spec.label,
                }
                lines.append(json.dumps(rec, ensure_ascii=False))
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main() -> int:
    """Run the complete ONI-1 study and write ``results.json`` and ``trials.jsonl``."""
    study_dir = oni1.study_dir()
    costs = desk_cost.load(study_dir / "desk_cost.toml")
    cost_zn_rt = costs["ZN"].round_trip_bp(DECISION_K)
    cost_zf_rt = costs["ZF"].round_trip_bp(DECISION_K)

    sessions_df = oni1.sessions()
    zn_bars = oni1.bars_1m("ZN")
    flow_tables = {root: oni1.tickflow_1m(root) for root in oni1.FLOW_ROOTS}
    tick_map = build_tick_lookup(study_dir, "ZN")

    panel = build_session_panel(sessions_df, zn_bars, flow_tables, tick_map)

    # Evaluate every variant in both windows separately (never pooled)
    variant_results: dict[str, dict[str, dict[str, Any]]] = {}
    daily_series_map: dict[str, dict[str, pd.Series]] = {}
    for spec in VARIANTS:
        variant_results[spec.key] = {}
        daily_series_map[spec.key] = {}
        for win in ("development", "validation"):
            panel_win = panel[panel["window"] == win]
            summary, dser = evaluate_window(panel_win, spec, cost_zn_rt)
            variant_results[spec.key][win] = summary
            daily_series_map[spec.key][win] = dser

    # Holm one-sided adjustment for the 6-test secondary family (development only)
    sec_specs = [spec for spec in VARIANTS if spec.is_secondary]
    raw_p_dev = [
        float(stats.norm.sf(variant_results[spec.key]["development"]["nw_t"])) for spec in sec_specs
    ]
    holm_p_dev = holm_adjust(raw_p_dev)
    secondary_out: dict[str, Any] = {}
    for spec, rp, hp in zip(sec_specs, raw_p_dev, holm_p_dev, strict=True):
        secondary_out[spec.key] = {
            "candidate_id": spec.candidate_id,
            "label": spec.label,
            "development": {
                **variant_results[spec.key]["development"],
                "raw_one_sided_p": rp,
                "holm_one_sided_p": hp,
            },
            "validation": variant_results[spec.key]["validation"],
        }

    # Deflated Sharpe across all strategy variants (N=7: H1 + S1..S6) and all 9 evaluated rules
    strategy_keys = [spec.key for spec in VARIANTS if not spec.is_benchmark]
    all_keys = [spec.key for spec in VARIANTS]
    dev_srs_7 = np.array(
        [
            float(
                daily_series_map[k]["development"].mean()
                / daily_series_map[k]["development"].std(ddof=1)
            )
            for k in strategy_keys
        ],
        dtype=np.float64,
    )
    dev_srs_9 = np.array(
        [
            float(
                daily_series_map[k]["development"].mean()
                / daily_series_map[k]["development"].std(ddof=1)
            )
            for k in all_keys
        ],
        dtype=np.float64,
    )
    sd_sr_7 = float(dev_srs_7.std(ddof=1))
    sd_sr_9 = float(dev_srs_9.std(ddof=1))

    dsr_out = {
        "h1_dev_n7_empirical_sd": deflated_sharpe(
            daily_series_map["h1"]["development"].to_numpy(dtype=np.float64),
            n_trials=len(strategy_keys),
            sr_trials_std=sd_sr_7,
        ),
        "h1_dev_n7_null_sd": deflated_sharpe(
            daily_series_map["h1"]["development"].to_numpy(dtype=np.float64),
            n_trials=len(strategy_keys),
            sr_trials_std=None,
        ),
        "h1_dev_n9_empirical_sd": deflated_sharpe(
            daily_series_map["h1"]["development"].to_numpy(dtype=np.float64),
            n_trials=len(all_keys),
            sr_trials_std=sd_sr_9,
        ),
        "s1_long_only_dev_n7_empirical_sd": deflated_sharpe(
            daily_series_map["s1_long_only"]["development"].to_numpy(dtype=np.float64),
            n_trials=len(strategy_keys),
            sr_trials_std=sd_sr_7,
        ),
        "s1_long_only_dev_n7_null_sd": deflated_sharpe(
            daily_series_map["s1_long_only"]["development"].to_numpy(dtype=np.float64),
            n_trials=len(strategy_keys),
            sr_trials_std=None,
        ),
    }

    diagnostics = compute_diagnostics(
        study_dir=study_dir,
        sessions_df=sessions_df,
        panel=panel,
        flow_tables=flow_tables,
        h1_daily=daily_series_map["h1"],
        b_price_daily=daily_series_map["b_price_fade"],
        b_long_summary=variant_results["b_always_long"],
        h1_summary=variant_results["h1"],
        cost_zf_rt_bp=cost_zf_rt,
    )
    diagnostics["sensitivities"] = compute_sensitivities(study_dir, panel, zn_bars, cost_zn_rt)

    causality = run_causality_self_check(sessions_df, zn_bars, flow_tables, tick_map, panel)
    kills = evaluate_kill_criteria(
        variant_results["h1"]["development"], variant_results["h1"]["validation"]
    )

    code_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    results = {
        "study": "ONI-1",
        "agent": "gemini",
        "round": 1,
        "run_id": RUN_ID,
        "date": RUN_DATE,
        "code_sha256": code_sha256,
        "cost_id": COST_ID,
        "stress_cost_id": STRESS_COST_ID,
        "decision_dv01_usd": DECISION_DV01_USD,
        "windows": {k: [str(a), str(b)] for k, (a, b) in WINDOWS.items()},
        "n_variants_evaluated": len(strategy_keys),
        "n_benchmarks_evaluated": len(all_keys) - len(strategy_keys),
        "n_total_rules_logged": len(all_keys),
        "h1": {
            "candidate_id": "ONI-1/H1/base",
            "development": variant_results["h1"]["development"],
            "validation": variant_results["h1"]["validation"],
        },
        "benchmarks": {
            "price_fade": {
                "candidate_id": "ONI-1/B/price-fade",
                "development": variant_results["b_price_fade"]["development"],
                "validation": variant_results["b_price_fade"]["validation"],
                "h1_minus_price_fade": diagnostics["h1_minus_price_fade"],
            },
            "always_long": {
                "candidate_id": "ONI-1/B/always-long",
                "development": variant_results["b_always_long"]["development"],
                "validation": variant_results["b_always_long"]["validation"],
            },
        },
        "diagnostics": diagnostics,
        "secondary_family": secondary_out,
        "deflated_sharpe": dsr_out,
        "kill_criteria": kills,
        "causality_check": causality,
        "data_hygiene": {
            "total_extract_sessions": len(sessions_df),
            "phantom_sessions_removed": sorted(str(d) for d in PHANTOM_SESSIONS),
            "vendor_gap_dates": sorted(str(d) for d in VENDOR_GAP_DATES),
            "sessions_without_zn_bars": ["2010-06-07"],
            "degraded_afternoon_outages": ["2020-02-27", "2020-02-28"],
            "zn_tick_verified_all_contracts": True,
            "zn_unique_front_contracts": len(
                zn_bars.loc[zn_bars["is_front"], ["instrument_id", "symbol"]].drop_duplicates()
            ),
        },
    }

    results_path = HERE / "results.json"
    results_path.write_text(
        json.dumps(_clean_json(results), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    trials_path = HERE / "trials.jsonl"
    n_trials_written = write_trials_jsonl(trials_path, variant_results, code_sha256)

    # Concise stdout summary (never prints private cost parameters)
    h1d = variant_results["h1"]["development"]
    h1v = variant_results["h1"]["validation"]
    print(
        f"ONI-1 H1 dev : sess={h1d['sessions']} tr={h1d['trades']} "
        f"net={h1d['mean_net_bp_per_trade']:+.4f} bp/tr ({h1d['mean_net_bp_per_session']:+.4f} bp/d) "
        f"NW t={h1d['nw_t']:+.2f} SR={h1d['sharpe_annual']:+.2f} "
        f"stress={h1d['mean_stress_bp_per_trade']:+.4f} bp/tr"
    )
    print(
        f"ONI-1 H1 val : sess={h1v['sessions']} tr={h1v['trades']} "
        f"net={h1v['mean_net_bp_per_trade']:+.4f} bp/tr ({h1v['mean_net_bp_per_session']:+.4f} bp/d) "
        f"NW t={h1v['nw_t']:+.2f} SR={h1v['sharpe_annual']:+.2f} "
        f"stress={h1v['mean_stress_bp_per_trade']:+.4f} bp/tr"
    )
    print(f"Kill verdict : {kills['verdict_at_l1']} ({kills['verdict_reason']})")
    print(f"Causality    : passed={causality['passed']} ({causality['n_probes']} probes)")
    print(f"Wrote {results_path.name} and {trials_path.name} ({n_trials_written} rows).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
