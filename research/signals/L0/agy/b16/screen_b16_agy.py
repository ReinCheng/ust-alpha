"""L0 sleeve screen for batch 16 cards M15-M18 (SLOPEMOM-1, CONVX-1, VRPZN-1, PCR-1).

Written and frozen before computing any card return. Reads development (2010-06-07..2018-12-31)
and validation (2019-01-01..2022-12-31) through ``ustalpha.screen.run_card``; never reads or
emits any observation dated 2023-01-01 or later (the sealed book holdout).

Literal rulings fixed before seeing any return
----------------------------------------------
Common conventions:
1. Holdout sealing: every non-price loader filters strictly ``date <= window.end`` (and raises
   ``HoldoutSealedError`` if any loaded observation is dated ``>= 2023-01-01``). Decisions are
   timestamped in UTC at the exact latest input ``available_at`` (or 00:00 America/New_York of
   the scheduled rebalance/exit session, strictly between the prior and current 15:00 marks) and
   never dated after ``window.end``.
2. Continuity across windows: when ``sample="validation"``, input series and schedules are built
   causally from ``2010-06-07`` through ``2022-12-31`` so rolling windows (156-week z-scores,
   252-session lows) and rebalance cadences do not artificially reset on 2019-01-01. During
   ``sample="development"``, nothing after ``2018-12-31`` is read.
3. Hold-N-sessions overlap rule (M16, M17, M18): each trigger at execution mark ``k`` sets target
   position ``side`` (``+1`` or ``-1`` unit of USD 3k DV01) for ``N = 5`` marked sessions
   (marks ``k..k+4``, closing at mark ``k+5``). Positions are non-stacking (capped at ``+-1``
   unit): a new same-sign trigger refreshes the 5-session countdown; an opposite-sign trigger
   flips the position immediately with a fresh 5-session countdown; a non-trigger observation
   (``|z| < threshold`` or condition false) leaves an unexpired hold open until its 5 sessions
   complete.
4. Weekly sampling (M17, M18): one observation per ISO calendar week, taken as the last valid
   observation session of that ISO week (Friday in normal weeks, Thursday when Friday is a
   holiday). Causal rolling 156-week z-score: ``(x_t - mean(x[t-155..t])) / sd(x[t-155..t])``
   with ``ddof=1`` and ``min_periods=156`` (all values timestamped ``<= t``; full 3-year warmup
   so trading begins mid-2013; ``2010-12`` sub-period is flat).
5. Holm-Bonferroni adjustment inside each card: computed over each card's secondary family
   (size 1 for each of M15-M18, so Holm p equals raw p) using two-sided and one-sided normal p-
   values of the Newey-West daily net t-statistic. H1 alone decides each card.

Card-specific rulings:
- M15 SLOPEMOM-1 (2s10s time-series momentum):
  * Inputs: Federal Reserve GSW zero yields ``SVENY02`` and ``SVENY10`` from
    ``ustalpha.data.gsw.load_gsw_curve()``, dropping blank holiday weekdays where either yield is
    NaN, with the module's documented 10-weekday publication lag (``available_at`` at 00:00 UTC).
  * Slope: ``SVENY10 - SVENY02``. Change: ``slope_t - slope_{t-L}`` over valid GSW observation
    sessions (H1 ``L = 63``; S1 ``L = 126``).
  * Rebalance cadence: every 21 marked ZT/ZN sessions starting from index 0 of the marked session
    calendar (``2010-06-07``), reading the latest valid GSW row with ``available_at`` strictly
    before that session's 15:00 NY mark.
  * Legs and sign: ``{"ZT": treasury("ZT"), "ZN": treasury("ZN")}`` (each USD 3k DV01 per unit).
    Positive slope change (steepening) -> steepener ``(ZT: +1, ZN: -1)``; negative slope change
    (flattening) -> flattener ``(ZT: -1, ZN: +1)``; zero -> flat ``(0, 0)``.
- M16 CONVX-1 (convexity hedging at multi-year lows):
  * Input: GSW 10-year zero yield ``SVENY10`` (consistent with M15's GSW zero yields), dropping
    blank holiday weekdays, using ``available_at`` (10-weekday lag).
  * Trigger on valid GSW session ``t``: ``y10_t <= min(y10[t-251..t])`` (full 252-session
    trailing low, ``min_periods=252``) AND ``(y10_t - y10_{t-10}) * 100 < threshold_bp``
    (H1 ``-15.0`` bp; S1 ``-10.0`` bp).
  * Execution: ZN long ``+1`` unit for 5 sessions from the first ZN 15:00 NY mark strictly after
    ``available_at`` of the triggering GSW row (non-stacking refresh rule above).
- M17 VRPZN-1 (ZN volatility risk premium):
  * H1 (``VRPZN-1/H1/vrp30``): 30-day constant-maturity ATM implied volatility ``atm_iv_ann``
    from ``features/v1/zn_option_iv/constant_maturity`` (``target_days == 30``, decimal annual
    Black-76 lognormal price vol) minus 21-session realised annualized lognormal price volatility
    of ZN's same-contract 15:00 marks ``std(log(mark_px / prev_px), 21, ddof=1) * sqrt(252)``
    (exact same units, never crossing a roll). Joined on ``trade_date == session_date``;
    ``decision_at = max(iv_available_at, zn_mark_available_at)``. Weekly (last valid day per ISO
    week), 156-week z-score; ``z >= +1.0`` -> ZN long 5 sessions; ``z <= -1.0`` -> ZN short 5
    sessions.
  * S1 (``VRPZN-1/S1/term_nf``): term structure ``near_atm_iv_ann - far_atm_iv_ann`` from the
    same ``target_days == 30`` constant-maturity table (~23d near minus ~44d far bracketing
    series; 100% coverage 2010-2022). Same weekly clock, ``decision_at = iv_available_at``,
    156-week z-score, ``+-1.0`` thresholds, ZN long/short 5 sessions.
- M18 PCR-1 (option positioning extremes):
  * Input: ``features/v1/zn_option_oi/oi`` filtered to ``family == 'ZN'``, ``futures_session``,
    ``option_root == 'OZN'`` (standard monthly/quarterly ZN options, consistent 2010-2022 without
    the 2011 Friday-weekly or 2017 Wednesday-weekly structural breaks), and
    ``expiry_date > trade_date``.
  * Front two expiries: on each trade date, the two earliest distinct future OZN ``expiry_date``s
    (requiring both expiries present and positive total call and put OI). Uses first-received
    ``open_interest`` (never revised ``open_interest_last``) with
    ``decision_at = max(available_at)`` across all included strike rows.
  * Ratio: ``put_oi / call_oi``. Weekly (last valid day per ISO week), 156-week z-score;
    H1 (``PCR-1/H1/z15``): ``z >= +1.5`` -> ZN long 5 sessions, ``z <= -1.5`` -> ZN short 5
    sessions; S1 (``PCR-1/S1/z10``): thresholds ``+-1.0``.
"""

import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.screen import (
    CardResult,
    LegSpec,
    Window,
    dumps_rows,
    marks,
    run_card,
    treasury,
)
from ustalpha.screen.windows import HOLDOUT_START, check_day

mpl.use("Agg")

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

NY: Final = "America/New_York"
RUN_ID: Final = "gemini-r0-20261207"
OUT_DIR: Final = Path(__file__).resolve().parent
START_DATE: Final = date(2010, 6, 7)
REBALANCE_SESSIONS: Final = 21
HOLD_SESSIONS: Final = 5
Z_WINDOW_WEEKS: Final = 156
RV_WINDOW_SESSIONS: Final = 21
TRADING_DAYS_PER_YEAR: Final = 252.0
CONVX_LOW_WINDOW: Final = 252
CONVX_CHG_WINDOW: Final = 10
NORM: Final = NormalDist()


@dataclass(frozen=True, slots=True, kw_only=True)
class VariantSpec:
    """Declarative specification of one screened card variant."""

    card_code: str
    card_name: str
    card_id: str
    role: str  # "H1" or "S1"
    legs: Mapping[str, LegSpec]
    builder: Callable[[Window], pd.DataFrame]
    description: str


# ------------------------------------------------------------------ pure math & scheduling


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values, preserving input order."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = [(i, p if math.isfinite(p) else 1.0) for i, p in enumerate(p_values)]
    ordered = sorted(indexed, key=lambda pair: pair[1])
    adjusted = [1.0] * m
    running_max = 0.0
    for rank, (orig_idx, p_val) in enumerate(ordered):
        mult = m - rank
        val = min(1.0, max(running_max, p_val * mult))
        running_max = val
        adjusted[orig_idx] = val if math.isfinite(p_values[orig_idx]) else math.nan
    return adjusted


def normal_p_values(t_stat: float) -> tuple[float, float]:
    """Return ``(two_sided_p, one_sided_gt0_p)`` from a normal t-statistic."""
    if not math.isfinite(t_stat):
        return math.nan, math.nan
    one_sided = 1.0 - NORM.cdf(t_stat)
    two_sided = 2.0 * (1.0 - NORM.cdf(abs(t_stat)))
    return two_sided, one_sided


def rolling_zscore(series: pd.Series, window: int) -> pd.Series:
    """Causal trailing z-score ``(x - mean) / sd`` with ``ddof=1`` and ``min_periods=window``."""
    mean = series.rolling(window, min_periods=window).mean()
    sd = series.rolling(window, min_periods=window).std(ddof=1)
    z = (series - mean) / sd
    return z.where(sd.gt(0.0))


def select_iso_week_last(frame: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """Select the last valid observation in each ISO calendar week (ascending by ``date_col``)."""
    ordered = frame.sort_values(date_col, kind="stable").reset_index(drop=True)
    dt_col = pd.to_datetime(ordered[date_col])
    iso = dt_col.dt.isocalendar()
    key = iso["year"].astype("int64") * 100 + iso["week"].astype("int64")
    return ordered.groupby(key, sort=True, as_index=False).tail(1).reset_index(drop=True)


def _to_utc_ns(values: pd.DatetimeIndex | pd.Series) -> IntArray:
    return np.asarray(pd.DatetimeIndex(values).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def _ny_midnight_utc_ns(days: Sequence[date]) -> IntArray:
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in days]).tz_localize(NY).tz_convert("UTC")
    return np.asarray(idx.as_unit("ns").asi8, dtype=np.int64)


def _default_min_trigger_ns(first_mark_date: date) -> int:
    """15:00 NY on the business day before ``first_mark_date``, as UTC ns."""
    prev_bday = pd.Timestamp(first_mark_date) - pd.offsets.BDay(1)
    cutoff = (prev_bday + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")
    return int(cutoff.as_unit("ns").value)


def schedule_hold_positions(
    mark_dates: Sequence[date],
    mark_avail_ns: IntArray,
    trigger_avail_ns: IntArray,
    trigger_sides: FloatArray,
    hold_sessions: int,
    *,
    leg_name: str = "ZN",
    min_trigger_ns: int | None = None,
) -> pd.DataFrame:
    """Map causal trigger timestamps to a non-stacking N-session hold target DataFrame.

    Args:
        mark_dates: Ascending session dates of the traded leg.
        mark_avail_ns: Strictly increasing UTC ns of each mark's ``available_at``.
        trigger_avail_ns: Ascending UTC ns when each signal became public.
        trigger_sides: Signed trigger values (``+1``, ``-1``, or ``0`` for no trigger).
        hold_sessions: Number of marked sessions to hold after each trigger execution.
        leg_name: Column name of the output target DataFrame.
        min_trigger_ns: Strict lower bound (UTC ns) for triggers eligible to execute on
            ``mark_dates[0]``; defaults to 15:00 NY on the business day before
            ``mark_dates[0]`` so stale pre-archive triggers never pile onto the first mark.

    Returns:
        Target DataFrame indexed by strictly increasing UTC timestamps (one row per mark),
        where every trigger executes at the first mark strictly after its ``available_at``
        and holds ``side`` for ``hold_sessions`` marks before returning to ``0.0``.
    """
    n_marks = len(mark_dates)
    if n_marks == 0:
        return pd.DataFrame(
            {leg_name: pd.Series(dtype=float)}, index=pd.DatetimeIndex([], tz="UTC")
        )

    floor_ns = _default_min_trigger_ns(mark_dates[0]) if min_trigger_ns is None else min_trigger_ns
    keep = trigger_avail_ns > floor_ns
    t_ns = trigger_avail_ns[keep]
    t_sides = trigger_sides[keep]

    exec_idx = np.searchsorted(mark_avail_ns, t_ns, side="right").astype(np.int64)
    trig_side_by_mark: dict[int, float] = {}
    trig_ts_by_mark: dict[int, int] = {}
    for k, ts_ns, side in zip(exec_idx, t_ns, t_sides, strict=True):
        ki = int(k)
        s = float(side)
        if 0 <= ki < n_marks and s != 0.0 and math.isfinite(s):
            trig_side_by_mark[ki] = s
            trig_ts_by_mark[ki] = max(trig_ts_by_mark.get(ki, int(ts_ns)), int(ts_ns))

    pos = np.zeros(n_marks, dtype=np.float64)
    decision_ns = _ny_midnight_utc_ns(mark_dates)
    active_side = 0.0
    remaining = 0
    for i in range(n_marks):
        if i in trig_side_by_mark:
            active_side = trig_side_by_mark[i]
            remaining = hold_sessions
            decision_ns[i] = trig_ts_by_mark[i]
        if remaining > 0:
            pos[i] = active_side
            remaining -= 1
        else:
            pos[i] = 0.0
            active_side = 0.0

    # Ensure every timestamp stays strictly before its intended mark and strictly increasing.
    if n_marks > 1 and not (np.diff(decision_ns) > 0).all():
        msg = "scheduled decision timestamps are not strictly increasing"
        raise ValueError(msg)
    if not (decision_ns < mark_avail_ns).all():
        msg = "scheduled decision timestamp fell on or after its execution mark"
        raise ValueError(msg)
    idx = pd.to_datetime(decision_ns, unit="ns", utc=True)
    return pd.DataFrame({leg_name: pos}, index=idx)


# ------------------------------------------------------------------ causal signal transforms


def slopemom_signal_from_gsw(
    gsw_valid: pd.DataFrame,
    mark_dates: Sequence[date],
    mark_avail_ns: IntArray,
    *,
    lookback: int,
    rebalance_every: int = REBALANCE_SESSIONS,
) -> pd.DataFrame:
    """Pure 2s10s slope time-series momentum target on a 21-session rebalance cadence.

    Args:
        gsw_valid: Valid (non-NaN) GSW rows with ``date``, ``available_at``, ``SVENY02``,
            ``SVENY10`` sorted ascending by ``date``.
        mark_dates: Ascending session dates of the ZT/ZN trading calendar.
        mark_avail_ns: Strictly increasing UTC ns of each session's 15:00 NY mark.
        lookback: GSW observation lookback for the slope change (63 for H1, 126 for S1).
        rebalance_every: Rebalance cadence in marked sessions (21).

    Returns:
        DataFrame with columns ``["ZT", "ZN"]`` indexed by UTC decision timestamps on
        rebalance marks (``i % rebalance_every == 0``). Positive 2s10s change -> steepener
        ``(ZT=+1, ZN=-1)``; negative -> flattener ``(ZT=-1, ZN=+1)``.
    """
    ordered = gsw_valid.sort_values("date", kind="stable").reset_index(drop=True)
    slope = ordered["SVENY10"].astype(float) - ordered["SVENY02"].astype(float)
    change = slope - slope.shift(lookback)
    gsw_avail_ns = _to_utc_ns(ordered["available_at"])
    chg_arr = change.to_numpy(dtype=np.float64)

    ny_mid_ns = _ny_midnight_utc_ns(mark_dates)
    rows_ts: list[int] = []
    rows_zt: list[float] = []
    rows_zn: list[float] = []
    for i in range(0, len(mark_dates), rebalance_every):
        # Latest GSW row strictly public before mark i.
        pos = int(np.searchsorted(gsw_avail_ns, int(mark_avail_ns[i]), side="left")) - 1
        val = chg_arr[pos] if pos >= 0 else math.nan
        sign = float(np.sign(val)) if math.isfinite(val) else 0.0
        ts_ns = int(ny_mid_ns[i])
        if pos >= 0 and gsw_avail_ns[pos] > ts_ns:
            ts_ns = int(gsw_avail_ns[pos])
        rows_ts.append(ts_ns)
        rows_zt.append(sign)
        rows_zn.append(-sign)

    idx = pd.to_datetime(np.asarray(rows_ts, dtype=np.int64), unit="ns", utc=True)
    return pd.DataFrame({"ZT": rows_zt, "ZN": rows_zn}, index=idx)


def convx_triggers_from_gsw(
    gsw_valid: pd.DataFrame,
    *,
    low_window: int = CONVX_LOW_WINDOW,
    chg_window: int = CONVX_CHG_WINDOW,
    chg_threshold_bp: float = -15.0,
) -> tuple[IntArray, FloatArray]:
    """Pure CONVX-1 trigger timestamps and sides (+1 or 0) from valid GSW 10y zero yields.

    Args:
        gsw_valid: Valid GSW rows with ``date``, ``available_at``, ``SVENY10`` ascending.
        low_window: Trailing window for the multi-year low check (252 GSW sessions).
        chg_window: Lookback for the yield drop (10 GSW sessions).
        chg_threshold_bp: Yield change threshold in bp (``-15.0`` H1, ``-10.0`` S1).

    Returns:
        ``(trigger_avail_ns, trigger_sides)`` aligned to ``gsw_valid``.
    """
    ordered = gsw_valid.sort_values("date", kind="stable").reset_index(drop=True)
    y10 = ordered["SVENY10"].astype(float)
    roll_min = y10.rolling(low_window, min_periods=low_window).min()
    chg_bp = (y10 - y10.shift(chg_window)) * 100.0
    trig = y10.le(roll_min) & chg_bp.lt(chg_threshold_bp)
    sides = np.where(trig.fillna(False).to_numpy(dtype=bool), 1.0, 0.0).astype(np.float64)
    return _to_utc_ns(ordered["available_at"]), sides


def weekly_zscore_triggers(
    daily_metric: pd.DataFrame,
    *,
    date_col: str,
    value_col: str,
    avail_col: str,
    z_window: int = Z_WINDOW_WEEKS,
    threshold: float = 1.0,
) -> tuple[IntArray, FloatArray, pd.DataFrame]:
    """Pure weekly ISO-week sampling, causal rolling z-score, and +-threshold trigger sides.

    Args:
        daily_metric: Daily observations with ``date_col``, ``value_col``, and ``avail_col``.
        date_col: Observation date column name.
        value_col: Numeric signal level column name.
        avail_col: UTC tz-aware publication timestamp column name.
        z_window: Trailing weekly z-score window (156 weeks).
        threshold: Symmetric z-score threshold (``z >= +threshold`` -> ``+1``,
            ``z <= -threshold`` -> ``-1``, else ``0``).

    Returns:
        ``(trigger_avail_ns, trigger_sides, weekly_frame)`` where ``weekly_frame`` carries
        ``z`` and ``side`` columns for diagnostics and tests.
    """
    clean = daily_metric.dropna(subset=[value_col, avail_col]).copy()
    weekly = select_iso_week_last(clean, date_col)
    z = rolling_zscore(weekly[value_col].astype(float), z_window)
    side = np.where(z.ge(threshold), 1.0, np.where(z.le(-threshold), -1.0, 0.0))
    side = np.where(z.notna(), side, 0.0).astype(np.float64)
    weekly = weekly.assign(z=z, side=side)
    return _to_utc_ns(weekly[avail_col]), side, weekly


# ------------------------------------------------------------------ guarded data loaders


@cache
def _load_gsw_upto(end_day: date) -> pd.DataFrame:
    check_day(end_day, "GSW end date")
    gsw = load_gsw_curve()
    obs_date = gsw["date"].dt.date
    out: pd.DataFrame = gsw.loc[
        obs_date <= end_day, ["date", "available_at", "SVENY02", "SVENY10"]
    ].copy()
    out = out.dropna(subset=["SVENY02", "SVENY10"]).reset_index(drop=True)
    if not out.empty:
        check_day(out["date"].dt.date.max(), "GSW observation")
    return out


def _year_partition_files(base_dir: Path, max_year: int) -> list[str]:
    """Return sorted Parquet paths under ``year=*`` partitions with ``year <= max_year``."""
    files = sorted(
        str(p)
        for p in base_dir.glob("year=*/*.parquet")
        if p.parent.name.startswith("year=")
        and p.parent.name[5:].isdigit()
        and int(p.parent.name[5:]) <= max_year
    )
    if not files:
        msg = f"no year <= {max_year} parquet partitions under {base_dir}"
        raise FileNotFoundError(msg)
    return files


@cache
def _load_option_iv_cm30(end_day: date) -> pd.DataFrame:
    check_day(end_day, "zn_option_iv end date")
    iv_dir = DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity"
    if not iv_dir.is_dir():
        msg = f"missing zn_option_iv constant_maturity directory: {iv_dir}"
        raise FileNotFoundError(msg)
    files = _year_partition_files(iv_dir, end_day.year)
    sql = """
    SELECT trade_date, valuation_at, available_at,
           atm_iv_ann, near_atm_iv_ann, far_atm_iv_ann,
           near_time_to_expiry_days, far_time_to_expiry_days
    FROM read_parquet($files, hive_partitioning = true)
    WHERE year <= $y1 AND trade_date <= $d1 AND target_days = 30
    ORDER BY trade_date
    """
    with connect_utc() as con:
        df = con.execute(
            sql,
            {
                "files": files,
                "y1": end_day.year,
                "d1": end_day,
            },
        ).df()
    df = utc_frame(df)
    if not df.empty:
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        check_day(max(df["trade_date"]), "zn_option_iv trade_date")
    return df


@cache
def _load_option_oi_pcr(end_day: date) -> pd.DataFrame:
    check_day(end_day, "zn_option_oi end date")
    oi_dir = DATA_DIR / "features" / "v1" / "zn_option_oi" / "oi"
    if not oi_dir.is_dir():
        msg = f"missing zn_option_oi oi directory: {oi_dir}"
        raise FileNotFoundError(msg)
    files = _year_partition_files(oi_dir, end_day.year)
    sql = """
    WITH base AS (
        SELECT trade_date, expiry_date, side, open_interest, available_at
        FROM read_parquet($files, hive_partitioning = true)
        WHERE year <= $y1 AND trade_date <= $d1
          AND family = 'ZN' AND futures_session AND option_root = 'OZN'
          AND expiry_date > trade_date
    ),
    ranked AS (
        SELECT trade_date, expiry_date,
               dense_rank() OVER (PARTITION BY trade_date ORDER BY expiry_date) AS erank
        FROM (SELECT DISTINCT trade_date, expiry_date FROM base)
    ),
    front2 AS (
        SELECT b.trade_date, b.side, b.open_interest, b.available_at, r.erank
        FROM base b JOIN ranked r USING (trade_date, expiry_date)
        WHERE r.erank <= 2
    )
    SELECT trade_date,
           count(DISTINCT erank) AS n_expiries,
           sum(open_interest) FILTER (WHERE side = 'P') AS put_oi,
           sum(open_interest) FILTER (WHERE side = 'C') AS call_oi,
           max(available_at) AS available_at
    FROM front2
    GROUP BY trade_date
    ORDER BY trade_date
    """
    with connect_utc() as con:
        df = con.execute(
            sql,
            {
                "files": files,
                "y1": end_day.year,
                "d1": end_day,
            },
        ).df()
    df = utc_frame(df)
    if df.empty:
        msg = f"no OZN front-two OI rows up to {end_day}"
        raise ValueError(msg)
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
    check_day(max(df["trade_date"]), "zn_option_oi trade_date")
    valid = df.loc[(df["n_expiries"] == 2) & (df["put_oi"] > 0) & (df["call_oi"] > 0)].copy()
    valid["pcr"] = valid["put_oi"].astype(float) / valid["call_oi"].astype(float)
    return valid.reset_index(drop=True)


def _zn_marks_full(w: Window) -> pd.DataFrame:
    """ZN marks from START_DATE through w.end (strictly bounded by w.sample)."""
    return marks.treasury_marks(["ZN"], start=START_DATE, end=w.end, sample=w.sample)


def _zt_zn_calendar_marks(w: Window) -> tuple[list[date], IntArray]:
    """Common marked session dates and earliest leg mark timestamp of ZT & ZN up to w.end."""
    m = marks.treasury_marks(["ZT", "ZN"], start=START_DATE, end=w.end, sample=w.sample)
    piv = m.pivot_table(
        index="session_date", columns="root", values="available_at", aggfunc="first"
    ).dropna()
    piv = piv.sort_index()
    # Use the earlier leg's mark timestamp so any decision strictly before it precedes both legs.
    earliest = pd.DatetimeIndex(
        np.minimum(_to_utc_ns(piv["ZT"]), _to_utc_ns(piv["ZN"])),
        tz="UTC",
    )
    return list(piv.index), _to_utc_ns(earliest)


# ------------------------------------------------------------------ card signal functions


def _make_slopemom(lookback: int) -> Callable[[Window], pd.DataFrame]:
    def signal(w: Window) -> pd.DataFrame:
        gsw = _load_gsw_upto(w.end)
        mark_dates, mark_ns = _zt_zn_calendar_marks(w)
        return slopemom_signal_from_gsw(
            gsw,
            mark_dates,
            mark_ns,
            lookback=lookback,
            rebalance_every=REBALANCE_SESSIONS,
        )

    return signal


def _make_convx(threshold_bp: float) -> Callable[[Window], pd.DataFrame]:
    def signal(w: Window) -> pd.DataFrame:
        gsw = _load_gsw_upto(w.end)
        zn = _zn_marks_full(w)
        mark_dates = list(zn["session_date"])
        mark_ns = _to_utc_ns(zn["available_at"])
        trig_ns, trig_sides = convx_triggers_from_gsw(
            gsw,
            low_window=CONVX_LOW_WINDOW,
            chg_window=CONVX_CHG_WINDOW,
            chg_threshold_bp=threshold_bp,
        )
        return schedule_hold_positions(
            mark_dates, mark_ns, trig_ns, trig_sides, HOLD_SESSIONS, leg_name="ZN"
        )

    return signal


def _vrpzn_h1(w: Window) -> pd.DataFrame:
    zn = _zn_marks_full(w).sort_values("session_date", kind="stable").reset_index(drop=True)
    log_ret = pd.Series(
        np.log(zn["mark_px"].to_numpy(dtype=float) / zn["prev_px"].to_numpy(dtype=float)),
        index=zn.index,
    )
    rv_ann = log_ret.rolling(RV_WINDOW_SESSIONS, min_periods=RV_WINDOW_SESSIONS).std(
        ddof=1
    ) * math.sqrt(TRADING_DAYS_PER_YEAR)
    zn_rv = pd.DataFrame(
        {
            "trade_date": zn["session_date"],
            "zn_available_at": zn["available_at"],
            "rv_ann": rv_ann,
        }
    )
    iv = _load_option_iv_cm30(w.end)
    merged = iv.merge(zn_rv, on="trade_date", how="inner")
    merged = merged.dropna(subset=["atm_iv_ann", "rv_ann"]).copy()
    merged["vrp"] = merged["atm_iv_ann"].astype(float) - merged["rv_ann"].astype(float)
    merged["decision_at"] = pd.to_datetime(
        np.maximum(_to_utc_ns(merged["available_at"]), _to_utc_ns(merged["zn_available_at"])),
        unit="ns",
        utc=True,
    )
    trig_ns, trig_sides, _ = weekly_zscore_triggers(
        merged,
        date_col="trade_date",
        value_col="vrp",
        avail_col="decision_at",
        z_window=Z_WINDOW_WEEKS,
        threshold=1.0,
    )
    mark_dates = list(zn["session_date"])
    mark_ns = _to_utc_ns(zn["available_at"])
    return schedule_hold_positions(
        mark_dates, mark_ns, trig_ns, trig_sides, HOLD_SESSIONS, leg_name="ZN"
    )


def _vrpzn_s1(w: Window) -> pd.DataFrame:
    zn = _zn_marks_full(w).sort_values("session_date", kind="stable").reset_index(drop=True)
    iv = _load_option_iv_cm30(w.end).dropna(subset=["near_atm_iv_ann", "far_atm_iv_ann"]).copy()
    iv["term_nf"] = iv["near_atm_iv_ann"].astype(float) - iv["far_atm_iv_ann"].astype(float)
    trig_ns, trig_sides, _ = weekly_zscore_triggers(
        iv,
        date_col="trade_date",
        value_col="term_nf",
        avail_col="available_at",
        z_window=Z_WINDOW_WEEKS,
        threshold=1.0,
    )
    mark_dates = list(zn["session_date"])
    mark_ns = _to_utc_ns(zn["available_at"])
    return schedule_hold_positions(
        mark_dates, mark_ns, trig_ns, trig_sides, HOLD_SESSIONS, leg_name="ZN"
    )


def _make_pcr(threshold: float) -> Callable[[Window], pd.DataFrame]:
    def signal(w: Window) -> pd.DataFrame:
        zn = _zn_marks_full(w).sort_values("session_date", kind="stable").reset_index(drop=True)
        oi = _load_option_oi_pcr(w.end)
        trig_ns, trig_sides, _ = weekly_zscore_triggers(
            oi,
            date_col="trade_date",
            value_col="pcr",
            avail_col="available_at",
            z_window=Z_WINDOW_WEEKS,
            threshold=threshold,
        )
        mark_dates = list(zn["session_date"])
        mark_ns = _to_utc_ns(zn["available_at"])
        return schedule_hold_positions(
            mark_dates, mark_ns, trig_ns, trig_sides, HOLD_SESSIONS, leg_name="ZN"
        )

    return signal


def build_variants() -> list[VariantSpec]:
    """Return the eight pre-registered variants (H1 + S1 for each of M15-M18)."""
    zt_zn = {"ZT": treasury("ZT"), "ZN": treasury("ZN")}
    zn_only = {"ZN": treasury("ZN")}
    return [
        VariantSpec(
            card_code="M15",
            card_name="SLOPEMOM-1",
            card_id="SLOPEMOM-1/H1/lb63",
            role="H1",
            legs=zt_zn,
            builder=_make_slopemom(63),
            description=(
                "Sign of 63-session GSW 2s10s zero-yield slope change, ZT/ZN DV01-neutral, "
                "rebalance every 21 sessions."
            ),
        ),
        VariantSpec(
            card_code="M15",
            card_name="SLOPEMOM-1",
            card_id="SLOPEMOM-1/S1/lb126",
            role="S1",
            legs=zt_zn,
            builder=_make_slopemom(126),
            description=(
                "Secondary: 126-session GSW 2s10s zero-yield slope change, "
                "rebalance every 21 sessions."
            ),
        ),
        VariantSpec(
            card_code="M16",
            card_name="CONVX-1",
            card_id="CONVX-1/H1/chg15bp",
            role="H1",
            legs=zn_only,
            builder=_make_convx(-15.0),
            description=(
                "GSW 10y zero yield at 252-session low and 10-session change < -15 bp "
                "-> ZN long 5 sessions."
            ),
        ),
        VariantSpec(
            card_code="M16",
            card_name="CONVX-1",
            card_id="CONVX-1/S1/chg10bp",
            role="S1",
            legs=zn_only,
            builder=_make_convx(-10.0),
            description=(
                "Secondary: GSW 10y zero yield at 252-session low and 10-session change < -10 bp "
                "-> ZN long 5 sessions."
            ),
        ),
        VariantSpec(
            card_code="M17",
            card_name="VRPZN-1",
            card_id="VRPZN-1/H1/vrp30",
            role="H1",
            legs=zn_only,
            builder=_vrpzn_h1,
            description=(
                "Weekly 30d CM ATM IV minus 21-session ZN realised vol, "
                "156-week z-score >= +1 long / <= -1 short ZN 5 sessions."
            ),
        ),
        VariantSpec(
            card_code="M17",
            card_name="VRPZN-1",
            card_id="VRPZN-1/S1/term_nf",
            role="S1",
            legs=zn_only,
            builder=_vrpzn_s1,
            description=(
                "Secondary: weekly near minus far ATM IV term structure (CM30 brackets), "
                "156-week z-score +-1 -> ZN 5 sessions."
            ),
        ),
        VariantSpec(
            card_code="M18",
            card_name="PCR-1",
            card_id="PCR-1/H1/z15",
            role="H1",
            legs=zn_only,
            builder=_make_pcr(1.5),
            description=(
                "Weekly OZN front-two-expiry put/call OI ratio, "
                "156-week z-score >= +1.5 long / <= -1.5 short ZN 5 sessions."
            ),
        ),
        VariantSpec(
            card_code="M18",
            card_name="PCR-1",
            card_id="PCR-1/S1/z10",
            role="S1",
            legs=zn_only,
            builder=_make_pcr(1.0),
            description=(
                "Secondary: weekly OZN front-two-expiry put/call OI ratio, "
                "156-week z-score +-1.0 -> ZN 5 sessions."
            ),
        ),
    ]


# ------------------------------------------------------------------ execution & reporting


def _data_diagnostics() -> dict[str, Any]:
    """Aggregate, non-price coverage diagnostics through 2022-12-31 (no holdout read)."""
    val_end = date(2022, 12, 31)
    gsw = _load_gsw_upto(val_end)
    gsw_2010 = gsw.loc[gsw["date"].dt.date >= START_DATE]
    iv = _load_option_iv_cm30(val_end)
    iv_valid = iv.dropna(subset=["atm_iv_ann", "near_atm_iv_ann", "far_atm_iv_ann"])
    iv_weeks = select_iso_week_last(iv_valid, "trade_date")
    oi = _load_option_oi_pcr(val_end)
    oi_weeks = select_iso_week_last(oi, "trade_date")
    zt_zn_days, _ = _zt_zn_calendar_marks(
        Window(sample="validation", start=date(2019, 1, 1), end=val_end)
    )
    zn_dev = marks.treasury_marks(
        ["ZN"], start=START_DATE, end=date(2018, 12, 31), sample="development"
    )
    zn_val = marks.treasury_marks(["ZN"], start=date(2019, 1, 1), end=val_end, sample="validation")
    return {
        "holdout_sealed_from": HOLDOUT_START.isoformat(),
        "gsw_valid_rows_2010_2022": len(gsw_2010),
        "gsw_first_date": gsw["date"].min().date().isoformat(),
        "gsw_last_date": gsw["date"].max().date().isoformat(),
        "zn_dev_marked_sessions": len(zn_dev),
        "zn_val_marked_sessions": len(zn_val),
        "zt_zn_common_sessions_2010_2022": len(zt_zn_days),
        "option_iv_cm30_valid_days_2010_2022": len(iv_valid),
        "option_iv_cm30_missing_days_2010_2022": int(len(iv) - len(iv_valid)),
        "option_iv_cm30_iso_weeks_2010_2022": len(iv_weeks),
        "option_oi_ozn_front2_valid_days_2010_2022": len(oi),
        "option_oi_ozn_front2_iso_weeks_2010_2022": len(oi_weeks),
    }


def _plot_cumulative_net(h1_results: Mapping[str, CardResult], out_path: Path) -> None:
    """Plot aggregate cumulative daily net P&L (yield bp) for H1 of M15-M18 (no prices)."""
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    colors = {
        "M15 SLOPEMOM-1": "#1f77b4",
        "M16 CONVX-1": "#d62728",
        "M17 VRPZN-1": "#2ca02c",
        "M18 PCR-1": "#9467bd",
    }
    for label, res in h1_results.items():
        s_dev = res.dev.simulation.daily["net_bp"]
        s_val = res.val.simulation.daily["net_bp"]
        combined = pd.concat([s_dev, s_val])
        cum = combined.cumsum()
        dates = pd.to_datetime(list(cum.index))
        ax.plot(dates, cum.to_numpy(dtype=float), label=label, linewidth=1.6, color=colors[label])
    ax.axvline(
        float(date(2019, 1, 1).toordinal() - date(1970, 1, 1).toordinal()),
        color="#444444",
        linestyle="--",
        linewidth=1.1,
        label="Val start (2019-01-01)",
    )
    ax.axhline(0.0, color="#888888", linestyle=":", linewidth=0.9)
    ax.set_title(
        "Batch 16 M15-M18 H1 Cumulative Net P&L (Development 2010-2018 & Validation 2019-2022)"
    )
    ax.set_xlabel("Session Date")
    ax.set_ylabel("Cumulative Net P&L (yield bp per USD 3k DV01 unit)")
    ax.legend(loc="best", frameon=True)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _plot_annual_sharpe_summary(h1_results: Mapping[str, CardResult], out_path: Path) -> None:
    """Plot development vs validation annualized net Sharpe for H1 of M15-M18."""
    labels = list(h1_results.keys())
    dev_sh = [
        res.dev.verdict.sharpe_annual if math.isfinite(res.dev.verdict.sharpe_annual) else 0.0
        for res in h1_results.values()
    ]
    val_sh = [
        res.val.verdict.sharpe_annual if math.isfinite(res.val.verdict.sharpe_annual) else 0.0
        for res in h1_results.values()
    ]
    x = np.arange(len(labels))
    width = 0.36
    fig, ax = plt.subplots(figsize=(9.0, 4.6))
    ax.bar(x - width / 2, dev_sh, width, label="Development (2010-2018)", color="#2b6cb0")
    ax.bar(x + width / 2, val_sh, width, label="Validation (2019-2022)", color="#dd6b20")
    ax.axhline(0.0, color="#444444", linewidth=0.9)
    ax.set_xticks(x, labels)
    ax.set_ylabel("Annualized Net Sharpe Ratio")
    ax.set_title("Batch 16 M15-M18 H1 Net Sharpe: Development vs Validation")
    ax.legend(loc="best", frameon=True)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _holm_card_summary(sec_results: Sequence[CardResult]) -> dict[str, dict[str, Any]]:
    """Compute Holm-Bonferroni adjusted p-values for a card's secondary family."""
    out: dict[str, dict[str, Any]] = {}
    for sample_name in ("development", "validation"):
        raw_two: list[float] = []
        raw_one: list[float] = []
        for res in sec_results:
            t_val = res.results[sample_name].verdict.nw_t_net
            p2, p1 = normal_p_values(t_val)
            raw_two.append(p2)
            raw_one.append(p1)
        adj_two = holm_adjust(raw_two)
        adj_one = holm_adjust(raw_one)
        for res, r2, r1, h2, h1 in zip(
            sec_results, raw_two, raw_one, adj_two, adj_one, strict=True
        ):
            card_entry = out.setdefault(res.card_id, {})
            card_entry[sample_name] = {
                "nw_t_net": None
                if not math.isfinite(res.results[sample_name].verdict.nw_t_net)
                else float(res.results[sample_name].verdict.nw_t_net),
                "raw_p_two_sided": None if not math.isfinite(r2) else float(r2),
                "raw_p_one_sided": None if not math.isfinite(r1) else float(r1),
                "holm_p_two_sided": None if not math.isfinite(h2) else float(h2),
                "holm_p_one_sided": None if not math.isfinite(h1) else float(h1),
                "holm_pass_05_two_sided": bool(math.isfinite(h2) and h2 <= 0.05),
                "family_size": len(sec_results),
            }
    return out


def run_all(*, write_outputs: bool = True) -> dict[str, Any]:
    """Run all four batch-16 sleeve cards (M15-M18), compute Holm, and write artifacts."""
    variants = build_variants()
    card_results: dict[str, CardResult] = {}
    all_trial_rows: list[dict[str, Any]] = []
    h1_results: dict[str, CardResult] = {}

    for spec in variants:
        res = run_card(
            spec.builder,
            spec.legs,
            spec.card_id,
            samples=("development", "validation"),
            run_id=RUN_ID,
        )
        card_results[spec.card_id] = res
        all_trial_rows.extend(
            res.trial_rows(note=f"{spec.card_code} {spec.role}: {spec.description}")
        )
        if spec.role == "H1":
            h1_results[f"{spec.card_code} {spec.card_name}"] = res

    cards_json: dict[str, Any] = {}
    for code in ("M15", "M16", "M17", "M18"):
        group = [v for v in variants if v.card_code == code]
        h1_spec = next(v for v in group if v.role == "H1")
        sec_specs = [v for v in group if v.role != "H1"]
        h1_res = card_results[h1_spec.card_id]
        sec_res = [card_results[v.card_id] for v in sec_specs]
        holm = _holm_card_summary(sec_res)

        for s_res in sec_res:
            for sample_name in ("development", "validation"):
                h_info = holm[s_res.card_id][sample_name]
                n_obs = s_res.results[sample_name].verdict.sessions
                cost_id = s_res.results[sample_name].verdict.cost_id
                all_trial_rows.extend(
                    {
                        "candidate_id": s_res.card_id,
                        "run_id": RUN_ID,
                        "sample": sample_name,
                        "metric": metric_name,
                        "value": h_info[metric_name],
                        "unit": "p",
                        "n_obs": int(n_obs),
                        "cost_id": cost_id,
                        "code": s_res.code,
                        "status": "ok",
                        "note": f"Holm within {code} secondary family (m={len(sec_res)})",
                    }
                    for metric_name in ("holm_p_two_sided", "holm_p_one_sided")
                )

        cards_json[f"{code}_{h1_spec.card_name}"] = {
            "card_code": code,
            "card_name": h1_spec.card_name,
            "h1_id": h1_spec.card_id,
            "l0_passed": h1_res.l0_passed,
            "book_candidate": None if h1_res.admission is None else h1_res.admission.book_candidate,
            "h1": {
                "description": h1_spec.description,
                **h1_res.to_json(),
            },
            "secondaries": [
                {
                    "description": s_spec.description,
                    **card_results[s_spec.card_id].to_json(),
                    "holm": holm[s_spec.card_id],
                }
                for s_spec in sec_specs
            ],
        }

    payload: dict[str, Any] = {
        "batch": "batch_2026-12-07_b16_sleeves",
        "run_id": RUN_ID,
        "screener": "antigravity",
        "cards_screened": ["M15 SLOPEMOM-1", "M16 CONVX-1", "M17 VRPZN-1", "M18 PCR-1"],
        "diagnostics": _data_diagnostics(),
        "cards": cards_json,
    }

    if write_outputs:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "results.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
        (OUT_DIR / "trials.jsonl").write_text(dumps_rows(all_trial_rows), encoding="utf-8")
        _plot_cumulative_net(h1_results, OUT_DIR / "fig1_cumulative_net_bp.png")
        _plot_annual_sharpe_summary(h1_results, OUT_DIR / "fig2_dev_vs_val_sharpe.png")

    return payload


if __name__ == "__main__":
    run_all(write_outputs=True)
