"""L0 batch 50 screen K: TVRP-1, the Treasury variance risk premium as a weekly ZN predictor.

Binding text: card TVRP-1 and the common rules of
``research/signals/L0/batch_2026-12-10_b50_advisers2.md`` and the common rules of
``batch_2026-12-08_b31_clocks.md``. Where the text is silent the numbered ``RULINGS`` below decide
(written into ``REPORT.md`` before any result). Options are inputs only: no option position.
Run from the repo root::

    uv run --locked python research/signals/L0/claude/b50k/run_b50k.py

Default: every input is cut at 2024-12-31 (development 2012-01-01..2018-12-31, validation
2019-2022, recent 2023-2024) and the CLOCKWF-1 2019-2024 book is rebuilt with the frozen machine
for the correlation. ``--post-pass-read`` is the card's single later read (Claude only): it is
refused unless ``results.json`` records an H1 pass, loads through 2026-11-30 and reports
2025-01-01..2026-11-30 only. Outputs are aggregates (no price level, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.screen import engine, marks, reference

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261210"
VARIANT: Final = "b50k"
CARD: Final = "TVRP-1"
COST_ID: Final = "desk-v1"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"
TRIALS: Final = "trials.jsonl"
NY: Final = "America/New_York"

SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
DATA_START: Final = date(2010, 6, 7)
TRADE_START: Final = date(2012, 1, 1)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (TRADE_START, date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END),
}
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2012": (TRADE_START, date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
CORR_YEARS: Final = tuple(range(2019, 2025))

# Signal constants (card)
IV_TARGET_DAYS: Final = 30.0
IV_MAX_AGE_DAYS: Final = 7
GRID_START: Final = 8 * 60 + 20  # 08:20 New York
GRID_END: Final = 15 * 60  # 15:00 New York
GRID_STEP: Final = 5
N_RET: Final = (GRID_END - GRID_START) // GRID_STEP  # 80 five-minute returns
MIN_RET: Final = 60
BAR_LOOKBACK: Final = 30  # a grid price uses a bar starting within the last 30 minutes
MIN0: Final = GRID_START - BAR_LOOKBACK  # first bar minute loaded (07:50)
HAR_W: Final = 5
HAR_M: Final = 22
HAR_H: Final = 22
HAR_MIN_W: Final = 4
HAR_MIN_M: Final = 17
HAR_MIN_H: Final = 18
HAR_MIN_ROWS: Final = 60
ANNUAL: Final = 252.0
Z_WIN: Final = 252
Z_MIN: Final = 200
Z_CLIP: Final = 2.0
S1_THRESHOLD: Final = 1.0
WARMUP_YEAR: Final = 2011  # normaliser history only (ruling R6)

# Gates (PROCESS section 1; batch 16 admission; batch 31 recent rule)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5

# Instruments and costs
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per unit
ROOTS: Final = ("ZN", "ZF", "ZB")
POINT_USD: Final[dict[str, float]] = {"ZF": 1000.0, "ZN": 1000.0, "ZB": 1000.0}
TICK: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32}
FEE_USD_SIDE: Final = 1.25

ARMS: Final = ("H1", "S1", "S2", "S3")
SENSITIVITIES: Final = ("H1lag", "H1from2013")

FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

RULINGS: Final = (
    "R1 calendar: master sessions are the sessions with a ZN 15:00 New York mark (harness "
    "marks.treasury_marks, the CLOCKWF-1 calendar); 'previous 252 sessions' and 'next 22 "
    "sessions' count master sessions. A week is an ISO week (Monday-Sunday); the week's last "
    "session is its last master session (exchange calendar, known in advance).",
    "R2 implied vol: the target_days = 30 rows of features/v1/zn_option_iv/constant_maturity. "
    "Their atm_iv_ann is already the 30-calendar-day constant-maturity ATM price IV: total "
    "variance (days x IV^2, ACT/365) interpolated linearly in time between the nearest listed "
    "expiries bracketing 30 days (near <= 30 <= far; ustalpha.factors.option_iv."
    "constant_maturity_iv); no further interpolation. IV_t = the IV of the latest valuation "
    "with available_at at or before 15:00 New York of session t (in practice the previous "
    "trade date's 15:00 valuation, published 12:00-13:00 New York the next day). Missing if "
    "that IV is missing or the valuation's trade date is more than 7 calendar days before t. "
    "The stale and zero-OI flags are not used.",
    "R3 realised variance: ZN front = the contract of the session's harness 15:00 mark "
    "(instrument_id), 1-minute bars from norm/v1/ohlcv-1m. Price at grid time T = close of the "
    "last bar (labelled by start) starting before T and at or after T - 30m, same session "
    "date; T = 08:20, 08:25, ..., 15:00 New York (80 log returns; the 15:00 price is the mark). "
    "RV_t = sum of squared finite returns x 80 / n, n >= 60, else missing.",
    "R4 HAR: RV_d = RV_t, RV_w = mean RV over t-4..t (>= 4 finite), RV_m = mean RV over "
    "t-21..t (>= 17 finite); target = mean RV over t+1..t+22 (>= 18 finite). OLS with an "
    "intercept. The fit used in calendar year Y uses every row from 2010-06-07 whose 22nd "
    "forward session is dated before Y (its target is fully realised by the end of Y-1); the "
    "2012 fit is the card's first fit (2010-06..2011-12). Forecast = 252 x the fitted mean "
    "daily RV (annual variance); a non-positive forecast is kept and counted.",
    "R5 VRP_t = IV_t^2 - HAR forecast_t (annual decimal variance). The 08:20-15:00 RV omits "
    "overnight variance and IV is ACT/365: both level gaps are absorbed by the rolling z.",
    "R6 normaliser warm-up: a 2012 z needs 252 earlier VRP values, but the card's first fit "
    "covers 2012 onward only. VRP for 2011 sessions is computed with a January 2011 fit on "
    "2010-06-07..2010-12 rows (all earlier data, causal) and used only as z history; no "
    "position before 2012. Sensitivity H1from2013 (not in Holm): z only from card-fit VRP, so "
    "trading starts in 2013.",
    "R7 z_t = (VRP_t - mean) / sd (ddof 1) over the finite VRP of the previous 252 master "
    "sessions (strictly before t), at least 200 finite; else missing.",
    "R8 timing: decisions at the 15:00 mark of the week's last session, executed at that mark "
    "(card: 'each Friday at 15:00'), held to the next decision mark. Same-mark execution "
    "assumes the signal is computed at the mark; the only input from the final minutes is the "
    "last 5-minute squared return (sign-free, one of 80 in one day's RV). Sensitivity H1lag "
    "(not in Holm): the same decisions executed at the next master session's mark. A decision "
    "session with z missing places no order (position unchanged); flat before the first z.",
    "R9 arms: H1 ZN units = clip(z, -2, 2) / 2 (unit = USD 3k DV01), weekly; S1 units = sign(z) "
    "if |z| > 1 else 0, weekly; S2 ZF +u and ZB -u with u as H1 (z > 0: steepener, "
    "DV01-neutral), weekly; S3 the H1 rule at every master session's mark.",
    "R10 simulation: the harness engine conventions (ustalpha.screen.engine), re-implemented "
    "so that the post-pass read can run: P&L of a session = units held after the previous mark "
    "x long_ret_bp (RISK-1 GSW DV01, yield bp per USD 3k DV01; a roll-gap NaN counts 0); cost = "
    "desk-v1 order cost per unit (DeskCost.order_cost_bp at USD 3k) x |change in units| (cost "
    "per unit of position change); at a roll the whole position is exited and re-entered "
    "(cost x (|u_prev| + |u_new|)). Each leg trades at its own mark of the decision session (its "
    "next own mark if missing). Each window is simulated flat to flat (the target in force is "
    "entered at the window's first mark; everything is closed at its last). The sealed run "
    "asserts equality with engine.simulate on validation and recent.",
    "R11 stress: desk-v1 replaced by one tick plus USD 1.25 per contract per order side, per "
    "unit: (tick + 1.25 / point value) x 100 / DV01 of the order's session (ZN 1/64, ZF 1/128, "
    "ZB 1/32 point).",
    "R12 statistics: weeks = ISO weeks with a session in the window; per-week numbers = window "
    "total / weeks; per unit turnover = window total / traded units (non-roll |change|, legs "
    "summed); gross/RT = total gross / total non-roll desk-v1 cost (gross per unit round trip "
    "over the unit round trip); mean |position| = mean over window sessions of |units held| "
    "(S2: the ZF leg). Floored daily t = mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) of the "
    "daily net (all window sessions, flat days 0).",
    "R13 L0 gates on development 2012-2018: floored t >= 2; net > 0 in at least 2 of the 3 "
    "sub-periods 2012, 2013-15, 2016-18 (batch 31 boundaries, first cut by the card's start); "
    "gross/RT >= 3; validation MDE = 2 x sd(development weekly net) / sqrt(validation weeks) <= "
    "development mean weekly net; at least 100 active weeks (a position held).",
    "R14 admission (batch 16) on development and validation: net > 0 in both; development "
    "floored t >= 1; daily mean without the five best days > 0 in both; largest calendar-year "
    "share of net <= 40% (development) and <= 60% (validation); daily correlation with the "
    "library EOM-1 H1 proxy (ustalpha.screen.reference.eom1_mtm) < 0.3 on pooled development and "
    "validation days. Plus recent net > 0 (batch 31).",
    "R15 CLOCKWF-1: the frozen machine (sha256 checked), full book, test years 2019-2024; "
    "correlation with the arm's daily net from one continuous 2012-2024 simulation on the "
    "CLOCKWF-1 calendar days of 2019-2024 (no position = 0). A pass needs < 0.3.",
    "R16 card pass = H1 passes L0, admission, recent net > 0 and CLOCKWF-1 correlation < 0.3. "
    "Holm within the card across H1, S1, S2, S3 per window (two-sided normal p of the floored "
    "t); a secondary never passes the card; sensitivities are outside Holm.",
    "R17 IC: Pearson (and Spearman) correlation, per window, of z on decision sessions with "
    "the next holding period's ZN return (sum of long_ret_bp from the decision mark to the "
    "next week's decision mark, bp per unit); decisions dated in the window.",
    "R18 seal: every reader filters by partition year and by date <= 2024-12-31 before use (IV "
    "rows also by available_at; the GSW curve is cut before any DV01); the latest date loaded "
    "is recorded and must be before 2025-01-01. --post-pass-read is refused unless "
    "results.json records an H1 pass; it loads to 2026-11-30 and reports 2025-01-01..2026-11-30.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """A row dated after the run's last readable date was loaded."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was asked for without a recorded H1 pass."""


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on a date after ``end``; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


@dataclass(frozen=True, slots=True, kw_only=True)
class Config:
    """Last readable date and the windows reported."""

    end: date
    windows: dict[str, tuple[date, date]]
    post_pass: bool
    out_name: str


def make_config(*, post_pass: bool = False) -> Config:
    """Default sealed run, or the post-pass read (only with the explicit flag)."""
    if post_pass:
        return Config(
            end=POSTPASS_END, windows=dict(POSTPASS_WINDOWS), post_pass=True, out_name=OUT_POSTPASS
        )
    return Config(end=SEAL_END, windows=dict(WINDOWS), post_pass=False, out_name=OUT_DEFAULT)


def post_pass_allowed(results_path: Path) -> bool:
    """True only when the sealed run's results record an H1 pass of the card."""
    if not results_path.is_file():
        return False
    res = json.loads(results_path.read_text())
    if res.get("post_pass_read"):
        return False
    return bool(res.get("card_pass") is True and res.get("arms", {}).get("H1", {}).get("pass"))


# ------------------------------------------------------------------ loaders


@dataclass(frozen=True, slots=True, kw_only=True)
class LegMarks:
    """One root's 15:00 marks (ascending sessions)."""

    root: str
    days: tuple[date, ...]
    inst: IntArray
    ret: FloatArray  # long_ret_bp into the session (NaN on a roll gap / first row)
    roll: FloatArray  # 1.0 at roll_out
    dv01: FloatArray
    mark_ns: IntArray


def _leg_from_frame(root: str, m: pd.DataFrame) -> LegMarks:
    m = m.sort_values("session_date").reset_index(drop=True)
    return LegMarks(
        root=root,
        days=tuple(m["session_date"]),
        inst=m["instrument_id"].to_numpy(dtype=np.int64),
        ret=m["long_ret_bp"].to_numpy(dtype=float),
        roll=m["roll_out"].to_numpy(dtype=float),
        dv01=m["dv01_bp"].to_numpy(dtype=float),
        mark_ns=np.asarray(pd.DatetimeIndex(m["available_at"]).as_unit("ns").asi8, dtype=np.int64),
    )


def load_treasury(cfg: Config) -> dict[str, LegMarks]:
    """Harness 15:00 marks of ZN, ZF, ZB; the GSW curve is cut at the data end first (R18)."""
    gsw = load_gsw_curve()
    cut = pd.Timestamp(cfg.end + timedelta(days=1), tz="UTC")
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < cut].reset_index(drop=True)
    guard("gsw", gsw["date"], cfg.end)
    marks._gsw = lambda: gsw  # DV01s only from the cut curve
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    out: dict[str, LegMarks] = {}
    for root in ROOTS:
        if cfg.post_pass:
            tm = marks._treasury_root(root, cfg.end, str(version))
        else:
            tm = marks.treasury_marks([root], sample="recent")
        tm = tm.loc[tm["session_date"] <= cfg.end].reset_index(drop=True)
        guard(f"marks:{root}", tm["session_date"], cfg.end)
        out[root] = _leg_from_frame(root, tm)
    return out


def load_iv(cfg: Config) -> pd.DataFrame:
    """30-day constant-maturity ZN ATM IV rows (trade_date, available_at, iv), sealed (R2)."""
    base = DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity"
    parts = []
    for y in range(DATA_START.year, cfg.end.year + 1):
        f = base / f"year={y}" / "part.parquet"
        if f.is_file():
            parts.append(
                pd.read_parquet(
                    f, columns=["trade_date", "available_at", "target_days", "atm_iv_ann"]
                )
            )
    df = pd.concat(parts, ignore_index=True)
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
    avail_ny = pd.DatetimeIndex(df["available_at"]).tz_convert(NY).date
    keep = (df["trade_date"] <= cfg.end) & (pd.Series(avail_ny, index=df.index) <= cfg.end)
    df = df.loc[keep & df["target_days"].eq(IV_TARGET_DAYS)]
    guard("iv:trade_date", df["trade_date"], cfg.end)
    guard("iv:available_at", pd.DatetimeIndex(df["available_at"]).tz_convert(NY).date, cfg.end)
    return (
        df.rename(columns={"atm_iv_ann": "iv"})[["trade_date", "available_at", "iv"]]
        .sort_values("available_at")
        .reset_index(drop=True)
    )


def iv_at_marks(iv: pd.DataFrame, days: Sequence[date]) -> FloatArray:
    """IV of the latest valuation with available_at <= 15:00 New York of each session (R2)."""
    if not days:
        return np.zeros(0)
    at = pd.DatetimeIndex(
        [pd.Timestamp(d.isoformat() + " 15:00").tz_localize(NY) for d in days]
    ).tz_convert("UTC")
    avail = pd.DatetimeIndex(iv["available_at"]).tz_convert("UTC").as_unit("ns").asi8
    k = np.searchsorted(avail, at.as_unit("ns").asi8, side="right") - 1
    out = np.full(len(days), np.nan)
    ok = k >= 0
    vals = iv["iv"].to_numpy(dtype=float)
    tdates = list(iv["trade_date"])
    for i in np.flatnonzero(ok):
        j = int(k[i])
        if (days[i] - tdates[j]).days <= IV_MAX_AGE_DAYS:
            out[i] = vals[j]
    return out


_BARS_SQL: Final = """
SELECT b.session_date, b.instrument_id,
    hour(timezone('America/New_York', b.ts_event)) * 60
        + minute(timezone('America/New_York', b.ts_event)) AS minute,
    b.close
FROM read_parquet($path, hive_partitioning = true) b
JOIN fronts f ON f.session_date = b.session_date AND f.instrument_id = b.instrument_id
WHERE b.year BETWEEN $y0 AND $y1 AND b.session_date <= $end
    AND CAST(timezone('America/New_York', b.ts_event) AS DATE) = b.session_date
    AND hour(timezone('America/New_York', b.ts_event)) * 60
        + minute(timezone('America/New_York', b.ts_event)) BETWEEN $m0 AND $m1
"""


def load_minute_closes(cfg: Config, zn: LegMarks) -> pd.DataFrame:
    """ZN front 1-minute closes, bars starting 07:50-14:59 New York, sealed (R3)."""
    fronts = pd.DataFrame({"session_date": list(zn.days), "instrument_id": zn.inst})
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ZN" / "**" / "*.parquet"
    with connect_utc() as con:
        con.register("fronts", fronts)
        df = con.execute(
            _BARS_SQL,
            {
                "path": str(path),
                "y0": DATA_START.year,
                "y1": cfg.end.year,
                "end": cfg.end,
                "m0": MIN0,
                "m1": GRID_END - 1,
            },
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard("zn_1m", df["session_date"], cfg.end)
    return df


# ------------------------------------------------------------------ realised variance and HAR


def grid_matrix(closes: pd.DataFrame, days: Sequence[date]) -> FloatArray:
    """Sessions x 1-minute close matrix for bars starting MIN0..GRID_END-1 (NaN if no bar)."""
    width = GRID_END - MIN0
    mat = np.full((len(days), width), np.nan)
    pos = {d: i for i, d in enumerate(days)}
    r = closes["session_date"].map(pos)
    ok = r.notna().to_numpy()
    rows = r.to_numpy()[ok].astype(np.int64)
    cols = closes["minute"].to_numpy(dtype=np.int64)[ok] - MIN0
    mat[rows, cols] = closes["close"].to_numpy(dtype=float)[ok]
    return mat


def daily_rv(mat: FloatArray) -> FloatArray:
    """RV per session from the 1-minute close matrix (ruling R3)."""
    ff = pd.DataFrame(mat).ffill(axis=1, limit=BAR_LOOKBACK - 1).to_numpy(dtype=float)
    grid = np.arange(GRID_START, GRID_END + 1, GRID_STEP)
    px = ff[:, grid - 1 - MIN0]  # price at T = close of the bar starting at T - 1 (ffilled)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.diff(np.log(px), axis=1)
    fin = np.isfinite(r)
    n = fin.sum(axis=1)
    ss = np.where(fin, r * r, 0.0).sum(axis=1)
    return np.where(n >= MIN_RET, ss * N_RET / np.maximum(n, 1), np.nan)


def _rolling_mean(x: FloatArray, window: int, min_n: int) -> FloatArray:
    s = pd.Series(x).rolling(window, min_periods=min_n).mean()
    return s.to_numpy(dtype=float)


def har_design(rv: FloatArray) -> tuple[FloatArray, FloatArray]:
    """HAR regressors [1, RV_d, RV_w, RV_m] at each session and the forward-22 target (R4)."""
    rv_w = _rolling_mean(rv, HAR_W, HAR_MIN_W)
    rv_m = _rolling_mean(rv, HAR_M, HAR_MIN_M)
    x = np.column_stack([np.ones(len(rv)), rv, rv_w, rv_m])
    fwd = pd.Series(rv[::-1]).rolling(HAR_H, min_periods=HAR_MIN_H).mean().to_numpy()[::-1]
    y = np.r_[fwd[1:], np.nan]  # mean of t+1..t+22
    y[len(rv) - HAR_H :] = np.nan  # the 22nd forward session must exist
    return x, y


@dataclass(frozen=True, slots=True, kw_only=True)
class HarFit:
    """HAR coefficients by the calendar year they are used in."""

    coef: dict[int, FloatArray]
    rows: dict[int, int]


def fit_har(days: Sequence[date], rv: FloatArray, years: Iterable[int]) -> HarFit:
    """OLS HAR fit for each year Y on rows whose 22nd forward session is before Y (R4)."""
    x, y = har_design(rv)
    n = len(days)
    target_end_year = np.array(
        [days[i + HAR_H].year if i + HAR_H < n else 10_000 for i in range(n)], dtype=np.int64
    )
    start_ok = np.array([d >= DATA_START for d in days], dtype=bool)
    usable = start_ok & np.isfinite(x).all(axis=1) & np.isfinite(y)
    coef: dict[int, FloatArray] = {}
    rows: dict[int, int] = {}
    for yr in years:
        sel = usable & (target_end_year < yr)
        rows[yr] = int(sel.sum())
        if sel.sum() < HAR_MIN_ROWS:
            continue
        b, *_ = np.linalg.lstsq(x[sel], y[sel], rcond=None)
        coef[yr] = np.asarray(b, dtype=float)
    return HarFit(coef=coef, rows=rows)


def har_forecast(days: Sequence[date], rv: FloatArray, fit: HarFit) -> FloatArray:
    """Annualised HAR forecast at each session with the fit of the session's year (R4)."""
    x, _ = har_design(rv)
    out = np.full(len(days), np.nan)
    for i, d in enumerate(days):
        b = fit.coef.get(d.year)
        if b is not None and np.isfinite(x[i]).all():
            out[i] = ANNUAL * float(x[i] @ b)
    return out


def rolling_z(v: FloatArray, window: int = Z_WIN, min_n: int = Z_MIN) -> FloatArray:
    """z_t from the finite values of the previous ``window`` sessions (strictly before t; R7)."""
    s = pd.Series(v).shift(1)
    mu = s.rolling(window, min_periods=min_n).mean().to_numpy(dtype=float)
    sd = s.rolling(window, min_periods=min_n).std(ddof=1).to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (v - mu) / sd
    return np.where(np.isfinite(z), z, np.nan)


# ------------------------------------------------------------------ decisions


def week_last(days: Sequence[date]) -> BoolArray:
    """True on the last master session of each ISO week (R1)."""
    keys = [d.isocalendar()[:2] for d in days]
    return np.array(
        [i == len(keys) - 1 or keys[i + 1] != keys[i] for i in range(len(keys))], dtype=bool
    )


def iso_week(d: date) -> tuple[int, int]:
    """ISO (year, week) of a date."""
    iso = d.isocalendar()
    return iso[0], iso[1]


def h1_units(z: FloatArray) -> FloatArray:
    """clip(z, -2, 2) / 2 (NaN stays NaN)."""
    return np.clip(z, -Z_CLIP, Z_CLIP) / Z_CLIP


def s1_units(z: FloatArray) -> FloatArray:
    """sign(z) when |z| > 1, else 0 (NaN stays NaN)."""
    return np.where(np.isfinite(z), np.where(np.abs(z) > S1_THRESHOLD, np.sign(z), 0.0), np.nan)


def decisions(
    days: Sequence[date], units: FloatArray, mask: BoolArray, *, lag: int = 0
) -> pd.Series:
    """Decision series (execution session date -> units) on masked sessions with finite units.

    ``lag`` shifts the execution to the ``lag``-th next master session (sensitivity H1lag).
    """
    idx = np.flatnonzero(mask & np.isfinite(units))
    if lag:
        idx = idx[idx + lag < len(days)]
        ex = idx + lag
    else:
        ex = idx
    return pd.Series(units[idx], index=[days[int(i)] for i in ex], dtype=float)


# ------------------------------------------------------------------ simulation (R10)


def stress_per_order(root: str, dv01_bp: FloatArray) -> FloatArray:
    """One tick plus USD 1.25 per contract, one side, per unit, yield bp (R11)."""
    pts = TICK[root] + FEE_USD_SIDE / POINT_USD[root]
    return pts * 100.0 / dv01_bp


def simulate_leg(
    lm: LegMarks, dec: pd.Series, lo: date, hi: date, order_cost: float
) -> pd.DataFrame:
    """Flat-to-flat simulation of one leg on its own marks in ``lo..hi`` (engine conventions)."""
    keep = np.array([lo <= d <= hi for d in lm.days], dtype=bool)
    days = [d for d, k in zip(lm.days, keep, strict=True) if k]
    if not days:
        return pd.DataFrame()
    dec = dec.sort_index()
    pos_dates = list(dec.index)
    k = np.searchsorted(
        np.array([d.toordinal() for d in pos_dates], dtype=np.int64),
        np.array([d.toordinal() for d in days], dtype=np.int64),
        side="right",
    )
    vals = dec.to_numpy(dtype=float)
    pos = np.where(k > 0, vals[np.maximum(k - 1, 0)], 0.0) if len(vals) else np.zeros(len(days))
    pos = pos.astype(float)
    pos[-1] = 0.0
    prev = np.r_[0.0, pos[:-1]]
    ret = np.nan_to_num(lm.ret[keep], nan=0.0)
    f = lm.roll[keep].copy()
    f[-1] = 0.0
    orders = f * (np.abs(prev) + np.abs(pos)) + (1 - f) * np.abs(pos - prev)
    stress = stress_per_order(lm.root, lm.dv01[keep])
    return pd.DataFrame(
        {
            "units": pos,
            "held": prev,
            "gross": prev * ret,
            "cost": orders * order_cost,
            "stress": orders * stress,
            "turnover": (1 - f) * np.abs(pos - prev),
            "trade_cost": (1 - f) * np.abs(pos - prev) * order_cost,
        },
        index=pd.Index(days, name="session_date"),
    )


def simulate_arm(
    legs: Mapping[str, tuple[LegMarks, pd.Series]], lo: date, hi: date, costs: Mapping[str, float]
) -> pd.DataFrame:
    """Daily frame of an arm (legs summed on the union of their sessions)."""
    frames = {r: simulate_leg(lm, dec, lo, hi, costs[r]) for r, (lm, dec) in legs.items()}
    cal = sorted({d for f in frames.values() for d in f.index})
    out = pd.DataFrame(index=pd.Index(cal, name="session_date"))
    for col in ("gross", "cost", "stress", "turnover", "trade_cost"):
        out[col] = sum(f[col].reindex(cal, fill_value=0.0) for f in frames.values())
    first = next(iter(frames))
    out["abs_units"] = frames[first]["units"].abs().reindex(cal).ffill().fillna(0.0)
    out["held_any"] = sum(
        (f["held"].abs() > 0).reindex(cal, fill_value=False).astype(float) for f in frames.values()
    )
    out["net"] = out["gross"] - out["cost"]
    out["net_stress"] = out["gross"] - out["stress"]
    return out


# ------------------------------------------------------------------ statistics


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if math.isfinite(float(x)) else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (finite inputs only)."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def _div(a: float, b: float) -> float:
    return a / b if b != 0 and math.isfinite(b) else math.nan


def window_stats(daily: pd.DataFrame) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only; R12)."""
    if daily.empty:
        return {"weeks": 0}
    wk = pd.Series([iso_week(d) for d in daily.index], index=daily.index)
    weekly = daily.groupby(wk.to_numpy())[["gross", "net", "net_stress", "held_any"]].sum()
    weeks = len(weekly)
    active = int((weekly["held_any"] > 0).sum())
    g, c, n = float(daily["gross"].sum()), float(daily["cost"].sum()), float(daily["net"].sum())
    turn, tc = float(daily["turnover"].sum()), float(daily["trade_cost"].sum())
    net = daily["net"].to_numpy(dtype=float)
    years = np.array([d.year for d in daily.index])
    by_year = {str(y): r4(float(net[years == y].sum())) for y in sorted(set(years.tolist()))}
    shares = [float(net[years == y].sum()) / n for y in set(years.tolist())] if n > 0 else []
    srt = np.sort(net)
    ex5 = srt[: max(len(srt) - BEST_N, 0)]
    sd = float(net.std(ddof=1))
    return {
        "sessions": len(daily),
        "weeks": weeks,
        "active_weeks": active,
        "mean_abs_position": r4(float(daily["abs_units"].mean())),
        "gross_total": r4(g),
        "cost_total": r4(c),
        "net_total": r4(n),
        "gross_bp_week": r4(g / weeks),
        "net_bp_week": r4(n / weeks),
        "net_stress_bp_week": r4(float(daily["net_stress"].sum()) / weeks),
        "turnover_units": r4(turn),
        "turnover_units_week": r4(turn / weeks),
        "gross_bp_per_unit_turnover": r4(_div(g, turn)),
        "net_bp_per_unit_turnover": r4(_div(n, turn)),
        "gross_over_rt": r4(_div(g, tc)),
        "gross_over_all_cost": r4(_div(g, c)),
        "t_floored": r4(floored_t(net)),
        "t_floored_gross": r4(floored_t(daily["gross"].to_numpy(dtype=float))),
        "t_floored_stress": r4(floored_t(daily["net_stress"].to_numpy(dtype=float))),
        "sharpe_annual": r4(float(net.mean()) / sd * math.sqrt(ANNUAL)) if sd > 0 else math.nan,
        "sd_weekly_net": r4(float(weekly["net"].std(ddof=1))) if weeks > 1 else math.nan,
        "daily_mean": r4(float(net.mean())),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "max_year_share": r4(max(shares)) if shares else math.nan,
        "net_by_year": by_year,
    }


def subperiods(daily: pd.DataFrame) -> dict[str, float]:
    """Development net total by sub-period (R13)."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        sel = [a <= d <= b for d in daily.index]
        out[k] = r4(float(daily.loc[sel, "net"].sum())) if any(sel) else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float], val_weeks: int) -> dict[str, Any]:
    """PROCESS section 1 gates on development (R13)."""
    if not dev.get("weeks"):
        return {"pass": False, "gates": {}, "val_mde": math.nan}
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    sd = dev.get("sd_weekly_net", math.nan)
    mde = 2.0 * sd / math.sqrt(val_weeks) if val_weeks and math.isfinite(sd) else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net_bp_week"]),
        "active_weeks_ge_100": dev["active_weeks"] >= UNDERPOWERED_N,
    }
    return {"gates": g, "val_mde": r4(mde), "pass": all(g.values())}


def admission(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (R14)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(isinstance(x, float | int) and math.isfinite(x) and x > 0)

    def le(x: Any, cap: float) -> bool:
        return bool(isinstance(x, float | int) and math.isfinite(x) and x <= cap)

    c = {
        "dev_net_gt_0": pos(dev.get("net_total")),
        "val_net_gt_0": pos(val.get("net_total")),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5")),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5")),
        "dev_year_share_le_40": le(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": le(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
    }
    return {
        "checks": c,
        "batch16_admitted": all(c.values()),
        "recent_net_gt_0": pos(rec.get("net_total")),
        "eom1_corr_devval": r4(eom_corr),
    }


def corr_series(a: pd.Series, b: pd.Series, min_obs: int = 250) -> float:
    """Pearson correlation on the inner join (NaN when short or constant)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def ic_stats(
    days: Sequence[date], z: FloatArray, zn_ret: FloatArray, mask: BoolArray, *, lo: date, hi: date
) -> dict[str, Any]:
    """IC of z with the next holding period's ZN return (R17)."""
    idx = np.flatnonzero(mask)
    zs, rs = [], []
    for a, b in itertools.pairwise(idx):
        if not (lo <= days[int(a)] <= hi) or not math.isfinite(z[a]):
            continue
        zs.append(float(z[a]))
        rs.append(float(np.nansum(zn_ret[a + 1 : b + 1])))
    n = len(zs)
    if n < 10:
        return {"n": n, "ic": math.nan, "ic_spearman": math.nan}
    za, ra = np.array(zs), np.array(rs)
    ic = float(np.corrcoef(za, ra)[0, 1])
    sp = float(pd.Series(za).rank().corr(pd.Series(ra).rank()))
    return {"n": n, "ic": r4(ic), "ic_t": r4(ic * math.sqrt(n - 2) / math.sqrt(1 - ic * ic)),
            "ic_spearman": r4(sp)}  # fmt: skip


# ------------------------------------------------------------------ CLOCKWF-1


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b50k", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> pd.Series:
    """CLOCKWF-1 full-book daily net, test years 2019-2024, frozen machine (sealed run)."""
    if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    f = _load_frozen()
    cfg = f.make_config(CORR_YEARS, post_pass=False)
    inp = f.load_inputs(cfg)
    m = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=CORR_YEARS,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    for k, v in f.LOADED.items():
        LOADED[f"clockwf1:{k}"] = v
    s = pd.Series(m.net["full"], index=list(inp.cal.days))
    return s.loc[[d.year in CORR_YEARS for d in s.index]]


# ------------------------------------------------------------------ signal


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """Signal arrays on the master (ZN) calendar."""

    days: tuple[date, ...]
    iv: FloatArray
    rv: FloatArray
    har: FloatArray
    vrp: FloatArray
    z: FloatArray
    z_strict: FloatArray
    fit: HarFit


def build_signal(cfg: Config, zn: LegMarks) -> Signal:
    """IV, RV, HAR forecast, VRP and z on the master calendar (R2-R7)."""
    days = zn.days
    iv = iv_at_marks(load_iv(cfg), days)
    rv = daily_rv(grid_matrix(load_minute_closes(cfg, zn), days))
    years = range(WARMUP_YEAR, cfg.end.year + 1)
    fit = fit_har(days, rv, years)
    har = har_forecast(days, rv, fit)
    vrp = iv * iv - har
    z = rolling_z(vrp)
    strict = np.where(np.array([d.year >= TRADE_START.year for d in days]), vrp, np.nan)
    return Signal(
        days=days,
        iv=iv,
        rv=rv,
        har=har,
        vrp=vrp,
        z=z,
        z_strict=rolling_z(strict),
        fit=fit,
    )


def signal_summary(sig: Signal, windows: Mapping[str, tuple[date, date]]) -> dict[str, Any]:
    """Coverage of the inputs per window (aggregates, no levels)."""
    out: dict[str, Any] = {
        "har_rows_by_year": {str(k): v for k, v in sig.fit.rows.items()},
        "har_years_fitted": sorted(sig.fit.coef),
        "har_nonpositive_forecasts": int((sig.har <= 0).sum()),
    }
    for w, (lo, hi) in windows.items():
        sel = np.array([lo <= d <= hi for d in sig.days], dtype=bool)
        zw = sig.z[sel]
        out[w] = {
            "sessions": int(sel.sum()),
            "iv_missing": int((~np.isfinite(sig.iv[sel])).sum()),
            "rv_missing": int((~np.isfinite(sig.rv[sel])).sum()),
            "z_missing": int((~np.isfinite(zw)).sum()),
            "z_share_above_1": r4(float((np.abs(zw[np.isfinite(zw)]) > 1).mean()))
            if np.isfinite(zw).any()
            else math.nan,
            "z_mean": r4(float(np.nanmean(zw))) if np.isfinite(zw).any() else math.nan,
        }
    return out


def arm_legs(
    sig: Signal, tm: Mapping[str, LegMarks]
) -> dict[str, dict[str, tuple[LegMarks, pd.Series]]]:
    """Leg marks and decisions of every arm and sensitivity (R8, R9)."""
    days = sig.days
    wl = week_last(days)
    every = np.ones(len(days), dtype=bool)
    trade_ok = np.array([d >= TRADE_START for d in days], dtype=bool)
    u = np.where(trade_ok, h1_units(sig.z), np.nan)
    u1 = np.where(trade_ok, s1_units(sig.z), np.nan)
    from2013 = np.array([d.year >= TRADE_START.year + 1 for d in days], dtype=bool)
    u_strict = np.where(from2013, h1_units(sig.z_strict), np.nan)  # R6: trading from 2013
    h1 = decisions(days, u, wl)
    return {
        "H1": {"ZN": (tm["ZN"], h1)},
        "S1": {"ZN": (tm["ZN"], decisions(days, u1, wl))},
        "S2": {"ZF": (tm["ZF"], h1), "ZB": (tm["ZB"], -h1)},
        "S3": {"ZN": (tm["ZN"], decisions(days, u, every))},
        "H1lag": {"ZN": (tm["ZN"], decisions(days, u, wl, lag=1))},
        "H1from2013": {"ZN": (tm["ZN"], decisions(days, u_strict, wl))},
    }


def engine_check(
    legs: Mapping[str, dict[str, tuple[LegMarks, pd.Series]]], costs: Mapping[str, float]
) -> dict[str, float]:
    """Largest |daily net| difference from ustalpha.screen.engine on validation and recent."""
    out: dict[str, float] = {}
    for arm in ("H1", "S2", "S3"):
        spec = legs[arm]
        for sample in ("validation", "recent"):
            lo, hi = WINDOWS[sample]
            mine = simulate_arm(spec, lo, hi, costs)
            cols = {}
            for root, (_, dec) in spec.items():
                cols[root] = dec
            tgt = pd.DataFrame(cols).sort_index().ffill().fillna(0.0)
            idx = pd.DatetimeIndex(
                [pd.Timestamp(d.isoformat() + " 14:00").tz_localize(NY) for d in tgt.index]
            )
            tgt.index = idx
            sim = engine.simulate(tgt, {r: engine.treasury(r) for r in spec}, sample=sample)
            ref = sim.daily["net_bp"]
            diff = (mine["net"] - ref.reindex(mine.index)).abs().max()
            out[f"{arm}:{sample}"] = float(diff)
    return out


# ------------------------------------------------------------------ run


def run(cfg: Config) -> dict[str, Any]:
    """The screen (default sealed run or the post-pass read)."""
    tm = load_treasury(cfg)
    desk = desk_cost.load()
    costs = {r: float(desk[r].order_cost_bp(K_DV01)) for r in ROOTS}
    sig = build_signal(cfg, tm["ZN"])
    legs = arm_legs(sig, tm)
    zn_ret = np.nan_to_num(tm["ZN"].ret, nan=0.0)
    wl = week_last(sig.days)
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "card": CARD,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_id": COST_ID,
        "unit": "yield bp per USD 3k DV01 unit; positions in units (fractional), weekly decisions",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "signal": signal_summary(sig, cfg.windows),
        "ic": {
            w: ic_stats(sig.days, sig.z, zn_ret, wl, lo=lo, hi=hi)
            for w, (lo, hi) in cfg.windows.items()
        },
        "arms": {},
        "sensitivity": {},
    }
    if not cfg.post_pass:
        results["engine_check_max_abs_diff"] = {
            k: r4(v) for k, v in engine_check(legs, costs).items()
        }
        if max(results["engine_check_max_abs_diff"].values()) > 1e-6:
            msg = "the simulator disagrees with ustalpha.screen.engine"
            raise AssertionError(msg)
    cw = None if cfg.post_pass else clockwf1_book()
    eom = (
        None
        if cfg.post_pass
        else pd.concat([reference.eom1_mtm("development"), reference.eom1_mtm("validation")])
    )
    for arm, spec in legs.items():
        st = {
            w: window_stats(simulate_arm(spec, lo, hi, costs))
            for w, (lo, hi) in cfg.windows.items()
        }
        a: dict[str, Any] = {"windows": st}
        if not cfg.post_pass:
            assert cw is not None
            assert eom is not None
            dev_daily = simulate_arm(spec, *WINDOWS["development"], costs)
            val_daily = simulate_arm(spec, *WINDOWS["validation"], costs)
            sub = subperiods(dev_daily)
            a["subperiods_dev_net"] = sub
            a["l0"] = l0_gates(st["development"], sub, int(st["validation"]["weeks"]))
            pooled = pd.concat([dev_daily["net"], val_daily["net"]])
            a["admission"] = admission(st, corr_series(pooled, eom))
            cont = simulate_arm(spec, TRADE_START, cfg.end, costs)["net"]
            mine = cont.reindex(cw.index).fillna(0.0)
            c = corr_series(mine, cw.astype(float))
            a["clockwf1_corr_2019_2024"] = r4(c)
            a["pass"] = bool(
                a["l0"]["pass"]
                and a["admission"]["batch16_admitted"]
                and a["admission"]["recent_net_gt_0"]
                and math.isfinite(c)
                and c < ADMIT_CORR
            )
        (results["arms"] if arm in ARMS else results["sensitivity"])[arm] = a
    for w in cfg.windows:
        ps = {k: p_two(results["arms"][k]["windows"][w].get("t_floored", math.nan)) for k in ARMS}
        adj = holm(ps)
        for k in ARMS:
            results["arms"][k]["windows"][w]["holm_p"] = adj.get(k, math.nan)
    if not cfg.post_pass:
        results["card_pass"] = bool(results["arms"]["H1"]["pass"])  # H1 alone decides (R16)
    results["loaded_max_date"] = max(LOADED.values())
    results["loaded"] = dict(sorted(LOADED.items()))
    if not cfg.post_pass and results["loaded_max_date"] >= "2025-01-01":
        msg = "seal breached"
        raise SealError(msg)
    return results


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else float(obj)
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    return obj


TRIAL_METRICS: Final = (
    ("weeks", "count", "weeks in window"),
    ("active_weeks", "count", "weeks with a position held"),
    ("mean_abs_position", "units", "mean |units held|, USD 3k DV01 units"),
    ("gross_bp_week", "bp", "gross bp per week"),
    ("net_bp_week", "bp", "net bp per week, desk-v1 per unit of position change"),
    ("gross_bp_per_unit_turnover", "bp", "gross bp per unit traded"),
    ("net_bp_per_unit_turnover", "bp", "net bp per unit traded"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("gross_over_rt", "ratio", "gross / non-roll desk-v1 cost (gross per unit RT / unit RT)"),
    ("net_stress_bp_week", "bp", "net bp per week, one tick + USD 1.25 per side stress"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok)."""
    rows: list[dict[str, Any]] = []
    groups = [(a, s, "") for a, s in results["arms"].items()]
    groups += [(a, s, "sensitivity (not in Holm), ") for a, s in results["sensitivity"].items()]
    for arm, a, tag in groups:
        for w, st in a["windows"].items():
            for metric, unit, note in TRIAL_METRICS:
                v = st.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                rows.append(
                    {
                        "candidate_id": f"{CARD}/{arm}/{VARIANT}",
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": float(v),
                        "unit": unit,
                        "n_obs": int(st["weeks"]),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": f"L0 batch 50 screen K: {tag}{note}",
                    }
                )
    for w, ic in results["ic"].items():
        v = ic.get("ic")
        if v is None or not math.isfinite(float(v)):
            continue
        rows.append(
            {
                "candidate_id": f"{CARD}/H1/{VARIANT}",
                "run_id": RUN_ID,
                "sample": w,
                "metric": "ic",
                "value": float(v),
                "unit": "corr",
                "n_obs": int(ic["n"]),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": "L0 batch 50 screen K: Pearson IC of z with next-week ZN return",
            }
        )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--post-pass-read`` (default off)."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single later read (2025-01-01..2026-11-30); refused without an H1 pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, results_path: Path | None = None) -> int:
    """Run the default screen, or the post-pass read when its flag is given and allowed."""
    args = parse_args(argv)
    if args.post_pass_read and not post_pass_allowed(results_path or HERE / OUT_DEFAULT):
        msg = "post-pass read refused: results.json records no H1 pass of TVRP-1"
        raise PostPassRefusedError(msg)
    cfg = make_config(post_pass=args.post_pass_read)
    results = _clean(run(cfg))
    (HERE / cfg.out_name).write_text(json.dumps(results, indent=1) + "\n")
    if not cfg.post_pass:
        rows = trial_rows(results, results["code_sha256"])
        (HERE / TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {cfg.out_name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
