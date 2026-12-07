"""Future-bar corruption test for the INTRA-2 Codex build on the development extract.

Overwrites every bar closing strictly after a sampled event's decision time (close of bar
starting at e+1, i.e., e+2 minutes) with random positive OHLCV noise across all 10 roots, and
confirms that no feature input at or before that event changes (raw, carried, and walk-forward
fits/scales/thresholds).
"""

import importlib.util
import json
import os
import sys
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR

type FloatArray = npt.NDArray[np.float64]

SEED: Final = 20261207
N_DECISIONS: Final = 200
TOL: Final = 1e-12
OHLCV_COLS: Final = ("open", "high", "low", "close", "volume")
SUMMARY_PATH: Final = Path(__file__).resolve().parent / "corruption_summary.json"


@dataclass(frozen=True, slots=True, kw_only=True)
class CorruptionSummary:
    """Aggregate pass/fail metrics of the INTRA-2 future-bar corruption suite."""

    study: str
    target_code: str
    n_decisions_tested: int
    n_roots_corrupted: int
    n_features: int
    horizons: tuple[int, ...]
    max_abs_diff_raw: float
    max_abs_diff_carried: float
    nan_mask_mismatches: int
    bitwise_identical_decisions: int
    walk_forward_years_checked: tuple[int, ...]
    walk_forward_coef_max_diff: float
    walk_forward_type_sd_max_diff: float
    walk_forward_threshold_max_diff: float
    passed: bool
    elapsed_seconds: float


def _load_codex_module() -> ModuleType:
    module_path = Path(__file__).resolve().parents[1] / "codex" / "intra2.py"
    spec = importlib.util.spec_from_file_location("codex_intra2", module_path)
    if spec is None or spec.loader is None:
        msg = f"Unable to load module spec from {module_path}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _sample_events(
    eligible: pd.DataFrame,
    n_samples: int,
    rng: np.random.Generator,
) -> list[int]:
    """Sample kept event indices stratified across years and covering all three event types."""
    years = sorted(eligible["year"].unique().tolist())
    base_quota, remainder = divmod(n_samples, len(years))
    chosen: list[int] = []
    for idx, year in enumerate(years):
        quota = base_quota + (1 if idx < remainder else 0)
        part = eligible.loc[eligible["year"].eq(year)]
        # Ensure all event types present in the year are represented before filling the quota.
        must = [
            int(part.loc[part["type"].eq(kind)].index[0])
            for kind in ("bls", "auction", "fomc")
            if part["type"].eq(kind).any()
        ]
        pool = [int(i) for i in part.index if int(i) not in must]
        take = min(max(0, quota - len(must)), len(pool))
        extra = [int(i) for i in rng.choice(pool, size=take, replace=False)] if take else []
        chosen.extend((*must[:quota], *extra))
    return sorted(chosen)[:n_samples]


def _corrupt_market(
    market: object,
    decision_utc: pd.Timestamp,
    rng: np.random.Generator,
) -> object:
    """Overwrite every minute bar closing strictly after decision_utc with positive noise."""
    bars: pd.DataFrame = market.bars.copy()  # type: ignore[attr-defined]
    future = bars.index > decision_utc
    n_fut = int(future.sum())
    if n_fut > 0:
        lo = rng.uniform(50.0, 150.0, size=n_fut)
        hi = lo + rng.uniform(0.1, 20.0, size=n_fut)
        close = rng.uniform(lo, hi)
        bars.loc[future, "open"] = close
        bars.loc[future, "high"] = hi
        bars.loc[future, "low"] = lo
        bars.loc[future, "close"] = close
        bars.loc[future, "volume"] = rng.uniform(1.0, 50_000.0, size=n_fut)
    return replace(market, bars=bars)  # type: ignore[type-var]


def _compare_prefix(base: FloatArray, actual: FloatArray) -> tuple[float, int]:
    """Compare arrays across rows, returning (max_abs_diff, nan_mask_mismatches)."""
    base_nan = np.isnan(base)
    actual_nan = np.isnan(actual)
    nan_mismatches = int(np.sum(base_nan != actual_nan))
    both_finite = (~base_nan) & (~actual_nan)
    max_diff = (
        float(np.max(np.abs(base[both_finite] - actual[both_finite]))) if both_finite.any() else 0.0
    )
    return max_diff, nan_mismatches


def _check_walk_forward(
    m2: ModuleType,
    model_rows: pd.DataFrame,
    rng: np.random.Generator,
) -> tuple[float, float, float]:
    """Corrupt all features and targets in year >= Y and verify annual ridge fits."""
    max_coef_diff = 0.0
    max_sd_diff = 0.0
    max_thr_diff = 0.0
    feature_cols = list(m2.FEATURES)
    for h in m2.HORIZONS:
        y_col = f"y_{h}"
        for year in m2.YEARS:
            base_fit = m2.walk_forward(model_rows, h, 0.001, years=(year,)).fits[0]
            corr = model_rows.copy()
            fut = corr["year"] >= year
            n_fut = int(fut.sum())
            corr.loc[fut, feature_cols] = rng.normal(1e4, 1e3, size=(n_fut, len(feature_cols)))
            corr.loc[fut, y_col] = rng.normal(1e4, 1e3, size=n_fut)
            corr_fit = m2.walk_forward(corr, h, 0.001, years=(year,)).fits[0]
            coef_diff = max(
                abs(base_fit.coefficients_scaled[k] - corr_fit.coefficients_scaled[k])
                for k in feature_cols
            )
            sd_diff = max(
                abs(base_fit.type_target_sd_bp[k] - corr_fit.type_target_sd_bp[k])
                for k in base_fit.type_target_sd_bp
            )
            thr_diff = abs(base_fit.primary_threshold_bp - corr_fit.primary_threshold_bp)
            max_coef_diff = max(max_coef_diff, coef_diff)
            max_sd_diff = max(max_sd_diff, sd_diff)
            max_thr_diff = max(max_thr_diff, thr_diff)
    return max_coef_diff, max_sd_diff, max_thr_diff


def _build_all_inputs(
    m2: ModuleType,
    calendar: pd.DataFrame,
    markets: Mapping[str, object],
    roots: tuple[str, ...],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    blocks = [m2.feature_block(calendar, markets[root], root) for root in roots]
    raw = m2.assemble_features(calendar, [pair[0] for pair in blocks])
    carried = m2.assemble_features(calendar, [pair[1] for pair in blocks])
    return raw, carried


def run_corruption_test(extract: Path) -> CorruptionSummary:
    """Execute the full INTRA-2 future-bar corruption suite on the development extract."""
    t0 = time.perf_counter()
    m2 = _load_codex_module()
    rng = np.random.default_rng(SEED)

    calendar = m2.load_events(extract)
    rolls = pd.read_parquet(
        extract / "rolls.parquet",
        columns=["root", "session_date", "front_id", "rolled"],
        filters=[
            ("session_date", ">=", pd.Timestamp(m2.START)),
            ("session_date", "<=", pd.Timestamp(m2.END)),
        ],
    )
    roots = ("ZN", "ZT", *m2.REPLICAS, *m2.CROSS)
    markets = {root: m2.load_market(extract, rolls, root) for root in roots}
    zn_labels = m2.outcomes(calendar, markets["ZN"], "ZN")
    zn_audit = m2.select_events(calendar, markets["ZN"], zn_labels)
    eligible = calendar.loc[zn_audit["kept"]]

    base_raw, base_carried = _build_all_inputs(m2, calendar, markets, roots)
    sampled_indices = _sample_events(eligible, N_DECISIONS, rng)
    decision_times = pd.DatetimeIndex(calendar["e"]) + 2 * m2.MINUTE

    max_raw_diff = 0.0
    max_carried_diff = 0.0
    nan_mismatches = 0
    bitwise_ok = 0

    for event_idx in sampled_indices:
        cutoff_utc = decision_times[event_idx]
        prefix_mask = decision_times <= cutoff_utc
        corrupted_markets = {
            root: _corrupt_market(markets[root], cutoff_utc, rng) for root in roots
        }
        corr_raw, corr_carried = _build_all_inputs(m2, calendar, corrupted_markets, roots)
        d_raw, e_raw = _compare_prefix(
            base_raw.loc[prefix_mask].to_numpy(dtype=float),
            corr_raw.loc[prefix_mask].to_numpy(dtype=float),
        )
        d_car, e_car = _compare_prefix(
            base_carried.loc[prefix_mask].to_numpy(dtype=float),
            corr_carried.loc[prefix_mask].to_numpy(dtype=float),
        )
        max_raw_diff = max(max_raw_diff, d_raw)
        max_carried_diff = max(max_carried_diff, d_car)
        nan_mismatches += e_raw + e_car
        if d_raw == 0.0 and d_car == 0.0 and e_raw == 0 and e_car == 0:
            bitwise_ok += 1

    model_rows = (
        eligible[["event_id", "e", "day", "year", "type"]].join(base_carried).join(zn_labels)
    )
    wf_coef_diff, wf_sd_diff, wf_thr_diff = _check_walk_forward(m2, model_rows, rng)

    passed = (
        max_raw_diff <= TOL
        and max_carried_diff <= TOL
        and nan_mismatches == 0
        and wf_coef_diff <= TOL
        and wf_sd_diff <= TOL
        and wf_thr_diff <= TOL
    )
    return CorruptionSummary(
        study="INTRA-2",
        target_code="research/signals/INTRA-2/codex/intra2.py",
        n_decisions_tested=len(sampled_indices),
        n_roots_corrupted=len(roots),
        n_features=len(base_carried.columns),
        horizons=tuple(int(h) for h in m2.HORIZONS),
        max_abs_diff_raw=max_raw_diff,
        max_abs_diff_carried=max_carried_diff,
        nan_mask_mismatches=nan_mismatches,
        bitwise_identical_decisions=bitwise_ok,
        walk_forward_years_checked=tuple(int(y) for y in m2.YEARS),
        walk_forward_coef_max_diff=wf_coef_diff,
        walk_forward_type_sd_max_diff=wf_sd_diff,
        walk_forward_threshold_max_diff=wf_thr_diff,
        passed=passed,
        elapsed_seconds=round(time.perf_counter() - t0, 2),
    )


def main() -> None:
    """Run the corruption suite and persist the JSON summary beside this script."""
    extract = Path(os.environ.get("USTALPHA_DATA_DIR", str(DATA_DIR)))
    summary = run_corruption_test(extract)
    payload = json.dumps(asdict(summary), indent=2) + "\n"
    SUMMARY_PATH.write_text(payload, encoding="utf-8")
    sys.stdout.write(payload)
    if not summary.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
