# ruff: noqa: PLR0912, PLR0915
"""L0 batch 50 screen L (Claude): TVRP-1, the Treasury variance risk premium as a weekly predictor.

Binding card: ``research/signals/L0/batch_2026-12-10_b50_advisers2.md`` (TVRP-1) with its common
rules and those of ``batch_2026-12-08_b31_clocks.md``. Readers, 15:00 marks, ledger, statistics and
the CLOCKWF-1 book are copied from screen H of batch 49b (``claude/b49h/run_b49h.py``) so the frozen
post-pass read depends on this file alone; implied vol, realised variance, HAR and VRP are new. The
numbered rulings are in ``REPORT.md`` (written before any return was computed). Run from the
worktree root::

    uv run --locked python research/signals/L0/claude/b50l/run_b50l.py

The default run reads nothing dated 2025-01-01 or later (partitions after 2024 are never opened;
every reader filters on the session date and ``guard`` raises on a later row). The card's single
post-pass read (``--post-pass-read``) is refused unless the sealed results record a pass of H1 and
no post-pass file exists yet. Writes ``results.json`` and ``trials.jsonl`` next to this file:
aggregates only, no price level, no cost parameter. Options are inputs only: no option position.
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.units import spec as futures_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type MarkMap = Mapping[tuple[date, int], float]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
CARD: Final = "TVRP-1"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
TAG: Final = "b50l"
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
DATA_START: Final = date(2010, 6, 7)
TRADE_START: Final = date(2012, 1, 1)
FIRST_FIT_YEAR: Final = 2012
HISTORY_START: Final = date(2011, 1, 1)  # VRP needed as z history from here (ruling 7)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2012, 1, 1), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END),
    "postpass_2025": (date(2025, 1, 1), date(2025, 12, 31)),
    "postpass_2026": (date(2026, 1, 1), POSTPASS_END),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2012-14": (2012, 2014),
    "2015-16": (2015, 2016),
    "2017-18": (2017, 2018),
}
UNIT_K: Final = 3.0  # USD thousands of DV01 per unit of position
FEE_USD_SIDE: Final = 1.25
MARK_HOUR: Final = 14
# realised variance (ruling 4)
RV_START_MIN: Final = 8 * 60 + 20  # 08:20 New York, minutes of the day
RV_REF_MIN: Final = 8 * 60  # reference bars start 08:00-08:19
RV_END_MIN: Final = 15 * 60  # bars starting before 15:00
RV_STEP: Final = 5
RV_N: Final = (RV_END_MIN - RV_START_MIN) // RV_STEP  # 80 intervals
RV_MIN_SPAN: Final = 40
# HAR (ruling 5)
HAR_W: Final = 5
HAR_M: Final = 22
HAR_H: Final = 22
HAR_MIN_W: Final = 4
HAR_MIN_M: Final = 18
HAR_MIN_H: Final = 18
ANNUAL: Final = 252.0
# implied vol and z (rulings 6-7)
IV_TARGET_DAYS: Final = 30.0
IV_MAX_AGE_DAYS: Final = 7
Z_LOOKBACK: Final = 252
Z_MIN: Final = 200
Z_CLIP: Final = 2.0
S1_THRESHOLD: Final = 1.0
# gates
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
VAL_YEARS: Final = 4.0
CW_YEARS: Final = tuple(range(2019, 2025))
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
LOADED: dict[str, str] = {}  # input -> latest date loaded (seal record)


# ------------------------------------------------------------------ configuration and seal


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was asked for without a recorded pass (or a second time)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Last readable date, reported windows and output file of one run."""

    data_end: date
    windows: Mapping[str, tuple[date, date]]
    post_pass: bool
    out_name: str


def make_config(*, post_pass: bool = False) -> RunConfig:
    """The default (sealed) run, or the card's single post-pass read when asked for."""
    if post_pass:
        return RunConfig(
            data_end=POSTPASS_END,
            windows=POSTPASS_WINDOWS,
            post_pass=True,
            out_name="results_postpass.json",
        )
    return RunConfig(data_end=SEAL_END, windows=WINDOWS, post_pass=False, out_name="results.json")


def check_post_pass_allowed(sealed: Path, out: Path) -> None:
    """Refuse the post-pass read unless the sealed run recorded an H1 pass and it was never run.

    A pass = H1 L0 pass and book candidate (batch 16 admission with the CLOCKWF-1 correlation, and
    recent net > 0) in this build. Agreement with the other build is checked by Claude by hand.
    """
    if out.exists():
        msg = f"{out.name} exists: the post-pass read is single"
        raise PostPassRefusedError(msg)
    if not sealed.exists():
        msg = f"{sealed.name} missing: run the sealed screen first"
        raise PostPassRefusedError(msg)
    res = json.loads(sealed.read_text())
    h1 = res.get(CARD, {}).get("arms", {}).get("H1", {})
    ok = bool(h1.get("l0", {}).get("pass")) and bool(h1.get("book", {}).get("book_candidate"))
    if not ok:
        msg = "the sealed screen records no H1 pass: the post-pass read is refused"
        raise PostPassRefusedError(msg)


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


def bar_files(root: str, end: date) -> list[str]:
    """1-minute partition files of a root for years up to ``end.year`` (later never opened)."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    out = [
        str(p)
        for y in range(DATA_START.year, end.year + 1)
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    if not out:
        msg = f"no 1-minute bars for {root}"
        raise FileNotFoundError(msg)
    return out


def iv_files(end: date) -> list[str]:
    """Constant-maturity IV partitions for years up to ``end.year`` (later never opened)."""
    base = DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity"
    out = [
        str(p)
        for y in range(DATA_START.year, end.year + 1)
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    if not out:
        msg = "no zn_option_iv constant_maturity partitions"
        raise FileNotFoundError(msg)
    return out


def mark_time_utc(day: date) -> pd.Timestamp:
    """15:00 New York on ``day`` as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(15, 0), tzinfo=NY)).tz_convert("UTC")


# ------------------------------------------------------------------ readers (from b49h)

_MARK_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = $hour
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_FIRST_SQL: Final = """
SELECT session_date, instrument_id, arg_min(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = 15
    AND minute(timezone('America/New_York', ts_event)) < 15
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_RV_SQL: Final = """
WITH b AS (
    SELECT session_date, instrument_id, ts_event, close,
        hour(timezone('America/New_York', ts_event)) * 60
            + minute(timezone('America/New_York', ts_event)) AS mod
    FROM read_parquet($files)
    WHERE session_date BETWEEN $d0 AND $d1
        AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
)
SELECT session_date, instrument_id,
    CASE WHEN mod < $start THEN -1 ELSE CAST(floor((mod - $start) / $step) AS INTEGER) END AS k,
    arg_max(close, ts_event) AS px
FROM b
WHERE mod >= $ref AND mod < $stop
GROUP BY ALL
"""

_IV_SQL: Final = """
SELECT CAST(trade_date AS DATE) AS trade_date, available_at, atm_iv_ann, cross_underlying
FROM read_parquet($files, hive_partitioning = false)
WHERE target_days = $target AND CAST(trade_date AS DATE) <= $d1
    AND CAST(timezone('America/New_York', available_at) AS DATE) <= $d1
ORDER BY available_at, trade_date
"""


def _dates(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.date


def _read_prices(
    sql: str, root: str, end: date, params: Mapping[str, Any]
) -> dict[tuple[date, int], float]:
    with connect_utc() as con:
        df = con.execute(
            sql, {"files": bar_files(root, end), "d0": DATA_START, "d1": end, **params}
        ).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(df["session_date"], df["instrument_id"], df["px"], strict=True)
    }


def read_marks(root: str, end: date) -> dict[tuple[date, int], float]:
    """15:00 marks: close of the last bar starting 14:00-14:59 New York (ruling 3)."""
    return _read_prices(_MARK_SQL, root, end, {"hour": MARK_HOUR})


def read_first_after_mark(root: str, end: date) -> dict[tuple[date, int], float]:
    """Close of each contract's first bar starting 15:00-15:14 New York (ruling 9)."""
    return _read_prices(_FIRST_SQL, root, end, {})


def read_fronts(roots: Sequence[str], end: date) -> dict[tuple[str, date], int]:
    """(root, session) -> front instrument id from ``rolls_volume`` (ruling 3)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"].isin(list(roots)) & r["front_id"].notna()]
    r = r.assign(session_date=_dates(r["session_date"]))
    r = r.loc[r["session_date"] <= end]
    guard("rolls_volume", r["session_date"], end)
    return {
        (str(a), d): int(f)
        for a, d, f in zip(r["root"], r["session_date"], r["front_id"], strict=True)
    }


def dv01_table(roots: Sequence[str], days: Sequence[date], end: date) -> dict[str, FloatArray]:
    """GSW ``dv01_bp`` per root and session (curve rows cut at ``end``; ruling 3)."""
    curve = load_gsw_curve()
    curve = curve.loc[curve["date"].dt.date <= end].reset_index(drop=True)
    guard("gsw_curve", curve["date"].dt.date, end)
    return {
        r: futures_dv01_bp_series(r, list(days), curve=curve).to_numpy(dtype=float) for r in roots
    }


def read_rv_buckets(end: date) -> pd.DataFrame:
    """ZN 5-minute bucket closes 08:00-15:00 New York per (session, contract, k) (ruling 4).

    ``k`` = -1 for the reference bucket (bars starting 08:00-08:19), else 0..79 for the interval
    starting 08:20 + 5k. ``px`` = close of the last 1-minute bar starting in the bucket.
    """
    params = {
        "files": bar_files("ZN", end),
        "d0": DATA_START,
        "d1": end,
        "start": RV_START_MIN,
        "step": RV_STEP,
        "ref": RV_REF_MIN,
        "stop": RV_END_MIN,
    }
    with connect_utc() as con:
        df = con.execute(_RV_SQL, params).df()
    df["session_date"] = _dates(df["session_date"])
    guard("bars:ZN:rv", df["session_date"], end)
    return df


def read_iv(end: date) -> pd.DataFrame:
    """30-day constant-maturity ZN ATM IV rows dated (trade and availability) up to ``end``."""
    with connect_utc() as con:
        df = con.execute(
            _IV_SQL, {"files": iv_files(end), "target": IV_TARGET_DAYS, "d1": end}
        ).df()
    df["trade_date"] = _dates(df["trade_date"])
    df["available_at"] = pd.to_datetime(df["available_at"], utc=True)
    guard("zn_option_iv:trade_date", df["trade_date"], end)
    guard("zn_option_iv:available_at", df["available_at"].dt.tz_convert(NY).dt.date, end)
    return df.reset_index(drop=True)


# ------------------------------------------------------------------ calendar


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Sessions (dates with a ZN front 15:00 mark) and ISO-week flags (ruling 2)."""

    days: list[date]
    pos: dict[date, int]
    week_key: IntArray  # ISO year * 100 + ISO week
    week_end: BoolArray  # last session of its ISO week


def make_calendar(days: Sequence[date]) -> Calendar:
    """Calendar of sorted unique sessions with week-end flags."""
    ds = sorted(set(days))
    key = np.array([d.isocalendar()[0] * 100 + d.isocalendar()[1] for d in ds], dtype=np.int64)
    week_end = np.ones(len(ds), dtype=bool)
    if len(ds) > 1:
        week_end[:-1] = key[:-1] != key[1:]
    return Calendar(days=ds, pos={d: i for i, d in enumerate(ds)}, week_key=key, week_end=week_end)


# ------------------------------------------------------------------ realised variance and HAR


def rv_from_closes(closes: FloatArray, n: int = RV_N, min_span: int = RV_MIN_SPAN) -> float:
    """Daily realised variance from bucket closes (ruling 4; pure).

    Args:
        closes: length ``n + 1``; index 0 = reference price (08:20), index j = close of interval
            j - 1; NaN = no bar in the bucket.
        n: intervals in a full session (80).
        min_span: fewest spanned intervals for a usable RV.

    Returns:
        Sum of squared log returns of the carried price path, scaled by ``n / spanned`` when the
        session spans fewer than ``n`` intervals; NaN when the rules of ruling 4 fail.
    """
    c = np.asarray(closes, dtype=float)
    if len(c) != n + 1:
        msg = f"expected {n + 1} closes, got {len(c)}"
        raise ValueError(msg)
    if not np.isfinite(c[0]):
        return math.nan
    have = np.flatnonzero(np.isfinite(c[1:]))
    if len(have) == 0:
        return math.nan
    span = int(have[-1]) + 1
    if span < min_span or len(have) < span / 2:
        return math.nan
    path = pd.Series(c[: span + 1]).ffill().to_numpy(dtype=float)
    lr = np.diff(np.log(path))
    return float(lr @ lr) * n / span


def daily_rv(
    buckets: pd.DataFrame, fronts: Mapping[tuple[str, date], int], cal: Calendar
) -> FloatArray:
    """RV of every calendar session from the front contract's buckets (ruling 4)."""
    out = np.full(len(cal.days), np.nan)
    b = buckets.loc[buckets["session_date"].isin(set(cal.days))]
    front = np.array([fronts.get(("ZN", d), -1) for d in b["session_date"]], dtype=np.int64)
    b = b.loc[b["instrument_id"].to_numpy(dtype=np.int64) == front]
    for d, g in b.groupby("session_date", sort=False):
        arr = np.full(RV_N + 1, np.nan)
        k = g["k"].to_numpy(dtype=np.int64) + 1
        ok = (k >= 0) & (k <= RV_N)
        arr[k[ok]] = g["px"].to_numpy(dtype=float)[ok]
        out[cal.pos[d]] = rv_from_closes(arr)
    return out


def _rolling_mean(x: FloatArray, n: int, min_n: int) -> FloatArray:
    return pd.Series(x).rolling(n, min_periods=min_n).mean().to_numpy(dtype=float)


def har_features(rv: FloatArray) -> FloatArray:
    """(n, 3) HAR features at t from RV_{<=t}: daily, 5-session and 22-session means (causal)."""
    x = np.asarray(rv, dtype=float)
    d = x.copy()
    w = _rolling_mean(x, HAR_W, HAR_MIN_W)
    m = _rolling_mean(x, HAR_M, HAR_MIN_M)
    f = np.column_stack([d, w, m])
    f[~np.isfinite(x)] = np.nan
    return f


def har_target(rv: FloatArray) -> FloatArray:
    """y_t = mean of RV_{t+1..t+22} (at least 18 present); NaN near the end."""
    x = pd.Series(np.asarray(rv, dtype=float))
    # rolling at j = mean of RV_{j-21..j}; at j = t + 22 that is RV_{t+1..t+22}
    fwd = x.rolling(HAR_H, min_periods=HAR_MIN_H).mean().shift(-HAR_H)
    return fwd.to_numpy(dtype=float)


def target_end_dates(days: Sequence[date]) -> list[date | None]:
    """Session of the last target RV of each row (t + 22), None when beyond the calendar."""
    n = len(days)
    return [days[i + HAR_H] if i + HAR_H < n else None for i in range(n)]


@dataclass(frozen=True, slots=True, kw_only=True)
class HarFit:
    """OLS coefficients (const, daily, weekly, monthly) of one January fit."""

    year: int
    coef: FloatArray
    n_train: int
    r2: float
    last_target: date


def fit_har(feats: FloatArray, y: FloatArray, days: Sequence[date], year: int) -> HarFit:
    """The January fit of ``year``: rows from ``DATA_START`` whose target ends before ``year``."""
    ends = target_end_dates(days)
    cut = date(year, 1, 1)
    train = np.array(
        [days[i] >= DATA_START and e is not None and e < cut for i, e in enumerate(ends)],
        dtype=bool,
    )
    train &= np.isfinite(feats).all(axis=1) & np.isfinite(y)
    if train.sum() < 100:
        msg = f"HAR fit {year}: only {int(train.sum())} training rows"
        raise ValueError(msg)
    xm = np.column_stack([np.ones(int(train.sum())), feats[train]])
    coef, *_ = np.linalg.lstsq(xm, y[train], rcond=None)
    resid = y[train] - xm @ coef
    r2 = 1.0 - float(resid @ resid) / float(((y[train] - y[train].mean()) ** 2).sum())
    last = max(e for e, t in zip(ends, train, strict=True) if t and e is not None)
    return HarFit(year=year, coef=coef, n_train=int(train.sum()), r2=r2, last_target=last)


def har_forecast_ann(
    rv: FloatArray, days: Sequence[date], end: date
) -> tuple[FloatArray, dict[int, HarFit]]:
    """Annualised HAR forecast of the next 22 sessions' variance at each session (rulings 5, 7).

    Sessions in year Y >= 2012 use the January fit of Y; sessions from ``HISTORY_START`` to 2011
    use the 2012 fit (z history only); earlier sessions are NaN.
    """
    feats, y = har_features(rv), har_target(rv)
    fits = {yr: fit_har(feats, y, days, yr) for yr in range(FIRST_FIT_YEAR, end.year + 1)}
    out = np.full(len(days), np.nan)
    for i, d in enumerate(days):
        if d < HISTORY_START:
            continue
        f = fits[max(d.year, FIRST_FIT_YEAR)]
        if np.isfinite(feats[i]).all():
            out[i] = ANNUAL * float(f.coef[0] + feats[i] @ f.coef[1:])
    return out, fits


# ------------------------------------------------------------------ implied vol, VRP and z


def iv_at_sessions(iv: pd.DataFrame, days: Sequence[date]) -> tuple[FloatArray, dict[str, int]]:
    """30-day IV known at each session's 15:00 mark (ruling 6; pure).

    Uses the latest valuation with ``available_at`` <= 15:00 New York of the session; if its IV is
    missing, the latest earlier finite one whose trade date is at most 7 days before the session.
    """
    rows = iv.sort_values(["available_at", "trade_date"], kind="stable").reset_index(drop=True)
    avail = (
        pd.to_datetime(rows["available_at"], utc=True)
        .dt.tz_localize(None)
        .to_numpy(dtype="datetime64[ns]")
    )
    vals = rows["atm_iv_ann"].to_numpy(dtype=float)
    tdate = list(rows["trade_date"])
    out = np.full(len(days), np.nan)
    counts = {"latest": 0, "fallback": 0, "missing": 0}
    for i, d in enumerate(days):
        cutoff = np.datetime64(mark_time_utc(d).tz_convert(None).as_unit("ns").to_datetime64())
        j = int(np.searchsorted(avail, cutoff, side="right")) - 1
        if j < 0:
            counts["missing"] += 1
            continue
        if np.isfinite(vals[j]):
            out[i] = vals[j]
            counts["latest"] += 1
            continue
        k = j - 1
        while k >= 0 and not np.isfinite(vals[k]):
            k -= 1
        if k >= 0 and (d - tdate[k]).days <= IV_MAX_AGE_DAYS:
            out[i] = vals[k]
            counts["fallback"] += 1
        else:
            counts["missing"] += 1
    return out, counts


def rolling_z(x: FloatArray, n: int = Z_LOOKBACK, min_n: int = Z_MIN) -> FloatArray:
    """(x_t - mean(x_{t-n..t-1})) / sd(x_{t-n..t-1}) with at least ``min_n`` present (ruling 7)."""
    v = np.asarray(x, dtype=float)
    out = np.full(len(v), np.nan)
    for t in range(1, len(v)):
        prev = v[max(0, t - n) : t]
        prev = prev[np.isfinite(prev)]
        if len(prev) < min_n or not np.isfinite(v[t]):
            continue
        sd = float(prev.std(ddof=1))
        if sd > 0:
            out[t] = (v[t] - float(prev.mean())) / sd
    return out


# ------------------------------------------------------------------ positions (ruling 8)


def weekly_hold(
    target: FloatArray, week_end: BoolArray, days: Sequence[date], start: date = TRADE_START
) -> FloatArray:
    """Hold the target decided at each week-end session (from ``start``) until the next one."""
    out = np.zeros(len(target))
    cur = 0.0
    for i, d in enumerate(days):
        if d >= start and week_end[i]:
            v = float(target[i])
            cur = v if np.isfinite(v) else 0.0
        out[i] = cur
    return out


def size_h1(z: FloatArray) -> FloatArray:
    """clip(z, -2, 2) / 2 units (NaN stays NaN)."""
    return np.clip(np.asarray(z, dtype=float), -Z_CLIP, Z_CLIP) / Z_CLIP


def size_s1(z: FloatArray) -> FloatArray:
    """sign(z) when |z| > 1, else 0 (NaN stays NaN)."""
    v = np.asarray(z, dtype=float)
    return np.where(np.isfinite(v), np.where(np.abs(v) > S1_THRESHOLD, np.sign(v), 0.0), np.nan)


def daily_hold(target: FloatArray, days: Sequence[date], start: date = TRADE_START) -> FloatArray:
    """Rebalance to the target every session from ``start`` (S3); missing -> flat."""
    t = np.asarray(target, dtype=float)
    on = np.array([d >= start for d in days], dtype=bool)
    return np.where(on & np.isfinite(t), t, 0.0)


# ------------------------------------------------------------------ ledger (from b49h)


def stress_side_bp(root: str, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, one side, bp of yield per 3k unit (ruling 10)."""
    s = futures_spec(root)
    dv01_usd = dv01_bp * 1e-4 * s.face_usd
    return s.tick * 100.0 / dv01_bp + FEE_USD_SIDE / dv01_usd


@dataclass(slots=True, kw_only=True)
class Ledger:
    """Daily ledger of one arm, indexed by calendar session (booking session; ruling 9)."""

    position: FloatArray  # units held from session i's fill to session i + 1's fill
    gross: FloatArray
    cost: FloatArray
    stress: FloatArray
    turnover: FloatArray  # units of position change booked on session i
    long_gross: FloatArray
    short_gross: FloatArray
    counts: dict[str, int] = field(default_factory=dict)

    def count(self, why: str, k: int = 1) -> None:
        """Count an event of the ledger build."""
        self.counts[why] = self.counts.get(why, 0) + k


def build_ledger(
    x: FloatArray,
    *,
    fronts: Sequence[int | None],
    marks: MarkMap,
    first: MarkMap | None,
    days: Sequence[date],
    dv01_bp: FloatArray,
    order_bp: float,
    stress_side: Sequence[float],
) -> Ledger:
    """Mark a target position path to market, contract by contract (rulings 3, 9, 10).

    ``x[i]`` is decided at session i's 15:00 mark and held to session i + 1. Each change of the
    position in a contract is filled at the first bar after session i's mark (``first``; at the
    mark itself when ``first`` is None, diagnostic D1). The P&L of session i + 1 = x_i (M_{i+1} -
    M_i) on the contract held minus each change times (fill - M_i), in bp per 3k unit at session
    i's dv01, with |change| desk-v1 orders and the one-tick stress booked on session i + 1 too.
    """
    n = len(x)
    led = Ledger(
        position=np.zeros(n),
        gross=np.zeros(n),
        cost=np.zeros(n),
        stress=np.zeros(n),
        turnover=np.zeros(n),
        long_gross=np.zeros(n),
        short_gross=np.zeros(n),
    )
    held_c: int | None = None
    held_x = 0.0
    for i in range(n):
        want = float(x[i]) if np.isfinite(x[i]) else 0.0
        c = fronts[i]
        if i >= n - 1 and want != 0.0:
            led.count("flat_last_session")
            want = 0.0
        if want != 0.0:
            ok = (
                c is not None
                and (days[i], c) in marks
                and (days[i + 1], c) in marks
                and np.isfinite(dv01_bp[i])
            )
            if not ok:
                led.count("flat_no_mark")
                want = 0.0
        if want == 0.0:
            c = held_c if held_c is not None else c
        changes: dict[int, float] = {}
        if held_c is not None and held_x != 0.0 and held_c != c:
            changes[held_c] = -held_x
            led.count("roll")
            held_x = 0.0
        if c is not None:
            d = want - (held_x if held_c == c else 0.0)
            if d != 0.0:
                changes[c] = changes.get(c, 0.0) + d
        if changes:
            last = i >= n - 1
            if last:
                if want != 0.0:
                    msg = "the last session must be flat"
                    raise ValueError(msg)
                led.count("close_on_last_session")
            book = i if last else i + 1  # the last session closes at its own mark (ruling 9)
            dv = float(dv01_bp[i - 1] if last and i > 0 else dv01_bp[i])
            for cc, dlt in changes.items():
                m = marks.get((days[i], cc))
                if m is None:
                    msg = "a changed contract has no mark on its change session"
                    raise ValueError(msg)
                fill = m if first is None or last else first.get((days[i], cc))
                if fill is None:
                    led.count("fill_at_mark_no_first_bar")
                    fill = m
                led.gross[book] -= dlt * (fill - m) * 100.0 / dv
                led.cost[book] += abs(dlt) * order_bp
                led.stress[book] += abs(dlt) * stress_side[i - 1 if last and i > 0 else i]
                led.turnover[book] += abs(dlt)
        if want != 0.0 and c is not None:
            m0, m1 = marks[(days[i], c)], marks[(days[i + 1], c)]
            pnl = want * (m1 - m0) * 100.0 / float(dv01_bp[i])
            led.gross[i + 1] += pnl
            if want > 0:
                led.long_gross[i + 1] += pnl
            else:
                led.short_gross[i + 1] += pnl
            led.count("active_sessions")
        led.position[i] = want
        held_c, held_x = (c, want) if want != 0.0 else (None, 0.0)
    return led


def combine_legs(signal_x: FloatArray, legs: Sequence[Ledger]) -> Ledger:
    """Sum the leg ledgers of a curve trade; position = the signal's per-leg units (S2)."""
    n = len(signal_x)
    out = Ledger(
        position=np.where(
            np.any([np.asarray(leg.position) != 0 for leg in legs], axis=0), signal_x, 0.0
        ),
        gross=np.zeros(n),
        cost=np.zeros(n),
        stress=np.zeros(n),
        turnover=np.zeros(n),
        long_gross=np.zeros(n),
        short_gross=np.zeros(n),
    )
    for leg in legs:
        out.gross += leg.gross
        out.cost += leg.cost
        out.stress += leg.stress
        out.turnover += leg.turnover
        for k, v in leg.counts.items():
            out.count(k, v)
    # long / short split by the sign of the steepener position decided on the previous session
    prev = np.concatenate([[0.0], out.position[:-1]])
    out.long_gross = np.where(prev > 0, out.gross, 0.0)
    out.short_gross = np.where(prev < 0, out.gross, 0.0)
    return out


# ------------------------------------------------------------------ arms


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One TVRP-1 arm: position path and legs ((root, sign) per leg)."""

    name: str
    sizing: str  # "h1" | "s1"
    weekly: bool
    legs: tuple[tuple[str, float], ...]
    latency: bool


ARMS: Final = (
    Arm(name="H1", sizing="h1", weekly=True, legs=(("ZN", 1.0),), latency=True),
    Arm(name="S1", sizing="s1", weekly=True, legs=(("ZN", 1.0),), latency=True),
    Arm(name="S2", sizing="h1", weekly=True, legs=(("ZF", 1.0), ("ZB", -1.0)), latency=True),
    Arm(name="S3", sizing="h1", weekly=False, legs=(("ZN", 1.0),), latency=True),
    Arm(name="D1", sizing="h1", weekly=True, legs=(("ZN", 1.0),), latency=False),
)
SECONDARIES: Final = ("H1", "S1", "S2", "S3")
ROOTS: Final = ("ZN", "ZF", "ZB")


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the arms need, loaded once."""

    cal: Calendar
    fronts: Mapping[tuple[str, date], int]
    marks: Mapping[str, MarkMap]
    first: Mapping[str, MarkMap]
    dv01: Mapping[str, FloatArray]
    order_bp: Mapping[str, float]
    rv: FloatArray
    iv: FloatArray
    iv_counts: Mapping[str, int]
    iv_cross_share: float


def load_inputs(cfg: RunConfig) -> Inputs:
    """Calendar, fronts, marks, first bars after the mark, dv01, desk-v1, RV and IV."""
    end = cfg.data_end
    fronts = read_fronts(ROOTS, end)
    marks = {r: read_marks(r, end) for r in ROOTS}
    cal = make_calendar([d for (d, i) in marks["ZN"] if fronts.get(("ZN", d)) == i])
    desk = desk_cost.load()
    rv = daily_rv(read_rv_buckets(end), fronts, cal)
    ivr = read_iv(end)
    iv, iv_counts = iv_at_sessions(ivr, cal.days)
    return Inputs(
        cal=cal,
        fronts=fronts,
        marks=marks,
        first={r: read_first_after_mark(r, end) for r in ROOTS},
        dv01=dv01_table(ROOTS, cal.days, end),
        order_bp={r: float(desk[r].order_cost_bp(UNIT_K)) for r in ROOTS},
        rv=rv,
        iv=iv,
        iv_counts=iv_counts,
        iv_cross_share=float(ivr["cross_underlying"].astype(float).mean()),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """VRP pipeline outputs on the calendar."""

    forecast_ann: FloatArray
    vrp: FloatArray
    z: FloatArray
    fits: Mapping[int, HarFit]


def make_signal(inp: Inputs, end: date) -> Signal:
    """HAR forecast, VRP and z on the calendar (rulings 5-7)."""
    fc, fits = har_forecast_ann(inp.rv, inp.cal.days, end)
    vrp = inp.iv**2 - fc
    return Signal(forecast_ann=fc, vrp=vrp, z=rolling_z(vrp), fits=fits)


def arm_position(arm: Arm, z: FloatArray, cal: Calendar) -> FloatArray:
    """The arm's per-leg-unit position path (ruling 8)."""
    tgt = size_h1(z) if arm.sizing == "h1" else size_s1(z)
    if arm.weekly:
        return weekly_hold(tgt, cal.week_end, cal.days)
    return daily_hold(tgt, cal.days)


def run_arms(inp: Inputs, sig: Signal) -> dict[str, Ledger]:
    """The ledger of every arm."""
    cal = inp.cal
    out: dict[str, Ledger] = {}
    for arm in ARMS:
        x = arm_position(arm, sig.z, cal)
        legs: list[Ledger] = []
        for root, sgn in arm.legs:
            dv = inp.dv01[root]
            legs.append(
                build_ledger(
                    sgn * x,
                    fronts=[inp.fronts.get((root, d)) for d in cal.days],
                    marks=inp.marks[root],
                    first=inp.first[root] if arm.latency else None,
                    days=cal.days,
                    dv01_bp=dv,
                    order_bp=inp.order_bp[root],
                    stress_side=[
                        stress_side_bp(root, float(v)) if np.isfinite(v) else math.nan for v in dv
                    ],
                )
            )
        out[arm.name] = legs[0] if len(legs) == 1 else combine_legs(x, legs)
    return out


# ------------------------------------------------------------------ IC (ruling 17)


def daily_long_returns(inp: Inputs, root: str = "ZN") -> FloatArray:
    """r[i + 1] = (M_{i+1} - M_i) x 100 / dv01_i of the front of session i (bp per 3k unit)."""
    cal = inp.cal
    out = np.full(len(cal.days), np.nan)
    mk, dv = inp.marks[root], inp.dv01[root]
    for i in range(len(cal.days) - 1):
        c = inp.fronts.get((root, cal.days[i]))
        if c is None:
            continue
        a, b = mk.get((cal.days[i], c)), mk.get((cal.days[i + 1], c))
        if a is not None and b is not None and np.isfinite(dv[i]):
            out[i + 1] = (b - a) * 100.0 / float(dv[i])
    return out


def next_week_returns(r: FloatArray, week_end: BoolArray) -> FloatArray:
    """At each week-end session i: sum of r over (i, next week-end]; NaN if any part missing."""
    n = len(r)
    ends = np.flatnonzero(week_end)
    out = np.full(n, np.nan)
    for a, b in itertools.pairwise(ends):
        seg = r[a + 1 : b + 1]
        if len(seg) and np.isfinite(seg).all():
            out[a] = float(seg.sum())
    return out


def ic_stats(z: FloatArray, fwd: FloatArray, sel: BoolArray) -> dict[str, Any]:
    """Spearman and Pearson IC of z with the next-week return on the selected decisions."""
    ok = sel & np.isfinite(z) & np.isfinite(fwd)
    n = int(ok.sum())
    if n < 10:
        return {"n_weeks": n}
    zs, fs = pd.Series(z[ok]), pd.Series(fwd[ok])
    sp = float(zs.corr(fs, method="spearman"))
    pe = float(zs.corr(fs))

    def tval(c: float) -> float:
        return c * math.sqrt(n - 2) / math.sqrt(max(1.0 - c * c, 1e-12))

    return {
        "n_weeks": n,
        "ic_spearman": r4(sp),
        "t_spearman": r4(tval(sp)),
        "ic_pearson": r4(pe),
        "t_pearson": r4(tval(pe)),
    }


# ------------------------------------------------------------------ statistics (from b49h)


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_se(x: FloatArray) -> float:
    """max(iid SE, NW lag 10 SE, NW lag 21 SE) of the mean (ruling 12)."""
    v = np.asarray(x, dtype=float)
    return max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))


def floored_t(x: FloatArray) -> float:
    """Mean / floored SE."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = floored_se(v)
    return float(v.mean() / se) if se > 0 else math.nan


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series."""
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean()) / sd * math.sqrt(252.0) if sd > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def window_index(cal: Calendar, lo: date, hi: date) -> IntArray:
    """Calendar indices of the sessions in [lo, hi]."""
    return np.array([i for i, d in enumerate(cal.days) if lo <= d <= hi], dtype=np.int64)


def window_stats(led: Ledger, cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only; ruling 11)."""
    idx = window_index(cal, lo, hi)
    n = len(idx)
    if n == 0:
        return {"sessions": 0}
    g, c, s = led.gross[idx], led.cost[idx], led.stress[idx]
    net, net_s = g - c, g - s
    pos = led.position[idx]
    wk = cal.week_key[idx]
    weeks = len(set(wk.tolist()))
    active_weeks = len(set(wk[pos != 0].tolist()))
    turn = float(led.turnover[idx].sum())
    gsum, nsum, csum = float(g.sum()), float(net.sum()), float(c.sum())
    yrs = np.array([cal.days[int(i)].year for i in idx])
    by_year = pd.Series(net).groupby(yrs).sum()
    span_years = ((hi - lo).days + 1) / 365.25
    srt = np.sort(net)
    ex5 = srt[: max(n - BEST_N, 0)]
    se = floored_se(net) if n > 2 else math.nan
    return {
        "sessions": n,
        "weeks": weeks,
        "active_weeks": active_weeks,
        "active_days": int((pos != 0).sum()),
        "mean_abs_position": r4(float(np.abs(pos).mean())),
        "share_at_clip": r4(float((np.abs(pos) >= 1.0).mean())),
        "turnover": r4(turn),
        "turnover_per_year": r4(turn / span_years),
        "gross_per_week": r4(gsum / weeks),
        "net_per_week": r4(nsum / weeks),
        "net_stress_per_week": r4(float(net_s.sum()) / weeks),
        "gross_per_day": r4(float(g.mean())),
        "net_per_day": r4(float(net.mean())),
        "net_stress_per_day": r4(float(net_s.mean())),
        "gross_per_turnover": r4(gsum / turn) if turn > 0 else math.nan,
        "net_per_turnover": r4(nsum / turn) if turn > 0 else math.nan,
        "gross_per_round_trip": r4(2.0 * gsum / turn) if turn > 0 else math.nan,
        "gross_over_rt": r4(gsum / csum) if csum > 0 else math.nan,
        "gross_total": r4(gsum),
        "net_total": r4(nsum),
        "t_floored": r4(floored_t(net)),
        "t_floored_gross": r4(floored_t(g)),
        "t_floored_stress": r4(floored_t(net_s)),
        "se_floored": r4(se),
        "sharpe_daily": r4(sharpe(net)),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "max_year_share": r4(float((by_year / nsum).max())) if nsum > 0 else math.nan,
        "long_gross_total": r4(float(led.long_gross[idx].sum())),
        "short_gross_total": r4(float(led.short_gross[idx].sum())),
        "long_days": int((pos > 0).sum()),
        "short_days": int((pos < 0).sum()),
        "by_year": {
            str(y): {"net_total": r4(float(v)), "share": r4(float(v) / nsum) if nsum else math.nan}
            for y, v in by_year.items()
        },
    }


def l0_gates(dev: Mapping[str, Any], led: Ledger, cal: Calendar) -> dict[str, Any]:
    """PROCESS section 1 gates on development 2012-2018 (ruling 13)."""
    lo, hi = WINDOWS["development"]
    idx = window_index(cal, lo, hi)
    net = led.gross[idx] - led.cost[idx]
    yrs = np.array([cal.days[int(i)].year for i in idx])
    sub = {k: r4(float(net[(yrs >= a) & (yrs <= b)].sum())) for k, (a, b) in SUBPERIODS.items()}
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    span_years = ((hi - lo).days + 1) / 365.25
    sd_eff = floored_se(net) * math.sqrt(len(net))
    mde = 2.0 * sd_eff / math.sqrt(VAL_YEARS * len(net) / span_years)
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(np.isfinite(mde) and mde <= dev["net_per_day"]),
    }
    under = dev["active_weeks"] < UNDERPOWERED_N
    ok = all(g.values())
    verdict = ("pass, underpowered: review" if under else "pass") if ok else "fail"
    return {
        "gates": g,
        "subperiod_net_total": sub,
        "val_mde_per_day": r4(mde),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": verdict,
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], corr: float) -> dict[str, Any]:
    """Batch 16 admission with the CLOCKWF-1 correlation, plus recent net > 0 (ruling 14)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(np.isfinite(x) and x > 0)

    c = {
        "dev_net_gt_0": pos(dev.get("net_per_day", math.nan)),
        "val_net_gt_0": pos(val.get("net_per_day", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "clockwf1_corr_lt_0p3": bool(np.isfinite(corr) and corr < ADMIT_CORR),
    }
    admitted = all(c.values())
    recent = pos(rec.get("net_per_day", math.nan))
    return {
        "checks": c,
        "batch16_admitted": admitted,
        "recent_net_gt_0": recent,
        "book_candidate": admitted and recent,
    }


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items() if np.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if np.isfinite(t) else math.nan


# ------------------------------------------------------------------ CLOCKWF-1 (from b49h)


def load_frozen() -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash."""
    sha = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if sha != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b50l", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, dict[str, Any]]:
    """CLOCKWF-1's 2019-2024 daily net (frozen functions, test years 2019-2024; ruling 15)."""
    f = load_frozen()
    cfg = f.make_config(CW_YEARS, post_pass=False)
    inp = f.load_inputs(cfg)
    m = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=CW_YEARS,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    sel = np.isin(inp.cal.year, list(CW_YEARS))
    days = [d for d, s in zip(inp.cal.days, sel, strict=True) if s]
    net = pd.Series(m.net["full"][sel], index=days)
    info = {
        "sessions": len(days),
        "sharpe_2019_2024": r4(f.sharpe(net.to_numpy())),
        "latest_date_loaded": max(f.LOADED.values()),
    }
    return net, info


def corr_with(led: Ledger, cal: Calendar, cw: pd.Series) -> float:
    """Daily correlation of an arm's 2019-2024 net with CLOCKWF-1 on CLOCKWF-1's sessions."""
    idx = window_index(cal, date(2019, 1, 1), date(2024, 12, 31))
    mine = pd.Series(led.gross[idx] - led.cost[idx], index=[cal.days[int(i)] for i in idx])
    x = mine.reindex(cw.index, fill_value=0.0).to_numpy(dtype=float)
    y = cw.to_numpy(dtype=float)
    if x.std() == 0 or y.std() == 0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


# ------------------------------------------------------------------ main


def arm_results(
    ledgers: Mapping[str, Ledger], cal: Calendar, cfg: RunConfig, cw: pd.Series | None
) -> dict[str, Any]:
    """Statistics, gates, admission, correlation and Holm of every arm."""
    out: dict[str, Any] = {"arms": {}}
    for a, led in ledgers.items():
        st = {w: window_stats(led, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        res: dict[str, Any] = {"stats": st, "counts": dict(led.counts)}
        if not cfg.post_pass and cw is not None:
            corr = corr_with(led, cal, cw)
            res["clockwf1_corr_2019_2024"] = r4(corr)
            res["l0"] = l0_gates(st["development"], led, cal)
            res["book"] = book_checks(st, corr)
        out["arms"][a] = res
    out["holm"] = {
        w: holm(
            {a: p_two(out["arms"][a]["stats"][w].get("t_floored", math.nan)) for a in SECONDARIES}
        )
        for w in cfg.windows
    }
    return out


def signal_diagnostics(inp: Inputs, sig: Signal, cfg: RunConfig) -> dict[str, Any]:
    """RV, IV, HAR and z coverage and shape (no price level)."""
    cal = inp.cal
    fwd = next_week_returns(daily_long_returns(inp), cal.week_end)
    days = np.array(cal.days, dtype=object)
    per: dict[str, Any] = {}
    for w, (lo, hi) in cfg.windows.items():
        sel = np.array([lo <= d <= hi for d in days], dtype=bool)
        dec = sel & cal.week_end & np.array([d >= TRADE_START for d in days], dtype=bool)
        z = sig.z[sel]
        zf = z[np.isfinite(z)]
        vr = sig.vrp[sel]
        per[w] = {
            "sessions": int(sel.sum()),
            "rv_present": int(np.isfinite(inp.rv[sel]).sum()),
            "iv_present": int(np.isfinite(inp.iv[sel]).sum()),
            "vrp_present": int(np.isfinite(vr).sum()),
            "z_present": len(zf),
            "share_vrp_gt_0": r4(float((vr[np.isfinite(vr)] > 0).mean()))
            if np.isfinite(vr).any()
            else math.nan,
            "z_mean": r4(float(zf.mean())) if len(zf) else math.nan,
            "z_sd": r4(float(zf.std(ddof=1))) if len(zf) > 1 else math.nan,
            "share_abs_z_gt_1": r4(float((np.abs(zf) > 1).mean())) if len(zf) else math.nan,
            "share_abs_z_ge_2": r4(float((np.abs(zf) >= 2).mean())) if len(zf) else math.nan,
            "ic_z_next_week_zn": ic_stats(sig.z, fwd, dec),
        }
    fits = {
        str(y): {
            "n_train": f.n_train,
            "r2": r4(f.r2),
            "last_target_session": f.last_target.isoformat(),
            "coef_daily_weekly_monthly": [r4(float(v)) for v in f.coef[1:]],
        }
        for y, f in sig.fits.items()
    }
    return {
        "per_window": per,
        "har_fits": fits,
        "iv_source_counts": dict(inp.iv_counts),
        "iv_cross_underlying_share": r4(inp.iv_cross_share),
    }


def run(cfg: RunConfig) -> dict[str, Any]:
    """Every arm on one calendar; writes the results file (and trials on the default run)."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inp = load_inputs(cfg)
    sig = make_signal(inp, cfg.data_end)
    ledgers = run_arms(inp, sig)
    cw, cw_info = (None, {}) if cfg.post_pass else clockwf1_book()
    results: dict[str, Any] = {
        "screen": "L0 batch 50 screen L",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "config": {
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": cfg.post_pass,
            "windows": {w: [a.isoformat(), b.isoformat()] for w, (a, b) in cfg.windows.items()},
        },
        "seal": {"latest_date_loaded": dict(LOADED)},
        "calendar": {
            "sessions": len(inp.cal.days),
            "first": inp.cal.days[0].isoformat(),
            "last": inp.cal.days[-1].isoformat(),
        },
        "clockwf1": cw_info,
        CARD: arm_results(ledgers, inp.cal, cfg, cw)
        | {"signal": signal_diagnostics(inp, sig, cfg)},
    }
    if max(LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    (HERE / cfg.out_name).write_text(json.dumps(clean(results), indent=1) + "\n")
    if not cfg.post_pass:
        write_trials(results, code)
    return results


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


METRICS: Final[tuple[tuple[str, str, str], ...]] = (
    ("weeks", "count", "ISO weeks with a session in the window"),
    ("active_weeks", "count", "weeks with a non-zero position"),
    ("mean_abs_position", "units", "mean |position| over all sessions, units of 3k DV01 per leg"),
    ("turnover", "units", "sum of |position change| over legs, units of 3k DV01"),
    ("gross_per_week", "bp", "gross bp per week per 3k unit"),
    ("net_per_week", "bp", "net bp per week, desk-v1 per unit of change"),
    ("net_stress_per_week", "bp", "net bp per week, one tick per side + fees"),
    ("gross_per_turnover", "bp", "gross bp per unit of turnover"),
    ("net_per_turnover", "bp", "net bp per unit of turnover"),
    ("gross_per_round_trip", "bp", "gross bp per round trip (2 units of turnover)"),
    ("gross_over_rt", "ratio", "total gross / total desk-v1 cost"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("t_floored_stress", "t", "stress net daily t"),
    ("sharpe_daily", "ratio", "annualised Sharpe of the daily net ledger"),
)


def write_trials(results: Mapping[str, Any], code: str) -> None:
    """One row per arm x sample x metric (finite values only)."""
    rows: list[dict[str, Any]] = []

    def row(
        cid: str, sample: str, metric: str, *, value: float, unit: str, n: int, note: str
    ) -> None:
        if not math.isfinite(value):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": f"L0 batch 50 screen L (Claude): {note}; rulings in b50l/REPORT.md",
            }
        )

    def num(v: Any) -> float:
        return float(v) if v is not None else math.nan

    card = results[CARD]
    for arm, res in card["arms"].items():
        cid = f"{CARD}/{arm}/{TAG}"
        st = res["stats"]
        for w, s in st.items():
            n = int(s["sessions"])
            for key, unit, note in METRICS:
                row(cid, w, key, value=num(s.get(key)), unit=unit, n=n, note=note)
        dev_n = int(st["development"]["sessions"])
        val_n = int(st["validation"]["sessions"])
        rec_n = int(st["recent"]["sessions"])
        extra = (
            ("development", "l0_pass", float(res["l0"]["pass"]), "pass", dev_n, "L0 verdict"),
            (
                "validation",
                "batch16_admitted",
                float(res["book"]["batch16_admitted"]),
                "pass",
                val_n,
                "batch 16 admission with the CLOCKWF-1 correlation",
            ),
            (
                "recent",
                "recent_net_gt_0",
                float(res["book"]["recent_net_gt_0"]),
                "pass",
                rec_n,
                "recent net > 0",
            ),
            (
                "validation",
                "corr_clockwf1_2019_2024",
                num(res["clockwf1_corr_2019_2024"]),
                "ratio",
                val_n,
                "daily correlation with CLOCKWF-1's 2019-2024 book",
            ),
        )
        for sample, metric, val, unit, n_obs, note in extra:
            row(cid, sample, metric, value=val, unit=unit, n=n_obs, note=note)
    for w, d in card["signal"]["per_window"].items():
        ic = d["ic_z_next_week_zn"]
        for key in ("ic_spearman", "ic_pearson"):
            row(
                f"{CARD}/H1/{TAG}",
                w,
                f"{key}_z_next_week",
                value=num(ic.get(key)),
                unit="ratio",
                n=int(ic.get("n_weeks", 0)),
                note="IC of z with the next-week ZN return (descriptive)",
            )
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: the default sealed run, or ``--post-pass-read`` (refused without a pass)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single frozen read after a pass: load to 2026-11-30, report 2025-2026",
    )
    args = ap.parse_args(argv)
    cfg = make_config(post_pass=args.post_pass_read)
    if cfg.post_pass:
        check_post_pass_allowed(HERE / "results.json", HERE / cfg.out_name)
    res = run(cfg)
    keys = ("weeks", "turnover", "net_per_week", "net_per_turnover", "t_floored")
    show: dict[str, Any] = {
        "out": cfg.out_name,
        "latest_date_loaded": max(LOADED.values()),
        CARD: {
            a: {w: {k: s.get(k) for k in keys} for w, s in r["stats"].items()}
            for a, r in res[CARD]["arms"].items()
        },
    }
    print(json.dumps(clean(show), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
