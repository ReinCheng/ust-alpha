"""INTRAGP-1 build B (batch 53): the walk-forward level forecast and its stage-0 IC gate.

Binding text: card INTRAGP-1 of ``research/signals/L0/batch_2026-12-10_b53_intragp.md`` and
section 5 of ``research/ideas/deep_2026-12-10/INTRADAY_GP.md``; the numbered rulings are
``RULINGS`` below (also written to ``results.json``). The INTRA-1 input blocks A-E come from the
INTRA-1 Codex build (``research/signals/INTRA-1/codex/intra1.py``, imported unchanged; its sha256 is
recorded), run on the INTRA-1 holdout-B extract with its last session set to 2024-12-31, so no bar,
roll row or calendar row dated 2025-01-01 or later is read. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b53b/run_b53b.py

Stage 0 is computed first: Spearman IC of the primary forecast on the ZN 30-minute return (fill at
the close of minute t+1, exit 30 minutes later), pooled 2014-2018 and 2023-2024, gate >= 0.020 on
both. Money is computed only if both pass. Outputs: ``results.json``, ``trials.jsonl`` and the
forecast series under ``runs/b53b/`` (not committed; its sha256 is in ``results.json``). Outputs are
aggregates only (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import logging
import math
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import rankdata

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.decisions import validate_trial

type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]
type Json = dict[str, Any]

HERE: Final = Path(__file__).resolve().parent
CODEX_PATH: Final = REPO_ROOT / "research" / "signals" / "INTRA-1" / "codex" / "intra1.py"
EXTRACT: Path = DATA_DIR / "studies" / "intra1_hb"  # module-level so the tests can move it
DEV_EXTRACT: Path = DATA_DIR / "studies" / "intra1"
RUNS: Path = REPO_ROOT / "runs" / "b53b"
FORECAST_FILE: Final = "intragp1_b53b_forecast.parquet"

CARD: Final = "INTRAGP-1"
BUILD: Final = "b53b"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)  # nothing on or after this date is loaded
END: Final = date(2024, 12, 31)
START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
OOS_YEARS: Final = tuple(range(2014, 2025))
WINDOWS: Final[dict[str, tuple[int, int]]] = {
    "development": (2014, 2018),
    "validation": (2019, 2022),
    "recent": (2023, 2024),
}
H: Final = 30
SD_SESSIONS: Final = 60
RIDGE_MULT: Final = 100
M2_ITER: Final = 300
IC_GATE: Final = 0.020
GATE_WINDOWS: Final = ("development", "recent")
REPRO_YEARS: Final = (2016, 2017, 2018)
REPRO_REPORTED_IC: Final = 0.02326442238598752  # INTRA-1 codex/results.json, h30 zn pooled
REPRO_TOL: Final = 0.002
MODELS: Final = ("ridge", "sign", "m2")
ARMS: Final = {"primary": "H1", "ridge": "S3", "sign": "S4", "m2": "S5"}

RULINGS: Final = (
    "R1 Features: INTRA-1 blocks A-E exactly as the INTRA-1 Codex build computes them (its "
    "build_panels, imported unchanged), on the INTRA-1 holdout-B extract read only to 2024-12-31 "
    "(loader filters on session_date; calendars filtered to the same end). Block F is not used.",
    "R2 Sessions: the INTRA-1 ZN screen (roll, no bars, half day by the 14:55-15:00 rule, "
    "coverage < 90%) plus the fixed half-day list of INTRA-1's HOLDOUT.md (day after "
    "Thanksgiving, 24 and 31 December, 3 July on a weekday, Good Friday), as INTRA-1's holdout "
    "runs applied it to the Codex build; weekend roll rows removed. Features are built on this "
    "ZN grid; a session the same screen drops for ZF is then removed from fitting, IC and money "
    "(the level target needs both legs).",
    "R3 Sign convention: returns are price-up bp (positive when yields fall), so the level target "
    "is the negative of the mean scaled yield change; a positive forecast means long. Each leg is "
    "the INTRA-1 30-minute return from the close of minute t+1 to the close of minute t+31 "
    "(TA-SCAN duration proxy).",
    "R4 Scaling: each leg is divided by the sample sd (ddof 1) of that leg at the same decision "
    "slot over the 60 previous kept sessions (all 60 must be finite; the current session is never "
    "in its own window); the level target is the mean of the two scaled legs.",
    "R5 Folds: annual expanding refit via the Codex build's annual_fold: training rows are kept "
    "sessions from 2010-06-07 whose label exits before 1 January of the forecast year (New York), "
    "winsorised 1/99% and z-scored on training rows only, missing inputs set to 0. All 72 slots "
    "(08:30-14:25) are fitted and forecast.",
    "R6 Ridge: sklearn Ridge(alpha = 100 x n_train) on the standardised inputs (INTRA-1 M1 "
    "convention, intercept fitted).",
    "R7 Sign-ensemble: s = mean over all inputs j of sign(b_j) x z_j, with b_j the training "
    "univariate OLS slope of the level target on z_j (sign 0 if b_j = 0, still counted in the "
    "mean); forecast = a + c x s with a, c from the training OLS of the target on s.",
    "R8 M2: HistGradientBoostingRegressor with INTRA-1's frozen settings (300 iterations, depth "
    "3, learning rate 0.05, l2 1.0, no early stopping, min leaf 2000, seed 20261207), fitted to "
    "the level target.",
    "R9 Primary f = mean of the three model forecasts, each divided by the sd (ddof 0) of its own "
    "in-sample fitted values on the fold's training rows (not centred). sd_fit is the sd of the "
    "in-sample fitted f.",
    "R10 Stage-0 IC: pooled Spearman over all scored decisions of the window, decisions "
    "08:30-14:20 (the 14:25 decision's 30-minute target ends at 14:56, after the 14:55 flat; "
    "INTRA-1's holdout engine has no 14:25 decision at h = 30). The 72-slot IC is reported beside "
    "it. Bootstrap t: non-circular 5-session moving blocks, 2000 draws (Codex build's code).",
    "R11 The INTRA-1 M2 reproduction (test): the same loader and features on the INTRA-1 "
    "development extract with no hygiene, M2 300 fitted to the ZN 30-minute return, pooled "
    "2016-2018 IC over all 72 slots, as the Codex build reported it.",
)


# ------------------------------------------------------------------------------------------------
# The INTRA-1 Codex build, imported unchanged; window and auction file name adapted
# ------------------------------------------------------------------------------------------------


def _load(name: str, path: Path) -> ModuleType:
    """Import a study module from its file, unchanged."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


CX: Final[Any] = _load("intra1_codex_build_for_b53b", CODEX_PATH)


def sha256(path: Path) -> str:
    """SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


@contextmanager
def codex_window(end: date) -> Iterator[None]:
    """Set the Codex module's last session ``END`` and horizons for this run only."""
    if end >= SEAL:
        msg = f"refused: last session {end} is on or after the seal {SEAL}"
        raise ValueError(msg)
    saved = CX.END, CX.HORIZONS
    CX.END, CX.HORIZONS = end, (H,)
    try:
        yield
    finally:
        CX.END, CX.HORIZONS = saved


def codex_adapter(directory: Path, target: Path) -> Path:
    """A directory the Codex loaders can read (symbolic links only, in a temporary folder)."""
    (target / "rolls.parquet").symlink_to(directory / "rolls.parquet")
    (target / "bars_1m").symlink_to(directory / "bars_1m", target_is_directory=True)
    cal = target / "calendars"
    cal.mkdir()
    for name in ("us_bls_0830.csv", "fomc_events.csv", "fed_tsy_ops.csv"):
        (cal / name).symlink_to(directory / "calendars" / name)
    found = sorted((directory / "calendars").glob("coupon_auctions_to_*.csv"))
    if len(found) != 1:
        msg = f"expected one coupon auction calendar, found {len(found)}"
        raise FileNotFoundError(msg)
    (cal / "coupon_auctions_to_2018.csv").symlink_to(found[0])
    return target


def easter(year: int) -> date:
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month = (h + el - 7 * m + 114) // 31
    day = (h + el - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def fixed_half_days(first: date, last: date) -> set[date]:
    """INTRA-1 HOLDOUT.md half-day list: day after Thanksgiving, 24/31 Dec, 3 Jul, Good Friday."""
    out: set[date] = set()
    for y in range(first.year, last.year + 1):
        nov1 = date(y, 11, 1)
        thanksgiving = nov1 + timedelta(days=(3 - nov1.weekday()) % 7 + 21)
        days = {
            thanksgiving + timedelta(days=1),
            date(y, 12, 24),
            date(y, 12, 31),
            easter(y) - timedelta(days=2),
        }
        if date(y, 7, 3).weekday() < 5:
            days.add(date(y, 7, 3))
        out |= {d for d in days if first <= d <= last}
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """The ZN-grid panel (blocks A-E, h = 30), ZF's prices on that grid and the ZF screen."""

    panel: Any  # CX.Panel
    zf_prices: FloatArray  # ZF as-of closes on the ZN grid, sessions x tape minutes
    zf_kept: frozenset[date]
    max_loaded_session: date
    counts: Json


def load_inputs(extract: Path, end: date, *, hygiene: bool) -> Inputs:
    """Load the extract to ``end`` and build INTRA-1 blocks A-E on the ZN grid (h = 30).

    Every input at a decision uses bars closed at or before it (the Codex build's features).
    With ``hygiene`` the weekend roll rows and the fixed half-day sessions are removed (R2).
    """
    with codex_window(end), TemporaryDirectory(prefix="b53b-") as tmp:
        adapter = codex_adapter(extract, Path(tmp))
        rolls = CX.load_rolls(adapter)
        schedule = (
            {r: s.loc[[d.weekday() < 5 for d in s.index]] for r, s in rolls.items()}
            if hygiene
            else rolls
        )
        roots = (*CX.TREASURIES, *CX.CROSS_ASSETS)
        tapes = {r: CX.load_tape(adapter, r, schedule[r]) for r in roots}
        calendar = CX.load_calendar(adapter)
        max_loaded = max(max(t.sessions) for t in tapes.values())
        max_loaded = max(max_loaded, *(max(s.index) for s in schedule.values()))
        if max_loaded >= SEAL:
            msg = f"seal breached: a session dated {max_loaded} was loaded"
            raise RuntimeError(msg)
        grid = CX.make_grid("ZN", tapes["ZN"], schedule["ZN"])
        n_engine = len(grid.dates)
        if hygiene:
            fixed = fixed_half_days(START, end)
            keep = np.array([d not in fixed for d in grid.dates], dtype=bool)
            dates = tuple(d for d, k in zip(grid.dates, keep, strict=True) if k)
            grid = replace(
                grid,
                dates=dates,
                times=CX._local_times(dates, CX.DECISIONS),
                prices=grid.prices[keep],
            )
        zf_grid = CX.make_grid("ZF", tapes["ZF"], schedule["ZF"])
        zf_prices = CX._on_grid(tapes["ZF"].prices, tapes["ZF"].sessions, grid)
        panel = CX.build_panels(tapes, grid, calendar)[H]
    return Inputs(
        panel=panel,
        zf_prices=zf_prices,
        zf_kept=frozenset(zf_grid.dates),
        max_loaded_session=max_loaded,
        counts={
            "zn_sessions_engine_screen": n_engine,
            "zn_sessions_after_fixed_half_days": len(grid.dates),
            "zf_sessions_kept_by_screen": len(zf_grid.dates),
            "inputs": len(panel.raw.columns),
        },
    )


# ------------------------------------------------------------------------------------------------
# Level target, models, forecast
# ------------------------------------------------------------------------------------------------


def leg_return(prices: FloatArray, root: str, latency: int = CX.LATENCY) -> FloatArray:
    """H-minute price-up bp from the close of minute t+latency, sessions x 72 decision slots."""
    cols = CX.SLOT_COLS + latency
    return np.asarray(CX.price_up_bp(prices[:, cols + H], prices[:, cols], root), dtype=float)


def trailing_sd(x: FloatArray, sessions: int = SD_SESSIONS) -> FloatArray:
    """Per slot, sd (ddof 1) over the ``sessions`` previous rows only (all finite), else NaN."""
    frame = pd.DataFrame(x).shift(1)
    sd = frame.rolling(sessions, min_periods=sessions).std(ddof=1).to_numpy(dtype=float, copy=True)
    sd[~(sd > 0)] = np.nan
    return sd


def level_target(zn: FloatArray, zf: FloatArray) -> FloatArray:
    """Mean of ZN and ZF returns, each scaled by its trailing same-slot sd (R3, R4)."""
    return 0.5 * (zn / trailing_sd(zn) + zf / trailing_sd(zf))


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """The level panel and the per-session aligned legs, after the ZF screen."""

    panel: Any  # CX.Panel with the level target
    zn: FloatArray  # sessions x 72, ZN 30-minute price-up bp
    zf: FloatArray
    dates: tuple[date, ...]


def make_study(inputs: Inputs) -> Study:
    """Drop sessions the ZF screen drops; attach the level target to the Codex panel."""
    p = inputs.panel
    grid = p.grid
    keep = np.array([d in inputs.zf_kept for d in grid.dates], dtype=bool)
    rows = np.repeat(keep, CX.N_SLOTS)
    dates = tuple(d for d, k in zip(grid.dates, keep, strict=True) if k)
    grid2 = replace(grid, dates=dates, times=grid.times[rows], prices=grid.prices[keep])
    zn = np.asarray(p.target_bp, dtype=float)[keep]
    zf = leg_return(inputs.zf_prices, "ZF")[keep]
    y = level_target(zn, zf)
    panel = CX.Panel(
        grid=grid2,
        horizon=H,
        raw=p.raw.loc[rows],
        filled=p.filled.loc[rows],
        target_bp=y,
    )
    return Study(panel=panel, zn=zn, zf=zf, dates=dates)


@dataclass(frozen=True, slots=True, kw_only=True)
class SignEnsemble:
    """Mean of sign(training slope) x z over inputs, mapped by a training OLS (R7)."""

    signs: FloatArray
    a: float
    c: float

    def score(self, x: npt.NDArray[np.float32]) -> FloatArray:
        """The raw sign-weighted mean of the standardised inputs."""
        return np.asarray(x, dtype=float) @ self.signs / len(self.signs)

    def predict(self, x: npt.NDArray[np.float32]) -> FloatArray:
        """Forecast of the level target."""
        return self.a + self.c * self.score(x)


def fit_sign(x: npt.NDArray[np.float32], y: FloatArray) -> SignEnsemble:
    """Fit the sign-ensemble on training rows only."""
    xd = np.asarray(x, dtype=float)
    yc = y - y.mean()
    xc = xd - xd.mean(axis=0)
    signs = np.sign(xc.T @ yc)
    s = xd @ signs / len(signs)
    sc = s - s.mean()
    var = float(sc @ sc)
    c = float(sc @ yc) / var if var > 0 else 0.0
    return SignEnsemble(signs=signs, a=float(y.mean() - c * s.mean()), c=c)


@dataclass(frozen=True, slots=True, kw_only=True)
class Forecasts:
    """Out-of-sample forecasts on the level panel's rows (NaN outside the forecast years)."""

    f: FloatArray
    z: dict[str, FloatArray]  # each model divided by its own in-sample fitted sd
    sd_fit: FloatArray  # in-sample sd of the fitted f, per row's fold
    fit_year: FloatArray
    audits: list[Json]


def forecast(panel: Any, years: Sequence[int]) -> Forecasts:
    """Annual expanding walk-forward of the three models and the primary f (R5-R9)."""
    size = panel.target_bp.size
    f = np.full(size, np.nan)
    sd_fit = np.full(size, np.nan)
    fit_year = np.full(size, np.nan)
    z = {m: np.full(size, np.nan) for m in MODELS}
    audits: list[Json] = []
    for year in years:
        fold = CX.annual_fold(panel, year)
        ridge = CX.fit_model(CX.Spec(model="M1", value=RIDGE_MULT), fold)
        m2 = CX.fit_model(CX.Spec(model="M2", value=M2_ITER), fold)
        sign = fit_sign(fold.train_x, fold.train_y)
        f_train = np.zeros(len(fold.train_y))
        f_test = np.zeros(len(fold.test_rows))
        sds: dict[str, float] = {}
        for name, model in (("ridge", ridge), ("sign", sign), ("m2", m2)):
            fitted = np.asarray(model.predict(fold.train_x), dtype=float)
            sd = float(fitted.std())
            if not sd > 0:
                msg = f"{year} {name}: zero in-sample fitted sd"
                raise ValueError(msg)
            sds[name] = sd
            pred = np.asarray(model.predict(fold.test_x), dtype=float) / sd
            z[name][fold.test_rows] = pred
            f_train += fitted / sd / len(MODELS)
            f_test += pred / len(MODELS)
        f[fold.test_rows] = f_test
        sd_fit[fold.test_rows] = float(f_train.std())
        fit_year[fold.test_rows] = year
        audits.append(
            dict(fold.audit)
            | {
                "sd_fit_f": float(f_train.std()),
                "insample_corr": {
                    "ridge_sign": _corr(ridge.predict(fold.train_x), sign.predict(fold.train_x)),
                    "ridge_m2": _corr(ridge.predict(fold.train_x), m2.predict(fold.train_x)),
                    "sign_m2": _corr(sign.predict(fold.train_x), m2.predict(fold.train_x)),
                },
                "sign_c": sign.c,
                "n_inputs_positive_sign": int((sign.signs > 0).sum()),
                "n_inputs_negative_sign": int((sign.signs < 0).sum()),
            }
        )
        logging.info("fold %d fitted (%d training rows)", year, len(fold.train_y))
    return Forecasts(f=f, z=z, sd_fit=sd_fit, fit_year=fit_year, audits=audits)


def _corr(a: npt.ArrayLike, b: npt.ArrayLike) -> float:
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


# ------------------------------------------------------------------------------------------------
# Stage 0: ICs
# ------------------------------------------------------------------------------------------------


def spearman(x: FloatArray, y: FloatArray) -> float:
    """Spearman correlation over finite pairs (average ranks for ties)."""
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        return math.nan
    return float(np.corrcoef(rankdata(x[ok]), rankdata(y[ok]))[0, 1])


def slot_mask(n_sessions: int, *, with_1425: bool) -> BoolArray:
    """Row mask over sessions x 72 slots; R10 drops the 14:25 decision for the IC."""
    keep = np.ones(CX.N_SLOTS, dtype=bool) if with_1425 else CX.DECISIONS < 14 * 60 + 25
    return np.tile(keep, n_sessions)


def ic_with_t(
    forecasts: Mapping[str, FloatArray], y: FloatArray, session: npt.NDArray[np.int64]
) -> dict[str, Json]:
    """Pooled Spearman IC of each forecast and its session-block bootstrap t (Codex code)."""
    names = list(forecasts)
    x = np.column_stack([forecasts[n] for n in names])
    ok = np.isfinite(y) & np.isfinite(x).all(axis=1)
    sessions = np.unique(session[ok])
    ids = np.searchsorted(sessions, session[ok]).astype(np.int64)
    counts = CX.session_block_counts(len(sessions))
    point = np.ones((1, len(sessions)), dtype=np.int32)
    observed = CX.bootstrap_rank_correlations(y[ok], x[ok], ids, point)[0]
    boot = CX.bootstrap_rank_correlations(y[ok], x[ok], ids, counts)
    out: dict[str, Json] = {}
    for j, n in enumerate(names):
        draws = boot[:, j][np.isfinite(boot[:, j])]
        se = float(draws.std(ddof=1))
        out[n] = {
            "ic": float(observed[j]),
            "t": float(observed[j]) / se,
            "n": int(ok.sum()),
            "sessions": len(sessions),
        }
    return out


def stage0(study: Study, fc: Forecasts) -> Json:
    """IC tables: primary and S3-S5 on ZN and ZF (and the level target), by window and year."""
    n_sess = len(study.dates)
    year = np.repeat(np.array([d.year for d in study.dates]), CX.N_SLOTS)
    session = np.repeat(np.arange(n_sess, dtype=np.int64), CX.N_SLOTS)
    fcs = {"primary": fc.f} | {m: fc.z[m] for m in MODELS}
    targets = {
        "ZN": study.zn.reshape(-1),
        "ZF": study.zf.reshape(-1),
        "level": np.asarray(study.panel.target_bp, dtype=float).reshape(-1),
    }
    out: Json = {}
    for label, with_1425 in (("slots_0830_1420", False), ("slots_0830_1425", True)):
        rows = slot_mask(n_sess, with_1425=with_1425)
        table: Json = {}
        for tname, y in targets.items():
            by: Json = {}
            for wname, (y0, y1) in WINDOWS.items():
                m = rows & (year >= y0) & (year <= y1)
                if label == "slots_0830_1420" and tname != "level":
                    by[wname] = ic_with_t({k: v[m] for k, v in fcs.items()}, y[m], session[m])
                else:
                    by[wname] = {
                        k: {"ic": spearman(v[m], y[m]), "n": int(np.isfinite(y[m]).sum())}
                        for k, v in fcs.items()
                    }
            for yr in OOS_YEARS:
                m = rows & (year == yr)
                by[str(yr)] = {k: {"ic": spearman(v[m], y[m])} for k, v in fcs.items()}
            table[tname] = by
            logging.info("stage-0 table %s %s done", label, tname)
        out[label] = table
    return out


def gate(table: Json) -> Json:
    """Stage-0 gate on the primary forecast and the ZN target (R10 slots)."""
    zn = table["slots_0830_1420"]["ZN"]
    checks = {w: bool(zn[w]["primary"]["ic"] >= IC_GATE) for w in GATE_WINDOWS}
    return {
        "rule": "primary Spearman IC on ZN 30m >= 0.020 pooled 2014-2018 AND pooled 2023-2024",
        "development_ic": zn["development"]["primary"]["ic"],
        "recent_ic": zn["recent"]["primary"]["ic"],
        "development_pass": checks["development"],
        "recent_pass": checks["recent"],
        "pass": all(checks.values()),
    }


def save_forecast(study: Study, fc: Forecasts, path: Path) -> str:
    """Write decision timestamps and forecasts (forecast years only); return the file's sha256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ok = np.isfinite(fc.fit_year)
    frame = pd.DataFrame(
        {
            "decision_utc": study.panel.grid.times[ok],
            "f": fc.f[ok],
            "z_ridge": fc.z["ridge"][ok],
            "z_sign": fc.z["sign"][ok],
            "z_m2": fc.z["m2"][ok],
            "sd_fit": fc.sd_fit[ok],
            "fit_year": fc.fit_year[ok].astype(np.int64),
        }
    )
    if frame["decision_utc"].max() >= pd.Timestamp(SEAL, tz="UTC"):
        msg = "a forecast row is dated on or after the seal"
        raise RuntimeError(msg)
    frame.to_parquet(path, index=False)
    return sha256(path)


# ------------------------------------------------------------------------------------------------
# INTRA-1 M2 reproduction (R11)
# ------------------------------------------------------------------------------------------------


def reproduce_intra1_m2(extract: Path = DEV_EXTRACT) -> Json:
    """M2 300 on the ZN 30-minute return, INTRA-1 development extract, pooled 2016-2018 IC."""
    inputs = load_inputs(extract, DEV_END, hygiene=False)
    panel = inputs.panel
    pred = np.full(panel.target_bp.size, np.nan)
    for year in REPRO_YEARS:
        fold = CX.annual_fold(panel, year)
        model = CX.fit_model(CX.Spec(model="M2", value=M2_ITER), fold)
        pred[fold.test_rows] = model.predict(fold.test_x)
    years = np.repeat(np.array([d.year for d in panel.grid.dates]), CX.N_SLOTS)
    m = np.isin(years, REPRO_YEARS)
    ic = spearman(pred[m], np.asarray(panel.target_bp, dtype=float).reshape(-1)[m])
    return {
        "ic_2016_2018_zn_m2_300": ic,
        "reported": REPRO_REPORTED_IC,
        "abs_diff": abs(ic - REPRO_REPORTED_IC),
        "within_tol": abs(ic - REPRO_REPORTED_IC) <= REPRO_TOL,
    }


# ------------------------------------------------------------------------------------------------
# Trials and the run
# ------------------------------------------------------------------------------------------------


def trials(table: Json, code: str) -> list[Json]:
    """Stage-0 IC rows (``IC0``) in the L0 trials format."""
    out: list[Json] = []
    note = f"L0 batch 53 build B (Claude), {CARD} stage 0; rulings in L0/claude/b53b/results.json"
    for tname in ("ZN", "ZF"):
        for wname in WINDOWS:
            for fname, arm in ARMS.items():
                cell = table["slots_0830_1420"][tname][wname][fname]
                tag = f"{tname.lower()}_{fname}_{arm.lower()}"
                base = {
                    "candidate_id": f"{CARD}/IC0/{BUILD}",
                    "run_id": RUN_ID,
                    "sample": wname,
                    "n_obs": cell["n"],
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": note,
                }
                out.append(
                    base
                    | {
                        "metric": f"ic_spearman_30m_{tag}",
                        "value": round(cell["ic"], 6),
                        "unit": "ratio",
                    }
                )
                out.append(
                    base
                    | {"metric": f"ic_bootstrap_t_{tag}", "value": round(cell["t"], 4), "unit": "t"}
                )
    for t in out:
        problems = validate_trial(t)
        if problems:
            msg = f"invalid trial: {problems}"
            raise ValueError(msg)
    return out


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, float | np.floating):
        v = float(value)
        return round(v, 6) if math.isfinite(v) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def run(*, with_repro: bool = True) -> Json:
    """Stage 0 (and the reproduction check); money only if stage 0 passes."""
    code = sha256(Path(__file__))
    inputs = load_inputs(EXTRACT, END, hygiene=True)
    study = make_study(inputs)
    logging.info("level panel: %d sessions", len(study.dates))
    fc = forecast(study.panel, OOS_YEARS)
    table = stage0(study, fc)
    g = gate(table)
    forecast_path = RUNS / FORECAST_FILE
    forecast_sha = save_forecast(study, fc, forecast_path)
    years = np.array([d.year for d in study.dates])
    corr_by_year = {
        str(yr): {
            f"{a}_{b}": _corr(
                fc.z[a][np.repeat(years == yr, CX.N_SLOTS)],
                fc.z[b][np.repeat(years == yr, CX.N_SLOTS)],
            )
            for a, b in (("ridge", "sign"), ("ridge", "m2"), ("sign", "m2"))
        }
        for yr in OOS_YEARS
    }
    res: Json = {
        "card": CARD,
        "build": BUILD,
        "run_id": RUN_ID,
        "binding": [
            "research/signals/L0/batch_2026-12-10_b53_intragp.md",
            "research/ideas/deep_2026-12-10/INTRADAY_GP.md section 5",
        ],
        "seal": SEAL.isoformat(),
        "max_session_loaded": inputs.max_loaded_session.isoformat(),
        "code_sha256": {
            "run_b53b.py": code,
            "INTRA-1/codex/intra1.py": sha256(CODEX_PATH),
        },
        "extract": "data/studies/intra1_hb (read to 2024-12-31 only)",
        "extract_manifest_sha256": sha256(EXTRACT / "MANIFEST.json"),
        "sessions": inputs.counts
        | {
            "level_sessions_after_zf_screen": len(study.dates),
            "by_year": {str(y): int((years == y).sum()) for y in sorted(set(years.tolist()))},
        },
        "forecast_file": f"runs/b53b/{FORECAST_FILE} (not committed)",
        "forecast_sha256": forecast_sha,
        "forecast_rows": int(np.isfinite(fc.fit_year).sum()),
        "folds": fc.audits,
        "model_forecast_corr_by_year": corr_by_year,
        "stage0": table,
        "stage0_gate": g,
        "rulings": list(RULINGS),
    }
    if g["pass"]:
        msg = "stage 0 passed: the money tests are not implemented in this build yet"
        raise NotImplementedError(msg)
    res["verdict"] = "rejected at stage 0 (no money computed)"
    res["money"] = None
    if with_repro:
        res["intra1_m2_reproduction"] = reproduce_intra1_m2()
    rows = trials(table, code)
    res["trials_written"] = len(rows)
    (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in rows))
    return res


def main() -> None:
    """Command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-repro", action="store_true", help="skip the INTRA-1 M2 check")
    ns = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stderr)
    logging.info("start %s", dt_now())
    res = run(with_repro=not ns.no_repro)
    logging.info("stage-0 gate: %s", json.dumps(_clean(res["stage0_gate"])))


def dt_now() -> str:
    """UTC wall clock for the log."""
    return datetime.now(UTC).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
