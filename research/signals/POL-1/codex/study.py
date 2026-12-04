"""Run the frozen POL-1 development and validation study on its isolated extract."""

import hashlib
import json
import math
import runpy
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.gsw import carry_rolldown_bp, zero_yield
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import pol1
from ustalpha.units import spec

NY = ZoneInfo("America/New_York")
RUN_ID = "codex-r1-20261204"
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 11.5}
DV01_USD = desk_cost.DECISION_K * 1_000
BP_PER_RETURN = 10_000
DEADBAND = 0.25
FEE_ROUND_TRIP_USD = 2.50
CURVE = (("ZN", 1), ("ZT", -1))
ID_COLUMNS = ("instrument_id", "symbol")
PRICE_COLUMNS = ("open", "high", "low", "close")
CLOSE_COLUMN = PRICE_COLUMNS.index("close")
FISCAL = "Fiscal Policy (Taxes OR Spending)"
TAX = "3. Taxes"
SPENDING = "4. Government spending"
MONETARY = "2. Monetary policy"
H1 = "POL-1/H1/base"
STATIC = "POL-1/B/static-curve"
VIX = "POL-1/B/vix"

type FloatArray = npt.NDArray[np.float64]
type Leg = tuple[str, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Registered target and signed legs, each per unit of USD 3k DV01."""

    candidate_id: str
    signal: str
    legs: tuple[Leg, ...] = CURVE


SECONDARY = (
    Variant(candidate_id="POL-1/S1/monetary", signal="monetary"),
    Variant(candidate_id="POL-1/S2/daily", signal="daily"),
    Variant(candidate_id="POL-1/S3/zt", signal="gpu", legs=(("ZT", 1),)),
    Variant(candidate_id="POL-1/S4/zn", signal="gpu", legs=(("ZN", 1),)),
    Variant(candidate_id="POL-1/S5/zfzb", signal="gpu", legs=(("ZB", 1), ("ZF", -1))),
    Variant(candidate_id="POL-1/S6/z60", signal="z60"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive UTC dates of scheduled decisions scored in one sample."""

    start: pd.Timestamp
    end: pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """UTC date labels for extracted sessions, decisions and feature warm-up."""

    sessions: pd.DatetimeIndex
    decisions: pd.DatetimeIndex
    history_sessions: pd.DatetimeIndex
    history_decisions: pd.DatetimeIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Categorical observations by month, daily observations by UTC date label."""

    categorical: pd.DataFrame
    daily: pd.Series[float]
    vix: pd.Series[float]


class Statistics(TypedDict):
    """Entry points from the repository's tested quant-alpha research toolkit."""

    nw_t_mean: Callable[[FloatArray, int], float]
    long_run_var: Callable[[FloatArray, int], float]
    adjust_pvalues: Callable[[list[float], str], list[float]]
    dsr: Callable[[FloatArray, int, float], dict[str, float]]


class PnlMetrics(TypedDict):
    """Monthly P&L and inference on the dates in a single sample."""

    months: int
    mean_bp_per_month: float
    mean_usd_per_month: float
    nw_lag: int
    nw_t: float | None
    nw_95_ci_bp: list[float] | None
    annualized_sharpe: float | None
    hit_rate: float


class PnlSummary(PnlMetrics):
    """Monthly P&L with concentration and decision-year attribution."""

    concentration: dict[str, object]
    by_year: dict[str, PnlMetrics]


class SampleResult(TypedDict):
    """Evidence for one candidate in one window, at the registered order size."""

    decision_months: int
    months: int
    exclusions: list[dict[str, str]]
    mean_abs_w: float
    share_long: float
    share_short: float
    share_flat: float
    turnover_units: float
    turnover_units_per_month: float
    decision_rebalances: int
    gross: PnlSummary
    desk_net: PnlSummary
    stress_net: PnlSummary


def require(condition: bool, message: str) -> None:
    """Fail on an input or accounting invariant, including under optimized Python."""
    if not condition:
        raise ValueError(message)


def day_index(values: pd.Series[Any] | pd.Index[Any]) -> pd.DatetimeIndex:
    """Encode exchange date labels at midnight UTC, independently of mark time."""
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True)).normalize()


def months(dates: pd.DatetimeIndex) -> pd.PeriodIndex:
    """Map UTC date labels to calendar months."""
    return dates.tz_localize(None).to_period("M")


def mark_times(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Convert date labels to their 15:00 New York timestamps in UTC."""
    local = dates.tz_localize(None) + pd.Timedelta(hours=15)
    return local.tz_localize(NY).tz_convert("UTC")


def last_session(dates: pd.DatetimeIndex, period: str) -> pd.DatetimeIndex:
    """Return the final session date label of each calendar month or week."""
    labels = dates.tz_localize(None).to_period(period)
    return pd.DatetimeIndex(pd.Series(dates).groupby(labels).last())


def _windows() -> tuple[dict[str, Window], pd.Timestamp, str]:
    registered = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["pol1"]
    manifest = pol1.manifest()
    require(manifest["study"] == "POL-1", "The extract is not the registered POL-1 snapshot")
    require(manifest["windows"] == registered, "Extract and registered POL-1 windows differ")
    holdout_start = pd.Timestamp(registered["holdout"][0], tz="UTC")
    window = {
        key: Window(start=pd.Timestamp(a, tz="UTC"), end=pd.Timestamp(b, tz="UTC"))
        for key in ("development", "validation")
        for a, b in (registered[key],)
    }
    return window, holdout_start, str(manifest["epu_downloaded"])


def _observation_dates(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    index = day_index(frame["date"])
    require(bool(len(index)) and not index.has_duplicates, f"{name} dates missing or repeated")
    return frame.drop(columns="date").set_axis(index).sort_index()


def _load_inputs(holdout: pd.Timestamp) -> Inputs:
    cat = _observation_dates(pol1.epu_categorical(), "categorical EPU")
    cat = cat.loc[:, [FISCAL, TAX, SPENDING, MONETARY]].set_axis(months(day_index(cat.index)))
    daily = _observation_dates(pol1.epu_daily(), "daily EPU")["epu_daily"]
    vix = _observation_dates(pol1.vix(), "VIX")["vix"]
    end_month = holdout.tz_localize(None).to_period("M") - 2
    expected = pd.period_range("1985-01", end_month, freq="M")
    require(cat.index.equals(expected), "Categorical history is incomplete or reaches the holdout")
    require(daily.index.max() < holdout and vix.index.max() < holdout, "Future index observations")
    for name, data in (("categorical", cat), ("daily", daily), ("VIX", vix)):
        values = data.to_numpy(dtype=np.float64)
        require(bool(np.all(np.isfinite(values) & (values > 0))), f"Invalid {name} index value")
    return Inputs(categorical=cat, daily=daily, vix=vix)


def _clock(inputs: Inputs, windows: Mapping[str, Window], holdout: pd.Timestamp) -> Clock:
    sessions = day_index(pol1.sessions()["session_date"]).sort_values()
    require(not sessions.has_duplicates and sessions.max() < holdout, "Invalid session calendar")
    decisions = last_session(sessions, "M")
    first = windows["development"].start.tz_localize(None).to_period("M")
    last = windows["validation"].end.tz_localize(None).to_period("M")
    require(months(decisions).equals(pd.period_range(first, last, freq="M")), "Calendar month gap")
    # The extract has no exchange calendar before June 2010. The proxy is used for features only.
    weekdays = pd.bdate_range(
        inputs.daily.index.min(), sessions[0] - pd.Timedelta(days=1), tz="UTC"
    )
    history = day_index(weekdays.append(sessions))
    return Clock(
        sessions=sessions,
        decisions=decisions,
        history_sessions=history,
        history_decisions=last_session(history, "M"),
    )


def _expanding_z(values: pd.Series[float], *, include_observation: bool) -> pd.Series[float]:
    expanding = values.expanding(min_periods=2)
    mean, sd = expanding.mean(), expanding.std(ddof=1)
    if not include_observation:
        mean, sd = mean.shift(), sd.shift()
    return (values - mean) / sd.mask(sd == 0)


def _vix_at_decisions(vix: pd.Series[float], dates: pd.DatetimeIndex) -> pd.Series[float]:
    # A close dated on the decision date is usable from the next session.
    source_index = pd.DatetimeIndex(vix.index)
    previous = source_index.searchsorted(dates, side="left") - 1
    source_days = source_index.take(previous)
    valid = (previous >= 0) & (months(source_days) == months(dates))
    return pd.Series(vix.to_numpy()[previous], index=dates, dtype=np.float64).where(valid)


def _log(values: pd.Series[float]) -> pd.Series[float]:
    return pd.Series(np.log(values.to_numpy(dtype=np.float64)), index=values.index)


def signals(inputs: Inputs, clock: Clock) -> pd.DataFrame:
    """Build registered z-scores from sources usable by each 15:00 decision."""
    cat = inputs.categorical
    gpu = _log(0.50 * cat[FISCAL] + 0.25 * cat[TAX] + 0.25 * cat[SPENDING])
    monetary = _log(cat[MONETARY])
    trailing = gpu.rolling(60, min_periods=60)
    previous_months = months(clock.decisions) - 1
    daily_21 = inputs.daily.reindex(clock.history_sessions).rolling(21, min_periods=21).mean()
    daily_21 = daily_21.shift().reindex(clock.history_decisions)
    vix_log = _log(_vix_at_decisions(inputs.vix, clock.history_decisions))
    table = pd.DataFrame(
        {
            "gpu": _expanding_z(gpu, include_observation=True).reindex(previous_months).to_numpy(),
            "monetary": (
                _expanding_z(monetary, include_observation=True).reindex(previous_months).to_numpy()
            ),
            "z60": (
                ((gpu - trailing.mean()) / trailing.std(ddof=1)).reindex(previous_months).to_numpy()
            ),
            "daily": _expanding_z(daily_21, include_observation=False).reindex(clock.decisions),
            "vix": _expanding_z(vix_log, include_observation=False).reindex(clock.decisions),
        },
        index=clock.decisions,
    )
    require(bool(np.isfinite(table.to_numpy()).all()), "A scheduled decision lacks a valid signal")
    return table


def _held(targets: FloatArray) -> FloatArray:
    held = np.empty_like(targets)
    actual = 0.0
    for i, target in enumerate(targets):
        if abs(target - actual) >= DEADBAND:
            actual = float(target)
        held[i] = actual
    return held


def positions(z_scores: pd.DataFrame) -> pd.DataFrame:
    """Clip z-scores and hold the last traded target until a 0.25-unit change."""
    clipped = z_scores.clip(-1.0, 1.0)
    return pd.DataFrame(
        {col: _held(clipped[col].to_numpy(dtype=np.float64)) for col in clipped},
        index=z_scores.index,
    )


def _check_feature_causality(inputs: Inputs, clock: Clock, z: pd.DataFrame) -> dict[str, int]:
    base = positions(z)
    assert_causal(positions, z.set_axis(mark_times(clock.decisions)))
    rng = np.random.default_rng(20261204)
    n_categorical = n_daily = n_vix = 0
    for date, month in zip(clock.decisions, months(clock.decisions), strict=True):
        cat_future = inputs.categorical.index >= month
        daily_future = inputs.daily.index >= date
        vix_future = inputs.vix.index >= date
        categorical = inputs.categorical.copy()
        daily, vix = inputs.daily.copy(), inputs.vix.copy()
        categorical.loc[cat_future, :] *= rng.uniform(
            3.0, 17.0, (int(cat_future.sum()), len(categorical.columns))
        )
        daily.loc[daily_future] *= rng.uniform(3.0, 17.0, int(daily_future.sum()))
        vix.loc[vix_future] *= rng.uniform(3.0, 17.0, int(vix_future.sum()))
        altered = signals(Inputs(categorical=categorical, daily=daily, vix=vix), clock)
        pd.testing.assert_frame_equal(altered.loc[:date], z.loc[:date], check_exact=True)
        pd.testing.assert_frame_equal(
            positions(altered).loc[:date], base.loc[:date], check_exact=True
        )
        n_categorical += int(cat_future.sum()) * len(categorical.columns)
        n_daily += int(daily_future.sum())
        n_vix += int(vix_future.sum())
    return {
        "scheduled_cutoffs": len(clock.decisions),
        "categorical_cells_corrupted": n_categorical,
        "daily_epu_values_corrupted": n_daily,
        "vix_values_corrupted": n_vix,
    }


def _c1_marks(bars: pd.DataFrame) -> pd.DataFrame:
    """Select marks by clock and contract only, leaving raw row numbers as keys."""
    local = bars["ts"].dt.tz_convert(NY)
    marked: pd.DataFrame = bars.loc[
        local.dt.hour.eq(14), ["ts", "session_date", *ID_COLUMNS, "is_front"]
    ].assign(date=lambda f: day_index(f["session_date"]))
    require(
        not marked.duplicated(["ts", *ID_COLUMNS]).any(), "Duplicate dated-contract minute bars"
    )
    local_dates = marked["ts"].dt.tz_convert(NY).dt.tz_localize(None)
    require(day_index(local_dates).equals(day_index(marked["date"])), "Mark in wrong CME session")
    return marked.drop_duplicates(["date", *ID_COLUMNS], keep="last")


def _roll_plan(marks: pd.DataFrame) -> pd.DataFrame:
    """Pair each front close with the contract held after its mark, on dated keys."""
    keyed = marks.assign(row=marks.index)
    front = keyed.loc[keyed["is_front"]].sort_values("date").set_index("date")
    require(not front.index.has_duplicates and len(front) > 1, "Invalid front mark coverage")
    front_keys = front.loc[:, list(ID_COLUMNS)]
    next_keys = front_keys.shift(-1)
    rolled = next_keys.notna().all(axis=1) & front_keys.ne(next_keys).any(axis=1)
    after_keys = front_keys.where(~rolled, next_keys).reset_index()
    mark_rows = keyed.set_index(["date", *ID_COLUMNS])["row"]
    after_rows = mark_rows.reindex(pd.MultiIndex.from_frame(after_keys))
    require(not after_rows.isna().any(), "A C1 roll is missing its incoming contract mark")
    after_keys = after_keys.set_index("date")
    require(
        bool((after_keys.iloc[:-1].to_numpy() == front_keys.iloc[1:].to_numpy()).all()),
        "A return would cross a dated contract roll",
    )
    return pd.DataFrame(
        {
            "front_row": front["row"],
            "after_row": after_rows.to_numpy(dtype=np.intp),
            "rolled": rolled,
        },
        index=front.index,
    )


def _reference_ticks(root: str, selected: pd.DataFrame, refs: pd.DataFrame) -> pd.Series[float]:
    ref = refs.loc[refs["root"].eq(root)]
    trades = selected.assign(row=selected.index).merge(
        ref, on=list(ID_COLUMNS), how="left", validate="many_to_many"
    )
    in_date = (
        trades["first_seen"].le(trades["date"])
        & trades["last_seen"].ge(trades["date"])
        & trades["expiration"].ge(trades["date"])
    )
    tick = trades.loc[in_date].set_index("row")["min_price_increment"]
    require(not tick.index.has_duplicates, f"{root} has ambiguous dated tick metadata")
    tick = tick.reindex(selected.index)
    require(
        bool(np.all(np.isfinite(tick.to_numpy()) & tick.gt(0))),
        f"{root} lacks a valid tick on a traded contract/date",
    )
    return tick


def _daily_steps(
    root: str, plan: pd.DataFrame, close: FloatArray, tick_points: pd.Series[float]
) -> pd.DataFrame:
    front_rows = plan["front_row"].to_numpy(dtype=np.intp)
    after_rows = plan["after_row"].to_numpy(dtype=np.intp)
    front_close, after_close = close[front_rows], close[after_rows]
    conversion = BP_PER_RETURN / DURATION[root]
    fee_points = FEE_ROUND_TRIP_USD / spec(root).point_usd
    front_half_bp = (
        (tick_points.loc[front_rows].to_numpy() + fee_points) * 0.5 * conversion / front_close
    )
    after_half_bp = (
        (tick_points.loc[after_rows].to_numpy() + fee_points) * 0.5 * conversion / after_close
    )
    return pd.DataFrame(
        {
            "long_bp": np.r_[np.nan, (front_close[1:] / after_close[:-1] - 1) * conversion],
            "rebalance_tick_bp": after_half_bp,
            "roll_tick_bp": np.where(plan["rolled"], front_half_bp + after_half_bp, 0.0),
            "rolled": plan["rolled"],
        },
        index=plan.index,
    )


def _check_price_causality(
    root: str,
    plan: pd.DataFrame,
    tick: pd.Series[float],
    base: pd.DataFrame,
    bars: pd.DataFrame,
    *,
    decisions: pd.DatetimeIndex,
) -> int:
    price = bars.loc[:, list(PRICE_COLUMNS)].to_numpy(dtype=np.float64)
    require(bool(np.all(np.isfinite(price) & (price > 0))), f"Invalid {root} OHLC values")
    times = pd.DatetimeIndex(bars["ts"])
    boundaries = times.searchsorted(mark_times(decisions), side="left")
    # A minute stamped 15:00 closes at 15:01. Restore the newly known block at each cutoff.
    # Each suffix is the same as a fresh shock to every future raw OHLC cell.
    prev = int(boundaries[0])
    altered = price.copy()
    rng = np.random.default_rng(20261204)
    altered[prev:] *= rng.uniform(1.5, 2.5, (len(bars) - prev, 1))
    for date, boundary in zip(decisions, boundaries, strict=True):
        altered[prev:boundary] = price[prev:boundary]
        shocked = _daily_steps(root, plan, altered[:, CLOSE_COLUMN], tick)
        pd.testing.assert_frame_equal(shocked.loc[:date], base.loc[:date], check_exact=True)
        prev = int(boundary)
    return int((len(bars) - boundaries).sum()) * len(PRICE_COLUMNS)


def _load_reference() -> pd.DataFrame:
    refs = pd.read_parquet(
        pol1.study_dir() / "instruments.parquet",
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "expiration",
            "min_price_increment",
        ],
        filters=[("root", "in", list(pol1.ROOTS)), ("instrument_class", "=", "F")],
    ).rename(columns={"raw_symbol": "symbol"})
    return refs.assign(
        **{name: day_index(refs[name]) for name in ("first_seen", "last_seen", "expiration")}
    )


def _load_root(
    root: str, refs: pd.DataFrame, clock: Clock, holdout: pd.Timestamp
) -> tuple[pd.DataFrame, dict[str, object]]:
    bars = pol1.bars_1m(root).reset_index(drop=True)
    ts = pd.DatetimeIndex(bars["ts"])
    require(
        ts.tz is not None and ts.is_monotonic_increasing and ts[-1] < holdout,
        f"Invalid or out-of-window {root} timestamps",
    )
    marks = _c1_marks(bars)
    plan = _roll_plan(marks)
    traded_rows = np.union1d(plan["front_row"], plan["after_row"])
    tick = _reference_ticks(root, marks.loc[traded_rows], refs)
    daily = _daily_steps(root, plan, bars["close"].to_numpy(dtype=np.float64), tick)
    dates = day_index(daily.index)
    require(dates.difference(clock.sessions).empty, f"{root} mark outside the extract calendar")
    n_shocked = _check_price_causality(root, plan, tick, daily, bars, decisions=clock.decisions)
    return daily, {
        "front_mark_sessions": len(daily),
        "sessions_without_front_mark": len(clock.sessions.difference(dates)),
        "front_fallback_marks": int(marks.loc[plan["front_row"], "ts"].dt.minute.ne(59).sum()),
        "roll_incoming_fallback_marks": int(
            marks.loc[plan.loc[plan["rolled"], "after_row"], "ts"].dt.minute.ne(59).sum()
        ),
        "rolls": int(plan["rolled"].sum()),
        "future_ohlc_cells_corrupted": n_shocked,
    }


def _fill_dates(
    decisions: pd.DatetimeIndex, legs: Sequence[pd.DataFrame]
) -> pd.Series[pd.Timestamp]:
    common = day_index(legs[0].index)
    for leg in legs[1:]:
        common = common.intersection(day_index(leg.index))
    # Hold the old basket until a mark on all legs is available at or after the decision.
    return pd.Series(common, index=common).reindex(decisions, method="bfill")


def replay(
    weight: pd.Series[float],
    legs: Sequence[Leg],
    market: Mapping[str, pd.DataFrame],
    order_bp: Mapping[str, float],
) -> pd.DataFrame:
    """Book monthly yield-bp P&L from consecutive C1 fills after scheduled decisions."""
    fill = _fill_dates(day_index(weight.index), [market[root] for root, _ in legs])
    ledger = pd.DataFrame(
        {
            "fill_date": fill,
            "exit_date": fill.shift(-1),
            "weight": weight,
            "turnover": weight.diff().fillna(weight).abs(),
        }
    )
    scored = ledger["exit_date"].notna()
    start, end = ledger.loc[scored, "fill_date"], ledger.loc[scored, "exit_date"]
    require(bool((start < end).all()), "Two monthly decisions overlap at one executable mark")
    w = ledger.loc[scored, "weight"]
    turnover = ledger.loc[scored, "turnover"]
    gross = pd.Series(0.0, index=w.index)
    desk_paid = gross.copy()
    tick_paid = gross.copy()
    for root, sign in legs:
        day = market[root]
        cumulative = day[["long_bp", "roll_tick_bp", "rolled"]].fillna(0).cumsum()
        interval = cumulative.loc[end].to_numpy() - cumulative.loc[start].to_numpy()
        leg_return, roll_ticks, rolls = interval.T
        contribution = w * sign * leg_return
        ledger.loc[scored, f"{root}_long_bp"] = leg_return
        ledger.loc[scored, f"{root}_gross_bp"] = contribution
        leg_paid = order_bp[root] * (turnover + 2 * w.abs() * rolls)
        ledger.loc[scored, f"{root}_net_bp"] = contribution - leg_paid
        gross += contribution
        desk_paid += leg_paid
        tick_paid += (
            turnover * day.loc[start, "rebalance_tick_bp"].to_numpy() + w.abs() * roll_ticks
        )
    ledger.loc[scored, "gross_bp"] = gross
    ledger.loc[scored, "net_bp"] = gross - desk_paid
    ledger.loc[scored, "stress_bp"] = gross - tick_paid
    net_legs = [f"{root}_net_bp" for root, _ in legs]
    np.testing.assert_allclose(
        ledger.loc[scored, net_legs].sum(axis=1), gross - desk_paid, atol=1e-12
    )
    require(
        bool(np.isfinite(ledger.loc[scored, ["gross_bp", "net_bp", "stress_bp"]]).all().all()),
        "Nonfinite P&L on a scored month",
    )
    return ledger


def _check_accounting() -> None:
    days = pd.date_range("2022-07-05", periods=5, tz="UTC")
    times = mark_times(days)
    bar_days = days.take([0, 2, 2, 2, 3, 4])
    bar_times = times.take([0, 2, 2, 2, 3, 4]) - pd.to_timedelta([1, 18, 1, 0, 1, 1], unit="min")
    bars = pd.DataFrame(
        {
            "ts": bar_times,
            "session_date": bar_days,
            "instrument_id": [42] * 6,
            "symbol": ["ZTU2", "ZTU2", "ZTZ2", "ZTU2", "ZTZ2", "ZTZ2"],
            "is_front": [True, True, False, True, True, True],
            "close": [100.0, 102.0, 200.0, 999.0, 204.0, 204.0],
        }
    )
    marks = _c1_marks(bars)
    require(marks.index.tolist() == [0, 1, 2, 4, 5], "C1 fallback or mark boundary failed")
    plan = _roll_plan(marks)
    tick = pd.Series(1 / 256, index=marks.index)
    daily = _daily_steps("ZT", plan, bars["close"].to_numpy(dtype=np.float64), tick)
    gain_bp = 0.02 * BP_PER_RETURN / DURATION["ZT"]
    np.testing.assert_allclose(daily["long_bp"].iloc[1:], [gain_bp, gain_bp, 0])
    require(daily.index[daily["rolled"]].equals(days[[2]]), "Roll is booked on the wrong day")
    np.testing.assert_allclose(_held(np.array([0.24, 0.25, 0.49, -0.5])), [0, 0.25, 0.25, -0.5])
    # Missing scheduled mark, old position rolled first, then a full reversal in the new contract.
    weight = pd.Series([0.5, -0.5, -0.5], index=days[[0, 1, 3]])
    ledger = replay(weight, (("ZT", 1),), {"ZT": daily}, {"ZT": 0.2})
    require(ledger["fill_date"].iloc[1] == days[2], "Missing-mark fill was backdated")
    np.testing.assert_allclose(ledger["gross_bp"].iloc[:2], [0.5 * gain_bp, -0.5 * gain_bp])
    np.testing.assert_allclose(
        (ledger["gross_bp"] - ledger["net_bp"]).iloc[:2], [0.5 * 0.2 + 2 * 0.5 * 0.2, 0.2]
    )
    half_points = (1 / 256 + FEE_ROUND_TRIP_USD / spec("ZT").point_usd) / 2
    half_per_price_bp = half_points * BP_PER_RETURN / DURATION["ZT"]
    np.testing.assert_allclose(
        (ledger["gross_bp"] - ledger["stress_bp"]).iloc[:2],
        half_per_price_bp * np.array([0.5 / 100 + 0.5 * (1 / 102 + 1 / 200), 1 / 200]),
    )
    require(pd.isna(ledger["net_bp"].iloc[-1]), "An unobserved exit was scored")


def _scored_window(
    replayed: pd.DataFrame, window: Window
) -> tuple[pd.DataFrame, list[dict[str, str]]]:
    sample = replayed.loc[window.start : window.end]
    expected = pd.period_range(window.start.date(), window.end.date(), freq="M")
    require(months(day_index(sample.index)).equals(expected), "Window has missing decisions")
    scored = sample.loc[sample["exit_date"].notna()]
    missing = sample.index.difference(scored.index)
    require(
        missing.empty or missing.equals(replayed.index[-1:]),
        "A nonterminal monthly decision cannot be scored",
    )
    exclusions = [
        {"decision_date": day.date().isoformat(), "reason": "no next decision mark in extract"}
        for day in day_index(missing)
    ]
    require(len(expected) == len(scored) + len(exclusions), "Monthly accounting failed")
    return scored, exclusions


def _nw_lag(n: int) -> int:
    return max(2, int(4 * (n / 100) ** (2 / 9)))


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _metrics(pnl: pd.Series[float], stats: Statistics) -> PnlMetrics:
    a = np.asarray(pnl, dtype=np.float64)
    n = len(a)
    require(n > 0 and bool(np.isfinite(a).all()), "Empty or invalid monthly P&L")
    lag = _nw_lag(n)
    mean = float(a.mean())
    nw_t = _finite(stats["nw_t_mean"](a, lag))
    variance = stats["long_run_var"](a, lag)
    spread = float(norm.ppf(0.975)) * math.sqrt(variance / n) if variance > 0 else None
    sd = float(a.std(ddof=1)) if n > 1 else 0.0
    return {
        "months": n,
        "mean_bp_per_month": mean,
        "mean_usd_per_month": mean * DV01_USD,
        "nw_lag": lag,
        "nw_t": nw_t,
        "nw_95_ci_bp": None if spread is None else [mean - spread, mean + spread],
        "annualized_sharpe": mean / sd * math.sqrt(12) if sd > 0 else None,
        "hit_rate": float((a > 0).mean()),
    }


def _extreme(pnl: pd.Series[float], date: pd.Timestamp) -> dict[str, float | str]:
    return {
        "decision_date": date.date().isoformat(),
        "bp": float(pnl.loc[date]),
        "mean_without_bp_per_month": float(pnl.drop(date).mean()),
    }


def _pnl_summary(pnl: pd.Series[float], stats: Statistics) -> PnlSummary:
    years = day_index(pnl.index).year
    annual = {str(year): _metrics(pnl.loc[years == year], stats) for year in years.unique()}
    omitted_t = {
        str(year): _metrics(pnl.loc[years != year], stats)["nw_t"]
        for year in years.unique()
        if bool(np.any(years != year))
    }
    finite_t = [value for value in omitted_t.values() if value is not None]
    return {
        **_metrics(pnl, stats),
        "concentration": {
            "best": _extreme(pnl, cast("pd.Timestamp", pnl.idxmax())),
            "worst": _extreme(pnl, cast("pd.Timestamp", pnl.idxmin())),
            "leave_one_year_out_t": omitted_t,
            "leave_one_year_out_t_range": [min(finite_t), max(finite_t)] if finite_t else None,
        },
        "by_year": annual,
    }


def _summary(
    scored: pd.DataFrame, exclusions: list[dict[str, str]], stats: Statistics
) -> SampleResult:
    w, turn = scored["weight"], scored["turnover"]
    return {
        "decision_months": len(scored) + len(exclusions),
        "months": len(scored),
        "exclusions": exclusions,
        "mean_abs_w": float(w.abs().mean()),
        "share_long": float(w.gt(0).mean()),
        "share_short": float(w.lt(0).mean()),
        "share_flat": float(w.eq(0).mean()),
        "turnover_units": float(turn.sum()),
        "turnover_units_per_month": float(turn.mean()),
        "decision_rebalances": int(turn.gt(0).sum()),
        "gross": _pnl_summary(scored["gross_bp"], stats),
        "desk_net": _pnl_summary(scored["net_bp"], stats),
        "stress_net": _pnl_summary(scored["stress_bp"], stats),
    }


def _available_carry_targets(clock: Clock) -> pd.Series[float]:
    weekly = last_session(clock.sessions, "W-FRI")
    decisions = mark_times(weekly)
    curves = pol1.gsw().set_index("available_at").sort_index()
    curve_terms = pd.DataFrame(
        {
            "spread_bp": carry_rolldown_bp(curves, 7.0, 1) - carry_rolldown_bp(curves, 1.9, 1),
            "funding_pct": zero_yield(curves, 1 / 12),
        }
    ).dropna()
    known = curve_terms.reindex(decisions, method="ffill")
    effr = _observation_dates(pol1.effr(), "EFFR")["effr"]
    # Map each fixing to the next Federal Reserve business date, never the observation date.
    fed = pd.date_range(
        effr.index.min(),
        clock.sessions[-1] + pd.Timedelta(days=7),
        freq=pd.offsets.CustomBusinessDay(calendar=USFederalHolidayCalendar()),
    )
    available = fed.take(fed.searchsorted(day_index(effr.index), side="right"))
    effective = effr.set_axis(available).groupby(level=0).last().reindex(weekly, method="ffill")
    funding_adjustment = (known["funding_pct"].to_numpy() - effective.to_numpy()) * 100 / 12
    carry = known["spread_bp"].to_numpy() + funding_adjustment * (1 / 7.0 - 1 / 1.9)
    require(bool(np.isfinite(carry).all()), "CARRY-1 reconstruction lacks a usable curve/fixing")
    return pd.Series(np.where(carry > 0, 1.0, -1.0), index=weekly)


def _comparison_positions(clock: Clock, zt: pd.DataFrame) -> pd.DataFrame:
    all_dates = pd.Series(clock.sessions, index=clock.sessions)
    session_number = all_dates.groupby(months(clock.sessions)).cumcount() + 1
    hlw_days = day_index(all_dates.loc[session_number == 10].index)
    hlw_signal = -zt["long_bp"].rolling(126, min_periods=126).sum()
    hlw_hold = np.sign(hlw_signal.reindex(hlw_days, method="ffill")).fillna(0.0)
    carry = _available_carry_targets(clock)
    return pd.DataFrame(
        {
            "HLW-1": hlw_hold.reindex(clock.decisions, method="ffill").fillna(0.0),
            "CARRY-1": carry.reindex(clock.decisions, method="ffill"),
        },
        index=clock.decisions,
    )


def _leg_attribution(frame: pd.DataFrame, kind: str) -> dict[str, float | None]:
    long_bp = float(frame[f"ZN_{kind}_bp"].sum())
    short_bp = float(frame[f"ZT_{kind}_bp"].sum())
    total = long_bp + short_bp
    return {
        "ZN_total_bp": long_bp,
        "ZT_total_bp": short_bp,
        "ZN_signed_share": long_bp / total if total != 0 else None,
        "ZT_signed_share": short_bp / total if total != 0 else None,
    }


def _diagnostics(scored: pd.DataFrame, comparisons: pd.DataFrame) -> dict[str, object]:
    peers = comparisons.loc[scored.index]
    correlations = {
        name: {
            "months": int(peers[name].notna().sum()),
            "pearson": _finite(float(scored["weight"].corr(peers[name]))),
        }
        for name in peers
    }
    years = day_index(scored.index).year
    return {
        "position_correlations": correlations,
        "gross_leg_attribution": _leg_attribution(scored, "gross"),
        "desk_net_leg_attribution": _leg_attribution(scored, "net"),
        "ZT_abs_move_lt_1bp_by_year": {
            str(year): {
                "months": len(group),
                "share": float(group["ZT_long_bp"].abs().lt(1).mean()),
            }
            for year, group in scored.groupby(years)
        },
    }


def _month_rows(scored: pd.DataFrame, signals_at_marks: pd.DataFrame) -> list[dict[str, object]]:
    return [
        {
            "decision_date": date.date().isoformat(),
            "entry_date": fill.date().isoformat(),
            "exit_date": end.date().isoformat(),
            "gpu_z": float(z),
            "w": float(w),
            "gross_bp": float(gross),
            "desk_net_bp": float(net),
            "stress_net_bp": float(stress),
        }
        for date, (fill, end, w, gross, net, stress, z) in zip(
            day_index(scored.index),
            scored[["fill_date", "exit_date", "weight", "gross_bp", "net_bp", "stress_bp"]]
            .assign(gpu_z=signals_at_marks["gpu"])
            .itertuples(index=False, name=None),
            strict=True,
        )
    ]


def _gates(primary: Mapping[str, SampleResult]) -> dict[str, object]:
    dev, val = (primary[name]["desk_net"] for name in ("development", "validation"))
    dev_t = dev["nw_t"]
    dev_pass = dev["mean_bp_per_month"] > 0 and dev_t is not None and dev_t >= 1.5
    val_pass = val["mean_bp_per_month"] > 0
    return {
        "development": {
            "rule": "mean net > 0 bp/month and NW t >= 1.5",
            "passed": dev_pass,
            "mean_net_bp_per_month": dev["mean_bp_per_month"],
            "nw_t": dev_t,
        },
        "validation": {
            "rule": "mean net > 0 bp/month",
            "passed": val_pass,
            "mean_net_bp_per_month": val["mean_bp_per_month"],
            "nw_t": val["nw_t"],
        },
        "L1_to_L2": {
            "rule": "both gates pass before blind replication and the owner-only holdout",
            "eligible": dev_pass and val_pass,
            "holdout_run": False,
        },
        "verdict": "eligible_for_L2" if dev_pass and val_pass else "rejected",
    }


def _trial_rows(
    samples: Mapping[str, dict[str, SampleResult]], code_sha: str
) -> list[dict[str, object]]:
    return [
        {
            "candidate_id": candidate,
            "run_id": RUN_ID,
            "sample": window,
            "metric": metric,
            "value": value,
            "unit": unit,
            "n_obs": result["months"],
            "cost_id": "desk-v1",
            "code": code_sha,
            "status": "ok" if value is not None else "failed",
            "note": "registered 3k DV01 per leg" if value is not None else "undefined statistic",
        }
        for candidate, windows in samples.items()
        for window, result in windows.items()
        for metric, unit, value in (
            ("net_bp_per_month", "bp", result["desk_net"]["mean_bp_per_month"]),
            ("nw_t", "t", result["desk_net"]["nw_t"]),
        )
    ]


def _reporting_p(t: float | None) -> float:
    return float(norm.sf(t)) if t is not None else 1.0


def _inference(
    dev_returns: Mapping[str, pd.Series[float]],
    sample_rows: Mapping[str, dict[str, SampleResult]],
    stats: Statistics,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    n = len(dev_returns)
    sharpes = [float(r.mean() / r.std(ddof=1)) for r in dev_returns.values() if r.std(ddof=1) > 0]
    require(len(sharpes) >= 2, "Too few finite development Sharpes to estimate trial dispersion")
    dispersion = float(np.std(sharpes, ddof=1))
    dsr = {
        cid: stats["dsr"](np.asarray(pnl, dtype=np.float64), n, dispersion)
        for cid, pnl in dev_returns.items()
    }
    family = [(v, sample_rows[v.candidate_id]["development"]) for v in SECONDARY]
    raw = [_reporting_p(row["desk_net"]["nw_t"]) for _, row in family]
    adjusted = stats["adjust_pvalues"](raw, "holm")
    secondary = [
        {
            "candidate_id": v.candidate_id,
            "sample": "development",
            "result": row,
            "p_one_sided": p,
            "p_holm": holm,
        }
        for (v, row), p, holm in zip(family, raw, adjusted, strict=True)
    ]
    return {
        "sample": "development",
        "n_trials": n,
        "cross_trial_monthly_sharpe_sd": dispersion,
        "candidate_metrics": dsr,
    }, secondary


def _evaluate(
    clock: Clock,
    market: Mapping[str, pd.DataFrame],
    windows: Mapping[str, Window],
    order_bp: Mapping[str, float],
    *,
    z: pd.DataFrame,
    stats: Statistics,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    w = positions(z)
    primary = replay(w["gpu"], CURVE, market, order_bp)
    base = {name: _scored_window(primary, window) for name, window in windows.items()}
    static_size = float(base["development"][0]["weight"].abs().mean())
    static = replay(pd.Series(static_size, index=w.index), CURVE, market, order_bp)
    benchmarks = {STATIC: static, VIX: replay(w["vix"], CURVE, market, order_bp)}
    samples = {H1: {name: _summary(*parts, stats) for name, parts in base.items()}}
    bench_reports: dict[str, object] = {
        "zero": {
            name: {
                "desk_net": _pnl_summary(frame["net_bp"] * 0.0, stats),
                "H1_minus_zero_is_H1": True,
            }
            for name, (frame, _) in base.items()
        }
    }
    for cid, ledger in benchmarks.items():
        bench = {name: _scored_window(ledger, window) for name, window in windows.items()}
        samples[cid] = {name: _summary(*parts, stats) for name, parts in bench.items()}
        bench_reports[cid] = {
            name: {
                "result": samples[cid][name],
                "H1_minus_benchmark": _pnl_summary(
                    base[name][0]["net_bp"] - frame["net_bp"], stats
                ),
            }
            for name, (frame, _) in bench.items()
        }
    dev_returns = {H1: base["development"][0]["net_bp"]}
    # Keep one extra mark to close the last development month without a validation return.
    dev_end = windows["development"].end
    first_val = w.index[w.index > dev_end][0]
    dev_weights = w.loc[:first_val]
    for v in SECONDARY:
        ledger = replay(dev_weights[v.signal], v.legs, market, order_bp)
        frame, excluded = _scored_window(ledger, windows["development"])
        samples[v.candidate_id] = {"development": _summary(frame, excluded, stats)}
        dev_returns[v.candidate_id] = frame["net_bp"]
    dsr, secondary = _inference(dev_returns, samples, stats)
    peers = _comparison_positions(clock, market["ZT"])
    result = {
        "H1": samples[H1],
        "benchmarks": bench_reports,
        "diagnostics": {name: _diagnostics(frame, peers) for name, (frame, _) in base.items()},
        "H1_monthly": {name: _month_rows(frame, z) for name, (frame, _) in base.items()},
        "secondary": secondary,
        "kill_criteria": _gates(samples[H1]),
        "deflated_sharpe": dsr,
        "n_variants_evaluated": len(dev_returns),
    }
    trial_rows = _trial_rows(samples, hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    return result, trial_rows


def main() -> None:
    """Run checks and write only public, derived results into the worker's folder."""
    _check_accounting()
    windows, holdout, vintage = _windows()
    inputs = _load_inputs(holdout)
    clock = _clock(inputs, windows, holdout)
    feature = signals(inputs, clock)
    feature_audit = _check_feature_causality(inputs, clock, feature)
    refs = _load_reference()
    roots = {root: _load_root(root, refs, clock, holdout) for root in pol1.ROOTS}
    market = {root: parts[0] for root, parts in roots.items()}
    models = desk_cost.load(pol1.study_dir() / "desk_cost.toml")
    order_bp = {root: models[root].order_cost_bp(desk_cost.DECISION_K) for root in pol1.ROOTS}
    stats = cast(
        "Statistics",
        runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py")),
    )
    results, trials = _evaluate(clock, market, windows, order_bp, z=feature, stats=stats)
    results.update(
        {
            "study": "POL-1",
            "run_id": RUN_ID,
            "cost_id": "desk-v1",
            "decision_dv01_usd_per_leg": DV01_USD,
            "stress_cost_id": "tick-v1",
            "epu_vintage": vintage,
            "data_audit": {
                "session_count": len(clock.sessions),
                "price_audit_by_root": {root: parts[1] for root, parts in roots.items()},
                "feature_causality": feature_audit,
                "synthetic_accounting": "passed",
                "holdout_read_or_scored": False,
            },
        }
    )
    out = Path(__file__).resolve().parent
    (out / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (out / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    )


if __name__ == "__main__":
    main()
