"""Run the registered CYCLE-1 development and validation replay on the frozen extract."""

import hashlib
import json
import math
import runpy
import sys
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import t as student_t

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import cycle1
from ustalpha.units import spec

type Floats = npt.NDArray[np.float64]
type Rows = npt.NDArray[np.intp]
type Flags = npt.NDArray[np.bool_]
type RuleRuns = dict[str, dict[str, list[Month]]]
type Windows = dict[str, list[str]]
type PnlField = Literal["gross_bp", "desk_net_bp", "stress_net_bp"]

HERE = Path(__file__).resolve().parent
RUN_ID = "codex-r1-20261204"
NY = ZoneInfo("America/New_York")
ONE_MINUTE = pd.Timedelta(minutes=1)
START_HISTORY = pd.Timestamp("1971-08-01")
DURATION = {"ZF": 4.1, "ZN": 6.3}
DV01_USD = 1_000 * desk_cost.DECISION_K
MATURITIES = (1, 2, 5, 7, 10)
CURVE_MATURITIES = tuple(sorted(set(MATURITIES) | {n - 1 for n in MATURITIES if n > 1}))
INFLATION_DECAY = 0.9868
OHLC = ["open", "high", "low", "close"]
CLOSE = OHLC.index("close")
CURVE_PARAMETERS = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
CURVE_SUPPORT = [f"SVENY{n:02d}" for n in CURVE_MATURITIES]
CONTRACT = ["instrument_id", "symbol"]
MARK_KEY = ["session_date", *CONTRACT]
SAMPLES = ("development", "validation")


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """Candidate identity, root and signal column fixed by the registration."""

    candidate_id: str
    signal: str
    root: str = "ZF"
    avoids_eom: bool = False


H1 = Rule(candidate_id="CYCLE-1/H1/base", signal="base")
SECONDARY = (
    Rule(candidate_id="CYCLE-1/S1/cf", signal="cf"),
    Rule(candidate_id="CYCLE-1/S2/zn", signal="base", root="ZN"),
    Rule(candidate_id="CYCLE-1/S3/noeom", signal="base", avoids_eom=True),
    Rule(candidate_id="CYCLE-1/S4/nu098", signal="nu098"),
)
BENCHMARKS = (
    Rule(candidate_id="CYCLE-1/B/always-long", signal="long"),
    Rule(candidate_id="CYCLE-1/B/level-value", signal="level"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Exchange session labels and monthly 15:00 New York clocks in UTC."""

    sessions: pd.DatetimeIndex
    marks_utc: pd.DatetimeIndex
    decisions_utc: pd.DatetimeIndex
    first_utc: pd.DatetimeIndex
    fourth_last_utc: pd.DatetimeIndex
    eom_start_utc: pd.DatetimeIndex
    eom_end_utc: pd.DatetimeIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkClock:
    """Raw bar rows for the front and post-roll contract at each usable UTC mark."""

    marks_utc: pd.DatetimeIndex
    front_rows: Rows
    held_rows: Rows
    rolls: Flags


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One continuous schedule of same-contract daily returns and cost inputs."""

    clock: MarkClock
    returns_bp: Floats
    front_order_stress_bp: Floats
    held_order_stress_bp: Floats
    audit: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Intervals:
    """Market row indices per decision. An unavailable endpoint has index equal to grid length."""

    entries: Rows
    exits: Rows


@dataclass(frozen=True, slots=True, kw_only=True)
class CurvePanel:
    """Yield inputs in percent, selected by each decision's UTC availability cutoff."""

    y5_pct: Floats
    cf_yields_pct: Floats
    cf_aged_yields_pct: Floats
    y5_observation_dates: pd.DatetimeIndex
    y5_available_at: pd.DatetimeIndex


class PublishedMonth(TypedDict):
    """Dates, position, signal and derived P&L published for a scheduled decision."""

    decision_date: str
    entry_date: str | None
    exit_date: str | None
    weight: float
    z: float | None
    gross_bp: float | None
    desk_net_bp: float | None
    stress_net_bp: float | None


class Month(PublishedMonth):
    """One decision with internal roll count and scoring status."""

    paid_rolls: int
    exclusion: str | None


class Metrics(TypedDict):
    """Monthly yield-bp P&L and concentration for one sample and measure."""

    months: int
    mean_bp_per_month: float
    mean_usd_per_month: float
    nw_lag: int
    nw_t: float | None
    annualized_sharpe: float | None
    hit_rate: float
    best_month: dict[str, str | float]
    worst_month: dict[str, str | float]
    leave_one_year_out_nw_t_range: list[float]
    leave_one_year_out_nw_t: dict[str, float | None]
    by_year: dict[str, dict[str, float | int | None]]


class Summary(TypedDict):
    """Coverage, positions and monthly results at the fixed USD 3k DV01 sizing."""

    scheduled_months: int
    months: int
    exclusions: list[dict[str, str | None]]
    mean_abs_weight: float
    share_long: float
    share_short: float
    share_flat: float
    paid_rolls: int
    gross: Metrics
    desk_net: Metrics
    tick_stress_net: Metrics
    monthly: list[PublishedMonth]


@dataclass(frozen=True, slots=True, kw_only=True)
class Inference:
    """Tested statistical estimators from the quantitative alpha research skill."""

    nw_t: Callable[[Floats, int], float]
    holm: Callable[[list[float]], list[float]]
    dsr: Callable[[Floats, int, float], dict[str, float]]


def at_1500(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Convert New York session date labels to UTC 15:00 New York timestamps."""
    return (days + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")


def date_label(stamp: pd.Timestamp) -> str:
    """Return the New York calendar date of a UTC clock instant."""
    return stamp.tz_convert(NY).date().isoformat()


def month_labels(clocks: pd.DatetimeIndex) -> pd.PeriodIndex:
    """Return the local calendar month containing each UTC instant."""
    return clocks.tz_convert(NY).tz_localize(None).to_period("M")


def build_calendar(sessions: pd.DataFrame) -> Calendar:
    """Freeze the monthly decision and EOM clocks from the extract's session calendar."""
    sessions = sessions.sort_values("session_date", ignore_index=True)
    dates = pd.DatetimeIndex(sessions["session_date"])
    months = dates.to_period("M")
    if not dates.is_unique or not months.unique().equals(pd.period_range(months[0], months[-1])):
        msg = "Session calendar contains duplicate dates or missing months"
        raise ValueError(msg)
    marks = at_1500(dates)
    number_from_end = sessions.groupby(months, sort=False).cumcount(ascending=False)
    regular = marks[sessions["n_bars"].to_numpy() > 300]
    regular_months = month_labels(regular)
    eom_number = pd.Series(0, index=regular).groupby(regular_months).cumcount(ascending=False)
    fourth_last = marks[number_from_end.eq(3)]
    eom_start = regular[eom_number.eq(3)]
    if not fourth_last.equals(eom_start):
        msg = "S3's registered fourth-last session and the EOM-1 start differ"
        raise ValueError(msg)
    return Calendar(
        sessions=dates,
        marks_utc=marks,
        decisions_utc=marks[~months.duplicated(keep="last")],
        first_utc=marks[~months.duplicated(keep="first")],
        fourth_last_utc=fourth_last,
        eom_start_utc=eom_start,
        eom_end_utc=regular[~regular_months.duplicated(keep="last")],
    )


def history_clock(calendar: Calendar) -> pd.DatetimeIndex:
    """Use last weekdays before extract coverage and scheduled CME decisions thereafter."""
    pre_extract = pd.date_range(
        START_HISTORY, calendar.sessions[0].replace(day=1) - pd.Timedelta(days=1), freq="BME"
    )
    return pd.DatetimeIndex(at_1500(pre_extract).append(calendar.decisions_utc))


def asof_rows(available_at: pd.DatetimeIndex, valid: Flags, decisions: pd.DatetimeIndex) -> Rows:
    """Find the latest supported curve row with available_at at or before each decision."""
    permitted = np.flatnonzero(valid)
    left = available_at.take(permitted).searchsorted(decisions, side="right") - 1
    if np.any(left < 0):
        msg = "A history decision precedes the first usable curve row"
        raise ValueError(msg)
    return permitted[left]


def curve_panel(curves: pd.DataFrame, decisions: pd.DatetimeIndex) -> CurvePanel:
    """Calculate percent zero yields using only supported, available GSW observations."""
    available_at = pd.DatetimeIndex(curves["available_at"])
    observed = pd.DatetimeIndex(curves["date"])
    if str(available_at.tz) != "UTC" or not available_at.is_monotonic_increasing:
        msg = "Expected sorted UTC GSW publication timestamps"
        raise ValueError(msg)
    if not observed.is_unique or (available_at < observed).any():
        msg = "GSW observation dates must be unique with a nonnegative availability lag"
        raise ValueError(msg)
    by_term = {n: zero_yield(curves, n).to_numpy(dtype=np.float64) for n in CURVE_MATURITIES}
    coverage = curves[CURVE_SUPPORT].notna().to_numpy(dtype=bool)
    y5_supported = coverage[:, CURVE_MATURITIES.index(5)] & np.isfinite(by_term[5])
    cf_supported = coverage.all(axis=1) & np.isfinite(np.column_stack(tuple(by_term.values()))).all(
        axis=1
    )
    y5_rows = asof_rows(available_at, y5_supported, decisions)
    cf_rows = asof_rows(available_at, cf_supported, decisions)
    return CurvePanel(
        y5_pct=by_term[5][y5_rows],
        cf_yields_pct=np.column_stack([by_term[n][cf_rows] for n in MATURITIES]),
        cf_aged_yields_pct=np.column_stack(
            [np.zeros(len(cf_rows)), *(by_term[n - 1][cf_rows] for n in MATURITIES if n > 1)]
        ),
        y5_observation_dates=observed.take(y5_rows),
        y5_available_at=available_at.take(y5_rows),
    )


def trend_inflation_pct(cpi: pd.Series[float], months: pd.PeriodIndex, nu: float) -> Floats:
    """Calculate the 120-month discounted core inflation trend through observation M-1."""
    values = cpi.to_numpy(dtype=np.float64)
    if not cpi.index.equals(pd.period_range(cpi.index[0], cpi.index[-1], freq="M")):
        msg = "Core CPI observation months must be complete and unique"
        raise ValueError(msg)
    if not np.isfinite(values).all() or np.any(values <= 0):
        msg = "Core CPI must be finite and positive"
        raise ValueError(msg)
    log_cpi = np.log(values)
    yoy_pct = 100 * (log_cpi[12:] - log_cpi[:-12])
    discount = nu ** np.arange(119, -1, -1, dtype=np.float64)
    trends = np.lib.stride_tricks.sliding_window_view(yoy_pct, 120) @ discount / discount.sum()
    aligned = pd.Series(trends, index=cpi.index[131:]).reindex(months - 1)
    if aligned.isna().any():
        msg = "Core CPI does not cover every required year-on-year observation"
        raise ValueError(msg)
    return np.asarray(aligned, dtype=np.float64)


def annual_rx_at_end_pct(curve: CurvePanel) -> Floats:
    """Mean 12-month log zero-bond excess return in percent, dated at its label end."""
    duration = np.asarray(MATURITIES, dtype=np.float64)
    starting = curve.cf_yields_pct[:-12]
    ending = curve.cf_aged_yields_pct[12:]
    rx_pct = starting * duration - ending * (duration - 1) - starting[:, :1]
    return np.concatenate((np.full(12, np.nan), rx_pct.mean(axis=1)))


def feature_panel(
    curve: CurvePanel, cpi: pd.Series[float], dates: pd.DatetimeIndex
) -> pd.DataFrame:
    """Assemble month-end features and annual labels at their availability dates."""
    months = month_labels(dates)
    return pd.DataFrame(
        {
            "y5_pct": curve.y5_pct,
            "trend_pct": trend_inflation_pct(cpi, months, INFLATION_DECAY),
            "trend_alt_pct": trend_inflation_pct(cpi, months, 0.98),
            "rx_at_end_pct": annual_rx_at_end_pct(curve),
            **{f"cf_y{n}_pct": curve.cf_yields_pct[:, i] for i, n in enumerate(MATURITIES)},
        },
        index=dates,
    )


def expanding_cycles(trend_pct: Floats, yields_pct: Floats) -> tuple[Floats, Floats, Floats]:
    """Refit OLS including decision M and scale its current residual by prefix residual SD."""
    design = np.column_stack((np.ones(len(trend_pct)), trend_pct))
    cycles_pct = np.full_like(yields_pct, np.nan)
    z = np.full_like(yields_pct, np.nan)
    slopes = np.full_like(yields_pct, np.nan)
    for end in range(3, len(trend_pct) + 1):
        x = design[:end]
        y = yields_pct[:end]
        coef = np.linalg.lstsq(x, y, rcond=None)[0]
        residuals_pct = y - x @ coef
        residual_sd_pct = residuals_pct.std(axis=0, ddof=1)
        cycles_pct[end - 1] = residuals_pct[-1]
        z[end - 1] = residuals_pct[-1] / np.where(residual_sd_pct > 0, residual_sd_pct, np.nan)
        slopes[end - 1] = coef[1]
    return cycles_pct, z, slopes


def common_factor_z(cycles_pct: Floats, rx_at_end_pct: Floats) -> Floats:
    """Forecast annual log excess returns from dated cycles and labels ending by M."""
    x = np.column_stack((np.ones(len(cycles_pct)), cycles_pct))
    valid = np.isfinite(x).all(axis=1)
    usable_labels = valid[:-12] & np.isfinite(rx_at_end_pct[12:])
    fitted_pct = np.full(len(x), np.nan)
    for i in range(12, len(x)):
        origins = np.flatnonzero(usable_labels[: i - 11])
        if valid[i] and len(origins) > x.shape[1]:
            coef, _, rank, _ = np.linalg.lstsq(x[origins], rx_at_end_pct[origins + 12], rcond=None)
            if rank == x.shape[1]:
                fitted_pct[i] = x[i] @ coef
    prior_sd_pct = pd.Series(fitted_pct).expanding(min_periods=2).std(ddof=1).shift().to_numpy()
    return fitted_pct / np.where(prior_sd_pct > 0, prior_sd_pct, np.nan)


def build_signals(panel: pd.DataFrame) -> pd.DataFrame:
    """Compute dated z-scores, clipped targets, and five-year regression slopes."""
    y5 = panel["y5_pct"]
    y5_pct = panel[["y5_pct"]].to_numpy(dtype=np.float64)
    trend_pct = panel["trend_pct"].to_numpy(dtype=np.float64)
    _, base_z, slopes = expanding_cycles(trend_pct, y5_pct)
    _, alt_z, _ = expanding_cycles(panel["trend_alt_pct"].to_numpy(dtype=np.float64), y5_pct)
    cf_yields_pct = panel[[f"cf_y{n}_pct" for n in MATURITIES]].to_numpy(dtype=np.float64)
    cf_cycles_pct, _, _ = expanding_cycles(trend_pct, cf_yields_pct)
    prior_level = y5.expanding(min_periods=2)
    level_z = y5.sub(prior_level.mean().shift()).div(prior_level.std(ddof=1).shift())
    z_scores = pd.DataFrame(
        {
            "base": base_z[:, 0],
            "nu098": alt_z[:, 0],
            "cf": common_factor_z(cf_cycles_pct, panel["rx_at_end_pct"].to_numpy(dtype=np.float64)),
            "level": level_z,
            "long": 1.0,
        },
        index=panel.index,
    )
    return pd.concat(
        [z_scores.add_suffix("_z"), z_scores.clip(-1, 1).add_suffix("_w")], axis=1
    ).assign(base_b=slopes[:, 0])


def verify_macro_causality(
    curves: pd.DataFrame,
    cpi: pd.Series[float],
    history: pd.DatetimeIndex,
    *,
    panel: pd.DataFrame,
    signals: pd.DataFrame,
    decisions: pd.DatetimeIndex,
) -> dict[str, int]:
    """Corrupt all unavailable macro observations at each study decision and replay signals."""
    assert_causal(build_signals, panel, cut_points=9)
    numeric = curves.select_dtypes(include="number").columns
    spoiled_curves = curves[numeric].fillna(1.0).mul(2.3).add(0.17)
    spoiled_curves["TAU1"] = spoiled_curves["TAU1"].abs().add(0.21)
    spoiled_curves["TAU2"] = spoiled_curves["TAU2"].abs().add(0.39)
    curve_impacts = cpi_impacts = 0
    for cut in decisions:
        unavailable_curves = curves["available_at"] > cut
        unavailable_cpi = cpi.index >= month_labels(pd.DatetimeIndex([cut]))[0]
        perturbed_curves = curves.copy()
        perturbed_curves.loc[unavailable_curves, numeric] = spoiled_curves.loc[unavailable_curves]
        perturbed_cpi = cpi.where(~unavailable_cpi, cpi * 1.7 + 13.0)
        changed_panel = feature_panel(
            curve_panel(perturbed_curves, history), perturbed_cpi, history
        )
        changed = build_signals(changed_panel)
        np.testing.assert_allclose(
            changed.loc[:cut].to_numpy(), signals.loc[:cut].to_numpy(), rtol=1e-12, atol=1e-12
        )
        curve_impacts += int(unavailable_curves.sum())
        cpi_impacts += int(unavailable_cpi.sum())
    return {
        "study_decisions_checked": len(decisions),
        "unavailable_gsw_row_perturbations": curve_impacts,
        "unavailable_cpi_perturbations": cpi_impacts,
        "additional_library_causal_cut_points": 9,
    }


def select_mark_clock(
    bars: pd.DataFrame, calendar: Calendar
) -> tuple[MarkClock, pd.DataFrame, Rows, pd.DatetimeIndex]:
    """Select the final complete bar from 14:00 through 14:59 per date and dated contract."""
    starts = pd.DatetimeIndex(bars["ts"])
    ends = starts + ONE_MINUTE
    if str(starts.tz) != "UTC" or not starts.is_monotonic_increasing:
        msg = "Expected ordered UTC minute starts"
        raise ValueError(msg)
    session_rows = calendar.sessions.get_indexer(pd.DatetimeIndex(bars["session_date"]))
    if np.any(session_rows < 0) or bars.duplicated(["ts", *CONTRACT]).any():
        msg = "Bars outside the session calendar or duplicate contract-minute keys"
        raise ValueError(msg)
    cutoff = calendar.marks_utc.take(session_rows)
    good = (starts >= cutoff - pd.Timedelta(hours=1)) & (ends <= cutoff)
    marks = (
        bars.loc[good, MARK_KEY]
        .assign(bar_row=np.flatnonzero(good))
        .drop_duplicates(MARK_KEY, keep="last")
    )
    front = bars.loc[bars["is_front"], MARK_KEY].drop_duplicates().sort_values("session_date")
    if front["session_date"].duplicated().any():
        msg = "Expected one dated front contract per represented session"
        raise ValueError(msg)
    front = front.merge(marks, on=MARK_KEY, how="left", validate="one_to_one")
    grid = front.dropna(subset=["bar_row"]).reset_index(drop=True)
    if len(grid) < 2:
        msg = "Fewer than two usable marks"
        raise ValueError(msg)
    next_rows = np.minimum(np.arange(1, len(grid) + 1, dtype=np.intp), len(grid) - 1)
    held = grid[CONTRACT].take(next_rows).reset_index(drop=True)
    roll = grid[CONTRACT].ne(held).any(axis=1).to_numpy(dtype=bool)
    held_marks = held.assign(session_date=grid["session_date"]).merge(
        marks, on=MARK_KEY, how="left", validate="one_to_one"
    )
    if held_marks["bar_row"].isna().any():
        msg = "Missing an incoming-contract mark at the last valid session before a switch"
        raise ValueError(msg)
    raw_transitions = front[CONTRACT].iloc[1:].to_numpy() != front[CONTRACT].iloc[:-1].to_numpy()
    if raw_transitions.any(axis=1).sum() != roll.sum():
        msg = "A front-contract switch disappeared across a missing-mark span"
        raise ValueError(msg)
    return (
        MarkClock(
            marks_utc=at_1500(pd.DatetimeIndex(grid["session_date"])),
            front_rows=grid["bar_row"].to_numpy(dtype=np.intp),
            held_rows=held_marks["bar_row"].to_numpy(dtype=np.intp),
            rolls=roll,
        ),
        marks,
        session_rows,
        ends,
    )


def daily_returns_bp(clock: MarkClock, prices_points: Floats, duration: float) -> Floats:
    """Calculate each marked long return in yield bp, within the contract held after entry."""
    exit_points = prices_points[clock.front_rows[1:], CLOSE]
    entry_points = prices_points[clock.held_rows[:-1], CLOSE]
    result_bp = 10_000 * (exit_points / entry_points - 1) / duration
    return np.concatenate((np.asarray([np.nan]), result_bp))


def tick_points_at_marks(marks: pd.DataFrame, instruments: pd.DataFrame) -> pd.Series[float]:
    """Resolve minimum ticks in price points by instrument id, symbol and session date."""
    definitions = instruments.rename(columns={"raw_symbol": "symbol"})
    options = marks.merge(definitions, on=CONTRACT, how="left")
    day = pd.to_datetime(options["session_date"])
    dated = day.between(options["first_seen"].dt.normalize(), options["last_seen"].dt.normalize())
    ticks = options.loc[dated].groupby("bar_row")["min_price_increment"].agg(["min", "max"])
    chosen = ticks["min"].reindex(marks["bar_row"])
    if chosen.isna().any() or (chosen <= 0).any() or ticks["min"].ne(ticks["max"]).any():
        msg = "A mark has a missing or ambiguous dated outright tick"
        raise ValueError(msg)
    return chosen


def verify_price_causality(
    clock: MarkClock,
    prices_points: Floats,
    bar_ends: pd.DatetimeIndex,
    decisions: pd.DatetimeIndex,
    duration: float,
) -> int:
    """Replace all OHLC with bar end after each cutoff and verify the marked return prefix."""
    original = daily_returns_bp(clock, prices_points, duration)
    work = prices_points.copy()
    previous_cut = len(work)
    corrupted_bars = 0
    for decision in decisions[::-1]:
        cut = int(bar_ends.searchsorted(decision, side="right"))
        work[cut:previous_cut] = work[cut:previous_cut] * 1.73 + 19.0
        previous_cut = cut
        comparison_end = int(clock.marks_utc.searchsorted(decision, side="right"))
        revised = daily_returns_bp(clock, work, duration)
        np.testing.assert_array_equal(revised[:comparison_end], original[:comparison_end])
        corrupted_bars += len(work) - cut
    return corrupted_bars


def roll_volume_disagreements(
    bars: pd.DataFrame,
    clock: MarkClock,
    calendar: Calendar,
    session_rows: Rows,
    bar_ends: pd.DatetimeIndex,
) -> list[str]:
    """List registered roll dates when incoming volume does not lead by that 15:00 mark."""
    roll_at = clock.marks_utc[clock.rolls]
    available = calendar.marks_utc.take(session_rows)
    on_roll_through_mark = available.isin(roll_at) & (bar_ends <= available)
    volume = bars.loc[on_roll_through_mark].groupby(MARK_KEY)["volume"].sum()
    before = volume.reindex(
        pd.MultiIndex.from_frame(bars.iloc[clock.front_rows[clock.rolls]][MARK_KEY])
    )
    after = volume.reindex(
        pd.MultiIndex.from_frame(bars.iloc[clock.held_rows[clock.rolls]][MARK_KEY])
    )
    misses = after.to_numpy() <= before.to_numpy()
    return [date_label(stamp) for stamp in roll_at[misses]]


def build_market(
    root: str,
    bars: pd.DataFrame,
    calendar: Calendar,
    instruments: pd.DataFrame,
    holdout_start: pd.Timestamp,
) -> Market:
    """Build marked same-contract yield-bp returns and dated tick-v1 order costs."""
    clock, marks, session_rows, ends = select_mark_clock(bars, calendar)
    if ends[-1] >= holdout_start:
        msg = f"{root} contains barred timestamps at the holdout boundary"
        raise ValueError(msg)
    prices_points = bars[OHLC].to_numpy(dtype=np.float64, copy=True)
    if not np.isfinite(prices_points).all() or np.any(prices_points <= 0):
        msg = f"{root} contains a nonpositive or nonfinite OHLC price"
        raise ValueError(msg)
    duration = DURATION[root]
    point_usd = spec(root).point_usd
    ticks_points = tick_points_at_marks(marks, instruments.loc[instruments["root"].eq(root)])
    marked_prices_points = prices_points[ticks_points.index.to_numpy(dtype=np.intp), CLOSE]
    contract_dv01_usd = marked_prices_points * point_usd * duration / 10_000
    order_stress_bp = (ticks_points * point_usd + 2.50) / (2 * contract_dv01_usd)
    fallback = (clock.marks_utc - ends.take(clock.front_rows)) / ONE_MINUTE
    incoming_fallback = clock.marks_utc[clock.rolls] - ends.take(clock.held_rows[clock.rolls])
    missing = calendar.marks_utc.difference(clock.marks_utc)
    return Market(
        clock=clock,
        returns_bp=daily_returns_bp(clock, prices_points, duration),
        front_order_stress_bp=order_stress_bp.loc[clock.front_rows].to_numpy(dtype=np.float64),
        held_order_stress_bp=order_stress_bp.loc[clock.held_rows].to_numpy(dtype=np.float64),
        audit={
            "raw_bars": len(bars),
            "usable_session_marks": len(clock.marks_utc),
            "missing_session_marks": len(missing),
            "missing_session_dates": [date_label(stamp) for stamp in missing],
            "fallback_front_marks": int((fallback > 0).sum()),
            "max_fallback_minutes": float(fallback.max()),
            "fallback_incoming_roll_marks": int((incoming_fallback > pd.Timedelta(0)).sum()),
            "mapped_rolls": int(clock.rolls.sum()),
            "incoming_volume_not_ahead_by_roll_mark": roll_volume_disagreements(
                bars, clock, calendar, session_rows, ends
            ),
            "future_ohlc_bars_perturbed": verify_price_causality(
                clock, prices_points, ends, calendar.decisions_utc, duration
            ),
        },
    )


def scheduled_early_close(day: date) -> bool:
    """Recognize Memorial Day, Thanksgiving and Black Friday on the S3 exit schedule."""
    if day.month == 5:
        return day.weekday() == 0 and day.day >= 25
    if day.month == 11:
        return (day.weekday() == 3 and 22 <= day.day <= 28) or (
            day.weekday() == 4 and 23 <= day.day <= 29
        )
    return False


def plan_intervals(calendar: Calendar, clock: MarkClock, *, avoids_eom: bool) -> Intervals:
    """Keep fixed decisions; move missing fills forward, except scheduled short S3 exit days."""
    grid = clock.marks_utc
    missing = len(grid)
    if avoids_eom:
        starts = calendar.first_utc[1:]
        scheduled_exits = calendar.fourth_last_utc[1:]
        early = np.asarray([scheduled_early_close(stamp.date()) for stamp in scheduled_exits])
        exits = grid.searchsorted(scheduled_exits, side="left") - early.astype(np.intp)
        entries = grid.searchsorted(starts, side="left")
        if np.any(exits >= missing) or np.any(entries >= exits):
            msg = "An S3 month has no executable entry and exit"
            raise ValueError(msg)
        if (grid.take(exits) > calendar.eom_start_utc[1:]).any():
            msg = "S3 would enter the EOM-1 window after a missing exit mark"
            raise ValueError(msg)
        return Intervals(entries=np.r_[entries, missing], exits=np.r_[exits, missing])
    entries = grid.searchsorted(calendar.decisions_utc, side="left")
    if np.any(entries[1:] <= entries[:-1]):
        msg = "Two scheduled decisions would share one executable mark"
        raise ValueError(msg)
    return Intervals(entries=entries, exits=np.r_[entries[1:], missing])


def pnl_month(
    market: Market,
    entry: int,
    exit_: int,
    weight: float,
    prior_weight: float,
    *,
    desk_order_bp: float,
    avoids_eom: bool,
) -> tuple[float, float, float, int]:
    """Book the monthly yield-bp return and both costs from the executable mark interval."""
    if exit_ <= entry:
        msg = "A month must have strictly increasing entry and exit marks"
        raise ValueError(msg)
    gross_bp = weight * float(market.returns_bp[entry + 1 : exit_ + 1].sum())
    # For continuous holds, roll the outgoing weight at an exit mark before resizing it.
    # S3 closes at that mark and has no position to roll afterwards.
    carry = slice(entry + 1, exit_ if avoids_eom else exit_ + 1)
    roll = market.clock.rolls[carry]
    rolls = int(roll.sum()) if weight != 0 else 0
    change = abs(weight - prior_weight)
    traded_units = change + 2 * abs(weight) * rolls
    roll_stress_bp = market.front_order_stress_bp[carry] + market.held_order_stress_bp[carry]
    stress_bp = change * float(market.held_order_stress_bp[entry])
    stress_bp += abs(weight) * float(roll_stress_bp[roll].sum())
    if avoids_eom:
        traded_units += abs(weight)
        stress_bp += abs(weight) * float(market.front_order_stress_bp[exit_])
    return gross_bp, gross_bp - traded_units * desk_order_bp, gross_bp - stress_bp, rolls


def replay(
    rule: Rule,
    decisions: pd.DatetimeIndex,
    signals: pd.DataFrame,
    market: Market,
    intervals: Intervals,
    *,
    desk_order_bp: float,
) -> list[Month]:
    """Replay signed monthly target weights and account for every scheduled decision."""
    weights = signals.loc[decisions, f"{rule.signal}_w"].to_numpy(dtype=np.float64)
    z_scores = signals.loc[decisions, f"{rule.signal}_z"].to_numpy(dtype=np.float64)
    if not np.isfinite(weights).all():
        msg = f"Undefined registered weight for {rule.candidate_id}"
        raise ValueError(msg)
    grid = market.clock.marks_utc
    outcomes: list[Month] = []
    for i, decision in enumerate(decisions):
        entry, exit_ = int(intervals.entries[i]), int(intervals.exits[i])
        weight = float(weights[i])
        row = Month(
            decision_date=date_label(decision),
            entry_date=date_label(grid[entry]) if entry < len(grid) else None,
            exit_date=date_label(grid[exit_]) if exit_ < len(grid) else None,
            weight=weight,
            z=float(z_scores[i]),
            gross_bp=None,
            desk_net_bp=None,
            stress_net_bp=None,
            paid_rolls=0,
            exclusion=None,
        )
        if exit_ == len(grid):
            row["exclusion"] = "next_month_exit_outside_extract"
        else:
            prior_weight = 0.0 if rule.avoids_eom or i == 0 else float(weights[i - 1])
            gross_bp, net_bp, stress_bp, rolls = pnl_month(
                market,
                entry,
                exit_,
                weight,
                prior_weight,
                desk_order_bp=desk_order_bp,
                avoids_eom=rule.avoids_eom,
            )
            if not np.isfinite([gross_bp, net_bp, stress_bp]).all():
                msg = f"Nonfinite return or cost for {rule.candidate_id} on {row['decision_date']}"
                raise ValueError(msg)
            row.update(
                {
                    "gross_bp": gross_bp,
                    "desk_net_bp": net_bp,
                    "stress_net_bp": stress_bp,
                    "paid_rolls": rolls,
                }
            )
        outcomes.append(row)
    return outcomes


def registered_windows() -> Windows:
    """Read the frozen decision windows from the repository config."""
    config = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["cycle1"]
    return {name: list(config[name]) for name in (*SAMPLES, "holdout")}


def run_candidates(
    calendar: Calendar,
    signals: pd.DataFrame,
    markets: dict[str, Market],
    desk_orders_bp: dict[str, float],
    windows: Windows,
) -> RuleRuns:
    """Evaluate the primary and benchmarks in both samples, with four development-only tests."""
    dates = [date_label(stamp) for stamp in calendar.decisions_utc]
    n_dev = sum(windows["development"][0] <= day <= windows["development"][1] for day in dates)
    runs: RuleRuns = {}
    for rule in (H1, *BENCHMARKS, *SECONDARY):
        market = markets[rule.root]
        intervals = plan_intervals(calendar, market.clock, avoids_eom=rule.avoids_eom)
        secondary = rule in SECONDARY
        decisions = calendar.decisions_utc[:n_dev] if secondary else calendar.decisions_utc
        months = replay(
            rule, decisions, signals, market, intervals, desk_order_bp=desk_orders_bp[rule.root]
        )
        if not rule.avoids_eom:
            verify_continuous_ledger(months, market, intervals, desk_orders_bp[rule.root])
        samples = SAMPLES[:1] if secondary else SAMPLES
        runs[rule.candidate_id] = {
            name: [
                row
                for row in months
                if windows[name][0] <= row["decision_date"] <= windows[name][1]
            ]
            for name in samples
        }
        if sum(map(len, runs[rule.candidate_id].values())) != len(decisions):
            msg = f"A scheduled decision was not assigned to a window for {rule.candidate_id}"
            raise AssertionError(msg)
    return runs


def load_inference() -> Inference:
    """Load the repository's tested Bartlett HAC, Holm and deflated Sharpe estimators."""
    skill = REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"
    qar = runpy.run_path(str(skill))
    return Inference(nw_t=qar["nw_t_mean"], holm=qar["adjust_pvalues"], dsr=qar["dsr"])


def nullable(value: float) -> float | None:
    """Use standard JSON null for an undefined statistic."""
    return value if math.isfinite(value) else None


def nw_lag(months: int) -> int:
    """Use the registered Bartlett HAC bandwidth with a two-month floor."""
    bandwidth = math.floor(4 * math.pow(months / 100, 2 / 9))
    return max(bandwidth, 2)


def year_metrics(gains_bp: Floats, inference: Inference) -> dict[str, float | int | None]:
    """Return monthly mean yield-bp P&L and t within a calendar decision year."""
    avg_bp = float(gains_bp.mean())
    return {
        "months": len(gains_bp),
        "mean_bp_per_month": avg_bp,
        "mean_usd_per_month": avg_bp * DV01_USD,
        "nw_t": nullable(inference.nw_t(gains_bp, nw_lag(len(gains_bp)))),
    }


def metrics(gains_bp: Floats, days: Sequence[str], inference: Inference) -> Metrics:
    """Summarize monthly yield-bp P&L, concentration and calendar-year sensitivity."""
    n = len(gains_bp)
    if n < 3 or n != len(days) or not np.isfinite(gains_bp).all():
        msg = "Expected at least three dated, finite monthly observations"
        raise ValueError(msg)
    years = np.asarray([day[:4] for day in days])
    distinct_years = sorted(set(years.tolist()))
    avg_bp = float(gains_bp.mean())
    sd_bp = float(gains_bp.std(ddof=1))
    total_bp = float(gains_bp.sum())
    leave_year = {year: gains_bp[years != year] for year in distinct_years}
    leave_t = {
        year: nullable(inference.nw_t(values, nw_lag(len(values))))
        for year, values in leave_year.items()
    }
    finite_t = [value for value in leave_t.values() if value is not None]

    def extreme(i: int) -> dict[str, str | float]:
        result_bp = float(gains_bp[i])
        return {
            "decision_date": days[i],
            "result_bp": result_bp,
            "mean_without_bp": (total_bp - result_bp) / (n - 1),
        }

    return Metrics(
        months=n,
        mean_bp_per_month=avg_bp,
        mean_usd_per_month=avg_bp * DV01_USD,
        nw_lag=nw_lag(n),
        nw_t=nullable(inference.nw_t(gains_bp, nw_lag(n))),
        annualized_sharpe=avg_bp / sd_bp * math.sqrt(12) if sd_bp > 0 else None,
        hit_rate=float((gains_bp > 0).mean()),
        best_month=extreme(int(gains_bp.argmax())),
        worst_month=extreme(int(gains_bp.argmin())),
        leave_one_year_out_nw_t_range=[min(finite_t), max(finite_t)] if finite_t else [],
        leave_one_year_out_nw_t=leave_t,
        by_year={year: year_metrics(gains_bp[years == year], inference) for year in distinct_years},
    )


def scored_months(months: list[Month]) -> list[Month]:
    """Check that every scheduled month is either scored or explicitly excluded."""
    dates = pd.PeriodIndex([row["decision_date"][:7] for row in months], freq="M")
    if not dates.equals(pd.period_range(dates[0], dates[-1], freq="M")):
        msg = "An expected decision month is duplicated or absent"
        raise AssertionError(msg)
    scored = [row for row in months if row["desk_net_bp"] is not None]
    excluded = [row for row in months if row["exclusion"] is not None]
    if len(months) != len(scored) + len(excluded) or any(row["exclusion"] for row in scored):
        msg = "Every scheduled month must be scored or carry one explicit exclusion"
        raise AssertionError(msg)
    return scored


def pnl_values(rows: list[Month], field: PnlField = "desk_net_bp") -> Floats:
    """Retrieve the finite P&L vector from already-scored decision rows."""
    values = np.asarray([row[field] for row in rows], dtype=np.float64)
    if not np.isfinite(values).all():
        msg = f"A scored month has undefined {field}"
        raise AssertionError(msg)
    return values


def summarize(months: list[Month], inference: Inference) -> Summary:
    """Summarize outcomes at the registered sizing, with the full month ledger."""
    scored = scored_months(months)
    days = [row["decision_date"] for row in scored]
    weights = np.asarray([row["weight"] for row in scored])
    return Summary(
        scheduled_months=len(months),
        months=len(scored),
        exclusions=[
            {"decision_date": row["decision_date"], "reason": row["exclusion"]}
            for row in months
            if row["exclusion"] is not None
        ],
        mean_abs_weight=float(np.abs(weights).mean()),
        share_long=float((weights > 0).mean()),
        share_short=float((weights < 0).mean()),
        share_flat=float((weights == 0).mean()),
        paid_rolls=sum(row["paid_rolls"] for row in scored),
        gross=metrics(pnl_values(scored, "gross_bp"), days, inference),
        desk_net=metrics(pnl_values(scored), days, inference),
        tick_stress_net=metrics(pnl_values(scored, "stress_net_bp"), days, inference),
        monthly=[
            PublishedMonth(
                decision_date=row["decision_date"],
                entry_date=row["entry_date"],
                exit_date=row["exit_date"],
                weight=row["weight"],
                z=row["z"],
                gross_bp=row["gross_bp"],
                desk_net_bp=row["desk_net_bp"],
                stress_net_bp=row["stress_net_bp"],
            )
            for row in months
        ],
    )


def paired_comparison(
    primary: list[Month], benchmark: list[Month], inference: Inference
) -> Metrics:
    """Compute H1 minus benchmark monthly desk net on exactly identical marked intervals."""
    h1, other = scored_months(primary), scored_months(benchmark)
    outputs = [
        [(row["decision_date"], row["entry_date"], row["exit_date"]) for row in rows]
        for rows in (h1, other)
    ]
    if outputs[0] != outputs[1]:
        msg = "Benchmark month pairs do not share the H1 calendar and execution marks"
        raise AssertionError(msg)
    return metrics(
        pnl_values(h1) - pnl_values(other), [row["decision_date"] for row in h1], inference
    )


def secondary_p_values(
    summaries: dict[str, dict[str, Summary]], inference: Inference
) -> dict[str, dict[str, float | None]]:
    """One-sided Student-t tail areas of development HAC t, Holm across the four tests."""
    stats = [summaries[rule.candidate_id]["development"]["desk_net"] for rule in SECONDARY]
    raw = [
        float(student_t.sf(row["nw_t"], df=row["months"] - 1)) if row["nw_t"] is not None else 1.0
        for row in stats
    ]
    return {
        rule.candidate_id: {
            "p_one_sided": p if stat["nw_t"] is not None else None,
            "holm_p_one_sided": adjusted if stat["nw_t"] is not None else None,
        }
        for rule, stat, p, adjusted in zip(SECONDARY, stats, raw, inference.holm(raw), strict=True)
    }


def deflated_sharpe(runs: RuleRuns, inference: Inference) -> dict[str, object]:
    """Use the five searched strategies' development monthly-Sharpe dispersion and count."""
    development = {
        rule.candidate_id: pnl_values(scored_months(runs[rule.candidate_id]["development"]))
        for rule in (H1, *SECONDARY)
    }
    sharpe_sd = float(np.std([x.mean() / x.std(ddof=1) for x in development.values()], ddof=1))
    count = len(development)
    h1_validation = pnl_values(scored_months(runs[H1.candidate_id]["validation"]))
    return {
        "n_trials": count,
        "development": {
            name: inference.dsr(x, count, sharpe_sd) for name, x in development.items()
        },
        "validation_h1_using_frozen_development_dispersion": inference.dsr(
            h1_validation, count, sharpe_sd
        ),
    }


def diagnostics(
    primary: list[Month], calendar: Calendar, market: Market
) -> dict[str, float | int | None]:
    """Compare H1 to the prior 21 marked ZF returns and to the next EOM-1 exposure window."""
    scored = scored_months(primary)
    all_dates = [date_label(stamp) for stamp in calendar.decisions_utc]
    positions = pd.Index(all_dates).get_indexer(pd.Index([row["decision_date"] for row in scored]))
    decisions = calendar.decisions_utc.take(positions)
    momentum_bp = pd.Series(market.returns_bp, index=market.clock.marks_utc).rolling(21).sum()
    momentum_sign = np.sign(momentum_bp.reindex(decisions, method="ffill").to_numpy())
    valid = np.isfinite(momentum_sign)
    weights = np.asarray([row["weight"] for row in scored])
    eom_start = [date_label(stamp) for stamp in calendar.eom_start_utc.take(positions + 1)]
    eom_end = [date_label(stamp) for stamp in calendar.eom_end_utc.take(positions + 1)]
    overlap = np.asarray(
        [
            start < cast(str, row["exit_date"]) and cast(str, row["entry_date"]) < end
            for row, start, end in zip(scored, eom_start, eom_end, strict=True)
        ],
        dtype=bool,
    )
    return {
        "tsm_21_marked_returns_sign_correlation": nullable(
            float(np.corrcoef(weights[valid], momentum_sign[valid])[0, 1])
        ),
        "momentum_pairs": int(valid.sum()),
        "h1_weight_and_eom_active_months": int(overlap.sum()),
        "h1_long_while_eom_active_months": int((overlap & (weights > 0)).sum()),
        "share_months_long_while_eom_active": float((overlap & (weights > 0)).mean()),
    }


def kill_criteria(primary: dict[str, Summary]) -> dict[str, object]:
    """Apply the registered development, validation and L1-to-L2 gates to H1 only."""
    dev, val = (primary[sample]["desk_net"] for sample in SAMPLES)
    dev_pass = dev["mean_bp_per_month"] > 0 and dev["nw_t"] is not None and dev["nw_t"] >= 1.5
    val_pass = val["mean_bp_per_month"] > 0
    advance = dev_pass and val_pass
    return {
        "development": {
            "criterion": "Mean desk net > 0 and NW t >= 1.5",
            "status": "pass" if dev_pass else "fail",
            "mean_net_bp_per_month": dev["mean_bp_per_month"],
            "nw_t": dev["nw_t"],
        },
        "validation": {
            "criterion": "Mean desk net > 0",
            "status": "pass" if val_pass else "fail",
            "mean_net_bp_per_month": val["mean_bp_per_month"],
            "nw_t": val["nw_t"],
        },
        "l1_to_l2": {
            "criterion": "Development and validation both pass",
            "status": "eligible for blind replication" if advance else "not triggered",
            "holdout_status": "unrun",
            "holdout_rules_if_promoted": {
                "reject": "Mean desk net <= 0",
                "validated": "Mean desk net > 0 and NW t >= 1.0",
                "watch": "Mean desk net > 0 and NW t < 1.0",
            },
        },
        "verdict": "eligible for L2" if advance else "reject at L1",
    }


def write_trials(summary: dict[str, dict[str, Summary]], code_sha256: str) -> None:
    """Record one scalar-metric trial per rule and sample, with its NW t alongside."""
    trials = []
    for candidate, samples in summary.items():
        for sample, row in samples.items():
            stat = row["desk_net"]
            trials.append(
                {
                    "candidate_id": candidate,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": "net_bp_per_month",
                    "value": stat["mean_bp_per_month"],
                    "unit": "yield bp/month",
                    "n_obs": stat["months"],
                    "cost_id": "desk-v1",
                    "code": code_sha256,
                    "status": "ok" if stat["nw_t"] is not None else "failed",
                    "nw_t": stat["nw_t"],
                    "note": (
                        f"NW t = {stat['nw_t']}. USD 3k DV01, {row['scheduled_months']} scheduled."
                    ),
                }
            )
    payload = "".join(json.dumps(row, sort_keys=True, allow_nan=False) + "\n" for row in trials)
    (HERE / "trials.jsonl").write_text(payload, encoding="utf-8")


def verify_continuous_ledger(
    months: list[Month], market: Market, intervals: Intervals, desk_order_bp: float
) -> None:
    """Reconcile monthly P&L against daily held weights, rebalances and both roll legs."""
    count = sum(row["exclusion"] is None for row in months)
    entries = intervals.entries[:count]
    last_exit = int(intervals.exits[count - 1])
    weights = np.asarray([row["weight"] for row in months[:count]])
    daily_held = np.repeat(weights, np.diff(np.r_[entries, last_exit]))
    daily = slice(int(entries[0]) + 1, last_exit + 1)
    gross_bp = float(daily_held @ market.returns_bp[daily])
    dw = np.abs(np.diff(np.r_[0.0, weights]))
    roll_units = np.abs(daily_held) * market.clock.rolls[daily]
    desk_bp = (dw.sum() + 2 * roll_units.sum()) * desk_order_bp
    stress_bp = float(dw @ market.held_order_stress_bp[entries])
    stress_bp += float(
        roll_units @ (market.front_order_stress_bp[daily] + market.held_order_stress_bp[daily])
    )
    np.testing.assert_allclose(
        [
            pnl_values(months[:count], field).sum()
            for field in ("gross_bp", "desk_net_bp", "stress_net_bp")
        ],
        [gross_bp, gross_bp - desk_bp, gross_bp - stress_bp],
        atol=1e-10,
    )


def verify_return_fixture() -> None:
    """Exercise deadline equality, a skipped mark, a price discontinuity and separate roll sides."""
    days = pd.date_range("2022-10-24", periods=5, freq="B")
    calendar = build_calendar(pd.DataFrame({"session_date": days.date, "n_bars": 900}))
    marks = calendar.marks_utc
    # Day 1 is unmarked, day 2 has a fallback and both legs, day 3 opens with only the new front.
    bars = pd.DataFrame(
        {
            "session_date": days.take([0, 0, 1, 2, 2, 3, 4]).date,
            "ts": marks.take([0, 0, 1, 2, 2, 3, 4])
            - ONE_MINUTE * np.asarray([1, 0, 61, 2, 1, 1, 1]),
            "instrument_id": 7,
            "symbol": ["old", "old", "old", "old", "new", "new", "new"],
            "is_front": [True, True, True, True, False, True, True],
        }
    )
    prices_points = np.repeat(
        np.asarray([100.0, 900.0, 800.0, 111.0, 200.0, 210.0, 220.0])[:, None], 4, axis=1
    )
    clock, _, _, ends = select_mark_clock(bars, calendar)
    np.testing.assert_array_equal(clock.front_rows, [0, 3, 5, 6])
    np.testing.assert_array_equal(clock.held_rows, [0, 4, 5, 6])
    verify_price_causality(clock, prices_points, ends, marks, 4.1)
    returns_bp = daily_returns_bp(clock, prices_points, 4.1)
    np.testing.assert_allclose(returns_bp[1:], np.asarray([0.11, 0.05, 10 / 210]) * 10_000 / 4.1)
    market = Market(
        clock=clock,
        returns_bp=returns_bp,
        front_order_stress_bp=np.asarray([0.11, 0.12, 0.13, 0.14]),
        held_order_stress_bp=np.asarray([0.11, 0.22, 0.13, 0.14]),
        audit={},
    )
    gross_bp = -0.5 * returns_bp[1]
    np.testing.assert_allclose(
        pnl_month(market, 0, 1, -0.5, 0.5, desk_order_bp=1.0, avoids_eom=False),
        (gross_bp, gross_bp - 2, gross_bp - 0.11 - 0.5 * (0.12 + 0.22), 1),
    )
    np.testing.assert_allclose(
        pnl_month(market, 0, 1, -0.5, 0.0, desk_order_bp=1.0, avoids_eom=True),
        (gross_bp, gross_bp - 1, gross_bp - 0.5 * (0.11 + 0.12), 0),
    )


def verify_macro_fixture() -> None:
    """Check as-of equality, log inflation, prefix OLS and forward-label availability."""
    available = pd.date_range("2020-02-01", periods=5, tz="UTC")
    decisions = available.take([2, 3])
    np.testing.assert_array_equal(
        asof_rows(available, np.asarray([1, 1, 0, 1, 1], dtype=bool), decisions), [1, 3]
    )
    months = pd.period_range("2000-01", periods=160, freq="M")
    cpi = pd.Series(100 * np.exp(0.001 * np.arange(len(months))), index=months)
    np.testing.assert_allclose(trend_inflation_pct(cpi, months[-10:], INFLATION_DECAY), 1.2)
    x = np.arange(4, dtype=np.float64)
    y = (2 + 3 * x + np.asarray([1, -1, -1, 1]))[:, None]
    cycle_pct, z, slopes = expanding_cycles(x, y)
    np.testing.assert_allclose(
        [cycle_pct[-1, 0], z[-1, 0], slopes[-1, 0]], [1.0, math.sqrt(3) / 2, 3.0]
    )
    rng = np.random.default_rng(428)
    cycles_pct = rng.normal(size=(48, len(MATURITIES)))
    exact_fit_pct = 1.7 + cycles_pct @ np.arange(1, 6, dtype=np.float64)
    labels_pct = np.r_[np.full(12, np.nan), exact_fit_pct[:-12]]
    common_z = common_factor_z(cycles_pct, labels_pct)
    expected_z = exact_fit_pct[40] / exact_fit_pct[18:40].std(ddof=1)
    np.testing.assert_allclose(common_z[40], expected_z)
    labels_pct[41:] *= -7
    np.testing.assert_array_equal(common_factor_z(cycles_pct, labels_pct)[:41], common_z[:41])


def history_audit(
    curve: CurvePanel,
    history: pd.DatetimeIndex,
    decisions: pd.DatetimeIndex,
    cpi: pd.Series[float],
    signals: pd.DataFrame,
) -> dict[str, object]:
    """Expose only date/coverage metadata and estimated coefficients, with no curve levels."""
    start = len(history) - len(decisions)
    observations = curve.y5_observation_dates[start:].tz_localize(None)
    local_dates = decisions.tz_convert(NY).tz_localize(None).normalize()
    age = (local_dates - observations).days.to_numpy()
    available = curve.y5_available_at[start:]
    example_months = ("2010-06", "2014-12", "2018-12", "2020-06", "2022-11", "2022-12")
    positions = month_labels(decisions).get_indexer(pd.PeriodIndex(example_months, freq="M"))
    examples = decisions.take(positions)
    b = signals.loc[examples, "base_b"].to_numpy(dtype=np.float64)
    coefficients = {date_label(day): float(slope) for day, slope in zip(examples, b, strict=True)}
    return {
        "first_history_decision": date_label(history[0]),
        "last_history_decision": date_label(history[-1]),
        "history_months": len(history),
        "pre_extract_last_weekday_decisions": start,
        "first_cpi_observation_month": str(cpi.index[0]),
        "last_cpi_observation_month": str(cpi.index[-1]),
        "gsw_curve_age_calendar_days_min_median_max": [
            int(age.min()),
            float(np.median(age)),
            int(age.max()),
        ],
        "gsw_min_minutes_since_available_at": float((decisions - available).min() / ONE_MINUTE),
        "base_regression_b_by_date": coefficients,
    }


def execution_audit(calendar: Calendar, market: Market) -> dict[str, object]:
    """Record scheduled month-end gaps, delayed fills and rolls on effective rebalance dates."""
    intervals = plan_intervals(calendar, market.clock, avoids_eom=False)
    actual = market.clock.marks_utc.take(intervals.entries)
    return {
        **market.audit,
        "month_end_rebalances_with_roll": int(market.clock.rolls[intervals.entries].sum()),
        "delayed_month_end_marks": {
            date_label(decision): date_label(entry)
            for decision, entry in zip(calendar.decisions_utc, actual, strict=True)
            if decision != entry
        },
    }


def gather_results(
    runs: RuleRuns,
    summaries: dict[str, dict[str, Summary]],
    calendar: Calendar,
    markets: dict[str, Market],
    inference: Inference,
) -> dict[str, object]:
    """Assemble publishable results, using only the development and validation runs."""
    h1 = summaries[H1.candidate_id]
    p_values = secondary_p_values(summaries, inference)
    return {
        "H1": h1,
        "benchmarks": {rule.candidate_id: summaries[rule.candidate_id] for rule in BENCHMARKS},
        "paired_desk_net_H1_minus_benchmark": {
            rule.candidate_id: {
                name: paired_comparison(
                    runs[H1.candidate_id][name], runs[rule.candidate_id][name], inference
                )
                for name in SAMPLES
            }
            for rule in BENCHMARKS
        },
        "diagnostics": {
            name: diagnostics(runs[H1.candidate_id][name], calendar, markets["ZF"])
            for name in SAMPLES
        },
        "secondary_family": {
            rule.candidate_id: {
                "development": summaries[rule.candidate_id]["development"],
                **p_values[rule.candidate_id],
            }
            for rule in SECONDARY
        },
        "kill_criteria": kill_criteria(h1),
        "deflated_sharpe": deflated_sharpe(runs, inference),
        "n_variants_evaluated": 1 + len(SECONDARY),
        "n_candidate_rules_logged_including_benchmarks": len(runs),
        "n_rule_window_trials": sum(map(len, runs.values())),
    }


def load_macro(
    expected: dict[str, int], holdout_start: pd.Timestamp
) -> tuple[pd.DataFrame, pd.Series[float]]:
    """Load the frozen curves and CPI and reject coverage inconsistent with the manifest."""
    curves = cycle1.gsw()
    raw_cpi = cycle1.core_cpi()
    cpi_index = pd.DatetimeIndex(raw_cpi["date"]).to_period("M")
    cpi = pd.Series(raw_cpi["core_cpi"].to_numpy(dtype=np.float64), index=cpi_index)
    if (
        len(curves) != expected["curves/gsw"]
        or len(cpi) != expected["macro/core_cpi"]
        or curves["available_at"].ge(holdout_start).any()
        or cpi.index[-1] != pd.Period(holdout_start.date(), freq="M") - 2
    ):
        msg = "Macro coverage disagrees with the frozen manifest or the start of the holdout"
        raise ValueError(msg)
    return curves, cpi


def load_markets(
    calendar: Calendar, expected: dict[str, int], holdout_start: pd.Timestamp
) -> dict[str, Market]:
    """Load only the registered ZF/ZN bars and outright tick metadata from the extract."""
    instruments = pd.read_parquet(
        cycle1.study_dir() / "instruments.parquet",
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "min_price_increment",
        ],
        filters=[("root", "in", list(DURATION))],
    )
    markets = {}
    for root in DURATION:
        bars = cycle1.bars_1m(root)
        if len(bars) != expected[f"bars_1m/{root}"]:
            msg = f"{root} row count disagrees with the manifest"
            raise ValueError(msg)
        markets[root] = build_market(root, bars, calendar, instruments, holdout_start)
    return markets


def main() -> None:
    """Run known-answer fixtures, frozen replay, coverage and publication checks."""
    verify_return_fixture()
    verify_macro_fixture()
    if sys.argv[1:] == ["--self-test"]:
        return
    if len(sys.argv) != 1:
        msg = "Usage: study.py [--self-test]"
        raise SystemExit(msg)
    windows = registered_windows()
    extract = cycle1.manifest()
    if extract["study"] != "CYCLE-1" or any(
        extract["windows"][name] != dates for name, dates in windows.items()
    ):
        msg = "Wrong study extract or windows"
        raise ValueError(msg)
    holdout = pd.Timestamp(windows["holdout"][0], tz="UTC")
    counts = cast(dict[str, int], extract["counts"])
    calendar = build_calendar(cycle1.sessions())
    expected_months = pd.period_range(windows["development"][0], windows["validation"][1], freq="M")
    if not month_labels(calendar.decisions_utc).equals(expected_months):
        msg = "Calendar coverage disagrees with the registered entry windows"
        raise ValueError(msg)
    history = history_clock(calendar)
    curves, cpi = load_macro(counts, holdout)
    curve = curve_panel(curves, history)
    panel = feature_panel(curve, cpi, history)
    signals = build_signals(panel)
    causal = verify_macro_causality(
        curves, cpi, history, panel=panel, signals=signals, decisions=calendar.decisions_utc
    )
    markets = load_markets(calendar, counts, holdout)
    table = desk_cost.load(cycle1.study_dir() / "desk_cost.toml")
    desk_orders_bp = {root: table[root].order_cost_bp(desk_cost.DECISION_K) for root in DURATION}
    inference = load_inference()
    runs = run_candidates(calendar, signals, markets, desk_orders_bp, windows)
    summaries = {
        rule: {name: summarize(months, inference) for name, months in samples.items()}
        for rule, samples in runs.items()
    }
    results = gather_results(runs, summaries, calendar, markets, inference)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    results.update(
        run_id=RUN_ID,
        code_sha256=code,
        decision_dv01_usd=DV01_USD,
        cost_id="desk-v1",
        stress_cost_id="tick-v1",
        windows={name: windows[name] for name in SAMPLES},
        macro_history=history_audit(curve, history, calendar.decisions_utc, cpi, signals),
        data_audit={root: execution_audit(calendar, market) for root, market in markets.items()},
        causal_checks={**causal, "known_answer_fixtures_passed": True},
    )
    (HERE / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_trials(summaries, code)


if __name__ == "__main__":
    main()
