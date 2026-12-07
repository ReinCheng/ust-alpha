"""Future-bar corruption test for the INTRA-1 Codex build on the development extract.

Overwrites every bar closing strictly after a sampled decision time with random positive OHLCV
noise across all 10 roots, and confirms that no feature input at or before that decision changes
(raw, session forward-filled, Block F options, and annual walk-forward fits/thresholds).
"""

import importlib.util
import json
import os
import sys
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.ta import bars as ta_bars

type FloatArray = npt.NDArray[np.float64]

SEED: Final = 20261207
N_DECISIONS: Final = 200
N_RAW_DEEP: Final = 12
N_BLOCK_F: Final = 20
TOL: Final = 1e-12
SUMMARY_PATH: Final = Path(__file__).resolve().parent / "corruption_summary.json"


@dataclass(frozen=True, slots=True, kw_only=True)
class CorruptionSummary:
    """Aggregate pass/fail metrics of the INTRA-1 future-bar corruption suite."""

    study: str
    target_code: str
    n_decisions_tested: int
    n_roots_corrupted: int
    n_features_blocks_ae: int
    n_features_with_f: int
    horizons: tuple[int, ...]
    max_abs_diff_raw: float
    max_abs_diff_filled: float
    nan_mask_mismatches: int
    bitwise_identical_decisions: int
    n_raw_parquet_deep_decisions: int
    raw_parquet_max_abs_diff: float
    raw_parquet_nan_mismatches: int
    n_block_f_decisions: int
    block_f_max_abs_diff: float
    block_f_nan_mismatches: int
    walk_forward_years_checked: tuple[int, ...]
    walk_forward_train_x_max_diff: float
    walk_forward_threshold_max_diff: float
    passed: bool
    elapsed_seconds: float


def _load_codex_module() -> ModuleType:
    module_path = Path(__file__).resolve().parents[1] / "codex" / "intra1.py"
    spec = importlib.util.spec_from_file_location("codex_intra1", module_path)
    if spec is None or spec.loader is None:
        msg = f"Unable to load module spec from {module_path}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _sample_decisions(
    dates: tuple[date, ...],
    n_slots: int,
    n_samples: int,
    rng: np.random.Generator,
) -> list[tuple[int, int]]:
    """Sample decision (day_idx, slot_idx) pairs stratified across all development years."""
    years = sorted({day.year for day in dates})
    by_year = {year: [i for i, day in enumerate(dates) if day.year == year] for year in years}
    base_quota, remainder = divmod(n_samples, len(years))
    chosen: list[tuple[int, int]] = []
    for idx, year in enumerate(years):
        quota = base_quota + (1 if idx < remainder else 0)
        year_days = by_year[year]
        day_choices = rng.choice(year_days, size=quota, replace=True)
        slot_choices = rng.integers(0, n_slots, size=quota)
        # Guarantee boundary slots (08:30 opening and 14:25 closing) appear each year.
        slot_choices[0] = 0
        if quota > 1:
            slot_choices[1] = n_slots - 1
        chosen.extend(
            (int(day_i), int(slot_i))
            for day_i, slot_i in zip(day_choices, slot_choices, strict=True)
        )
    return chosen


def _corrupt_tape(
    tape: object,
    decision_day: date,
    decision_col: int,
    rng: np.random.Generator,
) -> object:
    """Overwrite every bar closing strictly after (decision_day, decision_col) with noise."""
    sessions: tuple[date, ...] = tape.sessions  # type: ignore[attr-defined]
    prices: FloatArray = tape.prices.copy()  # type: ignore[attr-defined]
    prior_mark: FloatArray = tape.prior_mark.copy()  # type: ignore[attr-defined]

    day_arr = np.asarray(sessions, dtype=object)
    later_days = day_arr > decision_day
    same_day = day_arr == decision_day

    if same_day.any():
        same_idx = int(np.flatnonzero(same_day)[0])
        future_cols = prices.shape[1] - (decision_col + 1)
        if future_cols > 0:
            prices[same_idx, decision_col + 1 :] = rng.uniform(50.0, 200.0, size=future_cols)

    n_later = int(later_days.sum())
    if n_later > 0:
        prices[later_days, :] = rng.uniform(50.0, 200.0, size=(n_later, prices.shape[1]))
        prior_mark[later_days] = rng.uniform(50.0, 200.0, size=n_later)

    state = tape.state  # type: ignore[attr-defined]
    if state is not None:
        highs = state.highs.copy()
        lows = state.lows.copy()
        volume = state.volume.copy()
        on_hi = state.overnight_high.copy()
        on_lo = state.overnight_low.copy()
        if same_day.any():
            same_idx = int(np.flatnonzero(same_day)[0])
            future_cols = highs.shape[1] - (decision_col + 1)
            if future_cols > 0:
                lo_n = rng.uniform(50.0, 150.0, size=future_cols)
                hi_n = lo_n + rng.uniform(0.1, 20.0, size=future_cols)
                lows[same_idx, decision_col + 1 :] = lo_n
                highs[same_idx, decision_col + 1 :] = hi_n
                volume[same_idx, decision_col + 1 :] = rng.uniform(1.0, 50_000.0, size=future_cols)
        if n_later > 0:
            lo_f = rng.uniform(50.0, 150.0, size=(n_later, highs.shape[1]))
            hi_f = lo_f + rng.uniform(0.1, 20.0, size=(n_later, highs.shape[1]))
            lows[later_days, :] = lo_f
            highs[later_days, :] = hi_f
            volume[later_days, :] = rng.uniform(1.0, 50_000.0, size=(n_later, highs.shape[1]))
            on_lo_f = rng.uniform(50.0, 150.0, size=n_later)
            on_lo[later_days] = on_lo_f
            on_hi[later_days] = on_lo_f + rng.uniform(0.1, 20.0, size=n_later)
        state = replace(
            state,
            highs=highs,
            lows=lows,
            volume=volume,
            overnight_high=on_hi,
            overnight_low=on_lo,
        )

    return replace(tape, prices=prices, prior_mark=prior_mark, state=state)  # type: ignore[type-var]


def _compare_prefix(base: FloatArray, actual: FloatArray) -> tuple[float, int]:
    """Compare two arrays over all cells, returning (max_abs_diff, nan_mask_mismatches)."""
    base_nan = np.isnan(base)
    actual_nan = np.isnan(actual)
    nan_mismatches = int(np.sum(base_nan != actual_nan))
    both_finite = (~base_nan) & (~actual_nan)
    max_diff = (
        float(np.max(np.abs(base[both_finite] - actual[both_finite]))) if both_finite.any() else 0.0
    )
    return max_diff, nan_mismatches


def _check_raw_parquet_deep(
    m1: ModuleType,
    extract: Path,
    *,
    schedule: Mapping[str, pd.DataFrame],
    calendar: object,
    base_grid: object,
    base_panels: Mapping[int, object],
    decisions: list[tuple[int, int]],
    rng: np.random.Generator,
) -> tuple[float, int]:
    """Corrupt raw bar rows (ts + 1 min > decision_utc) before minute_bars/pack_tape."""
    roots = (*m1.TREASURIES, *m1.CROSS_ASSETS)
    raw_front: dict[str, pd.DataFrame] = {}
    for root in roots:
        raw = pd.read_parquet(
            extract / "bars_1m" / f"root={root}" / "part.parquet",
            columns=list(ta_bars.RAW_COLS),
            filters=[("session_date", ">=", m1.START), ("session_date", "<=", m1.END)],
        )
        front = dict(
            zip(
                schedule[root].index.to_list(),
                schedule[root]["front_id"].astype("int64"),
                strict=True,
            )
        )
        raw_front[root] = ta_bars.front_only(raw, front)

    max_diff = 0.0
    nan_mismatches = 0
    for day_idx, slot_idx in decisions:
        row_idx = day_idx * m1.N_SLOTS + slot_idx
        cutoff_utc = base_grid.times[row_idx]  # type: ignore[attr-defined]
        corrupted_tapes: dict[str, object] = {}
        for root in roots:
            df = raw_front[root].copy()
            # Bar start ts closes at ts + 1 min; strictly future bars have ts >= cutoff_utc.
            future = df["ts"] >= cutoff_utc
            n_fut = int(future.sum())
            if n_fut > 0:
                lo = rng.uniform(50.0, 150.0, size=n_fut)
                hi = lo + rng.uniform(0.1, 20.0, size=n_fut)
                close = rng.uniform(lo, hi)
                df.loc[future, "open"] = close
                df.loc[future, "high"] = hi
                df.loc[future, "low"] = lo
                df.loc[future, "close"] = close
                df.loc[future, "volume"] = rng.integers(1, 50_000, size=n_fut, dtype=np.uint64)
            minutes = ta_bars.minute_bars(df)
            corrupted_tapes[root] = m1.pack_tape(
                minutes, schedule[root], with_state=root in m1.TRADED_ROOTS
            )
        corr_grid = m1.make_grid("ZN", corrupted_tapes["ZN"], schedule["ZN"])
        corr_panels = m1.build_panels(corrupted_tapes, corr_grid, calendar)
        for h in m1.HORIZONS:
            b_raw = base_panels[h].raw.iloc[: row_idx + 1].to_numpy(dtype=float)  # type: ignore[attr-defined]
            c_raw = corr_panels[h].raw.iloc[: row_idx + 1].to_numpy(dtype=float)
            b_fill = base_panels[h].filled.iloc[: row_idx + 1].to_numpy(dtype=float)  # type: ignore[attr-defined]
            c_fill = corr_panels[h].filled.iloc[: row_idx + 1].to_numpy(dtype=float)
            d1, m1_err = _compare_prefix(b_raw, c_raw)
            d2, m2_err = _compare_prefix(b_fill, c_fill)
            max_diff = max(max_diff, d1, d2)
            nan_mismatches += m1_err + m2_err
    return max_diff, nan_mismatches


def _check_block_f(
    m1: ModuleType,
    extract: Path,
    *,
    schedule: pd.DataFrame,
    base_panel: object,
    decisions: list[tuple[int, int]],
    rng: np.random.Generator,
) -> tuple[float, int, int]:
    """Corrupt all option OI/IV rows available after decision t and verify Block F invariance."""
    folder = extract / "options"
    oi = m1._option_parts(
        folder / "oi",
        (
            *m1.OPTION_KEYS,
            "side",
            "strike_px",
            "open_interest",
            "available_at",
            "definition_at",
            "future_settle_px",
            "future_settle_at",
        ),
        mixed_roots=True,
    )
    iv = m1._option_parts(
        folder / "iv_expiries",
        (*m1.OPTION_KEYS, "available_at", "atm_iv_ann", "time_to_expiry_days"),
    )
    base_daily = m1.option_snapshots(oi, iv, schedule)
    base_with_f = m1.with_options(base_panel, base_daily)
    n_cols = len(base_with_f.raw.columns)

    max_diff = 0.0
    nan_mismatches = 0
    for day_idx, slot_idx in decisions:
        row_idx = day_idx * m1.N_SLOTS + slot_idx
        cutoff_utc = base_panel.grid.times[row_idx]  # type: ignore[attr-defined]
        oi_corr = oi.copy()
        iv_corr = iv.copy()
        fut_oi = oi_corr["available_at"] > cutoff_utc
        if fut_oi.any():
            oi_corr.loc[fut_oi, "open_interest"] = rng.integers(
                100_000, 900_000, size=int(fut_oi.sum())
            )
        fut_iv = iv_corr["available_at"] > cutoff_utc
        if fut_iv.any():
            iv_corr.loc[fut_iv, "atm_iv_ann"] = rng.uniform(0.5, 5.0, size=int(fut_iv.sum()))
        corr_daily = m1.option_snapshots(oi_corr, iv_corr, schedule)
        corr_with_f = m1.with_options(base_panel, corr_daily)
        b_arr = base_with_f.filled.iloc[: row_idx + 1].to_numpy(dtype=float)
        c_arr = corr_with_f.filled.iloc[: row_idx + 1].to_numpy(dtype=float)
        diff, n_err = _compare_prefix(b_arr, c_arr)
        max_diff = max(max_diff, diff)
        nan_mismatches += n_err
    return max_diff, nan_mismatches, n_cols


def _check_walk_forward(
    m1: ModuleType,
    base_panels: Mapping[int, object],
    rng: np.random.Generator,
) -> tuple[float, float]:
    """Corrupt all features and targets in year >= Y and verify annual fold and threshold."""
    max_x_diff = 0.0
    max_thr_diff = 0.0
    spec = m1.Spec(model="M1", value=100)
    for h in m1.HORIZONS:
        panel = base_panels[h]
        day_years = np.asarray([day.year for day in panel.grid.dates], dtype=np.int64)  # type: ignore[attr-defined]
        row_years = np.repeat(day_years, m1.N_SLOTS)
        for year in m1.YEARS:
            base_fold = m1.annual_fold(panel, year)
            base_fcst, _ = m1.chosen_forecast((base_fold,), spec, len(panel.raw))  # type: ignore[attr-defined]

            fut_rows = row_years >= year
            fut_days = day_years >= year
            corr_filled = panel.filled.copy()  # type: ignore[attr-defined]
            corr_filled.loc[fut_rows] = rng.normal(
                1e4, 1e3, size=(int(fut_rows.sum()), corr_filled.shape[1])
            )
            corr_y = panel.target_bp.copy()  # type: ignore[attr-defined]
            corr_y[fut_days] = rng.normal(1e4, 1e3, size=(int(fut_days.sum()), m1.N_SLOTS))
            corr_panel = replace(panel, filled=corr_filled, target_bp=corr_y)  # type: ignore[type-var]

            corr_fold = m1.annual_fold(corr_panel, year)
            corr_fcst, _ = m1.chosen_forecast((corr_fold,), spec, len(panel.raw))  # type: ignore[attr-defined]
            x_diff = float(np.max(np.abs(base_fold.train_x - corr_fold.train_x)))
            thr_diff = float(
                np.max(
                    np.abs(
                        base_fcst.threshold_bp[base_fold.test_rows]
                        - corr_fcst.threshold_bp[corr_fold.test_rows]
                    )
                )
            )
            max_x_diff = max(max_x_diff, x_diff)
            max_thr_diff = max(max_thr_diff, thr_diff)
    return max_x_diff, max_thr_diff


def run_corruption_test(extract: Path) -> CorruptionSummary:
    """Execute the full INTRA-1 future-bar corruption suite on the development extract."""
    t0 = time.perf_counter()
    m1 = _load_codex_module()
    rng = np.random.default_rng(SEED)

    schedule = m1.load_rolls(extract)
    roots = (*m1.TREASURIES, *m1.CROSS_ASSETS)
    tapes = {root: m1.load_tape(extract, root, schedule[root]) for root in roots}
    calendar = m1.load_calendar(extract)
    grid = m1.make_grid("ZN", tapes["ZN"], schedule["ZN"])
    base_panels = m1.build_panels(tapes, grid, calendar)

    decisions = _sample_decisions(grid.dates, m1.N_SLOTS, N_DECISIONS, rng)
    max_raw_diff = 0.0
    max_fill_diff = 0.0
    nan_mismatches = 0
    bitwise_ok = 0

    for day_idx, slot_idx in decisions:
        decision_day = grid.dates[day_idx]
        decision_col = int(m1.SLOT_COLS[slot_idx])
        row_idx = day_idx * m1.N_SLOTS + slot_idx
        corrupted_tapes = {
            root: _corrupt_tape(tapes[root], decision_day, decision_col, rng) for root in roots
        }
        kept_mask = grid.status.loc[list(tapes["ZN"].sessions)].to_numpy() == "kept"
        corr_grid = replace(grid, prices=corrupted_tapes["ZN"].prices[kept_mask])  # type: ignore[attr-defined]
        corr_panels = m1.build_panels(corrupted_tapes, corr_grid, calendar)
        decision_diff = 0.0
        decision_nan_err = 0
        for h in m1.HORIZONS:
            b_raw = base_panels[h].raw.iloc[: row_idx + 1].to_numpy(dtype=float)
            c_raw = corr_panels[h].raw.iloc[: row_idx + 1].to_numpy(dtype=float)
            b_fill = base_panels[h].filled.iloc[: row_idx + 1].to_numpy(dtype=float)
            c_fill = corr_panels[h].filled.iloc[: row_idx + 1].to_numpy(dtype=float)
            d_raw, e_raw = _compare_prefix(b_raw, c_raw)
            d_fill, e_fill = _compare_prefix(b_fill, c_fill)
            max_raw_diff = max(max_raw_diff, d_raw)
            max_fill_diff = max(max_fill_diff, d_fill)
            decision_diff = max(decision_diff, d_raw, d_fill)
            decision_nan_err += e_raw + e_fill
        nan_mismatches += decision_nan_err
        if decision_diff == 0.0 and decision_nan_err == 0:
            bitwise_ok += 1

    deep_decisions = decisions[:: max(1, len(decisions) // N_RAW_DEEP)][:N_RAW_DEEP]
    raw_deep_diff, raw_deep_nan = _check_raw_parquet_deep(
        m1,
        extract,
        schedule=schedule,
        calendar=calendar,
        base_grid=grid,
        base_panels=base_panels,
        decisions=deep_decisions,
        rng=rng,
    )

    tuning_decisions = [pair for pair in decisions if grid.dates[pair[0]].year >= 2016][:N_BLOCK_F]
    f_diff, f_nan, n_cols_f = _check_block_f(
        m1,
        extract,
        schedule=schedule["ZN"],
        base_panel=base_panels[15],
        decisions=tuning_decisions,
        rng=rng,
    )

    wf_x_diff, wf_thr_diff = _check_walk_forward(m1, base_panels, rng)

    passed = (
        max_raw_diff <= TOL
        and max_fill_diff <= TOL
        and nan_mismatches == 0
        and raw_deep_diff <= TOL
        and raw_deep_nan == 0
        and f_diff <= TOL
        and f_nan == 0
        and wf_x_diff <= TOL
        and wf_thr_diff <= TOL
    )
    return CorruptionSummary(
        study="INTRA-1",
        target_code="research/signals/INTRA-1/codex/intra1.py",
        n_decisions_tested=len(decisions),
        n_roots_corrupted=len(roots),
        n_features_blocks_ae=len(base_panels[15].raw.columns),
        n_features_with_f=n_cols_f,
        horizons=tuple(int(h) for h in m1.HORIZONS),
        max_abs_diff_raw=max_raw_diff,
        max_abs_diff_filled=max_fill_diff,
        nan_mask_mismatches=nan_mismatches,
        bitwise_identical_decisions=bitwise_ok,
        n_raw_parquet_deep_decisions=len(deep_decisions),
        raw_parquet_max_abs_diff=raw_deep_diff,
        raw_parquet_nan_mismatches=raw_deep_nan,
        n_block_f_decisions=len(tuning_decisions),
        block_f_max_abs_diff=f_diff,
        block_f_nan_mismatches=f_nan,
        walk_forward_years_checked=tuple(int(y) for y in m1.YEARS),
        walk_forward_train_x_max_diff=wf_x_diff,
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
