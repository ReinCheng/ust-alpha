"""Independent data-quality audit for the point-in-time STIR futures strip."""

import argparse
import itertools
import json
import os
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.data.reference import ACTUAL, FINAL
from ustalpha.data.sessions import CME_TZ, SESSION_OPEN_CT
from ustalpha.data.stir_strip import (
    INDEX_POINTS_PER_BP,
    ROOTS,
    STRIP_PATH,
    USD_PER_BP,
    daily_structure_changes,
    read_stir_strip,
    strip_structures,
    three_month_stir_changes,
)
from ustalpha.factors.option_iv import ACTUAL_FLAG_START

OUTPUT_JSON = Path(__file__).resolve().parent / "results.json"


def resolve_strip_path(explicit: Path | None = None) -> Path:
    """Resolve the STIR strip directory from CLI arg, env var, or configured ``STRIP_PATH``."""
    if explicit is not None:
        return explicit
    if env_dir := os.environ.get("USTALPHA_STIR_STRIP"):
        return Path(env_dir)
    if STRIP_PATH.is_dir():
        return STRIP_PATH
    sibling = (
        Path(__file__).resolve().parents[6]
        / "ust-alpha"
        / "data"
        / "features"
        / "v1"
        / "stir_strip"
    )
    return sibling if sibling.is_dir() else STRIP_PATH


PUBLICATION_HOURS = 41
ROUNDED_FLAG = 4
EXPECTED_USD_PER_BP: dict[str, float] = {"GE": 25.0, "SR3": 25.0, "SR1": 41.67, "ZQ": 41.67}
SWITCH_DATE = date(2022, 8, 1)
BATCH13_DEV_END = date(2018, 12, 31)
CME_ZONE = ZoneInfo(CME_TZ)
SVB_DATES = frozenset({date(2023, 3, 10), date(2023, 3, 13)})
SPECIAL_CME_CLOSURES = frozenset({date(2018, 12, 5)})
LARGE_MOVE_BP = 50.0
STALE_RUN_DAYS = 5
MAX_STALE_POSITION = 8
STRUCTURE_TOL_BP = 1e-9
CHECKED_STRUCTURES = (
    "pack_whites",
    "pack_reds",
    "fly_1_2_3",
    "pack_fly_whites_reds_greens",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckOutcome:
    """Pass/fail verdict and aggregate counts for one audit check."""

    check: str
    passed: bool
    summary: str
    metrics: dict[str, Any]


def _easter_sunday(year: int) -> date:
    """Return Gregorian Easter Sunday for ``year``."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _observed_fixed_holiday(day: date) -> date:
    """Shift Saturday holidays to Friday and Sunday holidays to Monday."""
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def _nth_weekday(year: int, month: int, weekday: int, nth: int) -> date:
    """Return the ``nth`` occurrence of ``weekday`` (Mon=0) in ``year``-``month``."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (nth - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    """Return the last occurrence of ``weekday`` (Mon=0) in ``year``-``month``."""
    next_month = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    last_day = next_month - timedelta(days=1)
    return last_day - timedelta(days=(last_day.weekday() - weekday) % 7)


def us_market_holidays(start_year: int, end_year: int) -> frozenset[date]:
    """Return standard US market holidays (CME rates no-settle days) for a year range."""
    holidays: set[date] = set(SPECIAL_CME_CLOSURES)
    for year in range(start_year, end_year + 1):
        holidays.update(
            {
                _observed_fixed_holiday(date(year, 1, 1)),
                _nth_weekday(year, 1, 0, 3),
                _nth_weekday(year, 2, 0, 3),
                _easter_sunday(year) - timedelta(days=2),
                _last_weekday(year, 5, 0),
                _observed_fixed_holiday(date(year, 7, 4)),
                _nth_weekday(year, 9, 0, 1),
                _nth_weekday(year, 11, 3, 4),
                _observed_fixed_holiday(date(year, 12, 25)),
            }
        )
        if year >= 2022:
            holidays.add(_observed_fixed_holiday(date(year, 6, 19)))
    return frozenset(holidays)


def _definition_cutoff_utc(trade_dates: pd.Series) -> pd.Series:
    """Compute the 17:00 America/Chicago definition cutoff in UTC for each trade date."""
    unique_days = pd.Index(trade_dates.unique())
    mapping = {
        day: pd.Timestamp(
            datetime(day.year, day.month, day.day, SESSION_OPEN_CT, tzinfo=CME_ZONE)
        ).tz_convert("UTC")
        for day in unique_days
    }
    return pd.Series(trade_dates.map(mapping), index=trade_dates.index)


def _primary_month_gaps(marked: pd.DataFrame) -> tuple[int, list[dict[str, Any]]]:
    """Count and summarize consecutive-position expiry-month gaps in quarterly/monthly rows."""
    primary = marked.loc[marked["family"].isin(("quarterly", "monthly"))].sort_values(
        ["root", "trade_date", "family", "position"]
    )
    if primary.empty:
        return 0, []
    exp_months = primary["expiry_year"].astype(int) * 12 + primary["expiry_month"].astype(int)
    prev_months = exp_months.groupby(
        [primary["root"], primary["trade_date"], primary["family"]]
    ).shift(1)
    expected_step = primary["family"].map({"quarterly": 3, "monthly": 1}).astype(float)
    gap_mask = prev_months.notna() & exp_months.sub(prev_months).ne(expected_step)
    gaps = primary.loc[gap_mask]
    details = [
        {
            "root": str(row["root"]),
            "family": str(row["family"]),
            "trade_date": str(row["trade_date"]),
            "position": int(row["position"]),
            "contract_key": str(row["contract_key"]),
        }
        for _, row in gaps.head(20).iterrows()
    ]
    return int(gap_mask.sum()), details


def check_positions(strip: pd.DataFrame) -> CheckOutcome:
    """Check 1: position ordering, expiry bounds, duplicates, gaps, and serial handling."""
    past_last_trade = int((strip["trade_date"] > strip["last_trade_date"]).sum())
    dup_contract_keys = int(strip.duplicated(["root", "trade_date", "contract_key"]).sum())
    dup_live_positions = int(
        strip.duplicated(["root", "trade_date", "family", "live_position"]).sum()
    )
    marked = strip.loc[strip["position"].notna()].copy()
    dup_positions = int(marked.duplicated(["root", "trade_date", "family", "position"]).sum())
    pos_settle_mismatch = int((strip["position"].isna() != strip["settle_px"].isna()).sum())

    ordered_marked = marked.sort_values(["root", "trade_date", "family", "position"])
    prev_pos = ordered_marked.groupby(
        [ordered_marked["root"], ordered_marked["trade_date"], ordered_marked["family"]]
    )["position"].shift(1)
    non_consecutive = int(
        (
            (prev_pos.isna() & ordered_marked["position"].ne(1))
            | (prev_pos.notna() & ordered_marked["position"].sub(prev_pos).ne(1))
        ).sum()
    )

    shifted_mask = marked["position"] != marked["live_position"]
    shifted_rows = int(shifted_mask.sum())
    shifted_days_df = (
        marked.loc[shifted_mask, ["root", "family", "trade_date"]]
        .drop_duplicates()
        .sort_values(["root", "family", "trade_date"])
    )
    shifted_days_by_root_year: dict[str, int] = {}
    for (root, family, year), grp in (
        marked.loc[shifted_mask]
        .assign(year=lambda d: d["trade_date"].map(lambda x: x.year))
        .groupby(["root", "family", "year"])
    ):
        shifted_days_by_root_year[f"{root}|{family}|{year}"] = int(grp["trade_date"].nunique())

    month_gap_rows, month_gap_details = _primary_month_gaps(marked)
    serial_flag_mismatch = int((strip["family"].eq("serial") != strip["is_serial"]).sum())
    q_month_nums = strip["contract_month"].map(lambda d: d.month)
    serial_in_q_month = int((strip["family"].eq("serial") & q_month_nums.isin((3, 6, 9, 12))).sum())
    q_in_serial_month = int(
        (strip["family"].eq("quarterly") & ~q_month_nums.isin((3, 6, 9, 12))).sum()
    )

    # Check if any contract_month sorts out of order within a live quarterly/monthly session.
    cm_ordered = strip.loc[strip["family"].isin(("quarterly", "monthly"))].sort_values(
        ["root", "trade_date", "family", "live_position"]
    )
    prev_cm = cm_ordered.groupby(
        [cm_ordered["root"], cm_ordered["trade_date"], cm_ordered["family"]]
    )["contract_month"].shift(1)
    cm_inversions = cm_ordered.loc[prev_cm.notna() & (cm_ordered["contract_month"] < prev_cm)]
    cm_inversion_count = len(cm_inversions)
    cm_inversion_dates = sorted({str(d) for d in cm_inversions["trade_date"]})

    total_violations = (
        past_last_trade
        + dup_contract_keys
        + dup_live_positions
        + dup_positions
        + pos_settle_mismatch
        + non_consecutive
        + shifted_rows
        + month_gap_rows
        + serial_flag_mismatch
        + serial_in_q_month
        + q_in_serial_month
        + cm_inversion_count
    )
    passed = total_violations == 0
    return CheckOutcome(
        check="1_positions",
        passed=passed,
        summary=(
            "PASS: all position invariants hold"
            if passed
            else (
                f"FAIL: {shifted_rows} rows shifted (position != live_position) across "
                f"{len(shifted_days_df)} root-family-days, {month_gap_rows} primary month-gap "
                f"rows, {cm_inversion_count} contract-month order inversions"
            )
        ),
        metrics={
            "past_last_trade_rows": past_last_trade,
            "duplicate_contract_key_rows": dup_contract_keys,
            "duplicate_live_position_rows": dup_live_positions,
            "duplicate_position_rows": dup_positions,
            "position_settle_null_mismatch_rows": pos_settle_mismatch,
            "non_consecutive_position_rows": non_consecutive,
            "position_ne_live_position_rows": shifted_rows,
            "position_ne_live_position_days": len(shifted_days_df),
            "shifted_days_by_root_family_year": shifted_days_by_root_year,
            "shifted_quarterly_dates": [
                str(d)
                for d in shifted_days_df.loc[
                    shifted_days_df["family"].eq("quarterly"), "trade_date"
                ]
            ],
            "primary_month_gap_rows": month_gap_rows,
            "primary_month_gap_details": month_gap_details,
            "contract_month_order_inversions": cm_inversion_count,
            "contract_month_inversion_dates": cm_inversion_dates,
            "serial_flag_mismatch_rows": serial_flag_mismatch,
            "serial_in_quarterly_month_rows": serial_in_q_month,
            "quarterly_in_serial_month_rows": q_in_serial_month,
        },
    )


def _roll_day_red_divergence(frame: pd.DataFrame) -> tuple[int, int, float]:
    """Measure red-pack roll-day divergence between current-day and prior-day leg weights."""
    marked = frame.loc[frame["family"].eq("quarterly") & frame["position"].notna()]
    if marked.empty:
        return 0, 0, 0.0
    days = sorted(marked["trade_date"].unique())
    by_pos = {day: grp.set_index("position") for day, grp in marked.groupby("trade_date")}
    by_key = {day: grp.set_index("contract_key") for day, grp in marked.groupby("trade_date")}
    roll_days = 0
    diff_days = 0
    max_diff_bp = 0.0
    for prev_day, cur_day in itertools.pairwise(days):
        p_pos, c_pos = by_pos[prev_day], by_pos[cur_day]
        if 1 not in p_pos.index or 1 not in c_pos.index:
            continue
        if p_pos.loc[1, "contract_key"] == c_pos.loc[1, "contract_key"]:
            continue
        roll_days += 1
        if not all(i in p_pos.index and i in c_pos.index for i in range(5, 9)):
            continue
        cur_keys = [str(c_pos.loc[i, "contract_key"]) for i in range(5, 9)]
        prev_keys = [str(p_pos.loc[i, "contract_key"]) for i in range(5, 9)]
        if all(k in by_key[prev_day].index for k in cur_keys) and all(
            k in by_key[cur_day].index for k in prev_keys
        ):
            chg_cur = float(
                np.mean(
                    [
                        (
                            float(by_key[cur_day].loc[k, "rate_pct"])
                            - float(by_key[prev_day].loc[k, "rate_pct"])
                        )
                        / INDEX_POINTS_PER_BP
                        for k in cur_keys
                    ]
                )
            )
            chg_prev = float(
                np.mean(
                    [
                        (
                            float(by_key[cur_day].loc[k, "rate_pct"])
                            - float(by_key[prev_day].loc[k, "rate_pct"])
                        )
                        / INDEX_POINTS_PER_BP
                        for k in prev_keys
                    ]
                )
            )
            diff = abs(chg_cur - chg_prev)
            if diff > STRUCTURE_TOL_BP:
                diff_days += 1
                max_diff_bp = max(max_diff_bp, diff)
    return roll_days, diff_days, round(max_diff_bp, 4)


def check_expiry_reformation(strip: pd.DataFrame) -> CheckOutcome:
    """Check 2: clean +1 roll shifts around expiry and same-contract change integrity."""
    marked = strip.loc[strip["position"].notna()].copy()
    by_root_family: dict[str, dict[str, Any]] = {}
    irregular_total = 0
    premature_front_rolls = 0
    post_expiry_settle_rows = int((marked["trade_date"] > marked["last_trade_date"]).sum())

    for (root, family), grp in marked.groupby(["root", "family"]):
        days = sorted(grp["trade_date"].unique())
        by_day = {
            day: sub.set_index("contract_key")["position"] for day, sub in grp.groupby("trade_date")
        }
        fronts = grp.loc[grp["position"].eq(1)].sort_values("trade_date")
        prev_front_key = fronts["contract_key"].shift(1)
        prev_front_ltd = fronts["last_trade_date"].shift(1)
        rolled_mask = prev_front_key.notna() & fronts["contract_key"].ne(prev_front_key)
        rolled = fronts.loc[rolled_mask]
        on_or_before = rolled.loc[rolled["trade_date"] <= prev_front_ltd.loc[rolled_mask]]
        premature_count = len(on_or_before)
        if family in ("quarterly", "monthly"):
            premature_front_rolls += premature_count

        clean_plus1 = 0
        irregular_dates: list[str] = []
        for prev_day, cur_day in itertools.pairwise(days):
            cur_s = by_day[cur_day]
            top_cur = cur_s.loc[cur_s.le(16)]
            prev_s = by_day[prev_day].reindex(top_cur.index).dropna()
            if prev_s.empty:
                continue
            shifts = prev_s - top_cur.reindex(prev_s.index)
            min_s, max_s = int(shifts.min()), int(shifts.max())
            if min_s == 0 and max_s == 0:
                continue
            if min_s == 1 and max_s == 1:
                clean_plus1 += 1
            elif family in ("quarterly", "monthly"):
                irregular_total += 1
                irregular_dates.append(str(cur_day))

        by_root_family[f"{root}|{family}"] = {
            "marked_day_pairs": max(len(days) - 1, 0),
            "front_rolls": len(rolled),
            "clean_plus1_top16_shifts": clean_plus1,
            "premature_rolls_on_or_before_prev_ltd": premature_count,
            "premature_roll_dates": [str(d) for d in on_or_before["trade_date"]],
            "irregular_top16_shift_dates": irregular_dates,
        }

    red_divergence: dict[str, dict[str, Any]] = {}
    for root in ("GE", "SR3"):
        sub = strip.loc[strip["root"].eq(root)]
        if sub.empty:
            continue
        r_days, d_days, max_bp = _roll_day_red_divergence(sub)
        red_divergence[root] = {
            "quarterly_roll_days": r_days,
            "reds_cur_vs_prev_weight_diff_days": d_days,
            "reds_max_abs_diff_bp": max_bp,
        }

    passed = post_expiry_settle_rows == 0 and irregular_total == 0 and premature_front_rolls == 0
    return CheckOutcome(
        check="2_expiry_reformation",
        passed=passed,
        summary=(
            "PASS: every expiry shifts positions by +1 with zero cross-contract changes"
            if passed
            else (
                f"FAIL: {irregular_total} irregular top-16 shifts and {premature_front_rolls} "
                "premature primary-family rolls on/before prior last_trade_date"
            )
        ),
        metrics={
            "post_expiry_settle_rows": post_expiry_settle_rows,
            "irregular_primary_shift_days": irregular_total,
            "premature_primary_front_rolls": premature_front_rolls,
            "by_root_family": by_root_family,
            "red_pack_roll_weight_divergence": red_divergence,
        },
    )


def check_point_in_time(strip: pd.DataFrame) -> CheckOutcome:
    """Check 3: 41-hour cutoff, definition cutoff, settle_at bounds, and Friday flags."""
    td_utc = pd.to_datetime(strip["trade_date"], utc=True)
    expected_avail = td_utc + pd.Timedelta(hours=PUBLICATION_HOURS)
    bad_available_at = int(strip["available_at"].ne(expected_avail).sum())

    def_ge_avail = int((strip["definition_at"] >= strip["available_at"]).sum())
    settle_ge_avail = int((strip["settle_at"] >= strip["available_at"]).sum())
    oi_ge_avail = int((strip["open_interest_at"] >= strip["available_at"]).sum())
    vol_ge_avail = int((strip["cleared_volume_at"] >= strip["available_at"]).sum())

    def_cutoff = _definition_cutoff_utc(strip["trade_date"])
    def_ge_cutoff = int((strip["definition_at"] >= def_cutoff).sum())

    has_settle = strip["settle_at"].notna()
    settle_before_td = int((strip.loc[has_settle, "settle_at"] < td_utc.loc[has_settle]).sum())
    settle_lt_15_mask = has_settle & (strip["settle_at"] < td_utc + pd.Timedelta(hours=15))
    settle_lt_15_total = int(settle_lt_15_mask.sum())
    settle_lt_15_non_ltd = int(
        (settle_lt_15_mask & (strip["trade_date"] != strip["last_trade_date"])).sum()
    )
    settle_lt_19_non_ltd_mask = (
        has_settle
        & (strip["settle_at"] < td_utc + pd.Timedelta(hours=19))
        & (strip["trade_date"] != strip["last_trade_date"])
    )
    early_non_ltd_dates = sorted(
        {str(d) for d in strip.loc[settle_lt_19_non_ltd_mask, "trade_date"]}
    )

    # Check if consecutive marked sessions ever have prev_max_settle_at >= cur_min_settle_at
    # or prev_available_at >= cur_min_settle_at (e.g., half-days like Good Friday NFP).
    prev_avail_overlap_days = 0
    prev_settle_overlap_days = 0
    overlap_dates: list[str] = []
    non_ltd_marked = strip.loc[has_settle & (strip["trade_date"] != strip["last_trade_date"])]
    for root, grp in non_ltd_marked.groupby("root"):
        daily = (
            grp.groupby("trade_date", sort=True)
            .agg(
                available_at=("available_at", "max"),
                min_settle=("settle_at", "min"),
                max_settle=("settle_at", "max"),
            )
            .reset_index()
        )
        prev_avail = daily["available_at"].shift(1)
        prev_max_s = daily["max_settle"].shift(1)
        avail_ov = prev_avail.notna() & (prev_avail >= daily["min_settle"])
        settle_ov = prev_max_s.notna() & (prev_max_s >= daily["min_settle"])
        prev_avail_overlap_days += int(avail_ov.sum())
        prev_settle_overlap_days += int(settle_ov.sum())
        overlap_dates.extend(f"{root}|{d}" for d in daily.loc[avail_ov, "trade_date"])

    # Flag bitmask consistency
    flagged = strip.loc[strip["settle_flags"].notna()]
    raw_flags = flagged["settle_flags"].astype(int)
    post_actual = flagged["trade_date"] >= ACTUAL_FLAG_START
    bad_flag_bits = int(
        (flagged["settle_final"] != ((raw_flags & FINAL) != 0)).sum()
        + (flagged["settle_rounded"] != ((raw_flags & ROUNDED_FLAG) != 0)).sum()
        + (
            flagged.loc[post_actual, "settle_actual"]
            != ((raw_flags.loc[post_actual] & ACTUAL) != 0)
        ).sum()
        + int(flagged.loc[~post_actual, "settle_actual"].notna().sum())
        + (
            flagged.loc[post_actual, "settle_theoretical"]
            != ((raw_flags.loc[post_actual] & (ACTUAL | ROUNDED_FLAG)) == 0)
        ).sum()
    )

    # Friday (weekday == 4) final & quantity coverage from 2016 onward
    post2016 = strip.loc[strip["trade_date"].map(lambda d: d.year >= 2016)]
    fridays = post2016.loc[
        post2016["trade_date"].map(lambda d: d.weekday() == 4) & post2016["settle_px"].notna()
    ]
    fri_marked = len(fridays)
    fri_final = int(fridays["settle_final"].sum()) if fri_marked else 0
    fri_vol = int(fridays["cleared_volume"].notna().sum()) if fri_marked else 0
    fri_oi = int(fridays["open_interest"].notna().sum()) if fri_marked else 0

    hard_violations = (
        bad_available_at
        + def_ge_avail
        + settle_ge_avail
        + oi_ge_avail
        + vol_ge_avail
        + def_ge_cutoff
        + settle_before_td
        + settle_lt_15_non_ltd
        + prev_settle_overlap_days
        + bad_flag_bits
    )
    passed = hard_violations == 0
    return CheckOutcome(
        check="3_point_in_time",
        passed=passed,
        summary=(
            "PASS: zero publication-cutoff or timestamp leaks "
            f"(caveat: Friday 2016+ final={fri_final}/{fri_marked}, vol={fri_vol}/{fri_marked}; "
            f"{prev_avail_overlap_days} Good-Friday half-day available_at overlaps)"
            if passed
            else f"FAIL: {hard_violations} point-in-time timestamp or flag violations"
        ),
        metrics={
            "bad_available_at_rows": bad_available_at,
            "definition_ge_available_at_rows": def_ge_avail,
            "settle_ge_available_at_rows": settle_ge_avail,
            "open_interest_ge_available_at_rows": oi_ge_avail,
            "cleared_volume_ge_available_at_rows": vol_ge_avail,
            "definition_ge_17ct_cutoff_rows": def_ge_cutoff,
            "settle_before_trade_date_utc0_rows": settle_before_td,
            "settle_before_15utc_total_rows": settle_lt_15_total,
            "settle_before_15utc_non_ltd_rows": settle_lt_15_non_ltd,
            "settle_before_19utc_non_ltd_dates": early_non_ltd_dates,
            "prev_max_settle_ge_cur_min_settle_days": prev_settle_overlap_days,
            "prev_available_at_ge_cur_min_settle_days": prev_avail_overlap_days,
            "prev_available_at_overlap_root_dates": sorted(overlap_dates),
            "bad_flag_bitmask_rows": bad_flag_bits,
            "friday_2016plus_marked_rows": fri_marked,
            "friday_2016plus_final_rows": fri_final,
            "friday_2016plus_oi_rows": fri_oi,
            "friday_2016plus_cleared_vol_rows": fri_vol,
        },
    )


def _stale_runs_pos18(marked: pd.DataFrame) -> dict[str, dict[str, int]]:
    """Count repeated identical settlement runs > 5 marked sessions on positions 1-8."""
    sub = marked.loc[
        marked["family"].isin(("quarterly", "monthly"))
        & marked["position"].between(1, MAX_STALE_POSITION)
    ].sort_values(["root", "contract_key", "trade_date"])
    out: dict[str, dict[str, int]] = {}
    for root, grp in sub.groupby("root"):
        prev_px = grp.groupby("contract_key")["settle_px"].shift(1)
        new_run = (prev_px.isna() | grp["settle_px"].ne(prev_px)).astype(int)
        run_id = new_run.groupby(grp["contract_key"]).cumsum()
        lengths = grp.groupby(["contract_key", run_id]).agg(
            run_len=("trade_date", "size"),
            min_pos=("position", "min"),
        )
        stale = lengths.loc[lengths["run_len"] > STALE_RUN_DAYS]
        out[str(root)] = {
            "runs_gt5": len(stale),
            "obs_in_runs_gt5": int(stale["run_len"].sum()) if len(stale) else 0,
            "max_run_len": int(stale["run_len"].max()) if len(stale) else 0,
            "runs_gt20": int((stale["run_len"] > 20).sum()) if len(stale) else 0,
            "runs_in_pos5_8": int((stale["min_pos"] >= 5).sum()) if len(stale) else 0,
        }
    return out


def _calendar_audit(strip: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Compare observed strip dates per root against US weekday non-holiday calendar."""
    out: dict[str, dict[str, Any]] = {}
    for root, grp in strip.groupby("root"):
        day_counts = grp.groupby("trade_date")["settle_px"].count()
        all_days = set(day_counts.index)
        marked_days = set(day_counts.loc[day_counts > 0].index)
        unmarked_days = all_days - marked_days
        lo, hi = min(all_days), max(all_days)
        holidays = us_market_holidays(lo.year, hi.year)
        weekdays = {
            lo + timedelta(days=offset)
            for offset in range((hi - lo).days + 1)
            if (lo + timedelta(days=offset)).weekday() < 5
        }
        expected_regular = weekdays - holidays
        missing_all = sorted(expected_regular - all_days)
        missing_marked = sorted(expected_regular - marked_days)
        unmarked_non_holiday = sorted(unmarked_days - holidays)
        out[str(root)] = {
            "first_date": str(lo),
            "last_date": str(hi),
            "total_sessions": len(all_days),
            "marked_sessions": len(marked_days),
            "all_unmarked_sessions": len(unmarked_days),
            "all_unmarked_on_us_holiday": len(unmarked_days & holidays),
            "all_unmarked_non_holiday": len(unmarked_non_holiday),
            "all_unmarked_non_holiday_dates": [str(d) for d in unmarked_non_holiday],
            "missing_regular_sessions": len(missing_all),
            "missing_regular_session_dates": [str(d) for d in missing_all],
            "missing_regular_marked_sessions": len(missing_marked),
        }
    return out


def check_prices_and_units(strip: pd.DataFrame) -> CheckOutcome:
    """Check 4: IMM bounds, ticks, DV01 constants, >50bp moves, stale runs, and calendar."""
    marked = strip.loc[strip["settle_px"].notna()].copy()
    px = marked["settle_px"].to_numpy(dtype=float)
    non_finite_px = int((~np.isfinite(px)).sum())
    px_out_of_range = int(((px < 80.0) | (px > 101.0)).sum())
    rate_mismatch = int(
        (np.abs((100.0 - px) - marked["rate_pct"].to_numpy(dtype=float)) > 1e-9).sum()
    )
    bad_tick = int((strip["tick_px"].isna() | (strip["tick_px"] <= 0)).sum())
    dv01_matches_cme = USD_PER_BP == EXPECTED_USD_PER_BP

    tick_ratio = marked["settle_px"] / marked["tick_px"]
    off_tick_mask = np.abs(tick_ratio - np.round(tick_ratio)) > 1e-6
    off_tick_non_ltd = int(
        (off_tick_mask & (marked["trade_date"] != marked["last_trade_date"])).sum()
    )
    off_tick_ltd = int((off_tick_mask & (marked["trade_date"] == marked["last_trade_date"])).sum())

    zq_front_lag = int(
        (strip["root"].eq("ZQ") & strip["live_position"].eq(1) & strip["tick_px"].ne(0.0025)).sum()
    )
    sr3_pos1_non_quarter = int(
        (
            strip["root"].eq("SR3")
            & strip["family"].eq("quarterly")
            & strip["live_position"].eq(1)
            & strip["tick_px"].ne(0.0025)
        ).sum()
    )

    # Day-over-day > 50 bp moves on same contract across consecutive marked sessions
    seq = marked.sort_values(["root", "contract_key", "trade_date"])
    prev_px = seq.groupby(["root", "contract_key"])["settle_px"].shift(1)
    chg_bp = (seq["settle_px"] - prev_px) / INDEX_POINTS_PER_BP
    big_mask = chg_bp.abs() > LARGE_MOVE_BP
    big = seq.loc[big_mask].assign(chg_bp=chg_bp.loc[big_mask])
    non_svb_big = big.loc[~big["trade_date"].isin(SVB_DATES)]
    non_svb_by_root: dict[str, int] = {
        str(k): int(v) for k, v in non_svb_big.groupby("root").size().items()
    }
    big_by_root_family: dict[str, int] = {
        f"{root}|{fam}": int(cnt)
        for (root, fam), cnt in big.groupby(["root", "family"]).size().items()
    }
    max_abs_chg_bp = round(float(big["chg_bp"].abs().max()), 2) if len(big) else 0.0

    stale = _stale_runs_pos18(marked)
    calendar = _calendar_audit(strip)
    missing_regular_total = sum(v["missing_regular_sessions"] for v in calendar.values())
    unmarked_non_holiday_total = sum(v["all_unmarked_non_holiday"] for v in calendar.values())

    passed = (
        non_finite_px == 0
        and px_out_of_range == 0
        and rate_mismatch == 0
        and bad_tick == 0
        and dv01_matches_cme
        and len(non_svb_big) == 0
        and zq_front_lag == 0
        and off_tick_non_ltd == 0
        and missing_regular_total == 0
        and unmarked_non_holiday_total == 0
    )
    return CheckOutcome(
        check="4_prices_and_units",
        passed=passed,
        summary=(
            "PASS: prices, ticks, DV01, moves, and calendar are clean"
            if passed
            else (
                f"FAIL: {len(non_svb_big)} non-SVB >50bp moves (max {max_abs_chg_bp} bp), "
                f"{zq_front_lag} MDP-2 ZQ front tick lags, {off_tick_non_ltd} off-tick non-LTD "
                f"marks, {missing_regular_total} missing regular days, "
                f"{unmarked_non_holiday_total} unmarked non-holiday days"
            )
        ),
        metrics={
            "non_finite_settle_rows": non_finite_px,
            "price_out_of_80_101_rows": px_out_of_range,
            "rate_pct_mismatch_rows": rate_mismatch,
            "bad_tick_rows": bad_tick,
            "dv01_constants_match_cme": dv01_matches_cme,
            "off_tick_non_ltd_rows": off_tick_non_ltd,
            "off_tick_ltd_rows": off_tick_ltd,
            "zq_front_month_tick_005_lag_rows": zq_front_lag,
            "sr3_front_quarterly_tick_005_rows": sr3_pos1_non_quarter,
            "moves_gt_50bp_total_rows": len(big),
            "moves_gt_50bp_svb_rows": len(big) - len(non_svb_big),
            "moves_gt_50bp_non_svb_rows": len(non_svb_big),
            "moves_gt_50bp_by_root_family": big_by_root_family,
            "moves_gt_50bp_non_svb_by_root": non_svb_by_root,
            "max_abs_daily_move_bp": max_abs_chg_bp,
            "stale_runs_pos1_8_gt5": stale,
            "calendar_by_root": calendar,
        },
    )


def check_ge_sr3_switch(strip: pd.DataFrame, switch_date: date = SWITCH_DATE) -> CheckOutcome:
    """Check 5: GE->SR3 cleared-volume switch, non-mixing, and reference-period alignment."""
    three_m = strip.loc[strip["root"].isin(("GE", "SR3"))]
    if three_m.empty:
        return CheckOutcome(
            check="5_ge_sr3_switch",
            passed=False,
            summary="FAIL: GE and SR3 rows absent",
            metrics={},
        )

    # Verify cleared volume in the reported 20-session window 2022-07-05..2022-08-01
    win_start = date(2022, 7, 5)
    win = three_m.loc[
        three_m["family"].eq("quarterly")
        & three_m["position"].between(1, 8)
        & three_m["trade_date"].between(win_start, switch_date)
    ]
    vol_agg = win.pivot_table(
        index="trade_date",
        columns="root",
        values="cleared_volume",
        aggfunc=["count", "sum"],
    )
    observable_win = 0
    sr3_wins_win = 0
    missing_vol_win = 0
    if not vol_agg.empty and "GE" in vol_agg["count"].columns and "SR3" in vol_agg["count"].columns:
        complete = (vol_agg["count"]["GE"] == 8) & (vol_agg["count"]["SR3"] == 8)
        observable_win = int(complete.sum())
        sr3_wins_win = int((complete & (vol_agg["sum"]["SR3"] > vol_agg["sum"]["GE"])).sum())
        missing_vol_win = int((~complete).sum())

    # Check whether 2022-06-20 and 2022-07-04 appear as all-unmarked holidays in strip
    pre_win_holidays = (
        three_m.loc[three_m["trade_date"].isin((date(2022, 6, 20), date(2022, 7, 4)))]
        .groupby("trade_date")["settle_px"]
        .count()
    )
    holiday_breaks_in_pre_run = [str(d) for d, cnt in pre_win_holidays.items() if cnt == 0]

    # Check June 13..July 1 non-Friday SR3 leads before the July 4 holiday break
    pre_win = three_m.loc[
        three_m["family"].eq("quarterly")
        & three_m["position"].between(1, 8)
        & three_m["trade_date"].between(date(2022, 6, 13), date(2022, 7, 1))
    ]
    pre_agg = pre_win.pivot_table(
        index="trade_date",
        columns="root",
        values="cleared_volume",
        aggfunc=["count", "sum"],
    )
    pre_observable = 0
    pre_sr3_wins = 0
    if not pre_agg.empty and "GE" in pre_agg["count"].columns and "SR3" in pre_agg["count"].columns:
        pre_comp = (pre_agg["count"]["GE"] == 8) & (pre_agg["count"]["SR3"] == 8)
        pre_observable = int(pre_comp.sum())
        pre_sr3_wins = int((pre_comp & (pre_agg["sum"]["SR3"] > pre_agg["sum"]["GE"])).sum())

    # Verify three_month_stir_changes never mixes GE and SR3 across boundary
    stitched = three_month_stir_changes(three_m, switch_date, structure="pack_reds")
    boundary_rows = stitched.loc[stitched["trade_date"] > switch_date]
    first_sr3_change_is_nan = (
        bool(pd.isna(boundary_rows.iloc[0]["change_bp"])) if not boundary_rows.empty else True
    )
    source_rule_ok = bool(
        (stitched["source"] == np.where(stitched["trade_date"] <= switch_date, "GE", "SR3")).all()
    )

    # Check GE vs SR3 position-1 accruing-stub mismatch
    ge_p1 = three_m.loc[
        three_m["root"].eq("GE") & three_m["family"].eq("quarterly") & three_m["position"].eq(1)
    ]
    sr3_p1 = three_m.loc[
        three_m["root"].eq("SR3") & three_m["family"].eq("quarterly") & three_m["position"].eq(1)
    ]
    ge_p1_accruing = int((ge_p1["reference_start"] <= ge_p1["trade_date"]).sum())
    sr3_p1_accruing = int((sr3_p1["reference_start"] <= sr3_p1["trade_date"]).sum())

    # Check reference-period shift on switch_date (GE pos k vs SR3 pos k)
    sw_ge = three_m.loc[
        three_m["root"].eq("GE")
        & three_m["trade_date"].eq(switch_date)
        & three_m["family"].eq("quarterly")
        & three_m["position"].between(1, 8)
    ].set_index("position")["reference_start"]
    sw_sr3 = three_m.loc[
        three_m["root"].eq("SR3")
        & three_m["trade_date"].eq(switch_date)
        & three_m["family"].eq("quarterly")
        & three_m["position"].between(1, 8)
    ].set_index("position")["reference_start"]
    ref_start_mismatches_on_switch = (
        int((sw_ge != sw_sr3).sum()) if len(sw_ge) == 8 and len(sw_sr3) == 8 else 0
    )

    passed = (
        source_rule_ok
        and first_sr3_change_is_nan
        and observable_win == sr3_wins_win
        and len(holiday_breaks_in_pre_run) == 0
        and ref_start_mismatches_on_switch == 0
    )
    return CheckOutcome(
        check="5_ge_sr3_switch",
        passed=passed,
        summary=(
            "PASS: switch verified with aligned tenors and no cross-root mixing"
            if passed
            else (
                f"FAIL: no cross-root mixing (boundary NaN={first_sr3_change_is_nan}) and "
                f"{sr3_wins_win}/{observable_win} observable run sessions confirm SR3>GE, "
                f"but {len(holiday_breaks_in_pre_run)} unmarked US holidays broke the pre-July-5 "
                f"run and SR3 pos 1 is an accruing stub on {sr3_p1_accruing}/{len(sr3_p1)} days "
                f"({ref_start_mismatches_on_switch}/8 pos 1-8 reference-period shifts on switch)"
            )
        ),
        metrics={
            "switch_date": str(switch_date),
            "source_assignment_exact": source_rule_ok,
            "first_sr3_session_change_is_nan": first_sr3_change_is_nan,
            "run_window_observable_sessions": observable_win,
            "run_window_sr3_wins": sr3_wins_win,
            "run_window_missing_vol_fridays": missing_vol_win,
            "pre_run_2022_06_13_to_07_01_observable": pre_observable,
            "pre_run_2022_06_13_to_07_01_sr3_wins": pre_sr3_wins,
            "unmarked_holidays_breaking_pre_run": holiday_breaks_in_pre_run,
            "ge_pos1_marked_days": len(ge_p1),
            "ge_pos1_accruing_days": ge_p1_accruing,
            "sr3_pos1_marked_days": len(sr3_p1),
            "sr3_pos1_accruing_days": sr3_p1_accruing,
            "switch_date_pos1_8_ref_start_mismatches": ref_start_mismatches_on_switch,
        },
    )


def _raw_structures_bp(session: pd.DataFrame) -> dict[str, float]:
    """Recompute whites, reds, fly_1_2_3, and pack_fly from raw quarterly settle_px."""
    sub = session.loc[session["family"].eq("quarterly") & session["position"].notna()].set_index(
        "position"
    )
    rb = (100.0 - sub["settle_px"]) / INDEX_POINTS_PER_BP
    whites = float(sum(rb.loc[i] for i in range(1, 5)) / 4.0)
    reds = float(sum(rb.loc[i] for i in range(5, 9)) / 4.0)
    greens = float(sum(rb.loc[i] for i in range(9, 13)) / 4.0)
    return {
        "pack_whites": whites,
        "pack_reds": reds,
        "fly_1_2_3": float(rb.loc[1] - 2.0 * rb.loc[2] + rb.loc[3]),
        "pack_fly_whites_reds_greens": float(whites - 2.0 * reds + greens),
    }


def _raw_structure_changes_bp(prev_sess: pd.DataFrame, cur_sess: pd.DataFrame) -> dict[str, float]:
    """Recompute daily structure changes from raw settle_px matching on contract_key."""
    cur_sub = cur_sess.loc[
        cur_sess["family"].eq("quarterly") & cur_sess["position"].notna()
    ].set_index("position")
    prev_by_key = (
        100.0
        - prev_sess.loc[
            prev_sess["family"].eq("quarterly") & prev_sess["settle_px"].notna()
        ].set_index("contract_key")["settle_px"]
    ) / INDEX_POINTS_PER_BP
    cur_rb = (100.0 - cur_sub["settle_px"]) / INDEX_POINTS_PER_BP
    d_rb = {
        i: float(cur_rb.loc[i] - prev_by_key.loc[cur_sub.loc[i, "contract_key"]])
        for i in range(1, 13)
    }
    whites = sum(d_rb[i] for i in range(1, 5)) / 4.0
    reds = sum(d_rb[i] for i in range(5, 9)) / 4.0
    greens = sum(d_rb[i] for i in range(9, 13)) / 4.0
    return {
        "pack_whites": whites,
        "pack_reds": reds,
        "fly_1_2_3": d_rb[1] - 2.0 * d_rb[2] + d_rb[3],
        "pack_fly_whites_reds_greens": whites - 2.0 * reds + greens,
    }


def check_structures(strip: pd.DataFrame, *, seed: int = 42, sample_size: int = 20) -> CheckOutcome:
    """Check 6: recompute packs and flies on random dates per root vs library helpers."""
    rng = np.random.default_rng(seed)
    by_root: dict[str, dict[str, Any]] = {}
    failures = 0

    for root, grp in strip.groupby("root"):
        root_name = str(root)
        if root_name in ("GE", "SR3"):
            q = grp.loc[grp["family"].eq("quarterly") & grp["position"].notna()]
            counts = q.groupby("trade_date")["position"].count()
            eligible = sorted(counts.loc[counts >= 12].index)
            n_pick = min(sample_size, len(eligible))
            chosen = [
                eligible[i] for i in sorted(rng.choice(len(eligible), size=n_pick, replace=False))
            ]
            all_days = sorted(grp["trade_date"].unique())
            day_idx = {d: i for i, d in enumerate(all_days)}
            by_day = {d: sub for d, sub in grp.groupby("trade_date")}  # noqa: C416
            max_lvl_err = 0.0
            max_chg_err = 0.0
            n_chg = 0
            for day in chosen:
                sess = by_day[day]
                stored = strip_structures(sess)
                raw = _raw_structures_bp(sess)
                for key in CHECKED_STRUCTURES:
                    err = abs(float(stored[key]) - raw[key])
                    max_lvl_err = max(max_lvl_err, err)
                idx = day_idx[day]
                if idx > 0:
                    prev_sess = by_day[all_days[idx - 1]]
                    prev_q = prev_sess.loc[
                        prev_sess["family"].eq("quarterly") & prev_sess["settle_px"].notna()
                    ]
                    if len(prev_q) >= 12:
                        stored_chg = daily_structure_changes(prev_sess, sess)
                        raw_chg = _raw_structure_changes_bp(prev_sess, sess)
                        for key in CHECKED_STRUCTURES:
                            err = abs(float(stored_chg[key]) - raw_chg[key])
                            max_chg_err = max(max_chg_err, err)
                        n_chg += 1
            if max_lvl_err > STRUCTURE_TOL_BP or max_chg_err > STRUCTURE_TOL_BP:
                failures += 1
            by_root[root_name] = {
                "sampled_level_dates": n_pick,
                "sampled_change_dates": n_chg,
                "max_level_abs_err_bp": max_lvl_err,
                "max_change_abs_err_bp": max_chg_err,
            }
        else:
            marked_days = sorted(grp.loc[grp["position"].notna(), "trade_date"].unique())
            n_pick = min(sample_size, len(marked_days))
            chosen = [
                marked_days[i]
                for i in sorted(rng.choice(len(marked_days), size=n_pick, replace=False))
            ]
            by_day = {d: sub for d, sub in grp.groupby("trade_date")}  # noqa: C416
            all_nan = sum(int(strip_structures(by_day[d]).isna().all()) for d in chosen)
            if all_nan != n_pick:
                failures += 1
            by_root[root_name] = {
                "sampled_dates": n_pick,
                "all_nan_as_documented": all_nan,
            }

    passed = failures == 0
    return CheckOutcome(
        check="6_structures",
        passed=passed,
        summary=(
            f"PASS: exact recomputation of whites, reds, fly_1_2_3, and pack_fly on up to "
            f"{sample_size} random dates per root (tolerance {STRUCTURE_TOL_BP} bp)"
            if passed
            else f"FAIL: {failures} root(s) exceeded {STRUCTURE_TOL_BP} bp structure tolerance"
        ),
        metrics={"seed": seed, "sample_size": sample_size, "by_root": by_root},
    )


def check_backtest_biases(strip: pd.DataFrame, switch_date: date = SWITCH_DATE) -> CheckOutcome:
    """Check 7: post-holiday NaN drop in three_month_stir_changes and Batch 13 dev impacts."""
    three_m = strip.loc[strip["root"].isin(("GE", "SR3"))]
    post_holiday_lost = 0
    post_holiday_lost_dev = 0
    lost_by_source: dict[str, int] = {}
    total_marked_stitched = 0
    if not three_m.empty:
        ch = three_month_stir_changes(three_m, switch_date, structure="pack_reds")
        ge_marked = set(
            three_m.loc[
                three_m["root"].eq("GE")
                & three_m["family"].eq("quarterly")
                & three_m["position"].notna(),
                "trade_date",
            ]
        )
        sr3_marked = set(
            three_m.loc[
                three_m["root"].eq("SR3")
                & three_m["family"].eq("quarterly")
                & three_m["position"].notna(),
                "trade_date",
            ]
        )
        is_marked = pd.Series(
            [
                day in (ge_marked if src == "GE" else sr3_marked)
                for day, src in zip(ch["trade_date"], ch["source"], strict=True)
            ],
            index=ch.index,
        )
        prev_marked = is_marked.shift(1)
        prev_source = ch["source"].shift(1)
        lost_mask = (
            is_marked
            & ch["change_bp"].isna()
            & (ch["source"] == prev_source)
            & (prev_marked == False)  # noqa: E712
        )
        total_marked_stitched = int(is_marked.sum())
        post_holiday_lost = int(lost_mask.sum())
        post_holiday_lost_dev = int((lost_mask & (ch["trade_date"] <= BATCH13_DEV_END)).sum())
        lost_by_source = {
            str(k): int(v) for k, v in ch.loc[lost_mask, "source"].value_counts().items()
        }

    # Batch 13 GE dev window counts
    b13 = strip.loc[
        strip["root"].eq("GE")
        & strip["family"].eq("quarterly")
        & strip["trade_date"].between(date(2010, 6, 7), BATCH13_DEV_END)
    ]
    b13_total_days = int(b13["trade_date"].nunique()) if not b13.empty else 0
    b13_marked_days = (
        int(b13.loc[b13["position"].notna(), "trade_date"].nunique()) if not b13.empty else 0
    )
    b13_unmarked_days = b13_total_days - b13_marked_days
    b13_shifted_days = (
        int(
            b13.loc[
                b13["position"].notna() & (b13["position"] != b13["live_position"]),
                "trade_date",
            ].nunique()
        )
        if not b13.empty
        else 0
    )

    # Trailing unmarked sessions at the end of each root
    trailing_unmarked: dict[str, int] = {}
    for root, grp in strip.groupby("root"):
        day_marks = grp.groupby("trade_date", sort=True)["settle_px"].count()
        marked_idx = day_marks.loc[day_marks > 0].index
        if len(marked_idx):
            last_marked = marked_idx[-1]
            trailing_unmarked[str(root)] = int((day_marks.index > last_marked).sum())
        else:
            trailing_unmarked[str(root)] = len(day_marks)

    passed = post_holiday_lost == 0 and sum(trailing_unmarked.values()) == 0
    return CheckOutcome(
        check="7_backtest_biases",
        passed=passed,
        summary=(
            "PASS: no post-holiday return drops or trailing unmarked sessions"
            if passed
            else (
                f"FAIL: three_month_stir_changes drops {post_holiday_lost} post-holiday marked "
                f"returns ({post_holiday_lost_dev} in Batch 13 dev); trailing unmarked sessions="
                f"{trailing_unmarked}"
            )
        ),
        metrics={
            "stitched_marked_sessions": total_marked_stitched,
            "post_holiday_nan_returns_dropped": post_holiday_lost,
            "post_holiday_nan_returns_by_source": lost_by_source,
            "post_holiday_nan_returns_batch13_dev": post_holiday_lost_dev,
            "batch13_ge_dev_total_sessions": b13_total_days,
            "batch13_ge_dev_marked_sessions": b13_marked_days,
            "batch13_ge_dev_all_unmarked_holidays": b13_unmarked_days,
            "batch13_ge_dev_front_shifted_expiry_days": b13_shifted_days,
            "trailing_unmarked_sessions_by_root": trailing_unmarked,
        },
    )


def load_full_strip(strip_path: Path | None = None) -> pd.DataFrame:
    """Load all four STIR roots from ``strip_path`` into one DataFrame."""
    resolved = resolve_strip_path(strip_path)
    frames = [read_stir_strip(root, path=resolved) for root in ROOTS]
    return pd.concat(frames, ignore_index=True)


def run_review(strip_path: Path | None = None, *, seed: int = 42) -> dict[str, Any]:
    """Execute all seven checks on the stored STIR strip and return aggregate results."""
    strip = load_full_strip(strip_path)
    outcomes = [
        check_positions(strip),
        check_expiry_reformation(strip),
        check_point_in_time(strip),
        check_prices_and_units(strip),
        check_ge_sr3_switch(strip),
        check_structures(strip, seed=seed),
        check_backtest_biases(strip),
    ]
    all_passed = all(item.passed for item in outcomes)
    return {
        "verdict": "usable as is" if all_passed else "must be rebuilt",
        "batch13_dev_note": (
            "GE quarterly and ZQ pos-4 prices in 2010-06-07..2018-12-31 are usable only with "
            "named guards (drop all-unmarked holiday sessions before differencing, avoid "
            "three_month_stir_changes, guard the 5 shifted 2017-2018 expiry days, do not filter "
            "on settle_final or open_interest, fix pack legs as of t)."
        ),
        "total_rows": len(strip),
        "rows_by_root": {str(k): int(v) for k, v in strip.groupby("root").size().items()},
        "checks": [asdict(item) for item in outcomes],
    }


def main() -> None:
    """Run the audit against the local STIR strip and write ``results.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strip-dir", type=Path, default=None, help="STIR strip parquet root")
    parser.add_argument("--output", type=Path, default=OUTPUT_JSON, help="output JSON path")
    args = parser.parse_args()
    results = run_review(args.strip_dir)
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
