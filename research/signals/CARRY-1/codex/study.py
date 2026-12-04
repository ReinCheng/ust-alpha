"""Run the registered CARRY-1 study on the development/validation extract."""

import importlib.util
import json
import math
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path
from typing import Literal, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.data.gsw import carry_rolldown_bp, zero_yield
from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import carry1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
FIRST_DAY = "2010-06-07"
VALIDATION_START = "2019-01-01"
EXTRACT_END = "2023-01-01"
FIRST_VAL = pd.Timestamp(VALIDATION_START, tz=UTC)
STOP = pd.Timestamp(EXTRACT_END, tz=UTC)
MINUTE = pd.Timedelta(minutes=1)
HORIZON_YEARS = 1 / 12
DV01_USD = 1_000 * DECISION_K
FEE_ROUND_TRIP_USD = 2.50
PRICE_COLUMNS = ["open", "high", "low", "close"]
CURVE_PARAMETERS = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
CONTRACT_KEYS = ["session_date", "instrument_id", "symbol"]
MARK_HOUR = 15
# The extract first prints on the finer ZT outright grid in the Jan 14 trading session.
ZT_TICK_CHANGE = pd.Timestamp("2019-01-14", tz=NY).tz_convert(UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """Fixed CTD maturity and duration proxies and outright contract specs."""

    root: str
    maturity_years: float
    duration_years: float
    point_value_usd: float
    tick_usd: float


# Maturities/durations: CARRY-1 pre-registration. Contract units: CME outright specs,
# transcribed in .claude/skills/ust-market-microstructure/references/futures.md.
ZT = Leg(root="ZT", maturity_years=1.9, duration_years=1.9, point_value_usd=2_000, tick_usd=7.8125)
ZN = Leg(root="ZN", maturity_years=7.0, duration_years=6.3, point_value_usd=1_000, tick_usd=15.625)
ZF = Leg(root="ZF", maturity_years=4.2, duration_years=4.1, point_value_usd=1_000, tick_usd=7.8125)
ZB = Leg(root="ZB", maturity_years=17.0, duration_years=13.5, point_value_usd=1_000, tick_usd=31.25)
type Pair = tuple[Leg, Leg]  # short end, long end
type CostRule = Literal["at_changes", "weekly_round_trip", "rolls_only"]
type Floats = NDArray[np.float64]
TWO_TEN: Pair = (ZT, ZN)
FIVE_THIRTY: Pair = (ZF, ZB)
LEGS = (ZT, ZF, ZN, ZB)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """UTC 15:00 New York marks for sessions, week ends and month ends."""

    sessions: pd.DatetimeIndex
    weekly: pd.DatetimeIndex
    monthly: pd.DatetimeIndex
    non_weekday_dates: list[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Marks immediately before/after the designated roll, indexed by UTC session mark."""

    quotes: pd.DataFrame
    future_rows: NDArray[np.int64]
    quality: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Trial:
    """Signed DV01 multiples, with +1 long the long-end leg and short the short end."""

    name: str
    pair: Pair
    weights: pd.Series
    cost_rule: CostRule = "at_changes"


class WeekExtreme(TypedDict):
    """Decision date, weekly outcome, and mean after deleting that week."""

    decision_date: str
    outcome_bp: float
    mean_without_bp: float | None


class Concentration(TypedDict):
    """One-week influence diagnostics in yield-equivalent bp and t units."""

    best_week: WeekExtreme
    worst_week: WeekExtreme
    leave_one_out_nw_t_min: float | None
    leave_one_out_nw_t_max: float | None


class Summary(TypedDict):
    """Weekly P&L metrics for one series and one window."""

    mean_bp: float
    usd_per_week: float
    usd_per_trading_day: float
    nw_lags: int
    nw_t: float | None
    annualized_sharpe: float | None
    hit_rate: float
    concentration: Concentration


class PublicWeek(TypedDict):
    """Public H1 position and paired P&L in yield-equivalent bp."""

    decision_date: str
    exit_date: str
    position: int
    gross_bp: float
    desk_net_bp: float
    stress_net_bp: float
    static_steepener_net_bp: float


class Statistics(Protocol):
    """The tested estimators in the repository's quant-alpha-research skill."""

    def nw_t_mean(self, x: Floats, lags: int) -> float:
        """Return the Bartlett HAC t of a weekly mean."""
        ...

    def sharpe(self, r: Floats, periods_per_year: float) -> dict[str, float]:
        """Return periodic and annualized Sharpe and higher moments."""
        ...

    def dsr(self, r: Floats, n_trials: int, sr_trials_std: float) -> dict[str, float | bool]:
        """Return the deflated Sharpe probability and its inputs."""
        ...

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Adjust one-sided p-values for the named family."""
        ...


def _statistics() -> Statistics:
    path = HERE.parents[3] / ".claude/skills/quant-alpha-research/scripts/qar.py"
    spec = importlib.util.spec_from_file_location("carry1_qar", path)
    if spec is None or spec.loader is None:
        msg = f"Cannot load the repository statistics toolkit at {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast("Statistics", module)


def _dates(frame: pd.DataFrame) -> pd.DatetimeIndex:
    """Parse date labels, which have no time of day or publication timezone."""
    return pd.DatetimeIndex(pd.to_datetime(frame["session_date"])).as_unit("ns")


def _ny_at(dates: pd.DatetimeIndex, hour: int) -> pd.DatetimeIndex:
    return (dates + pd.Timedelta(hours=hour)).tz_localize(NY).tz_convert(UTC).as_unit("ns")


def _local_date(at: pd.Timestamp) -> str:
    return at.tz_convert(NY).date().isoformat()


def _calendar(frame: pd.DataFrame) -> Calendar:
    dates = _dates(frame).sort_values()
    if dates.empty or dates.hasnans or dates.has_duplicates:
        msg = "The extract must provide unique session dates."
        raise ValueError(msg)
    non_weekdays = dates.day_of_week >= 5
    weekdays = dates[~non_weekdays]
    session_at = _ny_at(weekdays, MARK_HOUR)
    ungrouped = pd.Series(session_at)
    weekly = pd.DatetimeIndex(ungrouped.groupby(weekdays.to_period("W-FRI")).last())
    monthly = pd.DatetimeIndex(ungrouped.groupby(weekdays.to_period("M")).last())
    last_possible_session = pd.Timestamp(EXTRACT_END) - pd.offsets.BDay()
    expected = pd.period_range(FIRST_DAY, last_possible_session, freq="W-FRI")
    if not weekdays.to_period("W-FRI").unique().equals(expected):
        msg = "The session calendar does not account for every expected week."
        raise ValueError(msg)
    return Calendar(
        sessions=session_at,
        weekly=weekly,
        monthly=monthly,
        non_weekday_dates=[d.date().isoformat() for d in dates[non_weekdays]],
    )


def _mark_table(bars: pd.DataFrame) -> pd.DataFrame:
    local = bars["ts"].dt.tz_convert(NY)
    same_day = local.dt.date.eq(bars["session_date"])
    usable = (local.dt.hour < MARK_HOUR) & same_day
    metadata = bars.loc[usable, [*CONTRACT_KEYS, "ts"]]
    chosen = metadata.drop_duplicates(CONTRACT_KEYS, keep="last")
    # Every OHLC price is perturbed. The mark projection uses only clock and contract keys
    # to choose a row, then reads that row's close; the other fields cannot enter the study.
    corrupted = bars.loc[:, PRICE_COLUMNS] + 1_000.0
    marks = chosen.assign(
        bar_end=chosen["ts"] + MINUTE,
        close=bars.loc[chosen.index, "close"],
        corrupt_close=corrupted.loc[chosen.index, "close"],
    )
    return cast("pd.DataFrame", marks.drop(columns="ts").set_index(CONTRACT_KEYS))


def _roll_leads(bars: pd.DataFrame, rolls: pd.DataFrame) -> list[str]:
    subset = bars.loc[bars["session_date"].isin(rolls["session_date"])]
    clock = pd.Series(rolls.index, index=rolls["session_date"])
    through_mark = subset.loc[subset["ts"] + MINUTE <= subset["session_date"].map(clock)]
    sizes = through_mark.groupby(CONTRACT_KEYS)["volume"].sum()
    old = sizes.reindex(
        pd.MultiIndex.from_frame(rolls[["session_date", "pre_id", "pre_symbol"]]), fill_value=0
    )
    new = sizes.reindex(
        pd.MultiIndex.from_frame(rolls[["session_date", "post_id", "post_symbol"]]), fill_value=0
    )
    return [
        _local_date(at) for at in pd.DatetimeIndex(rolls.index)[new.to_numpy() <= old.to_numpy()]
    ]


def _market(
    bars: pd.DataFrame, calendar: Calendar, decisions: pd.DatetimeIndex, leg: Leg
) -> Market:
    ts = pd.DatetimeIndex(bars["ts"])
    if (
        bars.empty
        or ts.tz is None
        or not ts.is_monotonic_increasing
        or ts.max() + MINUTE >= STOP
        or ts.hasnans
        or not ts.floor("min").equals(ts)
        or bars.duplicated(["ts", "instrument_id", "symbol"]).any()
    ):
        msg = f"{leg.root} bars violate the extract clock, ordering or uniqueness contract."
        raise ValueError(msg)

    fronts = bars.loc[bars["is_front"], CONTRACT_KEYS].drop_duplicates().sort_values("session_date")
    dates = _dates(fronts)
    fronts = fronts.loc[dates.day_of_week < 5]
    dates = _dates(fronts)
    if dates.has_duplicates:
        msg = f"{leg.root} has multiple volume fronts on a session."
        raise ValueError(msg)
    marks = _mark_table(bars)
    pre = fronts.rename(columns={"instrument_id": "pre_id", "symbol": "pre_symbol"})
    post = pre[["pre_id", "pre_symbol"]].shift(-1).fillna(pre)
    quote_times = _ny_at(dates, MARK_HOUR)
    quotes = pre.set_axis(quote_times).assign(
        post_id=post["pre_id"].to_numpy(), post_symbol=post["pre_symbol"].to_numpy()
    )
    quotes = quotes.assign(
        roll=quotes["pre_id"].ne(quotes["post_id"]) | quotes["pre_symbol"].ne(quotes["post_symbol"])
    )
    for side in ("pre", "post"):
        key = pd.MultiIndex.from_frame(quotes[["session_date", f"{side}_id", f"{side}_symbol"]])
        matched = marks.reindex(key).set_axis(quote_times).add_prefix(f"{side}_")
        quotes = pd.concat([quotes, matched], axis=1)

    rolls = quotes.loc[quotes["roll"]]
    stale = quote_times.to_series() - quotes[["pre_bar_end", "post_bar_end"]].min(axis=1)
    stale = stale.dt.total_seconds() / 60
    week_age = stale.reindex(calendar.weekly)
    month_age = stale.reindex(calendar.monthly)
    coarsest_week_age = week_age.max()
    quality = {
        "bar_rows": len(bars),
        "sessions_without_front": [
            _local_date(at) for at in calendar.sessions.difference(quote_times)
        ],
        "weeks_with_stale_mark": int(week_age.gt(0).sum()),
        "weekly_mark_max_age_minutes": int(coarsest_week_age),
        "weekly_max_age_mark_dates": [
            _local_date(at) for at in calendar.weekly[week_age.eq(coarsest_week_age)]
        ],
        "weeks_with_mark_over_five_minutes_old": [
            _local_date(at) for at in calendar.weekly[week_age.gt(5)]
        ],
        "month_ends_with_stale_mark": int(month_age.gt(0).sum()),
        "rolls_in_extract": len(rolls),
        "rolls_with_stale_mark": [
            {"date": _local_date(at), "age_minutes": int(stale.loc[at])}
            for at in pd.DatetimeIndex(rolls.index)
            if stale.loc[at] > 0
        ],
        "roll_dates_incoming_volume_did_not_lead_at_1500": _roll_leads(bars, rolls),
        **_price_grid_quality(bars, quotes, decisions, leg),
    }
    future_rows = len(bars) - (ts + MINUTE).searchsorted(decisions, side="right")
    return Market(quotes=quotes, future_rows=future_rows, quality=quality)


def _price_grid_quality(
    bars: pd.DataFrame, quotes: pd.DataFrame, decisions: pd.DatetimeIndex, leg: Leg
) -> dict[str, object]:
    point_ticks = leg.point_value_usd / leg.tick_usd
    closes = bars["close"].to_numpy(dtype=np.float64) * point_ticks
    event_times = decisions.union(pd.DatetimeIndex(quotes.index[quotes["roll"]]))
    marks = quotes.reindex(event_times)[["pre_close", "post_close"]].to_numpy(dtype=np.float64)
    mark_ticks = marks * point_ticks
    return {
        "raw_close_rows_off_current_outright_tick_grid": int(
            (~np.isclose(closes, np.rint(closes), rtol=0, atol=1e-6)).sum()
        ),
        "decision_and_roll_dates_with_mark_off_current_tick_grid": [
            _local_date(at)
            for at in event_times[
                (
                    np.isfinite(mark_ticks)
                    & ~np.isclose(mark_ticks, np.rint(mark_ticks), rtol=0, atol=1e-6)
                ).any(axis=1)
            ]
        ],
    }


def _funding_clock(effr: pd.DataFrame) -> pd.DataFrame:
    dates = pd.DatetimeIndex(pd.to_datetime(effr["date"])).as_unit("ns")
    if dates.empty or dates.hasnans or dates.has_duplicates:
        msg = "EFFR observation dates must be nonempty, present and unique."
        raise ValueError(msg)
    end = dates.max() + pd.Timedelta(days=10)
    federal = USFederalHolidayCalendar().holidays(dates.min(), end)
    # Federal Reserve Banks stay open on the Friday preceding a Saturday holiday.
    fixed = {(1, 1), (6, 19), (7, 4), (11, 11), (12, 25)}
    following_days = federal + pd.Timedelta(days=1)
    observed_friday = [
        day.day_of_week == 4 and (next_day.month, next_day.day) in fixed
        for day, next_day in zip(federal, following_days, strict=True)
    ]
    closed = federal[~np.asarray(observed_friday, dtype=bool)]
    business = pd.date_range(
        dates.min(), end, freq=pd.offsets.CustomBusinessDay(holidays=closed.tolist())
    )
    following = business.take(business.searchsorted(dates, side="right"))
    out = effr.assign(available_at=_ny_at(following, 9), observation_date=dates)
    return out.sort_values(["available_at", "observation_date"], ignore_index=True)


def _latest(candidates: pd.DataFrame, decisions: pd.DatetimeIndex, available: str) -> pd.DataFrame:
    right = candidates.loc[candidates[available].notna()].sort_values(available, kind="stable")
    left = pd.DataFrame({"decision_at": decisions})
    return pd.merge_asof(
        left, right, left_on="decision_at", right_on=available, direction="backward"
    ).set_index("decision_at")


def _carry_panel(
    gsw: pd.DataFrame, effr: pd.DataFrame, decisions: pd.DatetimeIndex
) -> pd.DataFrame:
    long_short = gsw[["date", "available_at"]].rename(
        columns={"date": "curve_date", "available_at": "curve_at"}
    )
    one_month_pct = zero_yield(gsw, HORIZON_YEARS)
    funding = _latest(
        effr.loc[np.isfinite(effr["effr"])].rename(columns={"available_at": "funding_at"}),
        decisions,
        "funding_at",
    )
    columns = [
        funding[["funding_at", "observation_date"]].rename(
            columns={"observation_date": "funding_date"}
        )
    ]
    for name, (short, long) in (("two_ten", TWO_TEN), ("five_thirty", FIVE_THIRTY)):
        curve_bp = carry_rolldown_bp(gsw, long.maturity_years, 1) - carry_rolldown_bp(
            gsw, short.maturity_years, 1
        )
        covered = gsw[f"SVENY{math.ceil(long.maturity_years):02d}"].notna()
        candidates = long_short.assign(curve_bp=curve_bp, curve_funding_pct=one_month_pct)
        matched = _latest(candidates.loc[covered & np.isfinite(curve_bp)], decisions, "curve_at")
        slope_funding = 100 * HORIZON_YEARS * (1 / long.maturity_years - 1 / short.maturity_years)
        carry_bp = matched["curve_bp"] + slope_funding * (
            matched["curve_funding_pct"] - funding["effr"]
        )
        sources = matched[["curve_at", "curve_date"]].add_prefix(f"{name}_")
        columns.append(sources.assign(**{f"{name}_bp": carry_bp}))
        if name == "two_ten":
            columns.append(matched[["curve_bp"]].rename(columns={"curve_bp": "gsw_funding_bp"}))
    panel = pd.concat(columns, axis=1)
    if panel.isna().any().any():
        msg = "At least one decision lacks usable funding or a usable curve."
        raise ValueError(msg)
    return panel


def _direction(carry_bp: pd.Series) -> pd.Series:
    return pd.Series(np.where(carry_bp.gt(0), 1.0, -1.0), index=carry_bp.index).where(
        carry_bp.notna(), 0.0
    )


def _trials(panel: pd.DataFrame, calendar: Calendar) -> dict[str, Trial]:
    decision_times = pd.DatetimeIndex(panel.index)
    weekly = calendar.weekly.intersection(decision_times)
    dev = weekly[weekly < FIRST_VAL]
    month = calendar.monthly.intersection(decision_times)
    month = month[month < FIRST_VAL]
    current = panel.loc[dev, "two_ten_bp"]
    earlier = current.shift(1).expanding()
    mean_12_bp = panel.loc[month, "two_ten_bp"].rolling(12).mean().reindex(dev, method="ffill")
    scaled = (current / earlier.std(ddof=1).where(lambda std: std > 0)).clip(-1, 1).fillna(0.0)
    return {
        "h1": Trial(
            name="Weekly 2s10s sign",
            pair=TWO_TEN,
            weights=_direction(panel.loc[weekly, "two_ten_bp"]),
        ),
        "monthly": Trial(
            name="Month-end decisions",
            pair=TWO_TEN,
            weights=_direction(panel.loc[month, "two_ten_bp"]),
        ),
        "expanding_mean": Trial(
            name="Sign vs prior expanding mean",
            pair=TWO_TEN,
            weights=_direction(current - earlier.mean()),
        ),
        "carry1_12": Trial(
            name="Sign of trailing 12 month-end values",
            pair=TWO_TEN,
            weights=_direction(mean_12_bp),
        ),
        "five_thirty": Trial(
            name="Weekly 5s30s sign",
            pair=FIVE_THIRTY,
            weights=_direction(panel.loc[dev, "five_thirty_bp"]),
        ),
        "curve_funding": Trial(
            name="GSW one-month funding",
            pair=TWO_TEN,
            weights=_direction(panel.loc[dev, "gsw_funding_bp"]),
        ),
        "scaled": Trial(
            name="Carry over prior expanding SD",
            pair=TWO_TEN,
            weights=scaled,
            cost_rule="weekly_round_trip",
        ),
    }


def _marked_positions(
    weights: pd.Series, quotes: pd.DataFrame, times: pd.DatetimeIndex
) -> pd.DataFrame:
    booked = quotes.reindex(times)
    px = booked[["pre_close", "post_close"]].to_numpy(dtype=np.float64)
    missing = ~np.isfinite(px).all(axis=1) | (px <= 0).any(axis=1)
    late = (booked["pre_bar_end"].gt(times) | booked["post_bar_end"].gt(times)).to_numpy()
    invalid = missing | late
    if invalid.any():
        dates = [_local_date(at) for at in times[invalid]]
        msg = f"Missing, invalid or late same-session mark on {dates}"
        raise ValueError(msg)
    return booked.assign(weight=weights.reindex(times, method="ffill").fillna(0.0))


def _weekly_sums(values: pd.DataFrame, clock: pd.DatetimeIndex) -> pd.DataFrame:
    # Events on a weekly boundary enter the new holding interval, except for the
    # terminal liquidation, which belongs to the last interval.
    locations = (clock.searchsorted(values.index, side="right") - 1).clip(max=len(clock) - 2)
    if (locations < 0).any():
        msg = "An accounting event predates the first weekly interval."
        raise AssertionError(msg)
    return values.groupby(clock.take(locations)).sum().reindex(clock[:-1], fill_value=0)


def _leg_pnl(
    clock: pd.DatetimeIndex, trial: Trial, leg: Leg, market: Market, desk_round_trip_bp: float
) -> pd.DataFrame:
    weights = trial.weights
    weights = weights.loc[(weights.index >= clock[0]) & (weights.index < clock[-1])]
    changes = weights.loc[weights.ne(weights.shift(fill_value=0))]
    roll_dates = market.quotes.index[market.quotes["roll"]]
    inside_roll = roll_dates[(roll_dates >= clock[0]) & (roll_dates < clock[-1])]
    grid = clock.union(pd.DatetimeIndex(inside_roll)).union(pd.DatetimeIndex(changes.index))
    marks = _marked_positions(weights, market.quotes, grid)
    old_weight = marks["weight"].shift(fill_value=0.0).abs()
    held_at_roll = old_weight.where(marks.index.isin(inside_roll), 0.0)

    for key in ("id", "symbol"):
        if not (
            marks[f"post_{key}"].iloc[:-1].to_numpy() == marks[f"pre_{key}"].iloc[1:].to_numpy()
        ).all():
            msg = f"{leg.root} P&L segment crosses a dated-contract boundary."
            raise AssertionError(msg)
    price_return = (marks["pre_close"].shift(-1) / marks["post_close"] - 1).where(
        marks.index < clock[-1], 0.0
    )
    gross_bp = price_return * (10_000 / leg.duration_years) * marks["weight"]

    # Convert one outright round trip per contract to yield bp with its contemporaneous
    # fixed-duration DV01. Desk round trips always use the single approved order DV01.
    tick_usd = (
        np.where(grid < ZT_TICK_CHANGE, 2 * leg.tick_usd, leg.tick_usd)
        if leg == ZT
        else leg.tick_usd
    )
    stress_factor = (
        (tick_usd + FEE_ROUND_TRIP_USD) * 10_000 / (leg.duration_years * leg.point_value_usd)
    )
    pre_stress_bp = stress_factor / marks["pre_close"]
    post_stress_bp = stress_factor / marks["post_close"]
    desk_cost_bp = held_at_roll * desk_round_trip_bp
    stress_cost_bp = held_at_roll * (pre_stress_bp + post_stress_bp) / 2
    match trial.cost_rule:
        case "at_changes":
            executable = marks["weight"].where(marks.index < clock[-1], 0.0)
            orders = (executable - executable.shift(fill_value=0.0)).abs()
            desk_cost_bp = desk_cost_bp + orders * desk_round_trip_bp / 2
            trade_stress_bp = post_stress_bp.where(marks.index < clock[-1], pre_stress_bp)
            stress_cost_bp = stress_cost_bp + orders * trade_stress_bp / 2
        case "weekly_round_trip":
            magnitude = marks["weight"].abs().where(marks.index.isin(clock[:-1]), 0.0)
            desk_cost_bp = desk_cost_bp + magnitude * desk_round_trip_bp
            stress_cost_bp = stress_cost_bp + magnitude * post_stress_bp

    return _weekly_sums(
        pd.DataFrame(
            {
                "gross_bp": gross_bp,
                "desk_cost_bp": desk_cost_bp,
                "stress_cost_bp": stress_cost_bp,
                "active_rolls": held_at_roll.gt(0).astype(int),
            }
        ),
        clock,
    )


def _weekly_pnl(
    clock: pd.DatetimeIndex,
    trial: Trial,
    markets: Mapping[str, Market],
    cost_bp: Mapping[str, float],
    calendar: Calendar,
) -> pd.DataFrame:
    short, long = (
        _leg_pnl(clock, trial, leg, markets[leg.root], cost_bp[leg.root]) for leg in trial.pair
    )
    gross_bp = long["gross_bp"] - short["gross_bp"]
    weights = trial.weights.loc[
        (trial.weights.index >= clock[0]) & (trial.weights.index < clock[-1])
    ]
    sign_changes = (weights * weights.shift(fill_value=0)).lt(0)
    entries = pd.DataFrame({"sign_changes": sign_changes.astype(int)})
    weight_grid = clock.union(pd.DatetimeIndex(weights.index))
    position = weights.reindex(weight_grid, method="ffill").fillna(0)
    exposed = _weekly_sums(pd.DataFrame({"exposed": position.iloc[:-1].ne(0)}), clock)[
        "exposed"
    ].gt(0)
    session_locations = calendar.sessions.get_indexer(clock)
    day_counts = np.diff(session_locations)
    if (session_locations < 0).any() or not (day_counts > 0).all():
        msg = "Weekly boundaries must be increasing exchange sessions."
        raise AssertionError(msg)
    return pd.DataFrame(
        {
            "exit_at": clock[1:],
            "weight": position.reindex(clock[:-1]),
            "exposed": exposed,
            "sign_changes": _weekly_sums(entries, clock)["sign_changes"],
            "legs_rolled": short["active_rolls"] + long["active_rolls"],
            "trading_days": day_counts,
            "gross_bp": gross_bp,
            "desk_net_bp": gross_bp - short["desk_cost_bp"] - long["desk_cost_bp"],
            "stress_net_bp": gross_bp - short["stress_cost_bp"] - long["stress_cost_bp"],
        },
        index=clock[:-1],
    )


def _audit_causality(
    panel: pd.DataFrame,
    gsw: pd.DataFrame,
    effr: pd.DataFrame,
    calendar: Calendar,
    markets: Mapping[str, Market],
) -> dict[str, object]:
    carry_columns = ["two_ten_bp", "five_thirty_bp", "gsw_funding_bp"]

    def targets(features: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame(
            {name: trial.weights for name, trial in _trials(features, calendar).items()}
        )

    assert_causal(targets, panel[carry_columns], cut_points=9)
    original = _trials(panel, calendar)
    different_curve = dict.fromkeys(gsw.filter(regex=r"^SVEN(P)?Y\d{2}$").columns, 45.0)
    different_curve.update(
        zip(CURVE_PARAMETERS, (20.0, -30.0, 40.0, 50.0, 1.25, 4.75), strict=True)
    )
    bad_gsw = gsw.assign(**different_curve)
    bad_effr = effr.assign(effr=100.0)
    gsw_at = pd.DatetimeIndex(gsw["available_at"])
    effr_at = pd.DatetimeIndex(effr["available_at"])
    gsw_split = gsw_at.searchsorted(panel.index, side="right")
    effr_split = effr_at.searchsorted(panel.index, side="right")

    decision_times = pd.DatetimeIndex(panel.index)
    for cut, n_curve, n_effr in zip(decision_times, gsw_split, effr_split, strict=True):
        checked = _carry_panel(
            pd.concat([gsw.iloc[:n_curve], bad_gsw.iloc[n_curve:]]),
            pd.concat([effr.iloc[:n_effr], bad_effr.iloc[n_effr:]]),
            decision_times,
        )
        pd.testing.assert_frame_equal(checked.loc[:cut], panel.loc[:cut], check_exact=True)
        changed = _trials(checked, calendar)
        for name, trial in original.items():
            pd.testing.assert_series_equal(
                changed[name].weights.loc[:cut], trial.weights.loc[:cut], check_exact=True
            )

        # Mixing real and perturbed marks by source bar end is equivalent to changing
        # the raw OHLC suffix and projecting it afresh: the selector is price invariant.
        cut_clock = pd.DatetimeIndex([cut])
        for root, market in markets.items():
            quotes = market.quotes
            poisoned = quotes.assign(
                pre_close=quotes["pre_close"].where(
                    quotes["pre_bar_end"].le(cut), quotes["pre_corrupt_close"]
                ),
                post_close=quotes["post_close"].where(
                    quotes["post_bar_end"].le(cut), quotes["post_corrupt_close"]
                ),
            )
            for name, trial in original.items():
                if (name != "h1" and cut >= FIRST_VAL) or all(
                    leg.root != root for leg in trial.pair
                ):
                    continue
                baseline = _marked_positions(trial.weights, quotes, cut_clock)
                replay = _marked_positions(changed[name].weights, poisoned, cut_clock)
                state = [
                    "weight",
                    "pre_close",
                    "pre_bar_end",
                    "post_close",
                    "post_bar_end",
                    "post_id",
                    "post_symbol",
                ]
                pd.testing.assert_frame_equal(replay[state], baseline[state], check_exact=True)

    return {
        "passed": True,
        "decision_cutoffs": len(panel),
        "weekly_cutoffs": len(calendar.weekly),
        "additional_month_end_cutoffs": len(panel) - len(calendar.weekly),
        "gsw_row_cutoff_pairs_corrupted": int((len(gsw) - gsw_split).sum()),
        "effr_row_cutoff_pairs_corrupted": int((len(effr) - effr_split).sum()),
        "futures_bar_cutoff_pairs_corrupted_by_root": {
            root: int(market.future_rows.sum()) for root, market in markets.items()
        },
        "ohlc_fields_per_futures_bar": len(PRICE_COLUMNS),
        "volume_front_schedule_fixed_in_price_perturbation": True,
        "additional_assert_causal_cutoffs": 9,
        "known_answer_checks_passed": True,
    }


def _check_marks_and_rolls() -> None:
    days = pd.DatetimeIndex(["2022-03-04", "2022-03-07", "2022-03-11"])
    t0, roll, end = _ny_at(days, 15)
    # 15:00 starts a bar that completes too late. An overnight trade belongs to the
    # next session but must not proxy for that day's missing daytime quote.
    bars = pd.DataFrame(
        {
            "session_date": [days[0].date(), days[0].date(), days[1].date()],
            "instrument_id": [1, 1, 2],
            "symbol": ["X1", "X1", "X2"],
            "ts": [t0 - MINUTE, t0, t0 + pd.Timedelta(hours=4)],
            **dict.fromkeys(PRICE_COLUMNS, (100.0, 999.0, 200.0)),
        }
    )
    marks = _mark_table(bars)
    assert len(marks) == 1
    mark = marks.iloc[0]
    assert mark["close"] == 100
    assert mark["bar_end"] == t0
    assert mark["corrupt_close"] == 1_100
    changed = bars.assign(
        **{
            column: bars[column].where(bars["ts"] + MINUTE <= t0, bars[column] + 1_000.0)
            for column in PRICE_COLUMNS
        }
    )
    pd.testing.assert_frame_equal(_mark_table(changed), marks, check_exact=True)
    mark_times = pd.DatetimeIndex([t0, roll, end])
    market = Market(
        quotes=pd.DataFrame(
            {
                "pre_id": [1, 1, 2],
                "post_id": [1, 2, 2],
                "pre_symbol": ["X1", "X1", "X2"],
                "post_symbol": ["X1", "X2", "X2"],
                "pre_close": [100.0, 101.0, 204.0],
                "post_close": [100.0, 200.0, 204.0],
                "pre_bar_end": mark_times,
                "post_bar_end": mark_times,
                "roll": [False, True, False],
            },
            index=mark_times,
        ),
        future_rows=np.array([], dtype=np.int64),
        quality={},
    )
    clock = pd.DatetimeIndex([t0, end])
    test_leg = Leg(root="X", maturity_years=5, duration_years=5, point_value_usd=1_000, tick_usd=10)
    weights = pd.Series([1.0, -1.0], index=pd.DatetimeIndex([t0, roll]))
    trade = Trial(name="Roll and reversal", pair=TWO_TEN, weights=weights)
    result = _leg_pnl(clock, trade, test_leg, market, 2.0).iloc[0]
    # Old 100 -> 101 long and new 200 -> 204 short. One order each at entry and
    # liquidation, two at the roll, and two at the separate position reversal.
    assert math.isclose(result["gross_bp"], 20 - 40, abs_tol=1e-10)
    assert result["desk_cost_bp"] == 6
    assert result["active_rolls"] == 1
    assert math.isclose(
        result["stress_cost_bp"],
        12.5 * 10_000 / 5_000 * (0.5 / 100 + 0.5 / 101 + 1.5 / 200 + 0.5 / 204),
    )
    scaled = Trial(
        name="Scaled with roll",
        pair=TWO_TEN,
        weights=weights.iloc[:1] / 2,
        cost_rule="weekly_round_trip",
    )
    assert _leg_pnl(clock, scaled, test_leg, market, 2.0).iloc[0]["desk_cost_bp"] == 2


def _check_macro_clock() -> None:
    funding = _funding_clock(
        pd.DataFrame(
            {
                "date": ["2021-11-24", "2021-12-23", "2021-12-30", "2022-11-23"],
                "effr": [1.0] * 4,
            }
        )
    )
    assert funding["available_at"].dt.tz_convert(NY).dt.strftime("%Y-%m-%d %H:%M").tolist() == [
        "2021-11-26 09:00",
        "2021-12-24 09:00",
        "2021-12-31 09:00",
        "2022-11-25 09:00",
    ]

    cutoff = pd.Timestamp("2022-03-11 20:00", tz=UTC)
    releases = pd.DatetimeIndex([cutoff - MINUTE, cutoff, cutoff + MINUTE])
    curve = pd.DataFrame(
        {
            "date": pd.date_range("2022-02-23", periods=3, tz=UTC),
            "available_at": releases,
            "SVENY07": [1.0, 2.0, 3.0],
            "SVENY17": [1.0, 2.0, 3.0],
            "BETA0": [1.0, 2.0, 3.0],
            "BETA1": -1.0,
            "BETA2": 1.0,
            "BETA3": 2.0,
            "TAU1": 1.5,
            "TAU2": 3.0,
        }
    )
    effr = pd.DataFrame(
        {
            "available_at": releases,
            "observation_date": pd.date_range("2022-03-07", periods=3),
            "effr": [0.5, 1.0, 4.5],
        }
    )
    selected = _carry_panel(curve, effr, pd.DatetimeIndex([cutoff])).iloc[0]
    assert selected["two_ten_curve_at"] == cutoff
    assert selected["funding_at"] == cutoff

    def leg_bp(leg: Leg) -> float:
        maturity = leg.maturity_years
        remaining = maturity - HORIZON_YEARS
        y_pct = zero_yield(curve.iloc[1:2], maturity).iloc[0]
        shorter_pct = zero_yield(curve.iloc[1:2], remaining).iloc[0]
        return float(
            100 * (HORIZON_YEARS * (y_pct - 1) + remaining * (y_pct - shorter_pct)) / maturity
        )

    assert math.isclose(selected["two_ten_bp"], leg_bp(ZN) - leg_bp(ZT), abs_tol=1e-12)
    assert math.isclose(selected["five_thirty_bp"], leg_bp(ZB) - leg_bp(ZF), abs_tol=1e-12)

    # One genuinely blank fitted curve row cannot displace the last usable row.
    blank = curve.assign(SVENY07=[1.0, np.nan, 3.0], SVENY17=[1.0, np.nan, 3.0])
    skipped = _carry_panel(blank, effr, pd.DatetimeIndex([cutoff])).iloc[0]
    assert skipped["two_ten_curve_at"] == cutoff - MINUTE


def _maybe(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _lag(n: int) -> int:
    return int(max(math.floor(4 * (n / 100) ** (2 / 9)), 2))


def _concentration(values: pd.Series, stats: Statistics) -> Concentration:
    bp = values.to_numpy(dtype=np.float64)
    decisions = pd.DatetimeIndex(values.index)
    n = len(bp)

    def extreme(i: int) -> WeekExtreme:
        without = float(np.delete(bp, i).mean()) if n > 1 else None
        return {
            "decision_date": _local_date(decisions[i]),
            "outcome_bp": float(bp[i]),
            "mean_without_bp": without,
        }

    deleted = [
        t for i in range(n) if math.isfinite(t := stats.nw_t_mean(np.delete(bp, i), _lag(n - 1)))
    ]
    return {
        "best_week": extreme(int(bp.argmax())),
        "worst_week": extreme(int(bp.argmin())),
        "leave_one_out_nw_t_min": min(deleted, default=None),
        "leave_one_out_nw_t_max": max(deleted, default=None),
    }


def _summarize(values: pd.Series, days: int, stats: Statistics) -> Summary:
    bp = values.to_numpy(dtype=np.float64)
    n = len(bp)
    if n == 0 or days <= 0 or not np.isfinite(bp).all():
        msg = "Weekly inference requires a nonempty, finite series and trading-day count."
        raise ValueError(msg)
    mean_bp = float(bp.mean())
    return {
        "mean_bp": mean_bp,
        "usd_per_week": mean_bp * DV01_USD,
        "usd_per_trading_day": float(bp.sum()) * DV01_USD / days,
        "nw_lags": _lag(n),
        "nw_t": _maybe(stats.nw_t_mean(bp, _lag(n))),
        "annualized_sharpe": _maybe(stats.sharpe(bp, 52)["sr_annual"]),
        "hit_rate": float((bp > 0).mean()),
        "concentration": _concentration(values, stats),
    }


def _describe(weekly: pd.DataFrame, stats: Statistics) -> dict[str, object]:
    days = int(weekly["trading_days"].sum())
    return {
        "weeks": len(weekly),
        "trade_weeks": int(weekly["exposed"].sum()),
        "flat_weeks": int((~weekly["exposed"]).sum()),
        "trading_days": days,
        "sign_changes": int(weekly["sign_changes"].sum()),
        "flattener_share": float(weekly["weight"].gt(0).mean()),
        "steepener_share": float(weekly["weight"].lt(0).mean()),
        "legs_rolled": int(weekly["legs_rolled"].sum()),
        "gross": _summarize(weekly["gross_bp"], days, stats),
        "desk_net": _summarize(weekly["desk_net_bp"], days, stats),
        "stress": _summarize(weekly["stress_net_bp"], days, stats),
    }


def _window(
    weekly: pd.DataFrame,
    scheduled: pd.DatetimeIndex,
    excluded: Mapping[str, str],
    stats: Statistics,
) -> dict[str, object]:
    included = pd.DatetimeIndex(weekly.index)
    if not included.is_unique or not included.isin(scheduled).all():
        msg = "Weekly reconciliation found duplicate or unscheduled results."
        raise AssertionError(msg)
    missing = scheduled.difference(included)
    if set(excluded) != {_local_date(at) for at in missing}:
        msg = "Weekly reconciliation has an unlisted or extraneous exclusion."
        raise AssertionError(msg)
    trade_weeks = int(weekly["exposed"].sum())
    flat_weeks = int((~weekly["exposed"]).sum())
    assert len(scheduled) == trade_weeks + flat_weeks + len(excluded)
    return {
        **_describe(weekly, stats),
        "scheduled_weeks": len(scheduled),
        "excluded_weeks": dict(excluded),
        "by_year": {
            str(year): _describe(rows, stats)
            for year, rows in weekly.groupby(included.year, sort=True)
        },
    }


def _relative(
    primary: pd.DataFrame, benchmark: pd.DataFrame, stats: Statistics
) -> dict[str, object]:
    pd.testing.assert_index_equal(primary.index, benchmark.index)
    delta_bp = primary["desk_net_bp"] - benchmark["desk_net_bp"]
    days = primary["trading_days"]
    return {
        **_summarize(delta_bp, int(days.sum()), stats),
        "by_year": {
            str(year): _summarize(values, int(days.loc[values.index].sum()), stats)
            for year, values in delta_bp.groupby(pd.DatetimeIndex(delta_bp.index).year)
        },
    }


def _yield_changes(gsw: pd.DataFrame, weekly: pd.DataFrame) -> pd.Series:
    # Diagnostic outcome only. Require observation-date matches at both endpoints,
    # so the physical removal of late-available GSW rows cannot create a zero change.
    observed = gsw.set_index(gsw["date"].dt.date)["SVENY10"]
    start_date = pd.DatetimeIndex(weekly.index).tz_convert(NY).date
    start = observed.reindex(start_date).to_numpy(dtype=np.float64)
    end = observed.reindex(weekly["exit_at"].dt.tz_convert(NY).dt.date).to_numpy(dtype=np.float64)
    return pd.Series(100 * (end - start), index=weekly.index)


def _correlations(
    weekly: pd.DataFrame,
    benchmark: pd.DataFrame,
    yield_change_bp: pd.Series,
) -> dict[str, float | int | None]:
    net_bp = weekly["desk_net_bp"]
    return {
        "desk_net_vs_static_steepener_net": _maybe(float(net_bp.corr(benchmark["desk_net_bp"]))),
        "desk_net_vs_gsw_10y_zero_yield_change": _maybe(float(net_bp.corr(yield_change_bp))),
        "n_gsw_10y_matched_weeks": int(yield_change_bp.notna().sum()),
    }


def _weekly_public(weekly: pd.DataFrame, benchmark: pd.DataFrame) -> list[PublicWeek]:
    dates = pd.DatetimeIndex(weekly.index)
    exits = pd.DatetimeIndex(weekly["exit_at"])
    position = weekly["weight"].to_numpy(dtype=np.int64)
    pnl = weekly[["gross_bp", "desk_net_bp", "stress_net_bp"]].to_numpy(dtype=np.float64)
    static_net = benchmark["desk_net_bp"].to_numpy(dtype=np.float64)
    return [
        {
            "decision_date": _local_date(at),
            "exit_date": _local_date(exit_at),
            "position": int(weight),
            "gross_bp": float(gross_bp),
            "desk_net_bp": float(net_bp),
            "stress_net_bp": float(stress_bp),
            "static_steepener_net_bp": float(static_bp),
        }
        for at, exit_at, weight, (gross_bp, net_bp, stress_bp), static_bp in zip(
            dates, exits, position, pnl, static_net, strict=True
        )
    ]


def _load_macro() -> tuple[pd.DataFrame, pd.DataFrame]:
    gsw = (
        carry1.gsw()
        .assign(
            date=lambda df: df["date"].astype("datetime64[ns, UTC]"),
            available_at=lambda df: df["available_at"].astype("datetime64[ns, UTC]"),
        )
        .sort_values("available_at", ignore_index=True)
    )
    effr = _funding_clock(carry1.effr())
    if (
        gsw.empty
        or gsw["date"].isna().any()
        or gsw["date"].duplicated().any()
        or gsw["available_at"].isna().any()
        or gsw["available_at"].max() >= STOP
        or effr["observation_date"].max() >= pd.Timestamp(EXTRACT_END)
    ):
        msg = "The curve or funding input violates the preregistered extract boundary."
        raise ValueError(msg)
    return gsw, effr


def _verify_manifest() -> dict[str, int]:
    if not os.environ.get("USTALPHA_DATA_DIR"):
        msg = "Point USTALPHA_DATA_DIR at the CARRY-1 study extract."
        raise ValueError(msg)
    manifest = carry1.manifest()
    if (
        manifest.get("study") != "CARRY-1"
        or manifest.get("span") != [FIRST_DAY, EXTRACT_END]
        or manifest.get("roots") != list(carry1.ROOTS)
        or manifest["windows"]["development"] != [FIRST_DAY, "2018-12-31"]
        or manifest["windows"]["validation"] != [VALIDATION_START, "2022-12-31"]
        or manifest["windows"]["holdout"] != [EXTRACT_END, "2026-11-20"]
    ):
        msg = "Expected the registered CARRY-1 extract with the holdout physically removed."
        raise ValueError(msg)
    return {name: int(count) for name, count in manifest["counts"].items()}


def _kill_criteria(primary: pd.DataFrame, stats: Statistics) -> tuple[dict[str, object], str]:
    development = primary.loc[primary.index < FIRST_VAL, "desk_net_bp"].to_numpy(dtype=np.float64)
    validation = primary.loc[primary.index >= FIRST_VAL, "desk_net_bp"].to_numpy(dtype=np.float64)
    dev_t = stats.nw_t_mean(development, _lag(len(development)))
    validation_rejects = bool(validation.mean() <= 0)
    dev_rejects = bool(development.mean() <= 0 or not math.isfinite(dev_t) or dev_t < 1.5)
    rejected = dev_rejects or validation_rejects
    return {
        "development": {"rule": "mean net <= 0 or NW t < 1.5", "triggered": dev_rejects},
        "validation": {"rule": "mean net <= 0", "triggered": validation_rejects},
        "holdout": {
            "rule": "mean net <= 0 rejects; otherwise NW t >= 1.0 validates, else watch",
            "status": "ineligible" if rejected else "eligible_for_owner_run",
            "triggered": None,
        },
    }, "reject" if rejected else "eligible_for_owner_holdout"


def _source_quality(
    panel: pd.DataFrame, gsw: pd.DataFrame, effr: pd.DataFrame
) -> dict[str, object]:
    clock = pd.Series(panel.index, index=panel.index)
    curve_days = (clock.dt.normalize() - panel["two_ten_curve_date"]).dt.days
    funding_days = (
        clock.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize() - panel["funding_date"]
    ).dt.days
    return {
        "gsw_rows": len(gsw),
        "gsw_max_available_at": gsw["available_at"].max().isoformat(),
        "gsw_last_observation_date": gsw["date"].max().date().isoformat(),
        "effr_rows": len(effr),
        "effr_last_observation_date": effr["observation_date"].max().date().isoformat(),
        "h1_curve_observation_age_min_max_calendar_days": [
            int(curve_days.min()),
            int(curve_days.max()),
        ],
        "effr_observation_age_min_max_calendar_days": [
            int(funding_days.min()),
            int(funding_days.max()),
        ],
    }


def _stale_h1_reversals(
    weekly: pd.DataFrame, markets: Mapping[str, Market]
) -> dict[str, list[str]]:
    times = pd.DatetimeIndex(weekly.index[weekly["sign_changes"].gt(0)])
    flags = {
        leg.root: markets[leg.root].quotes["post_bar_end"].reindex(times).lt(times)
        for leg in TWO_TEN
    }
    return {root: [_local_date(at) for at in times[stale]] for root, stale in flags.items()}


def _results(
    *,
    calendar: Calendar,
    gsw: pd.DataFrame,
    effr: pd.DataFrame,
    panel: pd.DataFrame,
    markets: Mapping[str, Market],
    cost_bp: Mapping[str, float],
    stats: Statistics,
) -> dict[str, object]:
    clock = calendar.weekly
    development = clock[clock < FIRST_VAL]
    validation = clock[clock >= FIRST_VAL]
    # With the final Friday also the extract's last session, the final opportunity
    # has no forward mark. Liquidate the preceding position there.
    if calendar.sessions[-1] != clock[-1] or markets["ZN"].quotes.index[-1] != clock[-1]:
        msg = "The terminal weekly mark does not match the end of the extract."
        raise ValueError(msg)
    excluded = {_local_date(clock[-1]): "No next 15:00 session mark inside the extract"}
    trials = _trials(panel, calendar)
    h1 = _weekly_pnl(clock, trials["h1"], markets, cost_bp, calendar)
    always_short = Trial(
        name="Static steepener",
        pair=TWO_TEN,
        weights=pd.Series(-1.0, index=clock[:1]),
        cost_rule="rolls_only",
    )
    static = _weekly_pnl(clock, always_short, markets, cost_bp, calendar)
    dev_clock = clock[: len(development) + 1]
    dev_trials = {
        "h1": h1.loc[h1.index < FIRST_VAL],
        **{
            name: _weekly_pnl(dev_clock, trial, markets, cost_bp, calendar)
            for name, trial in trials.items()
            if name != "h1"
        },
    }
    trial_sharpes = [
        stats.sharpe(weekly["desk_net_bp"].to_numpy(dtype=np.float64), 1)["sr"]
        for weekly in dev_trials.values()
    ]
    trial_sd = float(np.std(trial_sharpes, ddof=1))
    if not math.isfinite(trial_sd):
        msg = "Deflation requires finite development Sharpes across all registered trials."
        raise ValueError(msg)

    primary = {}
    benchmarks = {}
    paired = {}
    yield_change_bp = _yield_changes(gsw, h1)
    for name, dates, omitted in (
        ("development", development, {}),
        ("validation", validation, excluded),
    ):
        weekly = h1.loc[h1.index.isin(dates)]
        same_weeks = static.loc[weekly.index]
        primary[name] = {
            **_window(weekly, dates, omitted, stats),
            "deflated_sharpe": stats.dsr(
                weekly["desk_net_bp"].to_numpy(dtype=np.float64), len(trials), trial_sd
            ),
            "correlations": _correlations(weekly, same_weeks, yield_change_bp.loc[weekly.index]),
            "weekly": _weekly_public(weekly, same_weeks),
        }
        benchmarks[name] = _window(same_weeks, dates, omitted, stats)
        paired[name] = _relative(weekly, same_weeks, stats)

    secondaries = {}
    p_values = []
    for name, weekly in dev_trials.items():
        if name == "h1":
            continue
        values = weekly["desk_net_bp"].to_numpy(dtype=np.float64)
        t = stats.nw_t_mean(values, _lag(len(values)))
        p = math.erfc(t / math.sqrt(2)) / 2 if math.isfinite(t) else 1.0
        p_values.append(p)
        secondaries[name] = {
            "name": trials[name].name,
            **_window(weekly, development, {}, stats),
            "p_one_sided": p,
            "deflated_sharpe": stats.dsr(values, len(trials), trial_sd),
        }
    for result, adjusted in zip(
        secondaries.values(), stats.adjust_pvalues(p_values, "holm"), strict=True
    ):
        result["p_holm_one_sided"] = adjusted

    criteria, verdict = _kill_criteria(h1, stats)
    return {
        "signal": "CARRY-1",
        "verdict": verdict,
        "dv01_usd_per_leg": DV01_USD,
        "n_variants_evaluated": len(trials),
        "trial_log": {
            name: {
                "rule": trial.name,
                "root_pair": [leg.root for leg in trial.pair],
                "scored_windows": ["development", "validation"]
                if name == "h1"
                else ["development"],
                "disposition": verdict if name == "h1" else "secondary",
            }
            for name, trial in trials.items()
        },
        "h1": primary,
        "static_steepener": benchmarks,
        "h1_minus_static_steepener": paired,
        "secondary_development": secondaries,
        "kill_criteria": criteria,
        "data_quality": {
            **_source_quality(panel.loc[calendar.weekly], gsw, effr),
            "session_count": len(calendar.sessions),
            "ignored_non_weekday_session_dates": calendar.non_weekday_dates,
            "h1_sign_change_dates_with_stale_mark_by_root": _stale_h1_reversals(h1, markets),
            "by_root": {root: market.quality for root, market in markets.items()},
        },
        "causality": _audit_causality(panel, gsw, effr, calendar, markets),
    }


def main() -> None:
    """Validate the bounded inputs and write the deterministic public results JSON."""
    expected_counts = _verify_manifest()
    _check_marks_and_rolls()
    _check_macro_clock()
    gsw, effr = _load_macro()
    calendar = _calendar(carry1.sessions())
    decisions = calendar.weekly.union(calendar.monthly[calendar.monthly < FIRST_VAL])
    panel = _carry_panel(gsw, effr, decisions)
    markets = {
        leg.root: _market(carry1.bars_1m(leg.root), calendar, decisions, leg) for leg in LEGS
    }
    counts = {
        "curves/gsw": len(gsw),
        "macro/effr": len(effr),
        **{f"bars_1m/{root}": market.quality["bar_rows"] for root, market in markets.items()},
    }
    if counts != expected_counts:
        msg = "CARRY-1 extract row counts differ from the manifest."
        raise ValueError(msg)
    try:
        table = load(carry1.study_dir() / "desk_cost.toml")
        cost_bp = {root: table[root].round_trip_bp(DECISION_K) for root in markets}
    except ValueError:
        msg = "The extract desk table cannot price the registered order."
        raise ValueError(msg) from None
    results = _results(
        calendar=calendar,
        gsw=gsw,
        effr=effr,
        panel=panel,
        markets=markets,
        cost_bp=cost_bp,
        stats=_statistics(),
    )
    (HERE / "results.json").write_text(
        json.dumps(results, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
