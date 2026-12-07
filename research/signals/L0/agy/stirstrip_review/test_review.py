"""Known-answer synthetic tests and read-only stored-strip checks for STIR strip audit."""

import importlib.util
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest

from ustalpha.data.reference import ACTUAL, FINAL
from ustalpha.data.stir_strip import ROOTS, USD_PER_BP


def _load_review_module() -> ModuleType:
    """Load sibling ``review.py`` without relative imports or ``sys.path`` mutation."""
    path = Path(__file__).resolve().with_name("review.py")
    spec = importlib.util.spec_from_file_location("stirstrip_review_mod", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load review module from {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review = _load_review_module()


def _has_stored_strip() -> bool:
    """Return True if all four root partitions exist under the resolved STIR strip directory."""
    strip_dir = review.resolve_strip_path()
    return strip_dir.is_dir() and all(
        any((strip_dir / f"root={root}").glob("year=*/part.parquet")) for root in ROOTS
    )


def _make_row(
    *,
    root: str,
    trade_date: date,
    contract_month: date,
    expiry_month: date,
    last_trade_date: date,
    live_position: int,
    position: int | None,
    settle_px: float | None,
    family: str = "quarterly",
    tick_px: float = 0.005,
    settle_hour_utc: int = 21,
    settle_flags: int | None = ACTUAL | FINAL,
    cleared_volume: float | None = 1000.0,
    open_interest: float | None = 5000.0,
    reference_start: date | None = None,
    reference_end: date | None = None,
) -> dict[str, object]:
    """Construct one synthetic STIR strip row with valid UTC publication timestamps."""
    td_utc = pd.Timestamp(trade_date, tz="UTC")
    avail = td_utc + pd.Timedelta(hours=review.PUBLICATION_HOURS)
    settle_at = None if settle_px is None else td_utc + pd.Timedelta(hours=settle_hour_utc)
    flags = None if settle_px is None else settle_flags
    ref_start = reference_start or (contract_month + timedelta(days=14))
    ref_end = reference_end or (expiry_month + timedelta(days=14))
    return {
        "root": root,
        "trade_date": trade_date,
        "contract_key": f"{root}|{expiry_month:%Y-%m}",
        "instrument_id": 1000 + live_position,
        "symbol": f"{root}X{expiry_month.year % 10}",
        "family": family,
        "is_serial": family == "serial",
        "contract_month": contract_month,
        "expiry_year": expiry_month.year,
        "expiry_month": expiry_month.month,
        "last_trade_date": last_trade_date,
        "definition_at": td_utc - pd.Timedelta(hours=2),
        "available_at": avail,
        "position": position,
        "live_position": live_position,
        "tick_px": tick_px,
        "settle_px": settle_px,
        "settle_at": settle_at,
        "settle_flags": flags,
        "settle_final": None if flags is None else bool(flags & FINAL),
        "settle_actual": None if flags is None else bool(flags & ACTUAL),
        "settle_rounded": None if flags is None else bool(flags & review.ROUNDED_FLAG),
        "settle_theoretical": None if flags is None else not bool(flags & (ACTUAL | 4)),
        "open_interest": open_interest,
        "open_interest_at": None if open_interest is None else td_utc + pd.Timedelta(hours=25),
        "cleared_volume": cleared_volume,
        "cleared_volume_at": None if cleared_volume is None else td_utc + pd.Timedelta(hours=25),
        "rate_pct": None if settle_px is None else 100.0 - settle_px,
        "ed_conversion_seam": False,
        "reference_start": ref_start,
        "reference_end": ref_end,
    }


def _clean_quarterly_strip(
    root: str,
    days: list[date],
    n_contracts: int = 12,
    *,
    base_px: float = 95.0,
    daily_step: float = 0.02,
    sr3_accruing_front: bool = False,
) -> pd.DataFrame:
    """Build a synthetic clean quarterly strip over ``days`` with ``n_contracts`` quarters."""
    rows: list[dict[str, object]] = []
    start_year, start_month = 2022, 9
    for d_idx, day in enumerate(days):
        for pos in range(1, n_contracts + 1):
            offset_q = pos - 1
            total_m = start_year * 12 + (start_month - 1) + 3 * offset_q
            exp_y, exp_m0 = divmod(total_m, 12)
            exp_m = exp_m0 + 1
            exp_month = date(exp_y, exp_m, 1)
            cm_total = total_m - (3 if root == "SR3" else 0)
            cm_y, cm_m0 = divmod(cm_total, 12)
            c_month = date(cm_y, cm_m0 + 1, 1)
            ltd = date(exp_y, exp_m, 19)
            ref_start = (
                date(2022, 6, 15) if (sr3_accruing_front and pos == 1) else date(exp_y, exp_m, 21)
            )
            px = base_px + d_idx * daily_step + 0.01 * pos
            rows.append(
                _make_row(
                    root=root,
                    trade_date=day,
                    contract_month=c_month,
                    expiry_month=exp_month,
                    last_trade_date=ltd,
                    live_position=pos,
                    position=pos,
                    settle_px=px,
                    tick_px=0.0025 if pos == 1 else 0.005,
                    reference_start=ref_start,
                    reference_end=date(exp_y, exp_m, 21) + timedelta(days=91),
                )
            )
    return pd.DataFrame(rows)


def test_check_positions_clean_and_defects() -> None:
    """Position check passes on clean strip and flags shifted positions and month inversions."""
    days = [date(2022, 7, 11), date(2022, 7, 12)]
    clean = _clean_quarterly_strip("GE", days, n_contracts=4)
    res_clean = review.check_positions(clean)
    assert res_clean.passed
    assert res_clean.metrics["position_ne_live_position_rows"] == 0
    assert res_clean.metrics["contract_month_order_inversions"] == 0

    # Inject unmarked front contract on day 2 shifting position != live_position
    shifted = clean.copy()
    mask_d2 = shifted["trade_date"].eq(days[1])
    shifted.loc[mask_d2 & shifted["live_position"].eq(1), ["position", "settle_px"]] = None
    for lp in (2, 3, 4):
        shifted.loc[mask_d2 & shifted["live_position"].eq(lp), "position"] = lp - 1
    res_shift = review.check_positions(shifted)
    assert not res_shift.passed
    assert res_shift.metrics["position_ne_live_position_rows"] == 3
    assert res_shift.metrics["position_ne_live_position_days"] == 1

    # Inject conversion-seam inversion (front contract sorted last)
    inverted = clean.copy()
    mask_d1 = inverted["trade_date"].eq(days[0])
    inverted.loc[mask_d1, "live_position"] = [4, 1, 2, 3]
    inverted.loc[mask_d1, "position"] = [4, 1, 2, 3]
    res_inv = review.check_positions(inverted)
    assert not res_inv.passed
    assert res_inv.metrics["contract_month_order_inversions"] == 1
    assert res_inv.metrics["primary_month_gap_rows"] == 1


def test_check_expiry_reformation_clean_roll_and_red_divergence() -> None:
    """Expiry check passes on a clean +1 roll and measures red-pack roll weight divergence."""
    before, after = date(2022, 9, 19), date(2022, 9, 20)
    rows: list[dict[str, object]] = []
    quarters = [
        (date(2022, 9, 1), date(2022, 9, 19)),
        (date(2022, 12, 1), date(2022, 12, 19)),
        (date(2023, 3, 1), date(2023, 3, 13)),
        (date(2023, 6, 1), date(2023, 6, 19)),
        (date(2023, 9, 1), date(2023, 9, 18)),
        (date(2023, 12, 1), date(2023, 12, 18)),
        (date(2024, 3, 1), date(2024, 3, 18)),
        (date(2024, 6, 1), date(2024, 6, 17)),
        (date(2024, 9, 1), date(2024, 9, 16)),
    ]
    for i, (cm, ltd) in enumerate(quarters, start=1):
        rows.append(
            _make_row(
                root="GE",
                trade_date=before,
                contract_month=cm,
                expiry_month=cm,
                last_trade_date=ltd,
                live_position=i,
                position=i,
                settle_px=96.0,
            )
        )
    # On roll day, quarter 1 has expired; contract 5 (old red 1) moves +10bp, contract 9 moves +2bp
    for i, (cm, ltd) in enumerate(quarters[1:], start=1):
        delta = 0.10 if i == 4 else (0.02 if i == 8 else 0.0)
        rows.append(
            _make_row(
                root="GE",
                trade_date=after,
                contract_month=cm,
                expiry_month=cm,
                last_trade_date=ltd,
                live_position=i,
                position=i,
                settle_px=96.0 + delta,
            )
        )
    frame = pd.DataFrame(rows)
    res = review.check_expiry_reformation(frame)
    assert res.passed
    assert res.metrics["irregular_primary_shift_days"] == 0
    assert res.metrics["premature_primary_front_rolls"] == 0
    # Red pack cur (legs 5..8 -> delta=[0,0,0,0.02], avg 0.5bp)
    # vs prev (4..7 -> delta=[0.10,0,0,0], avg 2.5bp) -> 2.0bp
    assert res.metrics["red_pack_roll_weight_divergence"]["GE"][
        "reds_max_abs_diff_bp"
    ] == pytest.approx(2.0)


def test_check_point_in_time_detects_cutoff_leak_and_half_day_overlap() -> None:
    """Point-in-time check catches receipt >= available_at and flags Good-Friday overlap."""
    clean = _clean_quarterly_strip("GE", [date(2021, 4, 1), date(2021, 4, 2)], n_contracts=2)
    assert review.check_point_in_time(clean).passed

    leaked = clean.copy()
    leaked.loc[0, "settle_at"] = leaked.loc[0, "available_at"]
    res_leak = review.check_point_in_time(leaked)
    assert not res_leak.passed
    assert res_leak.metrics["settle_ge_available_at_rows"] == 1

    # Simulate Good Friday 15:01 UTC early settle on day 2 -> prev available_at (17:00 UTC) overlaps
    half_day = clean.copy()
    d2_mask = half_day["trade_date"].eq(date(2021, 4, 2))
    half_day.loc[d2_mask, "settle_at"] = pd.Timestamp("2021-04-02 15:01:00", tz="UTC")
    res_half = review.check_point_in_time(half_day)
    assert res_half.passed
    assert res_half.metrics["prev_available_at_ge_cur_min_settle_days"] == 1


def test_check_prices_and_units_flags_large_move_and_stale_run() -> None:
    """Price check flags a 60 bp daily spike and a 6-day identical settlement run."""
    days = [date(2022, 7, d) for d in (11, 12, 13, 14, 15, 18, 19)]
    clean = _clean_quarterly_strip("GE", days, n_contracts=2, daily_step=0.01)
    assert review.check_prices_and_units(clean).passed
    assert USD_PER_BP == review.EXPECTED_USD_PER_BP

    bad = clean.copy()
    # Flat price for 6 days on position 1, then +60 bp spike on day 7
    p1 = bad["position"].eq(1)
    bad.loc[p1 & bad["trade_date"].isin(days[:6]), "settle_px"] = 96.50
    bad.loc[p1 & bad["trade_date"].isin(days[:6]), "rate_pct"] = 3.50
    bad.loc[p1 & bad["trade_date"].eq(days[6]), "settle_px"] = 97.10
    bad.loc[p1 & bad["trade_date"].eq(days[6]), "rate_pct"] = 2.90
    res_bad = review.check_prices_and_units(bad)
    assert not res_bad.passed
    assert res_bad.metrics["moves_gt_50bp_non_svb_rows"] == 1
    assert res_bad.metrics["stale_runs_pos1_8_gt5"]["GE"]["runs_gt5"] == 1


def test_check_structures_exact_recomputation() -> None:
    """Structure check matches strip_structures and daily_structure_changes to machine precision."""
    days = [date(2022, 7, 11), date(2022, 7, 12)]
    ge = _clean_quarterly_strip("GE", days, n_contracts=12)
    zq = pd.DataFrame(
        [
            _make_row(
                root="ZQ",
                trade_date=d,
                contract_month=date(2022, 7, 1),
                expiry_month=date(2022, 7, 1),
                last_trade_date=date(2022, 7, 29),
                live_position=1,
                position=1,
                settle_px=98.0,
                family="monthly",
                tick_px=0.0025,
            )
            for d in days
        ]
    )
    res = review.check_structures(pd.concat([ge, zq], ignore_index=True), sample_size=2)
    assert res.passed
    assert res.metrics["by_root"]["GE"]["max_level_abs_err_bp"] < 1e-12
    assert res.metrics["by_root"]["GE"]["max_change_abs_err_bp"] < 1e-12
    assert res.metrics["by_root"]["ZQ"]["all_nan_as_documented"] == 2


def test_check_switch_and_post_holiday_nan_bias() -> None:
    """Synthetic test reproduces SR3 accruing stub mismatch and post-holiday NaN drop."""
    d1, hol, d2 = date(2022, 7, 1), date(2022, 7, 4), date(2022, 7, 5)
    ge = _clean_quarterly_strip("GE", [d1, hol, d2], n_contracts=8)
    # Make July 4 all-unmarked holiday
    hol_mask = ge["trade_date"].eq(hol)
    ge.loc[hol_mask, ["position", "settle_px", "settle_at", "rate_pct"]] = None
    sr3 = _clean_quarterly_strip("SR3", [d1, d2], n_contracts=8, sr3_accruing_front=True)
    both = pd.concat([ge, sr3], ignore_index=True)

    sw = review.check_ge_sr3_switch(both, switch_date=d2)
    assert not sw.passed
    assert sw.metrics["unmarked_holidays_breaking_pre_run"] == ["2022-07-04"]
    assert sw.metrics["sr3_pos1_accruing_days"] == 2

    bias = review.check_backtest_biases(both, switch_date=d2)
    assert not bias.passed
    assert bias.metrics["post_holiday_nan_returns_dropped"] == 1


@pytest.mark.skipif(not _has_stored_strip(), reason="local STIR strip data not available")
def test_stored_strip_read_only_audit_reproduces_findings() -> None:
    """Read-only check on the stored STIR strip verifies aggregate row counts and key findings."""
    results = review.run_review()
    assert results["total_rows"] == 453_750
    assert results["verdict"] == "must be rebuilt"
    by_name = {item["check"]: item for item in results["checks"]}

    assert by_name["1_positions"]["metrics"]["past_last_trade_rows"] == 0
    assert by_name["1_positions"]["metrics"]["duplicate_contract_key_rows"] == 0
    assert by_name["1_positions"]["metrics"]["contract_month_inversion_dates"] == ["2023-04-14"]
    assert by_name["1_positions"]["metrics"]["position_ne_live_position_rows"] == 280

    assert by_name["3_point_in_time"]["passed"]
    assert by_name["3_point_in_time"]["metrics"]["settle_ge_available_at_rows"] == 0
    assert by_name["3_point_in_time"]["metrics"]["definition_ge_17ct_cutoff_rows"] == 0

    assert by_name["5_ge_sr3_switch"]["metrics"]["source_assignment_exact"]
    assert by_name["5_ge_sr3_switch"]["metrics"]["first_sr3_session_change_is_nan"]
    assert by_name["5_ge_sr3_switch"]["metrics"]["unmarked_holidays_breaking_pre_run"] == [
        "2022-06-20",
        "2022-07-04",
    ]

    assert by_name["6_structures"]["passed"]
    assert by_name["7_backtest_biases"]["metrics"]["post_holiday_nan_returns_dropped"] == 95
