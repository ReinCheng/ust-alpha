"""INTRAGP-1 build A (batch 53): the intraday level forecast, stage 0 (information coefficient).

Binding text: ``research/signals/L0/batch_2026-12-10_b53_intragp.md`` (card INTRAGP-1) and
``research/ideas/deep_2026-12-10/INTRADAY_GP.md`` section 5. The rulings are in ``RULINGS`` below
and in ``results.json``. Run from the repository root::

    uv run --locked python research/signals/L0/claude/b53a/run_b53a.py

What it does. The INTRA-1 engine (``research/signals/INTRA-1/claude/intra1.py``, commit 6e46071)
and its holdout wrapper (``holdout_intra1.py``, for the end-dated loaders and the data hygiene 1-4
of ``HOLDOUT.md``) are imported unchanged: sessions, input blocks A-E, the INTRA-1 30-minute
targets and the standardiser are theirs. New here: the level target (mean of the ZN and ZF
30-minute returns, each divided by its trailing 60-session sd at the same clock), three fixed
models (ridge with lambda = 100 n, a sign-ensemble, INTRA-1's M2 gradient boosting with 300
iterations), the equal-weight z-scored primary forecast, the annual expanding walk-forward from
2010-06-07 with out-of-sample years 2014-2024, and the stage-0 IC table and gate. Every bar, roll
and calendar row dated after 2024-12-31 is dropped at read; nothing dated 2025-01-01 or later is
loaded, and no IC or return on or after it is computed.

Money is computed only if stage 0 passes (the card's kill rule). Outputs: ``results.json`` and
``trials.jsonl`` beside this file (aggregates only: no price, no cost level or cost parameter) and
the out-of-sample forecast series under ``runs/b53a/`` (not committed; its sha256 is recorded).
"""

import argparse
import hashlib
import importlib.util
import json
import logging
import math
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final, Self

import numpy as np
import numpy.typing as npt
import pandas as pd
from threadpoolctl import threadpool_limits

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.decisions import validate_trial

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Json = dict[str, Any]

LOG: Final = logging.getLogger("b53a")

HERE: Final = Path(__file__).resolve().parent
INTRA1: Final = REPO_ROOT / "research" / "signals" / "INTRA-1"
WRAPPER_PATH: Final = INTRA1 / "holdout_intra1.py"
ENGINE_PATH: Final = INTRA1 / "claude" / "intra1.py"
INTRA1_HOLDOUT_A: Final = INTRA1 / "holdout_a" / "results.json"
EXTRACT: Final = DATA_DIR / "studies" / "intra1_hb"
FORECAST_DIR: Final = REPO_ROOT / "runs" / "b53a"
FORECAST_FILE: Final = "intragp1_forecast_b53a.parquet"


def _load_module(name: str, path: Path) -> ModuleType:
    """Import a study module from its file, unchanged."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


H: Final = _load_module("intra1_holdout_wrapper_b53a", WRAPPER_PATH)
E: Final = H.E  # the INTRA-1 engine as the wrapper imported it

CARD: Final = "INTRAGP-1"
BUILD: Final = "b53a"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)  # nothing on or after this date is loaded
DATA_END: Final = date(2024, 12, 31)
FIT_START: Final = date(2010, 6, 7)
OOS_YEARS: Final = tuple(range(2014, 2025))
WINDOWS: Final[dict[str, tuple[int, ...]]] = {
    "2014-2018": tuple(range(2014, 2019)),
    "2019-2022": tuple(range(2019, 2023)),
    "2023-2024": (2023, 2024),
}
SAMPLE_OF: Final = {"2014-2018": "development", "2019-2022": "validation", "2023-2024": "recent"}
H_MIN: Final = 30
SD_SESSIONS: Final = 60
SD_MIN_OBS: Final = 40
RIDGE_LAMBDA: Final = 100
M2_ITER: Final = 300
FIT_THREADS: Final = int(H.FIT_THREADS)  # 3, as INTRA-1's round-6 and holdout fits
GATE_IC: Final = 0.020
GATE_WINDOWS: Final = ("2014-2018", "2023-2024")
REPRO_YEARS: Final = (2016, 2017, 2018)
REPRO_TOL: Final = 0.002
MODELS: Final = ("ridge", "sign", "m2")
ARM_OF: Final = {"primary": "primary", "ridge": "S3", "sign": "S4", "m2": "S5"}
OWN_ROOTS: Final = ("ZN", "ZF")

RULINGS: Final = (
    "1 Sign and units: every return is the INTRA-1 engine's (P_exit / P_entry - 1) x 1e4 / D "
    "(D = 6.3 ZN, 4.4 ZF), the 'yield bp' of INTRA-1 with the price sign; the card's 'yield "
    "changes' are read as this price-signed bp, so a forecast > 0 predicts a price rise (long).",
    "2 Sessions and hygiene: the decision rows are INTRA-1's ZN kept sessions on the 08:30-14:25 "
    "5-minute grid with the holdout hygiene 1-4 of INTRA-1 HOLDOUT.md (weekend roll rows removed, "
    "fixed half-day list plus the engine's half-day and coverage rule, roll days dropped, "
    "days_to_me from the reference roll table). The ZF return of a row is ZF's own front on the "
    "same session date, missing when ZF's session is not kept (roll, half day, coverage).",
    "3 Level target: for each root, the 30-minute return of INTRA-1 (fill at the close of minute "
    "t+1, exit at the close of minute t+31) divided by its sample sd (ddof 1) at the same clock "
    "over the previous 60 rows of kept ZN sessions (the current session excluded), needing at "
    "least 40 finite values and a full 60-session lookback; the level target is the mean of the "
    "two scaled returns and is missing (never trained on) unless both exist.",
    "4 Training rows for forecast year Y: every decision row of a kept session from 2010-06-07 to "
    "31 December Y-1 with a finite level target (annual expanding refit; the first out-of-sample "
    "year is 2014). Inputs are INTRA-1 blocks A-E (70 inputs, h = 30 versions of evt_in_h and "
    "prev_target_h) from the engine's matrix_for, standardised by the engine's Standardiser "
    "(winsorise at the training 1st/99th percentiles, z-score with the training mean and sd, "
    "missing and zero-variance inputs set to 0) for all three models.",
    "5 Ridge (S3): sklearn Ridge with intercept, alpha = 100 x n_train on the standardised "
    "inputs (the engine's make_model M1, value 100).",
    "6 Sign-ensemble (S4): slope_j = univariate OLS slope (with intercept) of the level target on "
    "standardised input j in the training rows; s = (1/70) x sum_j sign(slope_j) x z_j over all "
    "70 inputs (a zero-variance input contributes 0); forecast = a + b x s with a, b from the OLS "
    "of the level target on s in the training rows.",
    "7 M2 (S5): the engine's make_model M2 with 300 iterations (max depth 3, learning rate 0.05, "
    "l2 1.0, early stopping off, min samples per leaf 2000, seed 20261207), 3 OpenMP threads as "
    "INTRA-1 fitted it, target = the level target.",
    "8 z-scoring: z_k = (forecast_k - mean of model k's in-sample fitted values) / sd (ddof 0) of "
    "those fitted values. The mean is removed because the card's 'z-scored' needs a centre and "
    "ridge at lambda = 100 n has an in-sample fitted mean (its intercept, the training drift) "
    "several times its fitted sd (ratios in results.json fits); without centring the forecast "
    "would be a near-constant long. Primary f = (z_ridge + z_sign + z_m2) / 3; sd_fit = sd of "
    "the in-sample fitted f (stored in the forecast file for the trading rule x* = f / sd_fit).",
    "9 IC: Spearman (average ranks) over every decision row of the window where forecast and "
    "target are finite, pooled over the window's rows (not an average of yearly ICs); 72 "
    "decisions a session including 14:25, whose 30-minute target ends at 14:56, as INTRA-1's IC. "
    "The ZN target is INTRA-1's h = 30 target; the ZF IC uses the same rows where ZF's session "
    "is kept. Model ICs (S3-S5) use the z-scored forecasts that enter f (per year identical to "
    "the raw forecasts' ICs).",
    "10 Gate: stage 0 passes only if the primary forecast's pooled ZN IC is >= 0.020 (unrounded, "
    "inclusive) in both 2014-2018 and 2023-2024. ZF, the models, 2019-2022 and the bootstrap t "
    "(INTRA-1's 5-session moving-block bootstrap, 2000 draws, primary pooled only) are reported "
    "and never decide.",
    "11 Seal: bars, rolls and the reference roll table are filtered at read to sessions on or "
    "before 2024-12-31 and checked; the four public schedule files (BLS 08:30, coupon auctions, "
    "FOMC, Fed Treasury operations) are read whole and rows after 2024-12-31 dropped before use. "
    "The extract is INTRA-1's holdout-B extract (intra1_hb), read only to 2024-12-31. The BLS, "
    "auction and FOMC files must hold rows in every forecast year; the Fed Treasury operation "
    "file is exempt from that check because it holds no Treasury operation dated in 2015 (the "
    "same file INTRA-1 used; on such days the engine sets to/since_fedop to the 480-minute cap).",
    "12 Reproduction check: INTRA-1's M2 300 on its own raw ZN h = 30 target, walk-forward "
    "2016-2018 on these inputs, must give the pooled 2016-2018 ZN IC that INTRA-1's holdout A "
    "reported with the same hygiene (tuning_ic_with_hygiene) within 0.002.",
    "13 Trials: stage-0 rows use candidate INTRAGP-1/IC0/b53a with the forecast, target and "
    "window in the metric name (spearman_ic_<root>_<forecast>[_y<year>]), sample development "
    "(2014-2018 and its years), validation (2019-2022) or recent (2023-2024), cost_id desk-v1 as "
    "the card's decision cost (no cost enters an IC).",
)


class SealError(RuntimeError):
    """A row dated on or after the seal (2025-01-01) was about to be used."""


def check_end(end: date) -> None:
    """Refuse any data end on or after the seal."""
    if end >= SEAL:
        msg = f"data end {end} is on or after the seal {SEAL}"
        raise SealError(msg)


def guard_dates(name: str, days: Sequence[date], end: date = DATA_END) -> date | None:
    """Raise ``SealError`` if any date in ``days`` is after ``end``; return the latest date."""
    if not len(days):
        return None
    last = max(days)
    if last > end:
        msg = f"{name}: a row dated {last} after {end} was loaded"
        raise SealError(msg)
    return last


# ------------------------------------------------------------------ data


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """The engine's bases for ZN and ZF and what was loaded."""

    bases: Mapping[str, Any]
    latest_loaded: Mapping[str, str]
    sessions_by_reason: Mapping[str, Mapping[str, int]]


def read_calendars(directory: Path, end: date) -> Any:
    """The four event calendars with every row after ``end`` dropped, as engine ``Calendars``."""
    check_end(end)
    cal = directory / "calendars"
    last = end.isoformat()

    def cut(frame: pd.DataFrame, col: str) -> pd.DataFrame:
        keep = frame[col].astype(str).str.slice(0, 10) <= last
        return pd.DataFrame(frame.loc[keep].reset_index(drop=True))

    bls = cut(pd.read_csv(cal / "us_bls_0830.csv", dtype=str), "date")
    auc = cut(pd.read_csv(H.auction_file(directory), dtype=str), "auction_date")
    fomc = cut(pd.read_csv(cal / "fomc_events.csv", dtype=str), "date")
    ops = cut(pd.read_csv(cal / "fed_tsy_ops.csv", dtype=str, comment="#"), "operationDate")
    for name, table, col in (
        ("us_bls_0830", bls, "date"),
        ("coupon_auctions", auc, "auction_date"),
        ("fomc_events", fomc, "date"),
    ):
        have = {int(str(d)[:4]) for d in table[col]}
        if missing := [y for y in OOS_YEARS if y not in have]:
            msg = f"calendar {name} has no rows in {missing}"
            raise ValueError(msg)
    return H.calendars_from_frames(bls, auc, fomc, ops, end)


def calendar_last_date(cal: Any) -> date | None:
    """Latest date in the calendars' events."""
    days = [d for ev in cal.events.values() for d in ev]
    return max(days) if days else None


def load_inputs(directory: Path = EXTRACT, end: date = DATA_END) -> Inputs:
    """Load the extract to ``end`` with INTRA-1's hygiene 1-4 and build the ZN and ZF bases."""
    check_end(end)
    cal = read_calendars(directory, end)
    rolls, _ = H.load_rolls(directory, end, weekend_filter=True)
    latest: dict[str, str] = {}
    guard = guard_dates("rolls", list(pd.to_datetime(rolls["session_date"]).dt.date), end)
    latest["rolls"] = str(guard)
    panels = {}
    for r in (*E.RATES, *E.CROSS):
        panels[r] = H.load_panel(directory, r, H.front_map(rolls, r), end)
        latest[f"bars_{r}"] = str(guard_dates(f"bars {r}", panels[r].sessions, end))
    latest["calendars"] = str(guard_dates("calendars", [calendar_last_date(cal) or end], end))
    fixed = H.fixed_half_days(H.START, end)
    ref = H.ref_sessions(H.REF_ROLLS, H.month_end(end))
    latest["ref_roll_table"] = str(guard_dates("reference roll table", ref, end))
    with H.engine_hygiene(fixed, ref):
        bases = {r: E.build_base(panels, cal, own=r) for r in OWN_ROOTS}
    reasons: dict[str, dict[str, int]] = {}
    for r, b in bases.items():
        cnt: dict[str, int] = {}
        for d, why in b.reasons.items():
            if FIT_START <= d <= end:
                cnt[why] = cnt.get(why, 0) + 1
        reasons[r] = dict(sorted(cnt.items()))
    return Inputs(bases=bases, latest_loaded=latest, sessions_by_reason=reasons)


# ------------------------------------------------------------------ design


@dataclass(frozen=True, slots=True, kw_only=True)
class Design:
    """INTRA-1's h = 30 ZN matrix plus the aligned ZF target and the level target (rows alike)."""

    m: Any  # engine Matrix: x (inputs), y (ZN 30-minute target), sess, dates, year, offset
    y_zf: FloatArray  # (n,) ZF 30-minute target on the same rows, NaN when ZF's session is dropped
    level: FloatArray  # (n,) level target
    sd_zn: FloatArray  # (n,) trailing same-clock sd used to scale the ZN target
    sd_zf: FloatArray  # (n,)


def trailing_sd(y: FloatArray, n_prev: int = SD_SESSIONS, min_obs: int = SD_MIN_OBS) -> FloatArray:
    """Same-column sample sd (ddof 1) over the previous ``n_prev`` rows; row i itself excluded.

    ``y`` is (sessions, clock times). Rows with fewer than ``n_prev`` earlier rows, or fewer than
    ``min_obs`` finite values in the window, are NaN. The value at row i uses rows i-n_prev..i-1.
    """
    k, g = y.shape
    out = np.full((k, g), np.nan)
    if k <= n_prev:
        return out
    win = np.lib.stride_tricks.sliding_window_view(y, n_prev, axis=0)[: k - n_prev]
    cnt = np.isfinite(win).sum(axis=2)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.nansum(win, axis=2) / cnt
        ss = np.nansum((win - mean[:, :, None]) ** 2, axis=2)
        sd = np.sqrt(ss / (cnt - 1))
    out[n_prev:] = np.where(cnt >= min_obs, sd, np.nan)
    return out


def build_design(
    bases: Mapping[str, Any], n_prev: int = SD_SESSIONS, min_obs: int = SD_MIN_OBS
) -> Design:
    """The decision matrix (ZN rows), the aligned ZF target and the level target (ruling 3)."""
    zn, zf = bases["ZN"], bases["ZF"]
    m = E.matrix_for(zn, H_MIN)
    y_n = np.asarray(zn.target[H_MIN], dtype=np.float64)
    pos_f = {d: i for i, d in enumerate(zf.dates)}
    align = np.array([pos_f.get(d, -1) for d in zn.dates], dtype=np.int64)
    y_f = E._take(np.asarray(zf.target[H_MIN], dtype=np.float64), align)
    sd_n = trailing_sd(y_n, n_prev, min_obs)
    sd_f = trailing_sd(y_f, n_prev, min_obs)
    with np.errstate(invalid="ignore", divide="ignore"):
        level = 0.5 * (y_n / sd_n + y_f / sd_f)
    level = np.where(np.isfinite(level), level, np.nan)
    return Design(
        m=m,
        y_zf=y_f.reshape(-1),
        level=level.reshape(-1),
        sd_zn=sd_n.reshape(-1),
        sd_zf=sd_f.reshape(-1),
    )


# ------------------------------------------------------------------ models


@dataclass(frozen=True, slots=True, kw_only=True)
class SignEnsemble:
    """Sign-ensemble (ruling 6): weights sign(slope_j) / p, then a + b x score."""

    w: FloatArray
    a: float
    b: float

    @classmethod
    def fit(cls, z: FloatArray, y: FloatArray) -> Self:
        """Fit on standardised training inputs ``z`` (n, p) and target ``y`` (n,)."""
        zc = z - z.mean(axis=0)
        yc = y - y.mean()
        var = np.einsum("ij,ij->j", zc, zc)
        cov = zc.T @ yc
        slope = np.divide(cov, var, out=np.zeros_like(cov), where=var > 0)
        w = np.sign(slope) / z.shape[1]
        s = z @ w
        sc = s - s.mean()
        den = float(sc @ sc)
        b = float(sc @ yc) / den if den > 0 else 0.0
        return cls(w=w, a=float(y.mean()) - b * float(s.mean()), b=b)

    def predict(self, z: FloatArray) -> FloatArray:
        """Forecast for standardised inputs ``z``."""
        return np.asarray(self.a + self.b * (z @ self.w), dtype=np.float64)


@dataclass(frozen=True, slots=True, kw_only=True)
class YearFit:
    """One forecast year: out-of-sample z-scores of each model, the primary f and diagnostics."""

    year: int
    test_idx: IntArray
    z: Mapping[str, FloatArray]  # model -> out-of-sample z-score
    f: FloatArray
    sd_fit: float
    n_train: int
    train_first: date
    train_last: date
    fitted_mean_over_sd: Mapping[str, float]


def _fit_predict(name: str, ztr: FloatArray, ytr: FloatArray, zte: FloatArray) -> tuple[
    FloatArray, FloatArray
]:  # fmt: skip
    """In-sample fitted values and out-of-sample forecasts of one model."""
    match name:
        case "ridge":
            model = E.make_model(E.Spec(kind="M1", value=RIDGE_LAMBDA), len(ytr))
        case "sign":
            se = SignEnsemble.fit(ztr, ytr)
            return se.predict(ztr), se.predict(zte)
        case "m2":
            model = E.make_model(E.Spec(kind="M2", value=M2_ITER), len(ytr))
        case _:
            msg = f"unknown model {name}"
            raise ValueError(msg)
    with threadpool_limits(limits=FIT_THREADS):
        model.fit(ztr, ytr)
        fitted = np.asarray(model.predict(ztr), dtype=np.float64)
        pred = np.asarray(model.predict(zte), dtype=np.float64)
    return fitted, pred


def train_rows(d: Design, year: int) -> IntArray:
    """Training rows for forecast ``year`` (ruling 4); refuses any row dated in or after it."""
    m = d.m
    sess_ok = np.array([s >= FIT_START for s in m.dates])
    train = np.flatnonzero((m.year < year) & sess_ok[m.sess] & np.isfinite(d.level))
    if len(train) == 0:
        msg = f"no training rows for {year}"
        raise ValueError(msg)
    if max(m.dates[int(s)] for s in np.unique(m.sess[train])) >= date(year, 1, 1):
        msg = f"training for {year} reaches into {year}"
        raise AssertionError(msg)
    return train


def fit_year(d: Design, year: int, models: Sequence[str] = MODELS) -> YearFit:
    """Fit the models on the training rows of ``year`` and z-score their forecasts (ruling 8)."""
    m = d.m
    train = train_rows(d, year)
    test = np.flatnonzero(m.year == year)
    std = E.Standardiser.fit(m.x[train])
    ztr = std.transform(m.x[train]).astype(np.float64)
    zte = std.transform(m.x[test]).astype(np.float64)
    ytr = d.level[train]
    z: dict[str, FloatArray] = {}
    z_fit: dict[str, FloatArray] = {}
    ratio: dict[str, float] = {}
    for name in models:
        fitted, pred = _fit_predict(name, ztr, ytr, zte)
        mu, sd = float(fitted.mean()), float(fitted.std())
        if not sd > 0:
            msg = f"{name} {year}: zero in-sample fitted sd"
            raise ValueError(msg)
        z[name] = (pred - mu) / sd
        z_fit[name] = (fitted - mu) / sd
        ratio[name] = mu / sd
    f = np.mean([z[k] for k in models], axis=0)
    f_fit = np.mean([z_fit[k] for k in models], axis=0)
    days = [m.dates[int(s)] for s in np.unique(m.sess[train])]
    return YearFit(
        year=year,
        test_idx=test,
        z=z,
        f=np.asarray(f, dtype=np.float64),
        sd_fit=float(f_fit.std()),
        n_train=len(train),
        train_first=min(days),
        train_last=max(days),
        fitted_mean_over_sd=ratio,
    )


def assemble(n: int, fits: Sequence[YearFit]) -> dict[str, FloatArray]:
    """Full-length forecast arrays (NaN outside the forecast years): primary, models, sd_fit."""
    out = {k: np.full(n, np.nan) for k in ("primary", *MODELS, "sd_fit")}
    for ft in fits:
        out["primary"][ft.test_idx] = ft.f
        out["sd_fit"][ft.test_idx] = ft.sd_fit
        for k in MODELS:
            out[k][ft.test_idx] = ft.z[k]
    return out


# ------------------------------------------------------------------ stage 0


def ic_table(
    d: Design, fc: Mapping[str, FloatArray], years: Sequence[int] = OOS_YEARS
) -> dict[str, Any]:
    """Pooled and by-year Spearman IC of every forecast on the ZN and ZF 30-minute returns."""
    m = d.m
    targets = {"ZN": m.y, "ZF": d.y_zf}
    out: dict[str, Any] = {}
    for root, y in targets.items():
        out[root] = {}
        for name in ("primary", *MODELS):
            f = fc[name]
            row: dict[str, Any] = {"pooled": {}, "by_year": {}}
            for w, ys in WINDOWS.items():
                sel = np.isin(m.year, ys) & np.isfinite(f) & np.isfinite(y)
                row["pooled"][w] = {"ic": E.spearman(f[sel], y[sel]), "n": int(sel.sum())}
            for yr in years:
                sel = (m.year == yr) & np.isfinite(f) & np.isfinite(y)
                row["by_year"][str(yr)] = {"ic": E.spearman(f[sel], y[sel]), "n": int(sel.sum())}
            out[root][ARM_OF[name]] = row
    return out


def bootstrap_primary(d: Design, f: FloatArray) -> dict[str, Any]:
    """INTRA-1's session-block bootstrap of the primary pooled IC (reported, never decides)."""
    m = d.m
    out: dict[str, Any] = {}
    for root, y in (("ZN", m.y), ("ZF", d.y_zf)):
        out[root] = {}
        for w, ys in WINDOWS.items():
            sel = np.isin(m.year, ys)
            out[root][w] = E.ic_bootstrap(f[sel], y[sel], m.sess[sel])
    return out


def stage0_gate(table: Mapping[str, Any]) -> dict[str, Any]:
    """Ruling 10: both pooled primary ZN ICs (2014-2018 and 2023-2024) must be >= 0.020."""
    ics = {w: float(table["ZN"]["primary"]["pooled"][w]["ic"]) for w in GATE_WINDOWS}
    checks = {w: bool(math.isfinite(v) and v >= GATE_IC) for w, v in ics.items()}
    return {
        "threshold": GATE_IC,
        "ic": ics,
        "pass_2014_2018": checks["2014-2018"],
        "pass_2023_2024": checks["2023-2024"],
        "pass": all(checks.values()),
    }


def level_ic(d: Design, fc: Mapping[str, FloatArray]) -> dict[str, Any]:
    """Pooled IC of each forecast on the level target it was fitted to (diagnostic)."""
    m = d.m
    out: dict[str, Any] = {}
    for name in ("primary", *MODELS):
        f = fc[name]
        out[ARM_OF[name]] = {
            w: E.spearman(f[np.isin(m.year, ys)], d.level[np.isin(m.year, ys)])
            for w, ys in WINDOWS.items()
        }
    return out


def model_correlations(fits: Sequence[YearFit]) -> dict[str, dict[str, float]]:
    """Pearson correlation of the out-of-sample model z-scores, by year (diagnostic)."""
    out: dict[str, dict[str, float]] = {}
    for ft in fits:
        c = np.corrcoef(np.vstack([ft.z[k] for k in MODELS]))
        out[str(ft.year)] = {
            "ridge_sign": float(c[0, 1]),
            "ridge_m2": float(c[0, 2]),
            "sign_m2": float(c[1, 2]),
        }
    return out


def reproduce_intra1(d: Design) -> dict[str, Any]:
    """Ruling 12: INTRA-1's M2 300 on its own ZN h = 30 target, pooled 2016-2018 IC."""
    m = d.m
    spec = next(s for s in E.SPECS if s.label == f"M2_iter={M2_ITER}")
    with threadpool_limits(limits=FIT_THREADS):
        fits = E.walk_forward(m, spec, REPRO_YEARS)
    f, _ = E.assemble(m, fits)
    sel = np.isin(m.year, REPRO_YEARS)
    got = E.spearman(f[sel], m.y[sel])
    ref = json.loads(INTRA1_HOLDOUT_A.read_text())
    want = float(ref["horizons"]["h30"]["tuning_ic_with_hygiene"]["ic"])
    return {
        "ic_2016_2018": got,
        "intra1_reported": want,
        "abs_diff": abs(got - want),
        "tolerance": REPRO_TOL,
        "ok": bool(abs(got - want) <= REPRO_TOL),
        "n": int((sel & np.isfinite(f) & np.isfinite(m.y)).sum()),
    }


def forecast_frame(d: Design, fc: Mapping[str, FloatArray]) -> pd.DataFrame:
    """Out-of-sample rows: decision time (UTC) and f, the model z-scores and sd_fit."""
    m = d.m
    idx = np.flatnonzero(np.isfinite(fc["primary"]))
    utc = pd.to_datetime(E.decision_utc_ns(m, idx), utc=True)
    frame = pd.DataFrame(
        {
            "decision_utc": utc,
            "f": fc["primary"][idx],
            "z_ridge": fc["ridge"][idx],
            "z_sign": fc["sign"][idx],
            "z_m2": fc["m2"][idx],
            "sd_fit": fc["sd_fit"][idx],
        }
    )
    if frame["decision_utc"].max() >= pd.Timestamp(SEAL, tz="UTC"):
        msg = "a forecast row on or after the seal"
        raise SealError(msg)
    return frame


def sha256_file(path: Path) -> str:
    """sha256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ outputs


def _clean(x: Any) -> Any:
    if isinstance(x, Mapping):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, float | np.floating):
        v = float(x)
        return round(v, 6) if math.isfinite(v) else None
    return x


def trial_rows(table: Mapping[str, Any], boot: Mapping[str, Any], code: str) -> list[Json]:
    """Stage-0 trial records (ruling 13)."""
    cid = f"{CARD}/IC0/{BUILD}"
    note = f"L0 batch 53 build A (Claude), {CARD} stage 0; rulings in L0/claude/b53a/results.json"
    rows: list[Json] = []

    def add(sample: str, metric: str, value: float, unit: str, n: int) -> None:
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
                "note": note,
            }
        )

    for root, per in table.items():
        r = root.lower()
        for arm, row in per.items():
            for w, v in row["pooled"].items():
                if v["ic"] is not None and math.isfinite(v["ic"]):
                    add(SAMPLE_OF[w], f"spearman_ic_{r}_{arm}", v["ic"], "ratio", v["n"])
            for yr, v in row["by_year"].items():
                w = next(k for k, ys in WINDOWS.items() if int(yr) in ys)
                if v["ic"] is not None and math.isfinite(v["ic"]):
                    add(SAMPLE_OF[w], f"spearman_ic_{r}_{arm}_y{yr}", v["ic"], "ratio", v["n"])
    for root, per in boot.items():
        for w, v in per.items():
            add(SAMPLE_OF[w], f"spearman_ic_t_{root.lower()}_primary", v["t"], "t", v["n"])
    for t in rows:
        if problems := validate_trial(t):
            msg = f"invalid trial {t['metric']}: {problems}"
            raise ValueError(msg)
    return rows


def run() -> dict[str, Any]:
    """Stage 0 end to end; returns the results (money only if the gate passes)."""
    t0 = time.monotonic()
    check_end(DATA_END)
    LOG.info("loading inputs to %s", DATA_END)
    inp = load_inputs()
    d = build_design(inp.bases)
    LOG.info("design ready (%.0fs)", time.monotonic() - t0)
    repro = reproduce_intra1(d)
    LOG.info("INTRA-1 reproduction ok=%s (%.0fs)", repro["ok"], time.monotonic() - t0)
    fits = []
    for y in OOS_YEARS:
        fits.append(fit_year(d, y))
        LOG.info("fitted %d (%.0fs)", y, time.monotonic() - t0)
    fc = assemble(len(d.m.y), fits)
    table = ic_table(d, fc)
    gate = stage0_gate(table)
    boot = bootstrap_primary(d, fc["primary"])
    LOG.info("stage 0 pass=%s (%.0fs)", gate["pass"], time.monotonic() - t0)
    frame = forecast_frame(d, fc)
    FORECAST_DIR.mkdir(parents=True, exist_ok=True)
    fpath = FORECAST_DIR / FORECAST_FILE
    frame.to_parquet(fpath, index=False)
    code = sha256_file(Path(__file__))
    m = d.m
    years_of = np.array([s.year for s in m.dates])
    res: dict[str, Any] = {
        "card": CARD,
        "build": BUILD,
        "run_id": RUN_ID,
        "code_sha256": code,
        "engine_sha256": sha256_file(ENGINE_PATH),
        "wrapper_sha256": sha256_file(WRAPPER_PATH),
        "rulings": list(RULINGS),
        "config": {
            "data_end": DATA_END.isoformat(),
            "seal": SEAL.isoformat(),
            "fit_start": FIT_START.isoformat(),
            "oos_years": list(OOS_YEARS),
            "windows": {w: list(ys) for w, ys in WINDOWS.items()},
            "horizon_min": H_MIN,
            "sd_sessions": SD_SESSIONS,
            "sd_min_obs": SD_MIN_OBS,
            "ridge_lambda_x_n": RIDGE_LAMBDA,
            "m2_iter": M2_ITER,
            "fit_threads": FIT_THREADS,
            "inputs": list(m.names),
            "extract": "data/studies/intra1_hb (read to 2024-12-31)",
        },
        "data": {
            "latest_loaded": dict(inp.latest_loaded),
            "zn_sessions_by_reason_2010_06_07_to_2024": dict(inp.sessions_by_reason["ZN"]),
            "zf_sessions_by_reason_2010_06_07_to_2024": dict(inp.sessions_by_reason["ZF"]),
            "kept_zn_sessions_by_year": {
                str(y): int((years_of == y).sum()) for y in sorted(set(years_of.tolist()))
            },
            "decision_rows": len(m.y),
            "level_target_finite_rows": int(np.isfinite(d.level).sum()),
            "zf_target_finite_rows": int(np.isfinite(d.y_zf).sum()),
        },
        "intra1_reproduction": repro,
        "fits": {
            str(ft.year): {
                "n_train": ft.n_train,
                "train_first": ft.train_first.isoformat(),
                "train_last": ft.train_last.isoformat(),
                "n_test": len(ft.test_idx),
                "sd_fit": ft.sd_fit,
                "fitted_mean_over_fitted_sd": dict(ft.fitted_mean_over_sd),
            }
            for ft in fits
        },
        "model_z_correlation_by_year": model_correlations(fits),
        "stage0": {
            "ic": table,
            "bootstrap_primary": boot,
            "ic_on_level_target_diagnostic": level_ic(d, fc),
            "gate": gate,
        },
        "forecast_file": {
            "path": f"runs/b53a/{FORECAST_FILE}",
            "sha256": sha256_file(fpath),
            "f_float64_sha256": hashlib.sha256(
                np.ascontiguousarray(frame["f"].to_numpy(dtype=np.float64)).tobytes()
            ).hexdigest(),
            "rows": len(frame),
            "first_decision_utc": frame["decision_utc"].min().isoformat(),
            "last_decision_utc": frame["decision_utc"].max().isoformat(),
            "columns": list(frame.columns),
        },
    }
    if gate["pass"]:
        res["verdict"] = "stage 0 passed: money tests required (not implemented in this run)"
        res["money"] = None
        msg = "stage 0 passed; the money tests must be added before this card can be decided"
        raise NotImplementedError(msg)
    res["verdict"] = (
        "rejected at stage 0: the primary forecast's pooled ZN IC is below 0.020 in "
        + " and ".join(w for w in GATE_WINDOWS if not gate[f"pass_{w.replace('-', '_')}"])
        + "; no money computed (card kill rule)"
    )
    res["money"] = None
    res["trials"] = trial_rows(table, boot, code)
    return res


def main(argv: Sequence[str] | None = None) -> int:
    """Run stage 0 and write ``results.json`` and ``trials.jsonl``."""
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    res = run()
    trials = res.pop("trials")
    (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1) + "\n")
    (HERE / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))
    LOG.info("wrote results.json and %d trials", len(trials))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
