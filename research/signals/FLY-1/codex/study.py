"""Reproduce the registered FLY-1 development and validation study from its isolated extract."""

import importlib.util
import json
import math
import sys
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import fly1
from ustalpha.units import spec

type Floats = NDArray[np.float64]
type Integers = NDArray[np.intp]
type Window = tuple[str, str]

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ONE_MINUTE = pd.Timedelta(minutes=1)
BASE_ROOTS = ("ZT", "ZF", "ZN")
ALT_ROOTS = ("ZF", "ZN", "ZB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}
MATURITY = {"ZT": 1.9, "ZF": 4.2, "ZN": 7.0, "ZB": 17.0}
HORIZON_YEARS = 1 / 12
MIN_HISTORY = 104
VALUE_WEEKS = 260
PCA_WEEKS = 52
TRADE_BAND = 0.25
DV01_USD = desk_cost.DECISION_K * 1_000
ROUND_TRIP_FEE_USD = 2.50
PRICES = ("open", "high", "low", "close")
FIT_COLUMNS = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
CANDIDATE_IDS = {
    "H1": "FLY-1/H1/base",
    "S1": "FLY-1/S1/value",
    "S2": "FLY-1/S2/carry",
    "S3": "FLY-1/S3/znbelly",
    "S4": "FLY-1/S4/pca",
    "S5": "FLY-1/S5/monthly",
    "S6": "FLY-1/S6/futvalue",
    "B": "FLY-1/B/static-long-belly",
}
RUN_ID = "codex-r1-20261204"


class Inference(Protocol):
    """Statistics from the quantitative alpha research skill."""

    def long_run_var(self, x: Floats, lags: int) -> float:
        """Return Bartlett long-run variance in squared input units."""

    def nw_t_mean(self, x: Floats, lags: int) -> float:
        """Return the Newey-West t-statistic of the mean."""

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Adjust p-values for the registered family."""

    def dsr(self, r: Floats, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Deflate Sharpe using a hurdle in native period units."""


class Trial(TypedDict):
    """One public metric from a candidate and sample."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


class Performance(TypedDict):
    """Per-period P&L and inference in one window."""

    mean_bp: float
    mean_usd: float
    nw_t: float
    nw_lag: int
    nw_mean_ci95_bp: list[float]
    sharpe_annual: float
    hit_rate: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Scheduled 15:00 New York times, represented in UTC."""

    days: pd.DatetimeIndex
    weekly: pd.DatetimeIndex
    monthly: pd.DatetimeIndex
    decisions: pd.DatetimeIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """Daily bookkeeping and causality replay for one contract root."""

    daily: pd.DataFrame
    poisoned_cumulative_bp: Floats
    fallback_dates: list[str]
    poisoned_prices: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Macro:
    """Raw GSW fit and EFFR inputs with their release clocks."""

    gsw: pd.DataFrame
    funding_pct: pd.Series


def iso_dates(index: pd.DatetimeIndex) -> list[str]:
    """Render UTC mark times as New York session dates."""
    return index.tz_convert(NY).strftime("%Y-%m-%d").tolist()


def at_1500(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Convert local date labels to their 15:00 New York mark in UTC."""
    return (dates + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC").as_unit("ns")


def make_clock(sessions: pd.DataFrame, development: Window) -> Clock:
    """Retain all extract session dates, including sessions missing a 15:00 mark."""
    dates = pd.DatetimeIndex(sessions["session_date"]).sort_values()
    assert dates.is_unique
    days = at_1500(dates)
    dates_by_day = pd.Series(dates, index=days)
    weekly = pd.DatetimeIndex(dates_by_day.groupby(dates.to_period("W-FRI")).last())
    monthly = pd.DatetimeIndex(dates_by_day.groupby(dates.to_period("M")).last())
    assert len(weekly) == len(pd.period_range(dates[0], dates[-1], freq="W-FRI"))
    weekly = at_1500(weekly)
    # Only S5's development decisions need features. The first later monthly mark closes its book.
    end = monthly.searchsorted(pd.Timestamp(development[1]), side="right")
    monthly = at_1500(monthly[: end + 1])
    return Clock(days=days, weekly=weekly, monthly=monthly, decisions=weekly.union(monthly))


def next_effr_release(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Return 09:00 New York on the next Federal Reserve business day, in UTC."""
    holidays = USFederalHolidayCalendar().holidays(dates.min(), dates.max() + pd.Timedelta(days=7))
    # Reserve Banks open on Fridays preceding Saturday holidays. Juneteenth began in 2022 here.
    holidays = holidays[(holidays.day_of_week != 4) & (holidays != pd.Timestamp("2021-06-18"))]
    business_dates = np.busday_offset(
        dates.to_numpy(dtype="datetime64[D]") + np.timedelta64(1, "D"),
        0,
        roll="forward",
        holidays=holidays.to_numpy(dtype="datetime64[D]"),
    )
    local_times = pd.DatetimeIndex(business_dates) + pd.Timedelta(hours=9)
    return local_times.tz_localize(NY).tz_convert("UTC").as_unit("ns")


def macro_inputs(clock: Clock, inventory: Macro) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Compute the two GSW flies and EFFR-funded carry in bp at each decision."""
    curve = inventory.gsw
    parameters = curve[list(FIT_COLUMNS)]
    valid_fit = parameters.notna().all(axis=1) & (parameters["TAU1"] > 0)
    valid_fit &= (parameters["BETA3"] == 0) | (parameters["TAU2"] > 0)
    usable = curve.loc[valid_fit]
    curve_positions = usable.index.searchsorted(clock.decisions, side="right") - 1
    funding_positions = inventory.funding_pct.index.searchsorted(clock.decisions, side="right") - 1
    assert (curve_positions >= 0).all()
    assert (funding_positions >= 0).all()
    chosen = usable.iloc[curve_positions]
    known_at = pd.DatetimeIndex(chosen.index)
    assert (known_at <= clock.decisions).all()
    assert (inventory.funding_pct.index[funding_positions] <= clock.decisions).all()
    funding_pct = inventory.funding_pct.to_numpy()[funding_positions]
    yields_bp: dict[str, Floats] = {}
    carry_bp: dict[str, Floats] = {}
    for root, maturity in MATURITY.items():
        remaining = maturity - HORIZON_YEARS
        initial_pct = zero_yield(chosen, maturity).to_numpy(dtype=np.float64)
        rolled_pct = zero_yield(chosen, remaining).to_numpy(dtype=np.float64)
        yields_bp[root] = 100 * initial_pct
        carry_bp[root] = (
            100
            / maturity
            * (HORIZON_YEARS * (initial_pct - funding_pct) + remaining * (initial_pct - rolled_pct))
        )
    result = pd.DataFrame(
        {
            "yield_fly_bp": fly_spread(yields_bp, BASE_ROOTS),
            "carry_fly_bp": fly_spread(carry_bp, BASE_ROOTS),
            "alt_yield_fly_bp": fly_spread(yields_bp, ALT_ROOTS),
            "alt_carry_fly_bp": fly_spread(carry_bp, ALT_ROOTS),
        },
        index=clock.decisions,
    )
    assert np.isfinite(result.to_numpy()).all()
    return result, known_at


def fly_spread[T: (Floats, pd.Series)](legs: Mapping[str, T], roots: tuple[str, ...]) -> T:
    """Apply the registered -1, +2, -1 fly."""
    front, belly, back = roots
    return 2 * legs[belly] - legs[front] - legs[back]


def mark_plan(bars: pd.DataFrame, root: str) -> pd.DataFrame:
    """Select C1 closes and assign the roll to the previous marked session."""
    local = bars["ts"].dt.tz_convert(NY)
    allowed = local.dt.hour == 14
    contracts = ["instrument_id", "symbol"]
    mark_key = ["session", *contracts]
    candidates = bars.loc[allowed, ["ts", "session_date", *contracts, "is_front"]].rename(
        columns={"session_date": "session"}
    )
    candidates["session"] = pd.to_datetime(candidates["session"])
    assert not candidates.duplicated(["ts", *mark_key]).any(), root
    assert (local.loc[allowed].dt.tz_localize(None).dt.normalize() == candidates["session"]).all()
    candidates = candidates.reset_index(names="source").drop_duplicates(mark_key, keep="last")
    front: pd.DataFrame = candidates.loc[candidates["is_front"]].reset_index(drop=True).copy()
    assert front["session"].is_unique, root
    assert front["session"].is_monotonic_increasing, root
    next_front = front[contracts].shift(-1)
    rolls = next_front.notna().all(axis=1) & next_front.ne(front[contracts]).any(axis=1)
    incoming = next_front.loc[rolls].assign(session=front.loc[rolls, "session"])
    incoming_source = candidates.set_index(mark_key)["source"].reindex(
        pd.MultiIndex.from_frame(incoming[mark_key])
    )
    assert incoming_source.notna().all(), f"{root} has unavailable incoming roll marks"
    front["held_source"] = front["source"]
    front.loc[rolls, "held_source"] = incoming_source.to_numpy(dtype=np.intp)
    front["roll"] = rolls
    current_contract = bars.iloc[front["source"].to_numpy()][contracts].to_numpy()[1:]
    prior_held = bars.iloc[front["held_source"].to_numpy()][contracts].to_numpy()[:-1]
    np.testing.assert_array_equal(current_contract, prior_held, err_msg=f"{root} crossed contracts")
    front.index = at_1500(pd.DatetimeIndex(front["session"]))
    return front


def one_way_stress_bp(
    marks: pd.DataFrame, definitions: pd.DataFrame, root: str, closes: Floats
) -> Floats:
    """Convert half the one-tick-plus-fee round trip to yield bp at each dated mark."""
    required = marks.reset_index(drop=True).reset_index(names="mark_id")
    matches = required.merge(definitions, on=["instrument_id", "symbol"], how="left")
    day = matches["session"]
    dated = matches.loc[
        (matches["first_seen"] < day + pd.Timedelta(days=1))
        & (matches["last_seen"] >= day)
        & (matches["expiration"] >= day)
        & (matches["min_price_increment"] > 0)
    ].sort_values("mark_id")
    assert dated["mark_id"].tolist() == required["mark_id"].tolist(), root
    point_usd = spec(root).point_usd
    contract_dv01_usd = closes * point_usd * DURATION[root] / 10_000
    round_trip_usd = dated["min_price_increment"].to_numpy() * point_usd + ROUND_TRIP_FEE_USD
    return np.asarray(0.5 * round_trip_usd / contract_dv01_usd, dtype=np.float64)


def poison_suffixes(
    values: Floats, available: pd.DatetimeIndex, cuts: pd.DatetimeIndex
) -> Iterator[int]:
    """Overwrite every value whose release is after each cut, reusing the poisoned suffix."""
    assert available.is_monotonic_increasing
    assert cuts.is_monotonic_increasing
    right = len(available)
    for row, left in reversed(list(enumerate(available.searchsorted(cuts, side="right")))):
        suffix = values[left:right]
        suffix[:] = np.nan_to_num(suffix, nan=101.0) * 3.7 + 101.0
        right = int(left)
        yield row


def single_contract_returns_bp(
    close: Floats, old_marks: Integers, held_marks: Integers, duration: float
) -> Floats:
    """Return each interval's price change in yield bp using the held contract."""
    return (close[old_marks[1:]] / close[held_marks[:-1]] - 1) * (10_000 / duration)


def load_leg(root: str, clock: Clock, definitions: pd.DataFrame, rolls: pd.DataFrame) -> Leg:
    """Read a root, validate its daily marks, and replay every price corruption cutoff."""
    bars = fly1.bars_1m(root)
    available = pd.DatetimeIndex(bars["ts"]) + ONE_MINUTE
    assert len(bars) > 0
    assert available.is_monotonic_increasing
    assert bars.index.equals(pd.RangeIndex(len(bars)))
    assert pd.to_datetime(bars["session_date"]).max() <= clock.days[-1].tz_convert(NY).tz_localize(
        None
    )
    plan = mark_plan(bars, root)
    recorded = rolls.loc[rolls["root"] == root].set_index("session_date").sort_index()
    recorded_front = recorded.reindex(pd.DatetimeIndex(plan["session"]))
    assert plan["symbol"].tolist() == recorded_front["front_symbol"].tolist()
    assert plan["instrument_id"].tolist() == recorded_front["front_id"].tolist()
    expected_rolls = recorded.loc[recorded["rolled"]].index
    pre_switch = plan.index.searchsorted(at_1500(pd.DatetimeIndex(expected_rolls)), side="left") - 1
    np.testing.assert_array_equal(np.flatnonzero(plan["roll"]), pre_switch)

    prices = bars[list(PRICES)].to_numpy(dtype=np.float64, copy=True)
    assert np.isfinite(prices).all(), root
    assert (prices > 0).all(), root
    close = prices[:, PRICES.index("close")]
    mark_rows = plan["source"].to_numpy(dtype=np.intp)
    held_rows = plan["held_source"].to_numpy(dtype=np.intp)
    after_roll = bars.iloc[held_rows][["instrument_id", "symbol"]].assign(
        session=plan["session"].to_numpy()
    )
    refs = definitions.loc[definitions["root"] == root]
    outgoing_stress_bp = one_way_stress_bp(plan, refs, root, close[mark_rows])
    active_stress_bp = one_way_stress_bp(after_roll, refs, root, close[held_rows])
    note_rolls = plan["roll"].to_numpy(dtype=bool)
    plan_daily = pd.DataFrame(
        {
            "ret_bp": np.r_[
                0.0, single_contract_returns_bp(close, mark_rows, held_rows, DURATION[root])
            ],
            "mark": 1.0,
            "roll": note_rolls.astype(np.float64),
            "roll_stress_bp": np.where(note_rolls, outgoing_stress_bp + active_stress_bp, 0),
            "active_stress_bp": active_stress_bp,
        },
        index=plan.index,
    )
    assert plan.index.isin(clock.days).all(), root
    daily = plan_daily.reindex(clock.days, fill_value=0.0)
    observed_count = plan.index.searchsorted(clock.decisions, side="right")
    replay = np.empty((len(clock.decisions), len(clock.decisions)))
    for row in poison_suffixes(prices, available, clock.decisions):
        changed_bp = single_contract_returns_bp(close, mark_rows, held_rows, DURATION[root])
        replay[row] = np.r_[0.0, 0.0, np.cumsum(changed_bp)][observed_count]
    after_cut = len(available) - available.searchsorted(clock.decisions, side="right")
    return Leg(
        daily=daily,
        poisoned_cumulative_bp=replay,
        fallback_dates=iso_dates(plan.index[plan["ts"].dt.minute != 59]),
        poisoned_prices=int(after_cut.sum()) * len(PRICES),
    )


def strictly_prior(stat: pd.Series, when: pd.DatetimeIndex) -> pd.Series:
    """Use the statistic at the latest weekly row whose timestamp is strictly earlier."""
    before = stat.index.searchsorted(when, side="left")
    return pd.Series(np.r_[np.nan, stat.to_numpy(dtype=np.float64)][before], index=when)


def standardize_value(observed_bp: pd.Series, weekly: pd.DatetimeIndex) -> pd.Series:
    """Subtract the trailing weekly anchor, then scale by earlier valid weekly values."""
    history = observed_bp.reindex(weekly)
    when = pd.DatetimeIndex(observed_bp.index)
    anchor_bp = history.rolling(VALUE_WEEKS, min_periods=MIN_HISTORY).mean()
    value_bp = observed_bp - strictly_prior(anchor_bp, when)
    sd_bp = value_bp.reindex(weekly).expanding(min_periods=MIN_HISTORY).std(ddof=1)
    scale_bp = strictly_prior(sd_bp, when)
    return value_bp / scale_bp.where(scale_bp > 0)


def standardize_carry(carry_bp: pd.Series, weekly: pd.DatetimeIndex) -> pd.Series:
    """Scale carry by the sample standard deviation of earlier weekly decisions."""
    sd_bp = carry_bp.reindex(weekly).expanding(min_periods=MIN_HISTORY).std(ddof=1)
    scale_bp = strictly_prior(sd_bp, pd.DatetimeIndex(carry_bp.index))
    return carry_bp / scale_bp.where(scale_bp > 0)


def banded_positions(signal: pd.Series) -> pd.Series:
    """Update the held scalar position after clipping if the absolute change reaches 0.25."""
    targets = np.clip(signal.to_numpy(dtype=np.float64), -1.0, 1.0)
    held = 0.0
    positions = np.empty(len(targets))
    for i, target in enumerate(targets):
        if abs(target - held) >= TRADE_BAND:
            held = target
        positions[i] = held
    return pd.Series(positions, index=signal.index)


def pca_ratios(weekly_cumulative_bp: pd.DataFrame) -> pd.DataFrame:
    """Tilt the fly orthogonal to the first two earlier 52-week covariance PCs."""
    ratios = np.full((len(weekly_cumulative_bp), len(BASE_ROOTS)), np.nan)
    if len(ratios) > PCA_WEEKS + 1:
        weekly_changes_bp = np.diff(weekly_cumulative_bp.to_numpy(dtype=np.float64), axis=0)
        samples = sliding_window_view(weekly_changes_bp[:-1], PCA_WEEKS, axis=0)
        centered = samples - samples.mean(axis=2, keepdims=True)
        covariance = centered @ centered.swapaxes(1, 2) / (PCA_WEEKS - 1)
        _, vectors = np.linalg.eigh(covariance)
        normal = vectors[:, :, 0]
        assert (np.abs(normal[:, 1]) > 1e-10).all(), "PCA belly loading cannot be normalized"
        hedge = normal * (2.0 / normal[:, 1:2])
        np.testing.assert_allclose((hedge[:, None, :] @ vectors[:, :, 1:]).ravel(), 0, atol=1e-10)
        ratios[PCA_WEEKS + 1 :] = hedge
    return pd.DataFrame(ratios, index=weekly_cumulative_bp.index, columns=list(BASE_ROOTS))


def signals(market: pd.DataFrame, clock: Clock) -> pd.DataFrame:
    """Compute registered z-scores and causal positions, including PCA hedges."""
    when = pd.DatetimeIndex(market.index)
    weekly = clock.weekly.intersection(when)
    monthly = clock.monthly.intersection(when)
    z_value = standardize_value(market["yield_fly_bp"], weekly)
    z_carry = standardize_carry(market["carry_fly_bp"], weekly)
    portable = (z_value + z_carry) / 2
    alt_value = standardize_value(market["alt_yield_fly_bp"], weekly)
    alt_carry = standardize_carry(market["alt_carry_fly_bp"], weekly)
    fut_index_bp = -fly_spread({root: market[root] for root in BASE_ROOTS}, BASE_ROOTS)
    fut_value = standardize_value(fut_index_bp, weekly)
    result = pd.DataFrame(
        {
            "H1": portable.reindex(weekly),
            "S1": z_value.reindex(weekly),
            "S2": z_carry.reindex(weekly),
            "S3": ((alt_value + alt_carry) / 2).reindex(weekly),
            "S4": portable.reindex(weekly),
            "S5": portable.reindex(monthly),
            "S6": ((fut_value + z_carry) / 2).reindex(weekly),
            "momentum_bp": market["yield_fly_bp"].reindex(weekly).diff(12),
        },
        index=market.index,
    )
    for candidate in CANDIDATE_IDS.keys() - {"B"}:
        dates = monthly if candidate == "S5" else weekly
        result[f"{candidate}_units"] = banded_positions(result[candidate].reindex(dates))
    ratios = pca_ratios(market.loc[weekly, list(BASE_ROOTS)])
    for root in BASE_ROOTS:
        result[f"pca_{root}"] = ratios[root]
        result[f"S4_{root}_units"] = ratios[root] * result["S4_units"]
    return result.sort_index(axis=1)


def verify_causality(
    clock: Clock,
    legs: Mapping[str, Leg],
    inventory: Macro,
    market: pd.DataFrame,
    scores: pd.DataFrame,
) -> dict[str, int | str]:
    """Run the library check and replay all raw future inputs at each decision boundary."""

    def features(data: pd.DataFrame) -> pd.DataFrame:
        return signals(data, clock)

    assert_causal(features, market, cut_points=15)
    gsw_values = inventory.gsw.to_numpy(dtype=np.float64, copy=True)
    effr_values = inventory.funding_pct.to_numpy(dtype=np.float64, copy=True)
    curve_times = pd.DatetimeIndex(inventory.gsw.index)
    funding_times = pd.DatetimeIndex(inventory.funding_pct.index)
    curves = poison_suffixes(gsw_values, curve_times, clock.decisions)
    funding = poison_suffixes(effr_values, funding_times, clock.decisions)
    for row, funding_row in zip(curves, funding, strict=True):
        assert row == funding_row
        changed = Macro(
            gsw=pd.DataFrame(gsw_values, index=curve_times, columns=inventory.gsw.columns),
            funding_pct=pd.Series(effr_values, index=funding_times),
        )
        replay, _ = macro_inputs(clock, changed)
        for root, leg in legs.items():
            replay[root] = leg.poisoned_cumulative_bp[row]
        # Including every earlier output catches delayed effects of future rows on positions.
        np.testing.assert_allclose(
            features(replay).iloc[: row + 1].to_numpy(dtype=np.float64),
            scores.iloc[: row + 1].to_numpy(dtype=np.float64),
            rtol=1e-12,
            atol=1e-12,
            equal_nan=True,
            err_msg=f"noncausal feature or position at {clock.decisions[row]}",
        )
    return {
        "status": "passed",
        "decision_cutoffs": len(clock.decisions),
        "library_cutoffs": 15,
        "post_cut_ohlc_values_poisoned_with_repetition": sum(
            x.poisoned_prices for x in legs.values()
        ),
        "unavailable_gsw_rows_poisoned_with_repetition": int(
            (len(curve_times) - curve_times.searchsorted(clock.decisions, side="right")).sum()
        ),
        "unavailable_effr_values_poisoned_with_repetition": int(
            (len(funding_times) - funding_times.searchsorted(clock.decisions, side="right")).sum()
        ),
    }


def effective_marks(when: pd.DatetimeIndex, days: pd.DatetimeIndex, daily: Floats) -> Integers:
    """Find the first C1 mark for all legs at or after each scheduled decision."""
    joint_marks = np.flatnonzero(daily.all(axis=1))
    first = days[joint_marks].searchsorted(when, side="left")
    positions = np.concatenate((joint_marks, np.array([len(days)], dtype=np.intp)))[first]
    reachable = positions[positions < len(days)]
    assert (np.diff(reachable) > 0).all(), "more than one decision maps to the same mark"
    return positions


def period_pnl(series_bp: Floats, exposure: Floats, entries: Integers, close: Integers) -> Floats:
    """Allocate marked yield-bp changes or roll charges to their prior exposure."""
    cum_bp = np.cumsum(series_bp, axis=0)
    return ((cum_bp[close] - cum_bp[entries]) * exposure).sum(axis=1)


def assert_daily_reconciliation(
    portfolio: pd.DataFrame,
    exposure: Floats,
    trade_marks: Integers,
    *,
    daily_returns_bp: Floats,
    daily_roll_desk_bp: Floats,
    daily_roll_stress_bp: Floats,
) -> None:
    """Check interval totals against daily inventory before each mark."""
    marks = np.arange(trade_marks[0] + 1, trade_marks[-1])
    if trade_marks[-1] < len(daily_returns_bp):
        marks = np.r_[marks, trade_marks[-1]]
    prior_period = np.searchsorted(trade_marks, marks, side="left") - 1
    prior = exposure[prior_period]
    daily = {
        "gross_bp": (daily_returns_bp[marks] * prior).sum(axis=1),
        "roll_desk_bp": (daily_roll_desk_bp[marks] * np.abs(prior)).sum(axis=1),
        "roll_stress_bp": (daily_roll_stress_bp[marks] * np.abs(prior)).sum(axis=1),
    }
    for column, values in daily.items():
        totals = np.bincount(prior_period, weights=values, minlength=len(exposure))
        valid = portfolio[column].notna()
        np.testing.assert_allclose(portfolio.loc[valid, column], totals[valid], atol=1e-10)


def book(
    when: pd.DatetimeIndex,
    days: pd.DatetimeIndex,
    legs: Sequence[pd.DataFrame],
    *,
    held: pd.Series,
    ready: pd.Series,
    desk_per_order_bp: Floats,
    ratios: Floats,
    static: bool = False,
) -> pd.DataFrame:
    """Book marked P&L, rebalance orders, and rolls in units of USD 3k DV01."""
    daily_mark = np.column_stack([leg["mark"].to_numpy(dtype=np.float64) for leg in legs])
    execution = effective_marks(when, days, daily_mark)
    expiry = np.r_[execution[1:], len(days)]
    full_period = expiry < len(days)
    entries, close = execution[full_period], expiry[full_period]
    position = held.to_numpy(dtype=np.float64)
    exposure = np.where(position[:, None] == 0, 0, position[:, None] * ratios)
    assert np.isfinite(exposure).all()
    position_change = np.abs(np.diff(position, prepend=0.0))
    leg_orders = np.abs(np.diff(exposure, prepend=np.zeros((1, len(legs))), axis=0))
    if static:
        position_change[:] = 0.0
        leg_orders[:] = 0.0

    ret_bp = np.column_stack([leg["ret_bp"].to_numpy(dtype=np.float64) for leg in legs])
    roll = np.column_stack([leg["roll"].to_numpy(dtype=np.float64) for leg in legs])
    roll_desk_bp = 2 * roll * desk_per_order_bp
    roll_stress_bp = np.column_stack([leg["roll_stress_bp"].to_numpy() for leg in legs])
    active_stress_bp = np.column_stack([leg["active_stress_bp"].to_numpy() for leg in legs])
    portfolio = pd.DataFrame(
        {
            "entry": days.append(pd.DatetimeIndex([pd.NaT], tz="UTC"))[execution],
            "exit": days.append(pd.DatetimeIndex([pd.NaT], tz="UTC"))[expiry],
            "held": position,
            "turnover": position_change,
            "rebalance_orders": leg_orders.sum(axis=1),
            "ready": ready.to_numpy(dtype=bool),
        },
        index=when,
    )
    interval = exposure[full_period]
    portfolio.loc[full_period, "gross_bp"] = period_pnl(ret_bp, interval, entries, close)
    portfolio.loc[full_period, "roll_desk_bp"] = period_pnl(
        roll_desk_bp, np.abs(interval), entries, close
    )
    portfolio.loc[full_period, "roll_stress_bp"] = period_pnl(
        roll_stress_bp, np.abs(interval), entries, close
    )
    portfolio.loc[full_period, "desk_net_bp"] = (
        portfolio.loc[full_period, "gross_bp"]
        - portfolio.loc[full_period, "roll_desk_bp"]
        - leg_orders[full_period] @ desk_per_order_bp
    )
    portfolio.loc[full_period, "stress_net_bp"] = (
        portfolio.loc[full_period, "gross_bp"]
        - portfolio.loc[full_period, "roll_stress_bp"]
        - (leg_orders[full_period] * active_stress_bp[entries]).sum(axis=1)
    )
    assert_daily_reconciliation(
        portfolio,
        exposure,
        execution,
        daily_returns_bp=ret_bp,
        daily_roll_desk_bp=roll_desk_bp,
        daily_roll_stress_bp=roll_stress_bp,
    )
    return portfolio


def in_window(index: pd.DatetimeIndex, window: Window) -> NDArray[np.bool_]:
    """Select rows by New York decision date, with both endpoints inclusive."""
    first, last = at_1500(pd.DatetimeIndex(window))
    return np.asarray((index >= first) & (index <= last))


def scoreable(
    portfolio: pd.DataFrame, window: Window, matched_index: pd.DatetimeIndex | None = None
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Account for every scheduled period, including warm-up and a missing terminal mark."""
    sample = portfolio.loc[in_window(pd.DatetimeIndex(portfolio.index), window)]
    warm_up = ~sample["ready"].to_numpy(dtype=bool)
    matched = (
        sample.index.isin(matched_index)
        if matched_index is not None
        else np.ones(len(sample), bool)
    )
    incomplete = sample["exit"].isna().to_numpy(dtype=bool) & ~warm_up
    unmatched = ~matched & ~warm_up & ~incomplete
    eligible = sample.loc[~(warm_up | incomplete | unmatched)].copy()
    assert len(sample) == len(eligible) + int(warm_up.sum() + incomplete.sum() + unmatched.sum())
    assert np.isfinite(eligible[["gross_bp", "desk_net_bp", "stress_net_bp"]].to_numpy()).all()
    assert (eligible["exit"] > eligible["entry"]).all()
    return eligible, {
        "scheduled": len(sample),
        "warm_up": int(warm_up.sum()),
        "scored": len(eligible),
        "exclusions": [
            {"decision_date": date, "reason": reason}
            for mask, reason in [
                (incomplete, "no next holding-period mark"),
                (unmatched, "outside H1 scored periods"),
            ]
            for date in iso_dates(pd.DatetimeIndex(sample.loc[mask].index))
        ],
        "first_scored_decision": iso_dates(pd.DatetimeIndex(eligible.index[:1]))[0],
        "last_scored_decision": iso_dates(pd.DatetimeIndex(eligible.index[-1:]))[0],
        "last_realized_mark": iso_dates(pd.DatetimeIndex(eligible["exit"].iloc[-1:]))[0],
    }


def nw_lag(count: int) -> int:
    """Return the lag count frozen in the pre-registration."""
    lag: int = math.floor(4 * (count / 100) ** (2 / 9))
    return max(lag, 2)


def performance(net_bp: Floats, annual: int, stats: Inference) -> Performance:
    """Summarize marked gross or net P&L for equally counted periods."""
    count = len(net_bp)
    mean_bp = float(net_bp.mean())
    lag = nw_lag(count)
    standard_error_bp = math.sqrt(stats.long_run_var(net_bp, lag) / count)
    sd_bp = float(net_bp.std(ddof=1))
    radius_bp = float(norm.ppf(0.975)) * standard_error_bp
    return {
        "mean_bp": mean_bp,
        "mean_usd": mean_bp * DV01_USD,
        "nw_t": stats.nw_t_mean(net_bp, lag),
        "nw_lag": lag,
        "nw_mean_ci95_bp": [mean_bp - radius_bp, mean_bp + radius_bp],
        "sharpe_annual": mean_bp / sd_bp * math.sqrt(annual) if sd_bp > 0 else math.nan,
        "hit_rate": float(np.mean(net_bp > 0)),
    }


def concentration(series: pd.Series, stats: Inference) -> dict[str, Any]:
    """Show extreme-period influence and omission of each calendar decision year."""
    returns_bp = series.to_numpy(dtype=np.float64)
    dates = pd.DatetimeIndex(series.index)
    years = dates.tz_convert(NY).year
    extremes = {"best": int(np.argmax(returns_bp)), "worst": int(np.argmin(returns_bp))}
    omitted_years = {str(year): returns_bp[years != year] for year in years.unique()}
    by_year_t = {
        year: stats.nw_t_mean(values, nw_lag(len(values))) for year, values in omitted_years.items()
    }
    supported_t = [t for t in by_year_t.values() if math.isfinite(t)]
    return {
        **{
            label: {
                "decision_date": iso_dates(dates[[row]])[0],
                "pnl_bp": float(returns_bp[row]),
                "mean_without_bp": float(np.delete(returns_bp, row).mean()),
            }
            for label, row in extremes.items()
        },
        "leave_one_year_out_nw_t_range": [min(supported_t), max(supported_t)],
        "leave_one_year_out_nw_t": by_year_t,
    }


def describe(portfolio: pd.DataFrame, annual: int, stats: Inference) -> dict[str, Any]:
    """Show H1, secondary or benchmark P&L and concentration by window."""
    columns = {"gross": "gross_bp", "desk_net": "desk_net_bp", "stress_net": "stress_net_bp"}
    years = pd.DatetimeIndex(portfolio.index).tz_convert(NY).year
    return {
        "weeks" if annual == 52 else "months": len(portfolio),
        "mean_abs_w": float(portfolio["held"].abs().mean()),
        "turnover_units_per_year": float(portfolio["turnover"].sum() * annual / len(portfolio)),
        "rebalance_orders_per_year": float(
            portfolio["rebalance_orders"].sum() * annual / len(portfolio)
        ),
        **{
            name: {
                **performance(portfolio[col].to_numpy(dtype=np.float64), annual, stats),
                "concentration": concentration(portfolio[col], stats),
            }
            for name, col in columns.items()
        },
        "by_year": {
            str(year): {
                "n_obs": len(group),
                **{f"{name}_bp": float(group[col].mean()) for name, col in columns.items()},
                "mean_abs_w": float(group["held"].abs().mean()),
                "turnover_units": float(group["turnover"].sum()),
            }
            for year, group in portfolio.groupby(years, sort=True)
        },
    }


def compare(h1: pd.DataFrame, benchmark: pd.DataFrame, stats: Inference) -> dict[str, Any]:
    """Compute the paired H1 increment against the rolls-only long belly."""
    assert h1.index.equals(benchmark.index)
    spread_bp = h1["desk_net_bp"] - benchmark["desk_net_bp"]
    years = pd.DatetimeIndex(h1.index).tz_convert(NY).year
    return {
        **performance(spread_bp.to_numpy(dtype=np.float64), 52, stats),
        "concentration": concentration(spread_bp, stats),
        "by_year": {str(year): float(group.mean()) for year, group in spread_bp.groupby(years)},
    }


def official_event_times() -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Read FOMC statement and nominal 5-year note auction times as UTC."""
    folder = CONFIG_DIR / "calendars"
    fomc = pd.read_csv(folder / "fomc_events.csv", usecols=["date", "statement_et"])
    auctions = pd.read_csv(
        folder / "treasury_auctions_notes_bonds.csv",
        usecols=[
            "auction_date",
            "closing_time_comp",
            "security_type",
            "original_security_term",
            "floating_rate",
            "inflation_index_security",
        ],
    )
    five_year = auctions.loc[
        (auctions["security_type"] == "Note")
        & (auctions["original_security_term"] == "5-Year")
        & (auctions["floating_rate"] == "No")
        & (auctions["inflation_index_security"] == "No")
    ]
    fomc_et = pd.DatetimeIndex(
        pd.to_datetime(fomc["date"] + " " + fomc["statement_et"], format="%Y-%m-%d %H:%M")
    )
    auction_et = pd.DatetimeIndex(
        pd.to_datetime(
            five_year["auction_date"] + " " + five_year["closing_time_comp"],
            format="%Y-%m-%d %I:%M %p",
        )
    )
    return (
        fomc_et.tz_localize(NY).tz_convert("UTC").sort_values(),
        auction_et.tz_localize(NY).tz_convert("UTC").sort_values(),
    )


def diagnostics(
    portfolio: pd.DataFrame,
    legs: Mapping[str, Leg],
    scores: pd.DataFrame,
    events: tuple[pd.DatetimeIndex, pd.DatetimeIndex],
) -> dict[str, Any]:
    """Measure contemporaneous factor exposure and signal-time fly momentum correlations."""
    entry, exit_ = pd.DatetimeIndex(portfolio["entry"]), pd.DatetimeIndex(portfolio["exit"])
    weekly_legs_bp = {
        root: leg.daily["ret_bp"].cumsum().loc[exit_].to_numpy()
        - leg.daily["ret_bp"].cumsum().loc[entry].to_numpy()
        for root, leg in legs.items()
        if root in BASE_ROOTS
    }
    net_bp = portfolio["desk_net_bp"]
    unpositioned_bp = pd.Series(fly_spread(weekly_legs_bp, BASE_ROOTS), index=net_bp.index)
    momentum_bp = scores["momentum_bp"].reindex(net_bp.index)
    event_stats = {}
    for name, times in zip(("fomc_statement", "nominal_5y_auction"), events, strict=True):
        flags = times.searchsorted(exit_, side="right") > times.searchsorted(entry, side="right")
        event_stats[name] = {
            "weeks_with_event": int(flags.sum()),
            "corr_with_h1_desk_net": float(net_bp.corr(pd.Series(flags, index=net_bp.index))),
        }
    return {
        "corr_net_with_zt_yield_change": float(
            net_bp.corr(pd.Series(-weekly_legs_bp["ZT"], index=net_bp.index))
        ),
        "corr_net_with_2s10s_yield_change": float(
            net_bp.corr(pd.Series(weekly_legs_bp["ZT"] - weekly_legs_bp["ZN"], index=net_bp.index))
        ),
        "corr_net_with_trailing_12w_gsw_fly_yield_change": float(net_bp.corr(momentum_bp)),
        "corr_unpositioned_fly_return_with_trailing_12w_gsw_fly_yield_change": float(
            unpositioned_bp.corr(momentum_bp)
        ),
        **event_stats,
    }


def load_macro(holdout_start: str) -> Macro:
    """Put every curve row and Fed funds observation on its availability clock."""
    gsw = fly1.gsw().set_index("available_at").sort_index().drop(columns="date")
    gsw.index = pd.DatetimeIndex(gsw.index).as_unit("ns")
    effr = fly1.effr().sort_values("date")
    funding_pct = pd.Series(
        effr["effr"].to_numpy(dtype=np.float64),
        index=next_effr_release(pd.DatetimeIndex(effr["date"])),
    )
    assert gsw.index.is_unique
    assert funding_pct.index.is_monotonic_increasing
    assert gsw.index.max() < pd.Timestamp(holdout_start, tz="UTC")
    assert effr["date"].max() < pd.Timestamp(holdout_start)
    assert np.isfinite(funding_pct.to_numpy()).all()
    return Macro(gsw=gsw, funding_pct=funding_pct)


def load_legs(clock: Clock) -> dict[str, Leg]:
    """Read the four roots and their dated outright tick definitions from the extract."""
    definitions = pd.read_parquet(
        fly1.study_dir() / "instruments.parquet",
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "expiration",
            "min_price_increment",
        ],
        filters=[("root", "in", list(DURATION)), ("instrument_class", "==", "F")],
    ).rename(columns={"raw_symbol": "symbol"})
    rolls = pd.read_parquet(fly1.study_dir() / "rolls.parquet")
    return {root: load_leg(root, clock, definitions, rolls) for root in DURATION}


def record_coverage(
    clock: Clock,
    legs: Mapping[str, Leg],
    inventory: Macro,
    selected_fits: pd.DatetimeIndex,
    *,
    weekly: pd.DataFrame,
    monthly: pd.DataFrame,
) -> dict[str, Any]:
    """Record missing or fallback marks and deferred fills without exposing vendor data values."""

    def delays(portfolio: pd.DataFrame) -> list[dict[str, str]]:
        moved = portfolio["entry"].notna() & (portfolio["entry"] != portfolio.index)
        decisions = iso_dates(pd.DatetimeIndex(portfolio.index[moved]))
        executions = iso_dates(pd.DatetimeIndex(portfolio.loc[moved, "entry"]))
        return [
            {"decision_date": d, "effective_mark_date": e}
            for d, e in zip(decisions, executions, strict=True)
        ]

    last_raw_fit = inventory.gsw.index.searchsorted(clock.decisions, side="right") - 1
    return {
        "extract_sessions": len(clock.days),
        "total_scheduled_weeks": len(clock.weekly),
        "marks_by_root": {
            root: {
                "sessions_with_mark": int(leg.daily["mark"].sum()),
                "unmarked_dates": iso_dates(clock.days[leg.daily["mark"] == 0]),
                "fallback_dates": leg.fallback_dates,
                "rolls": int(leg.daily["roll"].sum()),
            }
            for root, leg in legs.items()
        },
        "weekly_decisions_without_joint_mark": delays(weekly),
        "monthly_decisions_without_joint_mark": delays(monthly),
        "decisions_whose_latest_gsw_row_was_unfitted": iso_dates(
            clock.decisions[inventory.gsw.index[last_raw_fit] != selected_fits]
        ),
        "weekend_session_dates": iso_dates(clock.days[clock.days.tz_convert(NY).day_of_week > 4]),
    }


def portfolios(
    clock: Clock, legs: Mapping[str, Leg], scores: pd.DataFrame, development: Window
) -> dict[str, pd.DataFrame]:
    """Create the fixed hypotheses and the rolls-only static benchmark."""
    desk = desk_cost.load(fly1.study_dir() / "desk_cost.toml")
    price_bp = {root: desk[root].order_cost_bp(desk_cost.DECISION_K) for root in DURATION}
    development_weeks = int(in_window(clock.weekly, development).sum())
    weekly_through_exit = clock.weekly[: development_weeks + 1]
    dates = {"H1": clock.weekly, "B": clock.weekly, "S5": clock.monthly}
    result: dict[str, pd.DataFrame] = {}
    for variant in CANDIDATE_IDS:
        roots = ALT_ROOTS if variant == "S3" else BASE_ROOTS
        when = dates.get(variant, weekly_through_exit)
        static = variant == "B"
        w = pd.Series(1.0, index=when) if static else scores.loc[when, f"{variant}_units"]
        ready = pd.Series(True, index=when) if static else scores.loc[when, variant].notna()
        ratios = (
            scores.loc[when, [f"pca_{root}" for root in roots]].to_numpy(dtype=np.float64)
            if variant == "S4"
            else np.broadcast_to(np.array([-1.0, 2.0, -1.0]), (len(when), len(roots)))
        )
        result[variant] = book(
            when,
            clock.days,
            [legs[root].daily for root in roots],
            held=w,
            ready=ready,
            desk_per_order_bp=np.array([price_bp[root] for root in roots]),
            ratios=ratios,
            static=static,
        )
    return result


def test_boundaries() -> None:
    """Reconcile hand-calculated timing, roll, sizing, and cost fixtures."""
    dates = pd.date_range("2024-07-01", periods=5, freq="D")
    days = at_1500(dates)
    fallback = pd.Timedelta(minutes=2)
    times = pd.DatetimeIndex(
        [
            days[0] - ONE_MINUTE,
            days[0],
            days[1] - fallback,
            days[1] - ONE_MINUTE,
            days[3] - ONE_MINUTE,
        ]
    )
    toy_prices = np.array([100.0, 999.0, 101.0, 110.0, 111.1])
    bars = pd.DataFrame(
        {
            "ts": times,
            "session_date": dates[[0, 0, 1, 1, 3]],
            "instrument_id": [10, 10, 10, 11, 11],
            "symbol": ["OLD", "OLD", "OLD", "NEW", "NEW"],
            "is_front": [True, True, True, False, True],
        }
    )
    marks = mark_plan(bars, "toy")
    old = marks["source"].to_numpy(dtype=np.intp)
    held = marks["held_source"].to_numpy(dtype=np.intp)
    np.testing.assert_array_equal(old, [0, 2, 4])
    np.testing.assert_array_equal(held, [0, 3, 4])
    np.testing.assert_allclose(single_contract_returns_bp(toy_prices, old, held, 2), [50, 50])

    daily = pd.DataFrame(
        {
            "mark": [1, 1, 0, 1, 1],
            "ret_bp": 0.0,
            "roll": 0.0,
            "roll_stress_bp": 0.0,
            "active_stress_bp": 0.5,
        },
        index=days,
    )
    belly = daily.assign(
        ret_bp=[0, 2, 0, 3, -1], roll=[0, 1, 0, 0, 0], roll_stress_bp=[0, 1, 0, 0, 0]
    )
    when = days[[0, 2, 4]]
    target = pd.Series([1.1, -2.0, -0.78], index=when)
    weights = banded_positions(target)
    np.testing.assert_array_equal(weights, [1.0, -1.0, -1.0])
    np.testing.assert_array_equal(
        banded_positions(pd.Series([0.24, 0.25, 0.50, 0.30])), [0, 0.25, 0.50, 0.50]
    )
    toy_book = book(
        when,
        days,
        [daily, belly, daily],
        held=weights,
        ready=target.notna(),
        desk_per_order_bp=np.array([0.1, 0.2, 0.3]),
        ratios=np.tile([-1.0, 2.0, -1.0], (3, 1)),
    )
    assert toy_book["entry"].iloc[1] == days[3]
    np.testing.assert_allclose(toy_book["gross_bp"].iloc[:2], [10, 2])
    np.testing.assert_allclose(toy_book["desk_net_bp"].iloc[:2], [8.4, 0.4])
    np.testing.assert_allclose(toy_book["stress_net_bp"].iloc[:2], [6, -2])


def test_warm_up() -> None:
    """Check the two nested warm-ups and the EFFR calendar around a holiday weekend."""
    dates = pd.date_range("2010-01-01", periods=2 * MIN_HISTORY + 2, freq="W-FRI", tz="UTC")
    observations = pd.Series(np.square(np.arange(len(dates), dtype=np.float64)), index=dates)
    assert standardize_value(observations, dates).first_valid_index() == dates[2 * MIN_HISTORY]
    assert standardize_carry(observations, dates).first_valid_index() == dates[MIN_HISTORY]
    release = next_effr_release(pd.DatetimeIndex(["2020-07-02", "2020-07-03", "2022-06-17"]))
    assert iso_dates(release) == ["2020-07-03", "2020-07-06", "2022-06-21"]


def inference() -> Inference:
    """Load the repository's tested Newey-West, Holm and deflated-Sharpe routines."""
    path = REPO_ROOT / ".claude" / "skills" / "quant-alpha-research" / "scripts" / "qar.py"
    module_spec = importlib.util.spec_from_file_location("fly1_qar", path)
    assert module_spec is not None
    assert module_spec.loader is not None
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    return cast("Inference", module)


def test_secondary(
    books: Mapping[str, pd.DataFrame], development: Window, stats: Inference
) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    """Evaluate the six registered secondary tests, with a one-sided Holm correction."""
    summaries: dict[str, Any] = {}
    scored: dict[str, pd.DataFrame] = {}
    for variant in ["S1", "S2", "S3", "S4", "S5", "S6"]:
        portfolio, coverage = scoreable(books[variant], development)
        summary = describe(portfolio, 12 if variant == "S5" else 52, stats)
        p = float(norm.sf(summary["desk_net"]["nw_t"]))
        summaries[variant] = {
            "candidate_id": CANDIDATE_IDS[variant],
            **summary,
            "p_one_sided": p,
            "coverage": coverage,
        }
        scored[variant] = portfolio
    corrected = stats.adjust_pvalues(
        [summary["p_one_sided"] for summary in summaries.values()], "holm"
    )
    for summary, p_holm in zip(summaries.values(), corrected, strict=True):
        summary["holm_p_one_sided"] = p_holm
    return summaries, scored


def add_deflated_sharpe(
    development_summary: Mapping[str, Any],
    development_returns: Mapping[str, pd.DataFrame],
    validation_h1: pd.DataFrame,
    stats: Inference,
) -> dict[str, Any]:
    """Use distinct development hypotheses to deflate Sharpe on a common annual scale."""
    annual_sd = float(
        np.std([s["desk_net"]["sharpe_annual"] for s in development_summary.values()], ddof=1)
    )
    n_trials = len(development_summary)

    def haircut(pnl: pd.DataFrame, annual: int) -> dict[str, float]:
        return stats.dsr(
            pnl["desk_net_bp"].to_numpy(dtype=np.float64), n_trials, annual_sd / math.sqrt(annual)
        )

    return {
        "n_distinct_candidates": n_trials,
        "development_annual_sharpe_sd": annual_sd,
        "development": {
            variant: haircut(pnl, 12 if variant == "S5" else 52)
            for variant, pnl in development_returns.items()
        },
        "validation_h1_with_development_hurdle": haircut(validation_h1, 52),
    }


def kill_criteria(h1: Mapping[str, Any]) -> dict[str, Any]:
    """Apply both before-holdout gates to the frozen desk-net result."""
    dev, val = h1["development"]["desk_net"], h1["validation"]["desk_net"]
    dev_passes = dev["mean_bp"] > 0 and dev["nw_t"] >= 1.5
    val_passes = val["mean_bp"] > 0
    return {
        "development": {
            "status": "pass" if dev_passes else "fail",
            "min_nw_t": 1.5,
            "net_must_exceed_bp": 0.0,
            "observed_net_bp_per_week": dev["mean_bp"],
            "observed_nw_t": dev["nw_t"],
        },
        "validation": {
            "status": "pass" if val_passes else "fail",
            "net_must_exceed_bp": 0.0,
            "observed_net_bp_per_week": val["mean_bp"],
            "observed_nw_t": val["nw_t"],
        },
        "holdout": {
            "status": "pending_owner" if dev_passes and val_passes else "ineligible",
            "evaluated": False,
            "net_must_exceed_bp": 0.0,
            "validated_min_nw_t": 1.0,
        },
        "verdict": "eligible_for_owner_review" if dev_passes and val_passes else "rejected",
    }


def evaluate(
    books: Mapping[str, pd.DataFrame],
    windows: Mapping[str, Window],
    legs: Mapping[str, Leg],
    scores: pd.DataFrame,
    stats: Inference,
) -> dict[str, Any]:
    """Score H1, the benchmark, diagnostic correlations, and the development-only family."""
    h1, benchmark, differences, exposure = {}, {}, {}, {}
    markets = official_event_times()
    selected: dict[str, pd.DataFrame] = {}
    for sample, window in windows.items():
        pnl, coverage = scoreable(books["H1"], window)
        h1[sample] = {**describe(pnl, 52, stats), "coverage": coverage}
        reference, _ = scoreable(books["B"], window, pd.DatetimeIndex(pnl.index))
        benchmark[sample] = describe(reference, 52, stats)
        differences[sample] = compare(pnl, reference, stats)
        exposure[sample] = diagnostics(pnl, legs, scores, markets)
        selected[sample] = pnl
    secondaries, scored_secondary = test_secondary(books, windows["development"], stats)
    summary = {"H1": h1["development"], **secondaries}
    deflation = add_deflated_sharpe(
        summary, {"H1": selected["development"], **scored_secondary}, selected["validation"], stats
    )
    return {
        "n_variants_evaluated": len(summary),
        "n_secondary_tests": len(secondaries),
        "n_benchmarks": 1,
        "h1": h1,
        "benchmark": benchmark,
        "h1_minus_static": differences,
        "diagnostics": exposure,
        "secondary": secondaries,
        "deflated_sharpe": deflation,
        "kill_criteria": kill_criteria(h1),
    }


def trials(results: Mapping[str, Any], code: str) -> Iterator[Trial]:
    """Yield single-metric audit records for all evaluated candidate-window pairs."""
    entries = (
        [("H1", sample, summary) for sample, summary in results["h1"].items()]
        + [(variant, "development", summary) for variant, summary in results["secondary"].items()]
        + [("B", sample, summary) for sample, summary in results["benchmark"].items()]
    )
    for variant, sample, summary in entries:
        period = "month" if variant == "S5" else "week"
        n_obs = summary[f"{period}s"]
        net = summary["desk_net"]
        for metric, value, unit in [
            (f"net_bp_per_{period}", net["mean_bp"], f"bp/{period}"),
            ("nw_t", net["nw_t"], "t-statistic"),
        ]:
            yield Trial(
                candidate_id=CANDIDATE_IDS[variant],
                run_id=RUN_ID,
                sample=sample,
                metric=metric,
                value=value,
                unit=unit,
                n_obs=n_obs,
                cost_id="desk-v1",
                code=code,
                status="ok",
                note="rolls-only, matched H1 periods" if variant == "B" else "registered round 1",
            )


def main() -> None:
    """Run the preregistration and write reproducible public results within the worker folder."""
    test_boundaries()
    test_warm_up()
    config = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["fly1"]
    windows: dict[str, Window] = {
        label: (config[label][0], config[label][1]) for label in ("development", "validation")
    }
    holdout_start = config["holdout"][0]
    manifest = fly1.manifest()
    assert manifest["study"] == "CARRY-1"
    assert manifest["span"][1] == holdout_start
    clock = make_clock(fly1.sessions(), windows["development"])
    assert clock.days[-1] < pd.Timestamp(holdout_start, tz="UTC")
    macro = load_macro(holdout_start)
    legs = load_legs(clock)
    market, gsw_seen = macro_inputs(clock, macro)
    for root, leg in legs.items():
        market[root] = leg.daily["ret_bp"].cumsum().loc[clock.decisions]
    scores = signals(market, clock)
    audit = verify_causality(clock, legs, macro, market, scores)
    books = portfolios(clock, legs, scores, windows["development"])
    code = sha256(Path(__file__).read_bytes()).hexdigest()
    output = {
        "study_id": "FLY-1",
        "run_id": RUN_ID,
        "code_sha256": code,
        "decision_cost_id": "desk-v1",
        "decision_dv01_usd_per_order": DV01_USD,
        "stress_cost_id": "tick-v1",
        "windows_by_decision_date": windows,
        "causality": audit,
        "data_coverage": record_coverage(
            clock, legs, macro, gsw_seen, weekly=books["H1"], monthly=books["S5"]
        ),
        **evaluate(books, windows, legs, scores, inference()),
    }
    records = "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials(output, code))
    (HERE / "results.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text(records)


if __name__ == "__main__":
    main()
