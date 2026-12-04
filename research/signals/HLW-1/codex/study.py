"""Reproduce the frozen HLW-1 development and validation study from the CARRY-1 extract."""

import hashlib
import importlib.util
import json
import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import hlw1
from ustalpha.units import spec

type Floats = NDArray[np.float64]
type Rows = NDArray[np.intp]
type Flags = NDArray[np.bool_]

NY = ZoneInfo("America/New_York")
DV01_USD = 1_000 * desk_cost.DECISION_K
COST_ID = "desk-v1"
RUN_ID = "codex-r1-20261204"
FIRST_MONTH = "2010-12"
MAIN_LOOKBACK = 126
IMPULSE_LOOKBACK = 252
IMPULSE_HOLD = 20
IMPULSE_QUANTILE = 0.90
PRICE_COLUMNS = ("open", "high", "low", "close")
DURATIONS = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3}
H1 = "HLW-1/H1/base"
BENCHMARK = "HLW-1/B/static-flattener"
SECONDARIES = (
    ("HLW-1/S1/lookback21", "sign21", "ZN"),
    ("HLW-1/S2/lookback63", "sign63", "ZN"),
    ("HLW-1/S3/lookback252", "sign252", "ZN"),
    ("HLW-1/S4/zf", "sign126", "ZF"),
    ("HLW-1/S5/scaled", "scaled", "ZN"),
    ("HLW-1/S6/impulse", "impulse", "ZN"),
    ("HLW-1/S7/gsw1y", "gsw", "ZN"),
)
N_TRIALS = 1 + len(SECONDARIES)


class Inference(Protocol):
    """Statistics implemented and tested by the quant-alpha-research skill."""

    def nw_t_mean(self, x: Floats, lags: int) -> float:
        """Compute Bartlett Newey-West t for the mean."""

    def nw_slope(self, y: Floats, x: Floats, lags: int) -> tuple[float, float]:
        """Compute OLS slope and Bartlett Newey-West t."""

    def dsr(self, r: Floats, n_trials: int) -> dict[str, float]:
        """Compute the deflated Sharpe using the sampling-null trial dispersion."""

    def adjust_pvalues(self, p: list[float], method: str) -> list[float]:
        """Adjust a family of p-values."""


class Trial(TypedDict):
    """One row per candidate and scored window."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    nw_t: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Decision dates and expected New York 15:00 marks, indexed in UTC."""

    sessions: pd.DatetimeIndex
    marks: pd.DatetimeIndex
    early_closes: pd.DatetimeIndex
    stray_sessions: pd.DatetimeIndex
    monthly: pd.DatetimeIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkRows:
    """Raw bar row of each leg's closing, opening and prior same-contract mark."""

    close: Rows
    opening: Rows
    prior: Rows
    rolls: Flags


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """P&L return in yield bp and mark-specific half-round-trip stress in yield bp."""

    daily_bp: pd.Series
    close_stress_bp: pd.Series
    open_stress_bp: pd.Series
    rolls: pd.Series
    audit: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class ImpulseOrder:
    """Session offsets of an eligible signal and its planned trade."""

    decision: int
    entry: int
    exit: int
    weight: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Score:
    """Scored holds plus an explicit record of calendar or execution exclusions."""

    pnl: pd.DataFrame
    exclusions: list[dict[str, str]]


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyInputs:
    """The audited input tapes and frozen decision windows."""

    calendar: Calendar
    development: tuple[str, str]
    validation: tuple[str, str]
    decision_clock: pd.DatetimeIndex
    features: pd.DataFrame
    legs: dict[str, Leg]
    costs: dict[str, float]
    gsw_audit: dict[str, int]
    fomc_sessions: int

    def monthly(self, target: pd.Series, root: str = "ZN", *, full: bool = True) -> Score:
        """Score the chosen monthly target at the registered risk and cost."""
        clock = self.decision_clock
        active = clock[clock.tz_convert(NY).strftime("%Y-%m") >= FIRST_MONTH]
        if not full:
            clock = clock[: int(_date_window(clock, self.development).sum()) + 1]
            active = active[_date_window(active, self.development)]
        return _monthly_score(
            target.reindex(active),
            clock,
            self.legs["ZT"],
            self.legs[root],
            (self.costs["ZT"], self.costs[root]),
            liquidate=full,
        )


def _statistics() -> Inference:
    path = REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"
    module_spec = importlib.util.spec_from_file_location("hlw1_qar", path)
    if module_spec is None or module_spec.loader is None:
        msg = "quant-alpha-research inference module is unavailable"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return cast(Inference, module)


def _calendar(sessions: pd.DataFrame) -> Calendar:
    local_day = pd.DatetimeIndex(pd.to_datetime(sessions["session_date"], format="ISO8601"))
    marks = (local_day + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")
    if marks.empty or marks.hasnans or marks.has_duplicates or not marks.is_monotonic_increasing:
        msg = "extract sessions must be present, sorted, and unique"
        raise ValueError(msg)
    weekday = local_day.day_of_week < 5
    early = sessions["last_bar_ny"].dt.hour.to_numpy() < 14
    trading_sessions = marks[weekday]
    month_key = trading_sessions.tz_convert(NY).strftime("%Y-%m")
    within_month = pd.Series(month_key).groupby(month_key).cumcount()
    monthly = trading_sessions[within_month.eq(9).to_numpy(dtype=bool)]
    assert len(monthly) == month_key.nunique(), "a calendar month has fewer than ten sessions"
    return Calendar(
        sessions=trading_sessions,
        marks=marks[weekday & ~early],
        early_closes=marks[weekday & early],
        stray_sessions=marks[~weekday],
        monthly=monthly,
    )


def _dates(index: pd.DatetimeIndex) -> list[str]:
    return index.tz_convert(NY).strftime("%Y-%m-%d").tolist()


def _find_rows(table: pd.DataFrame, symbols: pd.Series) -> Rows:
    columns = table.columns.get_indexer(pd.Index(symbols))
    # Fill before casting. A direct float-to-integer conversion can turn NaN into row zero.
    row_numbers = table.fillna(-1).to_numpy(dtype=np.intp)
    return np.where(columns >= 0, row_numbers[np.arange(len(table)), columns], -1)


def _select_bars(bars: pd.DataFrame, calendar: Calendar) -> tuple[MarkRows, dict[str, Any]]:
    local_ts = bars["ts"].dt.tz_convert(NY)
    possible = bars.loc[local_ts.dt.hour.eq(14), ["ts", "session_date", "symbol", "is_front"]]
    same_date = possible["ts"].dt.tz_convert(NY).dt.date.eq(possible["session_date"])
    possible = possible.loc[same_date]
    if possible.empty or possible.duplicated(["ts", "symbol"]).any():
        msg = "missing or duplicated dated-contract bars in the 15:00 mark window"
        raise ValueError(msg)
    if possible["ts"].dt.floor("min").ne(possible["ts"]).any():
        msg = "mark candidates must be stamped at one-minute interval starts"
        raise ValueError(msg)
    selected = possible.drop_duplicates(["session_date", "symbol"], keep="last")
    # The mark selector intentionally depends only on keys and time, never on price values.
    table = (
        selected.assign(row=selected.index.to_numpy(dtype=np.intp))
        .pivot_table(index="session_date", columns="symbol", values="row", aggfunc="first")
        .reindex(calendar.marks.tz_convert(NY).date)
        .set_axis(calendar.marks)
    )
    fronts = bars.loc[bars["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if fronts["session_date"].duplicated().any():
        msg = "the extract has multiple front contracts in a session"
        raise ValueError(msg)
    front_by_day = fronts.set_index("session_date")["symbol"]
    full_front = front_by_day.reindex(calendar.sessions.tz_convert(NY).date)
    full_front.index = calendar.sessions
    assert full_front.iloc[1:].notna().all(), "a session lacks front-contract metadata"
    front = full_front.reindex(calendar.marks)
    opening = front.shift(-1).fillna(front)
    close_rows = _find_rows(table, front)
    opening_rows = _find_rows(table, opening)
    # At the mark ending the interval we know the front for that session. Its denominator
    # is the mark of that very contract on the preceding 15:00 session, including roll-ins.
    prior_rows = np.concatenate((np.array([-1], dtype=np.intp), opening_rows[:-1]))
    for chosen, expected in ((close_rows, front), (opening_rows, opening)):
        present = chosen >= 0
        matched = bars.iloc[chosen[present]]
        np.testing.assert_array_equal(
            matched["session_date"], calendar.marks[present].tz_convert(NY).date
        )
        np.testing.assert_array_equal(matched["symbol"], expected.iloc[present])
    rolls = (front.notna() & front.ne(opening)).to_numpy(dtype=bool)
    missing = close_rows < 0
    fallback_rows = close_rows[~missing]
    fallback = bars["ts"].iloc[fallback_rows].dt.minute.to_numpy() != 59
    nominal_rolls = full_front.loc[
        full_front.notna() & full_front.shift(-1).notna() & full_front.ne(full_front.shift(-1))
    ]
    effective_rolls = calendar.marks[rolls]
    assert len(nominal_rolls) == len(effective_rolls), "roll switches were lost on the mark grid"
    moved = [
        {
            "registered_roll_date": _dates(pd.DatetimeIndex([old]))[0],
            "last_scheduled_mark_date": _dates(pd.DatetimeIndex([new]))[0],
        }
        for old, new in zip(nominal_rolls.index, effective_rolls, strict=True)
        if old != new
    ]
    audit = {
        "missing_front_mark_dates": _dates(calendar.marks[missing]),
        "fallback_front_mark_dates": _dates(calendar.marks[~missing][fallback]),
        "dated_contract_switches": len(effective_rolls),
        "rolls_moved_for_early_close": moved,
        "unpriceable_roll_dates": _dates(calendar.marks[rolls & (missing | (opening_rows < 0))]),
        "unavailable_same_contract_return_dates": _dates(
            calendar.marks[missing | (prior_rows < 0)]
        ),
    }
    return MarkRows(close=close_rows, opening=opening_rows, prior=prior_rows, rolls=rolls), audit


def _gather(closes: Floats, rows: Rows) -> Floats:
    return np.where(rows >= 0, closes[rows], np.nan)


def _daily_returns(closes: Floats, rows: MarkRows, duration: float) -> Floats:
    return (_gather(closes, rows.close) / _gather(closes, rows.prior) - 1) * (1e4 / duration)


def _positions(features: pd.DataFrame, monthly: pd.DatetimeIndex) -> pd.DataFrame:
    """Futures features and target weights from all completed 15:00 marks through t."""
    short_bp = features["zt_bp"]
    changes = {f"change{n}_bp": -short_bp.rolling(n).sum() for n in (21, 63, MAIN_LOOKBACK, 252)}
    directions = {
        f"sign{n}": np.sign(changes[f"change{n}_bp"]).fillna(0.0)
        for n in (21, 63, MAIN_LOOKBACK, 252)
    }
    # Mask real gaps after excluding FOMC contributions from the same trailing clock slots.
    ex_fomc_bp = (
        -short_bp.mask(features["fomc"] & short_bp.notna(), 0.0).rolling(MAIN_LOOKBACK).sum()
    )
    month_grid = pd.DatetimeIndex(short_bp.index).intersection(monthly)
    monthly_bp = changes["change126_bp"].reindex(month_grid)
    earlier_sd_bp = monthly_bp.expanding(min_periods=2).std().shift(1)
    zscore = monthly_bp.div(earlier_sd_bp.where(earlier_sd_bp.gt(0)))
    impulse_bp = -short_bp.rolling(2).sum()
    threshold_bp = impulse_bp.abs().shift(1).rolling(IMPULSE_LOOKBACK).quantile(IMPULSE_QUANTILE)
    trigger = np.sign(impulse_bp).where(impulse_bp.abs().gt(threshold_bp), 0.0)
    return pd.DataFrame(
        {
            **changes,
            **directions,
            "ex_fomc_change_bp": ex_fomc_bp,
            "ex_fomc": np.sign(ex_fomc_bp).fillna(0.0),
            "zscore": zscore.reindex(short_bp.index),
            "scaled": zscore.clip(-1, 1).reindex(short_bp.index).fillna(0.0),
            "impulse_change_bp": impulse_bp,
            "impulse_threshold_bp": threshold_bp,
            "impulse": trigger,
        }
    )


def _audit_prices(
    raw: Floats,
    bar_starts: pd.DatetimeIndex,
    rows: MarkRows,
    marks: pd.DatetimeIndex,
    *,
    cuts: pd.DatetimeIndex,
    root: str,
    features: pd.DataFrame,
    monthly: pd.DatetimeIndex,
) -> dict[str, int]:
    duration = DURATIONS[root]
    reference = _daily_returns(raw[:, -1], rows, duration)
    if root == "ZT":
        base_features = features.assign(zt_bp=reference)
        base = _positions(base_features, monthly)
        assert_causal(lambda frame: _positions(frame, monthly), base_features, cut_points=12)
        executable = (
            features["zn_marks"].to_numpy(dtype=bool) & (rows.close >= 0) & (rows.opening >= 0)
        )
        dev = features["development"].to_numpy(dtype=bool)
        baseline_impulses = _impulse_path(
            base["impulse"].to_numpy(dtype=np.float64)[dev], executable
        )[0]
    # Reuse one corrupted tape. Each successive cutoff restores only the rows that have
    # just become available, so EVERY future OHLC is wrong on EVERY replay.
    rng = np.random.default_rng(41)
    working = raw * rng.uniform(1.2, 3.0, size=(len(raw), 1))
    last_bar = 0
    corrupted_bars = 0
    for cut in cuts:
        bar_stop = int(bar_starts.searchsorted(cut, side="left"))
        mark_stop = int(marks.searchsorted(cut, side="right"))
        working[last_bar:bar_stop] = raw[last_bar:bar_stop]
        last_bar = bar_stop
        corrupted_bars += len(raw) - bar_stop
        daily_bp = _daily_returns(working[:, -1], rows, duration)
        np.testing.assert_array_equal(reference[:mark_stop], daily_bp[:mark_stop])
        if root == "ZT":
            replay = _positions(features.assign(zt_bp=daily_bp), monthly)
            pd.testing.assert_frame_equal(
                base.iloc[:mark_stop], replay.iloc[:mark_stop], check_exact=True
            )
            impulse_positions, _, _ = _impulse_path(
                replay["impulse"].to_numpy(dtype=np.float64)[dev], executable
            )
            np.testing.assert_array_equal(
                baseline_impulses[:mark_stop], impulse_positions[:mark_stop]
            )
    return {"cutoffs": len(cuts), "bar_corruptions": corrupted_bars}


def _load_leg(
    root: str,
    calendar: Calendar,
    counts: dict[str, int],
    holdout: pd.Timestamp,
    *,
    cuts: pd.DatetimeIndex,
    features: pd.DataFrame,
    monthly: pd.DatetimeIndex,
) -> Leg:
    bars = hlw1.bars_1m(root).reset_index(drop=True)
    starts = pd.DatetimeIndex(bars["ts"])
    if (
        len(bars) != counts[f"bars_1m/{root}"]
        or starts.hasnans
        or str(starts.tz) != "UTC"
        or not starts.is_monotonic_increasing
        or starts[-1] >= holdout
    ):
        msg = f"{root} bars violate the manifest, UTC ordering, or the sealed holdout boundary"
        raise ValueError(msg)
    raw = bars.loc[:, list(PRICE_COLUMNS)].to_numpy(dtype=np.float64)
    if not np.isfinite(raw).all() or (raw <= 0).any():
        msg = f"{root} has nonfinite or nonpositive prices"
        raise ValueError(msg)
    rows, audit = _select_bars(bars, calendar)
    audit.update(
        {
            "rows": len(bars),
            "causality": _audit_prices(
                raw,
                starts,
                rows,
                calendar.marks,
                cuts=cuts,
                root=root,
                features=features,
                monthly=monthly,
            ),
        }
    )
    contract = spec(root)
    closes = raw[:, -1]
    duration = DURATIONS[root]
    half_stress_factor = (contract.tick_usd + 2.50) / (2 * duration * contract.point_usd * 1e-4)
    return Leg(
        daily_bp=pd.Series(_daily_returns(closes, rows, duration), index=calendar.marks),
        close_stress_bp=pd.Series(
            half_stress_factor / _gather(closes, rows.close), index=calendar.marks
        ),
        open_stress_bp=pd.Series(
            half_stress_factor / _gather(closes, rows.opening), index=calendar.marks
        ),
        rolls=pd.Series(rows.rolls, index=calendar.marks),
        audit=audit,
    )


def _gsw_change(curve: pd.DataFrame, marks: pd.DatetimeIndex) -> pd.Series:
    usable = pd.DatetimeIndex(curve["available_at"])
    one_year_pct = zero_yield(curve, 1.0).set_axis(usable).dropna()
    asof_pct = one_year_pct.reindex(marks, method="ffill")
    return (asof_pct - asof_pct.shift(MAIN_LOOKBACK)).mul(100.0)


def _gsw_with_audit(
    calendar: Calendar, cutoffs: pd.DatetimeIndex, holdout: pd.Timestamp, expected_rows: int
) -> tuple[pd.Series, dict[str, int]]:
    curve = hlw1.gsw().sort_values("available_at", ignore_index=True)
    available = pd.DatetimeIndex(curve["available_at"])
    if (
        len(curve) != expected_rows
        or str(available.tz) != "UTC"
        or available.hasnans
        or available.has_duplicates
        or available[-1] >= holdout
    ):
        msg = "GSW rows violate the manifest, availability clock, or the sealed holdout boundary"
        raise ValueError(msg)
    expected_bp = _gsw_change(curve, calendar.marks)
    numeric = curve.select_dtypes("number").columns
    true = curve.loc[:, numeric].to_numpy(dtype=np.float64)
    working = np.random.default_rng(42).uniform(0.5, 20, size=true.shape)
    last = 0
    corruptions = 0
    for cut in cutoffs:
        stop = int(available.searchsorted(cut, side="right"))
        working[last:stop] = true[last:stop]
        last = stop
        corruptions += len(curve) - stop
        replay = _gsw_change(
            curve.assign(**dict(zip(numeric, working.T, strict=True))), calendar.marks
        )
        pd.testing.assert_series_equal(expected_bp.loc[:cut], replay.loc[:cut])
        pd.testing.assert_series_equal(
            np.sign(expected_bp.loc[:cut]).fillna(0), np.sign(replay.loc[:cut]).fillna(0)
        )
    return expected_bp, {
        "cutoffs": len(cutoffs),
        "row_corruptions": corruptions,
        "rows": len(curve),
        "rows_without_fitted_1y": int(zero_yield(curve, 1.0).isna().sum()),
    }


def _date_window(index: pd.DatetimeIndex, window: tuple[str, str]) -> Flags:
    dates = index.tz_convert(NY).strftime("%Y-%m-%d")
    return np.asarray((dates >= window[0]) & (dates <= window[1]), dtype=bool)


def _placeable(short: Leg, long: Leg) -> pd.Series:
    return (
        short.close_stress_bp.notna()
        & short.open_stress_bp.notna()
        & long.close_stress_bp.notna()
        & long.open_stress_bp.notna()
    )


def _orders(weight: pd.Series, leg: Leg, order_bp: float) -> tuple[pd.Series, pd.Series]:
    last = weight.shift(1, fill_value=0.0)
    change = (weight - last).abs()
    # A coincident switch and resize closes the old contract and opens only the new target.
    # On a non-roll date the absolute change counts both halves of a reversal.
    desk_bp = change.where(~leg.rolls, last.abs() + weight.abs()) * order_bp
    old_bp = (last.abs() * leg.close_stress_bp).where(last.ne(0.0), 0.0)
    new_bp = (weight.abs() * leg.open_stress_bp).where(weight.ne(0.0), 0.0)
    stress_bp = (change * leg.close_stress_bp).where(change.ne(0.0), 0.0)
    stress_bp = stress_bp.where(~leg.rolls, old_bp + new_bp)
    return desk_bp.where(stress_bp.notna()), stress_bp


def _ledger(weight: pd.Series, short: Leg, long: Leg, costs: tuple[float, float]) -> pd.DataFrame:
    short_cost_bp, short_stress_bp = _orders(weight, short, costs[0])
    long_cost_bp, long_stress_bp = _orders(weight, long, costs[1])
    curve_bp = long.daily_bp - short.daily_bp
    return pd.DataFrame(
        {
            "gross_bp": weight.shift(1, fill_value=0.0).mul(curve_bp),
            "desk_bp": short_cost_bp + long_cost_bp,
            "stress_bp": short_stress_bp + long_stress_bp,
            "curve_bp": curve_bp,
            "long_yield_change_bp": -long.daily_bp,
        }
    )


def _record(
    ledger: pd.DataFrame,
    index: pd.DatetimeIndex,
    decision: pd.Timestamp,
    entry: pd.Timestamp,
    exit_at: pd.Timestamp,
    *,
    weight: float,
    reversal: bool,
    terminal: bool,
) -> dict[str, Any] | None:
    begin = int(index.searchsorted(entry))
    end = int(index.searchsorted(exit_at))
    rets = ledger.iloc[begin + 1 : end + 1]
    orders = ledger.iloc[begin : end + int(terminal)]
    if rets.empty or rets["curve_bp"].isna().any() or orders["stress_bp"].isna().any():
        return None
    gross_bp = float(rets["gross_bp"].sum())
    curve_bp = float(rets["curve_bp"].sum())
    np.testing.assert_allclose(gross_bp, weight * curve_bp, atol=1e-12, rtol=1e-12)
    return {
        "decision": decision,
        "entry": entry,
        "exit": exit_at,
        "sessions": end - begin,
        "weight": weight,
        "reversal": reversal,
        "terminal": terminal,
        "gross_bp": gross_bp,
        "net_bp": gross_bp - float(orders["desk_bp"].sum()),
        "stress_net_bp": gross_bp - float(orders["stress_bp"].sum()),
        "curve_bp": curve_bp,
        "long_yield_change_bp": float(rets["long_yield_change_bp"].sum()),
    }


def _monthly_score(
    target: pd.Series,
    decision_clock: pd.DatetimeIndex,
    short: Leg,
    long: Leg,
    costs: tuple[float, float],
    *,
    liquidate: bool,
) -> Score:
    marks = pd.DatetimeIndex(short.daily_bp.index)
    executable = _placeable(short, long)
    valid_marks = marks[executable.to_numpy(dtype=bool)]
    after_last = valid_marks[valid_marks > decision_clock[-1]]
    terminal = after_last[0] if liquidate and len(after_last) else None
    changes = target.reindex(decision_clock).loc[decision_clock.isin(valid_marks)].dropna()
    last_exit = (
        pd.DatetimeIndex([terminal]) if terminal is not None else pd.DatetimeIndex([], tz="UTC")
    )
    orders = changes.reindex(changes.index.union(last_exit), fill_value=0.0)
    weight = orders.reindex(marks, method="ffill").fillna(0.0)
    prior_weight = weight.shift(1, fill_value=0.0)
    ledger = _ledger(weight, short, long, costs)
    records: list[dict[str, Any]] = []
    exclusions: list[dict[str, str]] = []
    for i, start in enumerate(decision_clock):
        date = start.tz_convert(NY).strftime("%Y-%m-%d")
        final = i == len(decision_clock) - 1
        end = terminal if final else decision_clock[i + 1]
        if date[:7] < FIRST_MONTH:
            exclusions.append({"decision": date, "reason": "before registered first month"})
        elif final and not liquidate:
            # The extra decision is the endpoint of the December development hold.
            assert pd.isna(target.reindex(decision_clock).iloc[-1])
        elif start not in valid_marks or end not in valid_marks:
            reason = (
                "missing decision mark"
                if start not in valid_marks
                else "missing next decision mark"
            )
            exclusions.append({"decision": date, "reason": reason})
        else:
            assert end is not None
            hold_weight = cast(float, weight.loc[start])
            record = _record(
                ledger,
                marks,
                start,
                start,
                end,
                weight=hold_weight,
                reversal=cast(float, prior_weight.loc[start]) * hold_weight < 0,
                terminal=final,
            )
            if record is None:
                exclusions.append(
                    {"decision": date, "reason": "incomplete same-contract P&L or roll mark"}
                )
            else:
                records.append(record)
    pnl = pd.DataFrame.from_records(records).set_index("decision")
    assert len(pnl) + len(exclusions) == len(decision_clock) - int(not liquidate)
    return Score(pnl=pnl, exclusions=exclusions)


def _impulse_path(trigger: Floats, executable: Flags) -> tuple[Floats, list[ImpulseOrder], Rows]:
    positions = np.zeros(len(executable))
    available = np.flatnonzero(executable)
    free_at = 0
    orders: list[ImpulseOrder] = []
    missed: list[int] = []
    for decision in np.flatnonzero(trigger):
        if decision < free_at:
            continue
        entry = int(decision) + 1
        if entry >= len(executable) or not executable[entry]:
            missed.append(int(decision))
            continue
        # Entry depends only on that day's mark. A missing future exit can delay liquidation,
        # but it never cancels an earlier fill or releases a new position before the old one exits.
        next_exit = int(available.searchsorted(entry + IMPULSE_HOLD))
        free_at = int(available[next_exit]) if next_exit < len(available) else len(executable)
        weight = float(trigger[decision])
        positions[entry:free_at] = weight
        orders.append(
            ImpulseOrder(decision=int(decision), entry=entry, exit=free_at, weight=weight)
        )
    return positions, orders, np.array(missed, dtype=np.intp)


def _impulse_score(
    trigger: pd.Series, short: Leg, long: Leg, costs: tuple[float, float], *, dev_end: str
) -> Score:
    marks = pd.DatetimeIndex(trigger.index)
    end = int(marks.tz_convert(NY).strftime("%Y-%m-%d").searchsorted(dev_end, side="right"))
    executable = _placeable(short, long).to_numpy(dtype=bool)
    positions, orders, missed = _impulse_path(
        trigger.iloc[:end].to_numpy(dtype=np.float64), executable
    )
    exclusions = [
        {"decision": d, "reason": "missing impulse entry mark"} for d in _dates(marks[missed])
    ]
    ledger = _ledger(pd.Series(positions, index=marks), short, long, costs)
    recorded = [
        _record(
            ledger,
            marks,
            marks[o.decision],
            marks[o.entry],
            marks[o.exit],
            weight=o.weight,
            reversal=False,
            terminal=True,
        )
        if o.exit - o.entry == IMPULSE_HOLD and o.exit < len(marks)
        else None
        for o in orders
    ]
    for order, record in zip(orders, recorded, strict=True):
        if record is None:
            date = marks[order.decision].tz_convert(NY).strftime("%Y-%m-%d")
            exclusions.append({"decision": date, "reason": "incomplete impulse same-contract P&L"})
    pnl = pd.DataFrame.from_records([r for r in recorded if r is not None]).set_index("decision")
    assert len(pnl) + len(exclusions) == len(orders) + len(missed)
    return Score(pnl=pnl, exclusions=exclusions)


def _nw_lags(n: int) -> int:
    bandwidth = 4.0 * math.pow(n / 100, 2 / 9)
    return max(math.floor(bandwidth), 2)


def _number(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _metrics(series: pd.Series, stats: Inference, periods_per_year: float) -> dict[str, Any]:
    values = series.to_numpy(dtype=np.float64)
    assert len(values), "empty sample"
    assert np.isfinite(values).all(), "nonfinite outcomes"
    mean_bp = float(values.mean())
    sd_bp = float(values.std(ddof=1)) if len(values) > 1 else math.nan
    nw_t = stats.nw_t_mean(values, _nw_lags(len(values)))
    return {
        "mean_bp": mean_bp,
        "sd_bp": _number(sd_bp),
        "nw_t": _number(nw_t),
        "nw_lag": _nw_lags(len(values)),
        "sharpe_annual": (mean_bp / sd_bp * math.sqrt(periods_per_year) if sd_bp > 0 else None),
        "hit_rate": float(np.mean(values > 0)),
        "mean_usd": DV01_USD * mean_bp,
    }


def _concentration(series: pd.Series, stats: Inference) -> dict[str, Any]:
    dates = _dates(pd.DatetimeIndex(series.index))
    values = series.to_numpy(dtype=np.float64)
    years = pd.DatetimeIndex(series.index).tz_convert(NY).year.to_numpy()
    leave_year_out = {
        str(year): _number(
            stats.nw_t_mean(values[years != year], _nw_lags(int((years != year).sum())))
        )
        for year in np.unique(years)
    }
    finite = [v for v in leave_year_out.values() if v is not None]

    def extreme(i: int) -> dict[str, str | float | None]:
        held_out = values[np.arange(len(values)) != i]
        return {
            "decision": dates[i],
            "bp": float(values[i]),
            "mean_without_bp": float(held_out.mean()) if len(held_out) else None,
        }

    return {
        "best": extreme(int(values.argmax())),
        "worst": extreme(int(values.argmin())),
        "leave_one_year_out_nw_t": leave_year_out,
        "leave_one_year_out_nw_t_range": [min(finite), max(finite)] if finite else None,
    }


def _summary(
    pnl: pd.DataFrame, stats: Inference, *, per_trade: bool, periods_per_year: float
) -> dict[str, Any]:
    n = len(pnl)
    flattener = int(pnl["weight"].gt(0).sum())
    steepener = int(pnl["weight"].lt(0).sum())
    flat = int(pnl["weight"].eq(0).sum())
    assert n == flattener + steepener + flat
    years = pd.DatetimeIndex(pnl.index).tz_convert(NY).year
    by_year = {
        str(year): {
            "n_obs": len(rows),
            "gross_mean_bp": float(rows["gross_bp"].mean()),
            "desk_net": _metrics(rows["net_bp"], stats, periods_per_year),
            "stress_net_mean_bp": float(rows["stress_net_bp"].mean()),
            "flattener": int(rows["weight"].gt(0).sum()),
            "steepener": int(rows["weight"].lt(0).sum()),
            "flat": int(rows["weight"].eq(0).sum()),
        }
        for year, rows in pnl.groupby(years)
    }
    gross = _metrics(pnl["gross_bp"], stats, periods_per_year)
    net = _metrics(pnl["net_bp"], stats, periods_per_year)
    stress = _metrics(pnl["stress_net_bp"], stats, periods_per_year)
    for model, column in ((gross, "gross_bp"), (net, "net_bp"), (stress, "stress_net_bp")):
        model["usd_per_trading_day"] = float(pnl[column].sum() * DV01_USD / pnl["sessions"].sum())
        model["concentration"] = _concentration(pnl[column], stats)
    return {
        "trades" if per_trade else "months": n,
        "flattener": flattener,
        "steepener": steepener,
        "flat": flat,
        "flattener_share": flattener / n,
        "reversals": int(pnl["reversal"].sum()),
        "trading_days": int(pnl["sessions"].sum()),
        "gross": gross,
        "desk_net": net,
        "stress": stress,
        "by_year": by_year,
    }


def _score_window(score: Score, window: tuple[str, str], stats: Inference) -> dict[str, Any]:
    index = pd.DatetimeIndex(score.pnl.index)
    pnl = score.pnl.loc[_date_window(index, window)]
    exclusions = [row for row in score.exclusions if window[0] <= row["decision"] <= window[1]]
    summary = _summary(pnl, stats, per_trade=False, periods_per_year=12)
    summary["exclusions"] = exclusions
    summary["scheduled_months"] = len(pnl) + len(exclusions)
    assert summary["scheduled_months"] == (
        summary["flattener"] + summary["steepener"] + summary["flat"] + len(exclusions)
    )
    return summary


def _pair(pnl: pd.DataFrame, benchmark: pd.DataFrame, stats: Inference) -> dict[str, Any]:
    pd.testing.assert_index_equal(pnl.index, benchmark.index)
    pd.testing.assert_series_equal(pnl["curve_bp"], benchmark["curve_bp"])
    difference = pnl["net_bp"] - benchmark["net_bp"]
    return {
        **_metrics(difference, stats, 12),
        "months": len(difference),
        "concentration": _concentration(difference, stats),
        "by_year_mean_bp": {
            str(year): float(series.mean())
            for year, series in difference.groupby(
                pd.DatetimeIndex(difference.index).tz_convert(NY).year
            )
        },
    }


def _explain(
    pnl: pd.DataFrame, benchmark: pd.DataFrame, signal_bp: pd.Series, stats: Inference
) -> dict[str, Any]:
    signal = signal_bp.reindex(pnl.index)
    full = signal.notna() & ~pnl["terminal"]
    y = pnl.loc[full, "curve_bp"].to_numpy(dtype=np.float64)
    x = signal.loc[full].to_numpy(dtype=np.float64)
    lag = _nw_lags(len(y))
    beta, t_stat = stats.nw_slope(y, x, lag)
    return {
        "correlations": {
            "months": len(pnl),
            "desk_net_with_long_yield_change": _number(
                pnl["net_bp"].corr(pnl["long_yield_change_bp"])
            ),
            "desk_net_with_static_flattener_net": _number(pnl["net_bp"].corr(benchmark["net_bp"])),
        },
        "curve_projection": {
            "full_months_with_valid_signal": len(y),
            "unavailable_signal_months": int(signal.isna().sum()),
            "excluded_terminal": int((signal.notna() & pnl["terminal"]).sum()),
            "slope_bp_per_bp": _number(beta),
            "nw_t": _number(t_stat),
            "nw_lag": lag,
        },
    }


def _public_holds(pnl: pd.DataFrame, benchmark: pd.Series | None = None) -> list[dict[str, Any]]:
    cols = [
        "entry",
        "exit",
        "sessions",
        "weight",
        "reversal",
        "terminal",
        "gross_bp",
        "net_bp",
        "stress_net_bp",
    ]
    public = pnl.loc[:, cols].reset_index()
    if benchmark is not None:
        public = public.assign(static_flattener_net_bp=benchmark.to_numpy(dtype=np.float64))
    for column in ("decision", "entry", "exit"):
        public[column] = public[column].dt.tz_convert(NY).dt.strftime("%Y-%m-%d")
    return cast(list[dict[str, Any]], public.to_dict(orient="records"))


def _dsr(values: pd.Series, stats: Inference) -> dict[str, float | int | None]:
    data = values.to_numpy(dtype=np.float64)
    if len(data) < 3 or data.std(ddof=1) == 0:
        return {"probability": None, "distinct_candidates": N_TRIALS}
    dsr = stats.dsr(data, N_TRIALS)
    return {
        "probability": _number(dsr["dsr"]),
        "distinct_candidates": N_TRIALS,
        "null_sharpe_per_observation": _number(dsr["sr0"]),
        "null_dispersion_per_observation": _number(dsr["sr_trials_std"]),
    }


def _trial(candidate: str, sample: str, summary: dict[str, Any], code: str) -> Trial:
    trade = "trades" in summary
    net = summary["desk_net"]
    usable = net["nw_t"] is not None
    return Trial(
        candidate_id=candidate,
        run_id=RUN_ID,
        sample=sample,
        metric="net_bp_per_trade" if trade else "net_bp_per_month",
        value=net["mean_bp"],
        nw_t=net["nw_t"],
        unit="bp",
        n_obs=summary["trades" if trade else "months"],
        cost_id=COST_ID,
        code=code,
        status="ok" if usable else "failed",
        note="Exploratory impulse, one observation per trade."
        if trade
        else (
            "Newey-West t is undefined." if not usable else "Net at the registered cost and risk."
        ),
    )


def _known_answers(stats: Inference) -> None:
    dates = pd.date_range("2021-03-11", periods=8, freq="B")
    close_time = dates.date
    time = (dates + pd.Timedelta(hours=15)).tz_localize(NY)
    time = time.tz_convert("UTC")
    assert list(time.hour[:4]) == [20, 20, 19, 19], "New York close must move in UTC at DST"
    # A roll after mark 1. Both legs have unequal price levels and the 15:00 bar is a decoy.
    bars = pd.DataFrame(
        {
            "ts": time[[0, 1, 1, 1, 2, 3, 4]] - pd.to_timedelta([1, 2, 1, 0, 1, 0, 1], unit="min"),
            "session_date": close_time[[0, 1, 1, 1, 2, 3, 4]],
            "symbol": ["A", "A", "B", "A", "B", "B", "B"],
            "is_front": [True, True, False, True, True, True, True],
        }
    )
    cal = Calendar(
        sessions=time[:5],
        marks=time[:5],
        early_closes=time[:0],
        stray_sessions=time[:0],
        monthly=time[:0],
    )
    rows, _ = _select_bars(bars, cal)
    closes = np.array([100.0, 101.0, 200.0, 999.0, 202.0, 999.0, 203.0])
    np.testing.assert_allclose(
        _daily_returns(closes, rows, 2), [np.nan, 50.0, 50.0, np.nan, np.nan]
    )
    np.testing.assert_array_equal(rows.rolls, [False, True, False, False, False])
    index = pd.date_range("2021-02-01", periods=30, tz="UTC")
    triggers = np.zeros(len(index))
    triggers[[0, 4, 21]] = [1, -1, -1]
    positions, orders, missed = _impulse_path(triggers, np.ones(len(index), dtype=bool))
    assert orders[0] == ImpulseOrder(decision=0, entry=1, exit=21, weight=1)
    assert orders[1] == ImpulseOrder(decision=21, entry=22, exit=len(index), weight=-1)
    assert len(missed) == 0
    assert positions[0] == positions[21] == 0
    assert positions[20] == 1
    after_gap = np.ones(len(index), dtype=bool)
    after_gap[21] = False
    gap_positions, _, _ = _impulse_path(triggers, after_gap)
    np.testing.assert_array_equal(positions[:21], gap_positions[:21])
    cost_index = time[:5]
    constant_stress_bp = pd.Series(0.125, index=cost_index)
    leg = Leg(
        daily_bp=constant_stress_bp,
        close_stress_bp=constant_stress_bp,
        open_stress_bp=constant_stress_bp,
        rolls=pd.Series([False, False, False, True, False], index=cost_index),
        audit={},
    )
    cost_bp, stress_bp = _orders(
        pd.Series([1.0, 1.0, -1.0, -0.5, 0.0], index=cost_index), leg, 0.25
    )
    np.testing.assert_allclose(cost_bp, [0.25, 0.0, 0.5, 0.375, 0.125])
    np.testing.assert_allclose(stress_bp, [0.125, 0.0, 0.25, 0.1875, 0.0625])
    np.testing.assert_allclose(stats.adjust_pvalues([0.05, 0.02, 0.5], "holm"), [0.10, 0.06, 0.50])
    asof = pd.date_range("2021-04-01 19:00", periods=MAIN_LOOKBACK + 1, tz="UTC")
    curve = pd.DataFrame(
        {
            "available_at": [asof[0], asof[-1], asof[-1] + pd.Timedelta(seconds=1)],
            "BETA0": [1.0, 2.0, 100.0],
            "BETA1": 0.0,
            "BETA2": 0.0,
            "BETA3": 0.0,
            "TAU1": 1.0,
            "TAU2": 1.0,
        }
    )
    gsw_bp = _gsw_change(curve, asof)
    assert gsw_bp.iloc[:-1].isna().all()
    assert gsw_bp.iloc[-1] == 100.0


def _load_inputs() -> StudyInputs:
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["hlw1"]
    development = (str(windows["development"][0]), str(windows["development"][1]))
    validation = (str(windows["validation"][0]), str(windows["validation"][1]))
    holdout = pd.Timestamp(windows["holdout"][0], tz="UTC")
    manifest = hlw1.manifest()
    assert manifest["study"] == "CARRY-1"
    assert manifest["span"] == [
        development[0],
        str(holdout.date()),
    ]
    calendar = _calendar(hlw1.sessions())
    assert calendar.sessions[-1] < holdout
    decision_clock = calendar.monthly[
        _date_window(calendar.monthly, (development[0], validation[1]))
    ]
    active_clock = decision_clock[decision_clock.tz_convert(NY).strftime("%Y-%m") >= FIRST_MONTH]
    dev = _date_window(calendar.marks, development)
    dev_marks = calendar.marks[dev]
    cuts = decision_clock.union(dev_marks)
    events = pd.read_csv(CONFIG_DIR / "calendars/fomc_dates.csv", dtype="str")
    statements = events.loc[events["kind"].isin(["statement", "unscheduled_statement"]), "date"]
    fomc = calendar.marks.tz_convert(NY).strftime("%Y-%m-%d").isin(statements)
    design = pd.DataFrame({"fomc": fomc, "development": dev}, index=calendar.marks)
    counts = manifest["counts"]
    legs = {
        root: _load_leg(
            root, calendar, counts, holdout, cuts=cuts, features=design, monthly=active_clock
        )
        for root in ("ZF", "ZN")
    }
    zn_marks = legs["ZN"].close_stress_bp.notna() & legs["ZN"].open_stress_bp.notna()
    legs["ZT"] = _load_leg(
        "ZT",
        calendar,
        counts,
        holdout,
        cuts=cuts,
        features=design.assign(zn_marks=zn_marks),
        monthly=active_clock,
    )
    features = _positions(design.assign(zt_bp=legs["ZT"].daily_bp), active_clock)
    gsw_bp, gsw_audit = _gsw_with_audit(
        calendar, decision_clock, holdout, manifest["counts"]["curves/gsw"]
    )
    features = features.assign(gsw=np.sign(gsw_bp).fillna(0.0))
    cost_models = desk_cost.load(hlw1.study_dir() / "desk_cost.toml")
    try:
        costs = {root: cost_models[root].order_cost_bp(desk_cost.DECISION_K) for root in legs}
    except ValueError:
        msg = "the registered order risk failed the desk cost lookup"
        raise ValueError(msg) from None

    return StudyInputs(
        calendar=calendar,
        development=development,
        validation=validation,
        decision_clock=decision_clock,
        features=features,
        legs=legs,
        costs=costs,
        gsw_audit=gsw_audit,
        fomc_sessions=int(fomc.sum()),
    )


def _secondaries(inputs: StudyInputs, stats: Inference) -> dict[str, dict[str, Any]]:
    family = {}
    p_values: list[float] = []
    for candidate, signal, root in SECONDARIES:
        target = inputs.features[signal]
        if signal == "impulse":
            start, end = inputs.development
            score = _impulse_score(
                target,
                inputs.legs["ZT"],
                inputs.legs[root],
                (inputs.costs["ZT"], inputs.costs[root]),
                dev_end=end,
            )
            years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.2425
            summary = _summary(
                score.pnl, stats, per_trade=True, periods_per_year=len(score.pnl) / years
            )
            summary["exclusions"] = score.exclusions
            summary["trade_records"] = _public_holds(score.pnl)
        else:
            score = inputs.monthly(target, root, full=False)
            summary = _score_window(score, inputs.development, stats)
        summary["deflated_sharpe"] = _dsr(score.pnl["net_bp"], stats)
        t_stat = summary["desk_net"]["nw_t"]
        p = float(norm.sf(t_stat)) if t_stat is not None else 1.0
        summary["p_one_sided"] = p
        p_values.append(p)
        family[candidate] = summary
    for summary, p in zip(family.values(), stats.adjust_pvalues(p_values, "holm"), strict=True):
        summary["p_holm_one_sided"] = p
    return family


def main() -> None:
    """Run the frozen study and write its machine-readable results and trials."""
    stats = _statistics()
    _known_answers(stats)
    inputs = _load_inputs()
    features = inputs.features
    decision_clock = inputs.decision_clock
    development, validation = inputs.development, inputs.validation

    h1 = inputs.monthly(features["sign126"])
    benchmark = inputs.monthly(pd.Series(1.0, index=decision_clock))
    no_fomc = inputs.monthly(features["ex_fomc"])
    pd.testing.assert_index_equal(h1.pnl.index, benchmark.pnl.index)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    primary: dict[str, Any] = {}
    static: dict[str, Any] = {}
    diagnostics: dict[str, Any] = {}
    trials: list[Trial] = []
    for sample, window in (("development", development), ("validation", validation)):
        pnl = h1.pnl.loc[_date_window(pd.DatetimeIndex(h1.pnl.index), window)]
        base = benchmark.pnl.reindex(pnl.index)
        primary[sample] = _score_window(h1, window, stats)
        assert primary[sample]["scheduled_months"] == int(
            _date_window(decision_clock, window).sum()
        )
        primary[sample]["deflated_sharpe"] = _dsr(pnl["net_bp"], stats)
        static[sample] = _score_window(benchmark, window, stats)
        static[sample]["h1_minus_benchmark"] = _pair(pnl, base, stats)
        diagnostics[sample] = {
            "exclude_fomc": _score_window(no_fomc, window, stats),
            **_explain(pnl, base, features["change126_bp"], stats),
        }
        trials.extend(
            (
                _trial(H1, sample, primary[sample], code),
                _trial(BENCHMARK, sample, static[sample], code),
            )
        )

    family = _secondaries(inputs, stats)
    trials.extend(
        _trial(candidate, "development", summary, code) for candidate, summary in family.items()
    )

    dev_net = primary["development"]["desk_net"]
    val_net = primary["validation"]["desk_net"]
    pass_dev = dev_net["mean_bp"] > 0 and dev_net["nw_t"] is not None and dev_net["nw_t"] >= 1.5
    pass_val = val_net["mean_bp"] > 0
    beat_static = all(summary["h1_minus_benchmark"]["mean_bp"] > 0 for summary in static.values())
    kills = {
        "1_development": {
            "verdict": "pass" if pass_dev else "reject",
            "rule": "mean net > 0 and NW t >= 1.5",
        },
        "2_validation": {"verdict": "pass" if pass_val else "reject", "rule": "mean net > 0"},
        "3_holdout": {
            "verdict": "pending" if pass_dev and pass_val else "ineligible",
            "rule": (
                "mean net <= 0 rejects, positive mean and NW t >= 1.0 validates, otherwise watch"
            ),
        },
        "incremental_to_static": {
            "verdict": "pass" if beat_static else "fail",
            "rule": "positive paired desk-net mean in each window",
        },
    }
    output = {
        "run_id": RUN_ID,
        "study": "HLW-1",
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "decision_dv01_usd_per_leg": DV01_USD,
        "windows": {"development": development, "validation": validation},
        "h1": primary,
        "benchmark": static,
        "diagnostics": diagnostics,
        "secondary": family,
        "n_variants_evaluated": N_TRIALS,
        "n_secondary_tests": len(family),
        "kill_criteria": kills,
        "verdict": "eligible_for_review" if pass_dev and pass_val and beat_static else "reject",
        "data_audit": {
            "extract": "CARRY-1",
            "full_calendar_sessions": len(inputs.calendar.sessions),
            "scheduled_15_et_marks": len(inputs.calendar.marks),
            "early_close_dates": _dates(inputs.calendar.early_closes),
            "off_session_artifacts": _dates(inputs.calendar.stray_sessions),
            "roots": {root: leg.audit for root, leg in inputs.legs.items()},
            "gsw": inputs.gsw_audit,
            "fomc_statement_dates_on_mark_grid": inputs.fomc_sessions,
        },
        "monthly_holds": _public_holds(h1.pnl, benchmark.pnl["net_bp"]),
    }
    destination = Path(__file__).resolve().parent
    (destination / "results.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    (destination / "trials.jsonl").write_text(
        "".join(json.dumps(t, allow_nan=False) + "\n" for t in trials)
    )


if __name__ == "__main__":
    main()
