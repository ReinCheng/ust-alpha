"""Independent INTL-1 replication using the frozen development/validation extract."""

import hashlib
import importlib.util
import json
import math
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import t as student_t

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.events import load_events
from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import intl1
from ustalpha.units import spec

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
WEEK = "W-FRI"
MINUTE = pd.Timedelta(minutes=1)
HOUR = pd.Timedelta(hours=1)
OHLC = ["open", "high", "low", "close"]
CLOSE = OHLC.index("close")
CONTRACT = ["instrument_id", "symbol"]
DURATION: Final = {"ZN": 6.3, "ZF": 4.1, "ZT": 1.9}  # INTL-1 section 1
EVENT_HOURS = ("08:30", "10:00", "14:00")
YIELDS = ("bund10", "gilt10", "jgb10")
COUNTRIES = ("DEU", "GBR", "JPN")
GSW_PARAMS = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
# First fine-grid trading date in this extract, also identified in the TSM-1 audit.
ZT_FINE_TICK = date(2019, 1, 14)
US_DV01 = 1000 * desk_cost.DECISION_K
RUN_ID = "codex-r1-20261204"

type Floats = NDArray[np.float64]
type Rows = NDArray[np.intp]
type Bounds = tuple[date, date]
type Summary = dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """A preregistered target and its signed futures legs."""

    candidate_id: str
    target: str
    legs: tuple[tuple[str, int], ...]


RULES: Final = (
    Rule(candidate_id="INTL-1/H1/base", target="base", legs=(("ZN", 1),)),
    Rule(candidate_id="INTL-1/S1/zscore", target="zscore", legs=(("ZN", 1),)),
    Rule(candidate_id="INTL-1/S2/zf", target="base", legs=(("ZF", 1),)),
    Rule(candidate_id="INTL-1/S3/equalweights", target="equalweights", legs=(("ZN", 1),)),
    Rule(candidate_id="INTL-1/S4/dewgb", target="dewgb", legs=(("ZN", 1),)),
    Rule(candidate_id="INTL-1/S5/curve", target="base", legs=(("ZN", 1), ("ZT", -1))),
)
BENCHMARK = Rule(candidate_id="INTL-1/B/always-long", target="static", legs=(("ZN", 1),))


@dataclass(frozen=True, slots=True, kw_only=True)
class YieldInputs:
    """Observation-date labels, UTC release times, and percent yields or GSW parameters."""

    gsw: pd.DataFrame
    foreign: tuple[pd.DataFrame, ...]
    gdp: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Marks:
    """15:00 UTC-converted mark clock and positional bar indices for the two roll legs."""

    clock: pd.DatetimeIndex
    front: Rows
    outgoing: Rows  # contract held from this mark until the next mark
    rolls: NDArray[np.bool_]


@dataclass(frozen=True, slots=True, kw_only=True)
class Estimate:
    """Mean yield-equivalent bp per week and Bartlett Newey-West inference."""

    weeks: int
    mean_bp_per_week: float
    nw_lag: int
    nw_t: float
    nw_se_bp_per_week: float
    one_sided_95_upper_bp_per_week: float
    usd_per_week: float
    annualized_sharpe: float
    hit_rate: float


class ResearchStats(Protocol):
    """Subset of the tested quant-alpha-research statistics toolkit."""

    def nw_t_mean(self, x: Floats, lags: int) -> float:
        """Return the HAC t-statistic of a mean."""

    def long_run_var(self, x: Floats, lags: int) -> float:
        """Return Bartlett long-run variance."""

    def nw_slope(self, y: Floats, x: Floats, lags: int) -> tuple[float, float]:
        """Return the intercept-adjusted slope and its HAC t-statistic."""

    def dsr(self, r: Floats, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Return deflated Sharpe with per-week Sharpe dispersion."""

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Return Holm-adjusted p-values in the input order."""


class Trial(TypedDict):
    """One structured result per candidate, sample and metric."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def toolkit() -> ResearchStats:
    """Load the local research toolkit without taking a dependency on a global package."""
    path = REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"
    loader_spec = importlib.util.spec_from_file_location("intl1_qar", path)
    if loader_spec is None or loader_spec.loader is None:
        msg = "Cannot load the repository's quantitative inference toolkit"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(loader_spec)
    sys.modules[loader_spec.name] = module
    loader_spec.loader.exec_module(module)
    return cast(ResearchStats, module)


def days(values: Any) -> pd.DatetimeIndex:
    """Read date labels at UTC midnight, without interpreting them as NY instants."""
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True)).normalize()


def clock_at(day_labels: pd.DatetimeIndex, time: pd.Timedelta) -> pd.DatetimeIndex:
    """Build a UTC timestamp at a fixed New York time on each date label."""
    return (day_labels.tz_localize(None) + time).tz_localize(NY).tz_convert("UTC")


def week_id(at: pd.DatetimeIndex) -> pd.PeriodIndex:
    """Identify the Friday-ended week of each decision in New York."""
    return at.tz_convert(NY).tz_localize(None).to_period(WEEK)


def iso_dates(index: pd.DatetimeIndex) -> list[str]:
    """Return ISO dates for UTC date labels or 15:00 NY marks."""
    return index.strftime("%Y-%m-%d").tolist()


def last_weekly(at: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Return the last eligible session in each Friday-ended week."""
    return at[~week_id(at).duplicated(keep="last")]


def read_inputs(holdout_start: pd.Timestamp) -> YieldInputs:
    """Load macro data from the frozen extract and apply published availability rules."""
    raw_gsw = intl1.gsw().loc[:, ["date", "available_at", *GSW_PARAMS]]
    gsw = raw_gsw.sort_values(["available_at", "date"], ignore_index=True)
    assert gsw["date"].is_unique
    assert gsw["available_at"].is_unique
    assert gsw["available_at"].max() < holdout_start
    assert gsw["date"].lt(gsw["available_at"]).all()

    foreign = []
    for name in YIELDS:
        data = intl1.foreign_yield(name).sort_values("date", ignore_index=True)
        labels = days(data["date"])
        assert labels.is_unique
        assert labels.max() < holdout_start
        assert np.isfinite(data[name]).all()
        # Next Monday-Friday business day, at 15:00 NY (including a weekday holiday).
        release = clock_at(labels + pd.offsets.BDay(), 15 * HOUR)
        foreign.append(data.assign(date=labels, available_at=release))
    raw_gdp = intl1.gdp_usd()
    assert not raw_gdp.duplicated(["year", "country"]).any()
    gdp = raw_gdp.pivot_table(index="year", columns="country", values="gdp_usd")
    gdp = gdp.loc[:, list(COUNTRIES)].sort_index()
    assert (np.isfinite(gdp) & gdp.gt(0)).all().all()
    assert gdp.index.max() <= holdout_start.year - 2
    return YieldInputs(gsw=gsw, foreign=tuple(foreign), gdp=gdp)


def asof_rows(at: pd.DatetimeIndex, table: pd.DataFrame, values: Floats) -> Rows:
    """Take the last finite row available at or before each decision, with exact ties allowed."""
    ready = pd.DatetimeIndex(table["available_at"])
    valid = np.flatnonzero(np.isfinite(values))
    observed = ready.take(valid)
    assert observed.is_monotonic_increasing
    offsets = observed.searchsorted(at, side="right") - 1
    if np.any(offsets < 0):
        msg = "An INTL-1 decision has no usable yield history"
        raise ValueError(msg)
    picked = valid[offsets]
    assert (ready.take(picked) <= at).all()
    return picked


def decision_inputs(
    at: pd.DatetimeIndex, inputs: YieldInputs
) -> tuple[pd.DataFrame, dict[str, pd.DatetimeIndex]]:
    """Build yield levels in bp and GDP shares using only releases usable by 15:00 NY."""
    us = zero_yield(inputs.gsw, 10.0).to_numpy(dtype=np.float64) * 100
    picks = asof_rows(at, inputs.gsw, us)
    values = {"us_bp": us[picks]}
    dates = {"gsw": pd.DatetimeIndex(inputs.gsw["date"]).take(picks)}
    for name, frame in zip(YIELDS, inputs.foreign, strict=True):
        bp = frame[name].to_numpy(dtype=np.float64) * 100
        rows = asof_rows(at, frame, bp)
        values[f"{name}_bp"] = bp[rows]
        dates[name] = pd.DatetimeIndex(frame["date"]).take(rows)
    years = at.tz_convert(NY).year - 2
    gdp = inputs.gdp.reindex(years).to_numpy(dtype=np.float64)
    assert np.isfinite(gdp).all()
    assert (gdp > 0).all()
    shares = gdp / gdp.sum(axis=1, keepdims=True)
    de_gb = gdp[:, :2] / gdp[:, :2].sum(axis=1, keepdims=True)
    values.update({country: shares[:, i] for i, country in enumerate(COUNTRIES)})
    values.update({"gdp_de_pair": de_gb[:, 0], "gdp_gb_pair": de_gb[:, 1]})
    return pd.DataFrame(values, index=at), dates


def expanding_forecast(spread_bp: Floats, us_bp: Floats) -> tuple[Floats, Floats, Floats, Floats]:
    """Fit through the pair ending at t and return forecast bp, fitted SD bp, beta and mean y."""
    x = spread_bp[:-1]
    y = np.diff(us_bp)
    n = np.arange(1, len(us_bp), dtype=np.float64)
    mx, my = np.cumsum(x) / n, np.cumsum(y) / n
    xx = np.cumsum(x * x) - n * mx**2
    xy = np.cumsum(x * y) - n * mx * my
    beta = np.divide(xy, xx, out=np.full_like(xx, np.nan), where=(n > 1) & (xx > 0))
    fit_sd_bp = np.abs(beta) * np.sqrt(np.maximum(xx, 0) / np.maximum(n - 1, 1))
    forecast_bp = my + beta * (spread_bp[1:] - mx)
    forecast, scale, slope, mean = (
        np.concatenate(([np.nan], values)) for values in (forecast_bp, fit_sd_bp, beta, my)
    )
    return forecast, scale, slope, mean


def signal_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Build signed unit targets, using the just-completed pair and earlier normalizers."""
    us = frame["us_bp"].to_numpy(dtype=np.float64)
    foreign = frame[[f"{name}_bp" for name in YIELDS]].to_numpy(dtype=np.float64)
    gdp = frame[list(COUNTRIES)].to_numpy(dtype=np.float64)
    gdp_pair = frame[["gdp_de_pair", "gdp_gb_pair"]].to_numpy(dtype=np.float64)
    spreads: dict[str, Floats] = {
        "base": us - (foreign * gdp).sum(axis=1),
        "equalweights": us - foreign.mean(axis=1),
        "dewgb": us - (foreign[:, :2] * gdp_pair).sum(axis=1),
    }
    values = {}
    for name, spread in spreads.items():
        forecast_bp, fit_sd_bp, beta, mean_bp = expanding_forecast(spread, us)
        factor = np.divide(
            -forecast_bp, fit_sd_bp, out=np.full_like(forecast_bp, np.nan), where=fit_sd_bp > 0
        )
        values.update(
            {
                f"{name}_spread_bp": spread,
                f"{name}_forecast_bp": forecast_bp,
                f"{name}_beta": beta,
                f"{name}_target": np.clip(factor, -1.0, 1.0),
                f"{name}_mean_change_bp": mean_bp,
            }
        )
    s = pd.Series(spreads["base"], index=frame.index)
    trailing = s.shift(1).rolling(156, min_periods=156)
    us_indexed = frame["us_bp"]
    return pd.DataFrame(values, index=frame.index).assign(
        zscore_target=((s - trailing.mean()) / trailing.std(ddof=1)).clip(-1, 1),
        level_bp=us_indexed - us_indexed.shift(1).expanding().mean(),
    )


def held_weights(targets: Floats) -> Floats:
    """Start flat and fill only changes of at least 0.25 unit at a weekly mark."""
    if not np.isfinite(targets).all() or np.any(np.abs(targets) > 1):
        msg = "Active decisions must have finite, clipped unit targets"
        raise ValueError(msg)
    weights = np.empty_like(targets)
    held = 0.0
    for i, target in enumerate(targets):
        if abs(target - held) >= 0.25:
            held = float(target)
        weights[i] = held
    return weights


def weights_at(signals: pd.DataFrame, live: pd.DatetimeIndex) -> pd.DataFrame:
    """Replay active decisions from flat; ZF and both curve legs share the H1 rule."""
    return pd.DataFrame(
        {
            name: held_weights(signals.loc[live, f"{name}_target"].to_numpy(dtype=np.float64))
            for name in dict.fromkeys(rule.target for rule in RULES)
        },
        index=live,
    )


def mark_rows(bars: pd.DataFrame, bar_end: pd.DatetimeIndex) -> Marks:
    """Select C1 marks and match the next front on the last marked session before its switch."""
    local_start = (bar_end - MINUTE).tz_convert(NY)
    candidates = bars.loc[local_start.hour == 14, ["session_date", *CONTRACT, "is_front"]]
    last = candidates.drop_duplicates(["session_date", *CONTRACT], keep="last")
    front = last.loc[last["is_front"]].sort_values("session_date").reset_index(names="bar_row")
    assert front["session_date"].is_unique
    assert len(front) >= 2
    key = pd.MultiIndex.from_frame(front[CONTRACT])
    rolls = np.concatenate((key[1:] != key[:-1], [False]))
    next_key = front[CONTRACT].shift(-1)
    wanted = pd.MultiIndex.from_frame(front.loc[rolls, ["session_date"]].join(next_key.loc[rolls]))
    transfer = last.reset_index(names="bar_row").set_index(["session_date", *CONTRACT])
    assert transfer.index.is_unique
    incoming = transfer["bar_row"].reindex(wanted)
    if incoming.isna().any():
        msg = "The incoming contract lacks a C1 mark on the session before a front switch"
        raise ValueError(msg)
    closing_rows = front["bar_row"].to_numpy(dtype=np.intp)
    outgoing = closing_rows.copy()
    outgoing[rolls] = incoming.to_numpy(dtype=np.intp)
    at = clock_at(days(front["session_date"]), 15 * HOUR)
    assert (bar_end.take(closing_rows) <= at).all()
    assert (bar_end.take(outgoing) <= at).all()
    assert (bar_end.take(closing_rows) > at - HOUR).all()
    assert (bar_end.take(outgoing) > at - HOUR).all()
    assert pd.MultiIndex.from_frame(bars.iloc[outgoing[:-1]][CONTRACT]).equals(key[1:])
    # Check the unfiltered front sequence too: skipping a mark must not hide a complete roll.
    raw_front = bars.loc[bars["is_front"], ["session_date", *CONTRACT]].drop_duplicates()
    raw_front = raw_front.sort_values("session_date")
    assert raw_front["session_date"].is_unique
    raw_key = pd.MultiIndex.from_frame(raw_front[CONTRACT])
    assert np.array_equal(raw_key[1:][raw_key[1:] != raw_key[:-1]], key[1:][rolls[:-1]])
    return Marks(clock=at, front=closing_rows, outgoing=outgoing, rolls=rolls)


def dated_ticks(root: str, orders: pd.DataFrame) -> Floats:
    """Resolve tick-v1 by instrument ID, symbol and the session's definition-valid date."""
    reference = pd.read_parquet(
        intl1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[
            ("root", "==", root),
            ("instrument_id", "in", orders["instrument_id"].unique().tolist()),
            ("raw_symbol", "in", orders["symbol"].unique().tolist()),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    merged = (
        orders.reset_index(drop=True)
        .reset_index(names="order_row")
        .merge(reference, on=CONTRACT, how="left", validate="many_to_one")
    )
    d = days(merged["session_date"])
    first = days(merged["first_seen"])
    last = days(merged["last_seen"])
    # The reference builder's validity tolerance accounts for feed/session date boundaries.
    if not ((first - pd.Timedelta(days=1) <= d) & (d <= last + pd.Timedelta(days=3))).all():
        msg = f"{root} has a trade without a date-valid exact contract definition"
        raise ValueError(msg)
    tick = merged.sort_values("order_row")["min_price_increment"].to_numpy(dtype=np.float64)
    assert np.isfinite(tick).all()
    assert (tick > 0).all()
    if root == "ZT":
        # The extract keeps the final definition of each id/symbol. Preserve the older
        # tick when a contract's lifetime straddles the documented change in the tape.
        older = days(orders["session_date"]) < pd.Timestamp(ZT_FINE_TICK, tz="UTC")
        tick = np.where(older, np.maximum(tick, 1 / 128), tick)
    return tick


def stress_orders_bp(root: str, bars: pd.DataFrame, rows: Rows, prices: Floats) -> Floats:
    """Half a dated outright tick plus USD 1.25 per contract, expressed in yield bp."""
    tick_points = dated_ticks(root, bars.iloc[rows][["session_date", *CONTRACT]])
    point_usd = spec(root).point_usd
    contract_dv01_usd = prices[:, CLOSE].take(rows) * DURATION[root] * point_usd / 1e4
    return (tick_points * point_usd + 2.50) / (2 * contract_dv01_usd)


def event_schedule() -> pd.DataFrame:
    """Deduplicate supplied 08:30/10:00 releases and scheduled 14:00 FOMC dates."""
    events = load_events()[["time_utc"]]
    fomc = pd.read_csv(CONFIG_DIR / "calendars/fomc_dates.csv")
    scheduled = fomc.loc[fomc["kind"].isin(["statement", "minutes"]), "date"]
    at = clock_at(days(scheduled), 14 * HOUR)
    times = pd.DatetimeIndex(
        pd.concat([events["time_utc"], pd.Series(at)], ignore_index=True).drop_duplicates()
    ).as_unit("ns")
    schedule = pd.DataFrame(
        {
            "starts_at": times,
            "ends_at": times + HOUR,
            "hour": times.tz_convert(NY).strftime("%H:%M"),
        }
    )
    return schedule.loc[schedule["hour"].isin(EVENT_HOURS)].sort_values("starts_at")


def daily_event_returns(
    bars: pd.DataFrame, bar_end: pd.DatetimeIndex, marks: Marks, schedule: pd.DataFrame
) -> tuple[pd.DataFrame, Summary]:
    """Attribute signed long-ZN yield bp within each release hour at the daily return's scale."""
    observed = schedule.loc[
        schedule["starts_at"].ge(marks.clock[0]) & schedule["ends_at"].le(marks.clock[-1])
    ].reset_index(drop=True)
    starts = pd.DatetimeIndex(observed["starts_at"])
    ends = pd.DatetimeIndex(observed["ends_at"])
    intervals = marks.clock.searchsorted(ends, side="left")
    assert (intervals > 0).all()
    assert (starts >= marks.clock.take(intervals - 1)).all()

    rows = bars.iloc[marks.outgoing[intervals - 1]]
    requested = observed.assign(
        instrument_id=rows["instrument_id"].to_numpy(),
        symbol=rows["symbol"].to_numpy(),
        session_date=starts.tz_convert(NY).date,
        interval=intervals,
        reference_close=rows["close"].to_numpy(),
    )
    use = bars["session_date"].isin(requested["session_date"])
    tape = bars.loc[use, ["session_date", *CONTRACT, "close"]].assign(bar_end=bar_end[use])
    boundaries = {
        name: pd.merge_asof(
            requested.sort_values(name),
            tape,
            left_on=name,
            right_on="bar_end",
            by=["session_date", *CONTRACT],
        ).sort_values("starts_at")
        for name in ("starts_at", "ends_at")
    }
    before, after = boundaries["starts_at"], boundaries["ends_at"]
    covered = before["close"].notna() & after["bar_end"].gt(after["starts_at"])
    event_bp = (
        1e4 * (after["close"] - before["close"]) / (DURATION["ZN"] * after["reference_close"])
    ).where(covered)
    returns = (
        after.assign(event_bp=event_bp)
        .pivot_table(index="interval", columns="hour", values="event_bp", aggfunc="sum")
        .reindex(index=range(len(marks.clock)), columns=list(EVENT_HOURS))
        .fillna(0.0)
        .set_axis(marks.clock)
    )
    coverage = {
        hour: {
            "scheduled_hours": int(after["hour"].eq(hour).sum()),
            "covered_hours": int((after["hour"].eq(hour) & covered).sum()),
            "uncovered_at": [
                stamp.isoformat()
                for stamp in after.loc[after["hour"].eq(hour) & ~covered, "starts_at"]
            ],
        }
        for hour in EVENT_HOURS
    }
    return returns, coverage


def daily_long_bp(root: str, marks: Marks, price_points: Floats) -> Floats:
    """Mark long returns in single contracts, with each day divided by its start price and D."""
    close = price_points[marks.front[1:], CLOSE]
    reference = price_points[marks.outgoing[:-1], CLOSE]
    return np.concatenate(([0.0], (close / reference - 1) * 1e4 / DURATION[root]))


def audit_prices(
    bar_end: pd.DatetimeIndex, prices: Floats, marks: Marks, cutoffs: pd.DatetimeIndex
) -> Summary:
    """Corrupt every OHLC after every cutoff while checking the past C1 decision clock."""
    corrupt = prices.copy()
    boundaries = bar_end.searchsorted(cutoffs, side="right")
    nominal = last_weekly(marks.clock)
    right = len(bar_end)
    for cutoff, left in zip(reversed(cutoffs), boundaries[::-1], strict=True):
        # Going backwards lets every later bar stay corrupted in every subsequent experiment.
        corrupt[left:right] = 1.7 * corrupt[left:right] + 25.0
        right = left
        earlier_marks = marks.clock <= cutoff
        seen_front = corrupt[marks.front, CLOSE]
        seen_outgoing = corrupt[marks.outgoing, CLOSE]
        checked_rows = np.concatenate((marks.front[earlier_marks], marks.outgoing[earlier_marks]))
        np.testing.assert_array_equal(corrupt[checked_rows], prices[checked_rows])
        alternate = last_weekly(marks.clock[(seen_front > 0) & (seen_outgoing > 0)])
        assert alternate[alternate <= cutoff].equals(nominal[nominal <= cutoff])
    assert np.all(corrupt[right:] > prices[right:])
    bar_pairs = int((len(bar_end) - boundaries).sum())
    return {
        "cutoffs": len(cutoffs),
        "future_bar_cutoff_pairs": bar_pairs,
        "ohlc_pairs": 4 * bar_pairs,
    }


def weekly_market(
    root: str,
    sessions: pd.DatetimeIndex,
    burn_in: pd.DatetimeIndex,
    manifest: Summary,
    *,
    forbidden: pd.Timestamp,
    schedule: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DatetimeIndex, Summary]:
    """Load one root, validate dated rolls and compute mark-to-mark weekly returns."""
    bars = intl1.bars_1m(root).reset_index(drop=True)
    at = pd.DatetimeIndex(bars["ts"]).as_unit("ns")
    bar_end = at + MINUTE
    assert bar_end.is_monotonic_increasing
    assert str(bar_end.tz) == "UTC"
    assert bar_end[-1] < forbidden
    assert len(bars) == manifest["counts"][f"bars_1m/{root}"]
    assert not bars.duplicated(["ts", *CONTRACT]).any()
    assert bars[["session_date", *CONTRACT, "is_front"]].notna().all().all()
    prices = bars[OHLC].to_numpy(dtype=np.float64)
    assert np.isfinite(prices).all()
    assert (prices > 0).all()
    marks = mark_rows(bars, bar_end)
    decision_at = last_weekly(marks.clock)
    assert len(marks.clock.difference(sessions)) == 0

    mark_stress = stress_orders_bp(root, bars, marks.front, prices)
    roll_open_stress = stress_orders_bp(root, bars, marks.outgoing[marks.rolls], prices)
    entry_stress = mark_stress.copy()
    entry_stress[marks.rolls] = roll_open_stress
    roll_stress = np.where(marks.rolls, mark_stress + entry_stress, 0.0)
    daily = pd.DataFrame(
        {
            "long_bp": daily_long_bp(root, marks, prices),
            "rolls": marks.rolls,
            "roll_stress_bp": roll_stress,
        },
        index=marks.clock,
    )
    event_coverage: Summary = {}
    if root == "ZN":
        event, event_coverage = daily_event_returns(bars, bar_end, marks, schedule)
        daily = daily.join(event)
    locations = marks.clock.get_indexer(decision_at)
    # Each hold receives the mark intervals and any incumbent rolls in (entry, exit].
    cumulative = daily.cumsum().iloc[locations]
    week = cumulative.shift(-1) - cumulative
    week = week.iloc[:-1].assign(entry_stress_bp=entry_stress[locations[:-1]])
    assert np.isfinite(week.to_numpy(dtype=np.float64)).all()
    audit = {
        "bar_rows": len(bars),
        "marked_sessions": len(marks.clock),
        "sessions_without_mark": iso_dates(sessions.difference(marks.clock)),
        "front_fallback_dates": iso_dates(marks.clock[bar_end.take(marks.front) < marks.clock]),
        "incoming_roll_fallback_dates": iso_dates(
            marks.clock[marks.rolls & (bar_end.take(marks.outgoing) < marks.clock)]
        ),
        "roll_sessions": iso_dates(marks.clock[marks.rolls]),
        "event_hour_coverage": event_coverage,
        "price_perturbation": audit_prices(
            bar_end, prices, marks, pd.DatetimeIndex(burn_in.append(decision_at))
        ),
    }
    if root == "ZT":
        fine = prices[:, CLOSE] * 128
        first_fine = bars.loc[fine != np.rint(fine), "session_date"].min()
        assert first_fine == ZT_FINE_TICK
        audit["first_session_observed_on_finer_tick_grid"] = first_fine.isoformat()
    return week, decision_at, audit


def audit_macro(
    inputs: YieldInputs,
    at: pd.DatetimeIndex,
    live: pd.DatetimeIndex,
    matched: pd.DataFrame,
    *,
    signals: pd.DataFrame,
    weights: pd.DataFrame,
) -> Summary:
    """Change every not-yet-usable yield row and GDP year, then replay the signal path."""
    assert_causal(signal_frame, matched, cut_points=12, atol=0.0)
    params = inputs.gsw[GSW_PARAMS].to_numpy(dtype=np.float64, copy=True)
    foreign = [
        frame[name].to_numpy(dtype=np.float64, copy=True)
        for frame, name in zip(inputs.foreign, YIELDS, strict=True)
    ]
    gdp = inputs.gdp.to_numpy(dtype=np.float64, copy=True)
    gsw_bound = pd.DatetimeIndex(inputs.gsw["available_at"]).searchsorted(at, side="right")
    foreign_bounds = [
        pd.DatetimeIndex(frame["available_at"]).searchsorted(at, side="right")
        for frame in inputs.foreign
    ]
    cutoff_years = at.tz_convert(NY).year - 2
    gdp_bound = inputs.gdp.index.searchsorted(cutoff_years, side="right")
    gsw_right, gdp_right = len(params), len(gdp)
    f_right = [len(col) for col in foreign]
    for i in reversed(range(len(at))):
        left = int(gsw_bound[i])
        chunk = np.nan_to_num(params[left:gsw_right], nan=0.0)
        params[left:gsw_right, :4] = 17.0 - 2.1 * chunk[:, :4]
        params[left:gsw_right, 4:] = 2.3 + 1.7 * np.abs(chunk[:, 4:])
        gsw_right = left
        for j, (col, bounds) in enumerate(zip(foreign, foreign_bounds, strict=True)):
            left = int(bounds[i])
            col[left : f_right[j]] = 17.0 - 2.1 * col[left : f_right[j]]
            f_right[j] = left
        gdp_left = int(gdp_bound[i])
        gdp[gdp_left:gdp_right] *= np.array([2.0, 3.0, 5.0])
        gdp_right = gdp_left
        alternative = YieldInputs(
            gsw=inputs.gsw.assign(**dict(zip(GSW_PARAMS, params.T, strict=True))),
            foreign=tuple(
                frame.assign(**{name: col})
                for frame, name, col in zip(inputs.foreign, YIELDS, foreign, strict=True)
            ),
            gdp=pd.DataFrame(gdp, index=inputs.gdp.index, columns=inputs.gdp.columns),
        )
        replay, _ = decision_inputs(at, alternative)
        np.testing.assert_array_equal(
            replay.iloc[: i + 1].to_numpy(), matched.iloc[: i + 1].to_numpy()
        )
        new_signals = signal_frame(replay)
        np.testing.assert_array_equal(
            new_signals.iloc[: i + 1].to_numpy(), signals.iloc[: i + 1].to_numpy()
        )
        kept = live[: live.searchsorted(at[i], side="right")]
        np.testing.assert_array_equal(
            weights_at(new_signals, kept).to_numpy(), weights.loc[kept].to_numpy()
        )
    return {
        "status": "passed",
        "weekly_cutoffs": len(at),
        "futures_decision_cutoffs": len(live),
        "gsw_row_cutoff_pairs": int((len(params) - gsw_bound).sum()),
        "foreign_row_cutoff_pairs": {
            name: int((len(col) - bounds).sum())
            for name, col, bounds in zip(YIELDS, foreign, foreign_bounds, strict=True)
        },
        "gdp_year_cutoff_pairs": int((len(gdp) - gdp_bound).sum()),
        "library_feature_check_cutoffs": 12,
    }


def score(
    rule: Rule,
    markets: dict[str, pd.DataFrame],
    w: pd.Series,
    costs: dict[str, desk_cost.DeskCost],
    *,
    benchmark: bool = False,
) -> pd.DataFrame:
    """Book P&L at 3k DV01 per unit per leg with incumbent rolls before target changes."""
    at = markets[rule.legs[0][0]].index
    held = w.loc[at]
    rebalance = held.diff().fillna(held).abs()
    if benchmark:
        rebalance = rebalance * 0
    book = pd.DataFrame(
        {
            "w": held,
            "rebalance_units": rebalance,
            "order_units": 0.0,
            "gross_bp": 0.0,
            "desk_bp": 0.0,
            "stress_bp": 0.0,
        },
        index=at,
    )
    for root, sign in rule.legs:
        week = markets[root]
        assert week.index.equals(at)
        orders = rebalance + 2 * held.abs() * week["rolls"]
        gross_bp = sign * held * week["long_bp"]
        stress_bp = rebalance * week["entry_stress_bp"] + held.abs() * week["roll_stress_bp"]
        try:
            order_bp = costs[root].order_cost_bp(desk_cost.DECISION_K)
        except ValueError:
            msg = f"{root} has no usable desk-v1 estimate at the registered decision size"
            raise ValueError(msg) from None
        book = book.assign(
            order_units=book["order_units"] + orders,
            gross_bp=book["gross_bp"] + gross_bp,
            desk_bp=book["desk_bp"] + gross_bp - orders * order_bp,
            stress_bp=book["stress_bp"] + gross_bp - stress_bp,
        )
    assert np.isfinite(book.to_numpy(dtype=np.float64)).all()
    return book


def lag_for(n: int) -> int:
    """Return the preregistered weekly Newey-West lag for n observations."""
    lag = math.floor(4 * math.pow(n / 100, 2 / 9))
    return max(lag, 2)


def estimate(series: pd.Series, qar: ResearchStats) -> Estimate:
    """Compute weekly mean, uncertainty, annualized Sharpe and the fraction of positive weeks."""
    value = series.to_numpy(dtype=np.float64)
    assert len(value) >= 5
    assert np.isfinite(value).all()
    n = len(value)
    lag = lag_for(n)
    mean = float(value.mean())
    se = math.sqrt(qar.long_run_var(value, lag) / n)
    return Estimate(
        weeks=n,
        mean_bp_per_week=mean,
        nw_lag=lag,
        nw_t=qar.nw_t_mean(value, lag),
        nw_se_bp_per_week=se,
        one_sided_95_upper_bp_per_week=mean + float(student_t.ppf(0.95, df=n - 1)) * se,
        usd_per_week=mean * US_DV01,
        annualized_sharpe=math.sqrt(52) * mean / float(value.std(ddof=1)),
        hit_rate=float((value > 0).mean()),
    )


def concentration(series: pd.Series, qar: ResearchStats) -> Summary:
    """Report both weekly extremes and the effect of each year on the sample's HAC t."""
    index = pd.DatetimeIndex(series.index)
    best, worst = index[int(series.argmax())], index[int(series.argmin())]
    yearly_t = {
        str(year): qar.nw_t_mean(remaining.to_numpy(dtype=np.float64), lag_for(len(remaining)))
        for year in index.year.unique()
        if len(remaining := series.loc[index.year != year]) >= 5
    }
    return {
        "best_week": {
            "decision_date": best.date().isoformat(),
            "bp": float(series.loc[best]),
            "mean_without_bp_per_week": float(series.drop(best).mean()),
        },
        "worst_week": {
            "decision_date": worst.date().isoformat(),
            "bp": float(series.loc[worst]),
            "mean_without_bp_per_week": float(series.drop(worst).mean()),
        },
        "leave_one_year_out_nw_t": yearly_t,
        "leave_one_year_out_nw_t_range": [min(yearly_t.values()), max(yearly_t.values())],
    }


def exposure(frame: pd.DataFrame) -> Summary:
    """Summarize risk units, rebalances and per-leg order turnover including rolls."""
    return {
        "mean_abs_w": float(frame["w"].abs().mean()),
        "long_share": float(frame["w"].gt(0).mean()),
        "short_share": float(frame["w"].lt(0).mean()),
        "flat_share": float(frame["w"].eq(0).mean()),
        "rebalance_weeks": int(frame["rebalance_units"].gt(0).sum()),
        "mean_abs_dw_per_week": float(frame["rebalance_units"].mean()),
        "mean_order_units_per_week": float(frame["order_units"].mean()),
    }


PNL = {"gross": "gross_bp", "desk_net": "desk_bp", "tick_stress": "stress_bp"}


def pnl_summary(frame: pd.DataFrame, qar: ResearchStats) -> Summary:
    """Return estimates and concentration for each P&L measure, with annual breakdowns."""
    return {
        "weeks": len(frame),
        **{
            label: {
                **asdict(estimate(frame[column], qar)),
                "concentration": concentration(frame[column], qar),
            }
            for label, column in PNL.items()
        },
        "by_year": {
            str(year): {
                "weeks": len(group),
                **(exposure(group) if "w" in group else {}),
                **{label: asdict(estimate(group[column], qar)) for label, column in PNL.items()},
            }
            for year, group in frame.groupby(pd.DatetimeIndex(frame.index).year)
        },
    }


def week_counts(live: pd.DatetimeIndex, scored: pd.DatetimeIndex, bounds: Bounds) -> Summary:
    """Account for every expected Friday-ended week, listing incomplete holds."""
    start, end = bounds
    calendar = pd.period_range(start, end, freq=WEEK)
    # A window ending Monday can overlap a Friday week assigned to the next window.
    expected = calendar[calendar.end_time.date <= end]
    rows = live[(live.date >= start) & (live.date <= end)]
    if not expected.equals(week_id(rows)):
        msg = f"Unaccounted weekly decisions in {start} to {end}"
        raise AssertionError(msg)
    missed = rows.difference(scored)
    assert len(missed) <= 1
    assert missed.empty or missed[0] == live[-1]
    assert len(expected) == len(scored) + len(missed)
    return {
        "expected": len(expected),
        "scored": len(scored),
        "exclusions": [
            {"decision_date": stamp.date().isoformat(), "reason": "no next weekly mark in extract"}
            for stamp in missed
        ],
    }


def beta_path(matched: pd.DataFrame, signals: pd.DataFrame, qar: ResearchStats) -> list[Summary]:
    """Report H1's year-end expanding yield-regression estimates in bp per 100 bp of spread."""
    index = pd.DatetimeIndex(matched.index)
    years = index.year
    out = []
    for year in years.unique():
        end = int(np.flatnonzero(years == year)[-1])
        x = signals["base_spread_bp"].iloc[:end].to_numpy(dtype=np.float64)
        y = np.diff(matched["us_bp"].iloc[: end + 1].to_numpy(dtype=np.float64))
        lag = lag_for(len(y))
        beta, t_value = qar.nw_slope(y, x, lag)
        centered = x - x.mean()
        fitted = y.mean() + beta * centered
        np.testing.assert_allclose(signals["base_beta"].iloc[end], beta, rtol=1e-10, atol=1e-14)
        forecast_bp = y.mean() + beta * (signals["base_spread_bp"].iloc[end] - x.mean())
        np.testing.assert_allclose(signals["base_forecast_bp"].iloc[end], forecast_bp, atol=1e-10)
        np.testing.assert_allclose(
            signals["base_target"].iloc[end],
            np.clip(-forecast_bp / fitted.std(ddof=1), -1, 1),
            atol=1e-10,
        )
        out.append(
            {
                "year": int(year),
                "decision_date": index[end].date().isoformat(),
                "train_pairs": len(y),
                "beta_bp_per_100bp": 100 * beta,
                "nw_lag": lag,
                "nw_t": t_value,
                "r_squared": float(1 - np.var(y - fitted) / np.var(y)),
            }
        )
    return out


def diagnostics(
    book: pd.DataFrame,
    market: pd.DataFrame,
    signals: pd.DataFrame,
    matched: pd.DataFrame,
    gsw_dates: pd.DatetimeIndex,
) -> Summary:
    """Measure exposure versus yield level, forecast fit and signed ZN event-hour attribution."""
    subset = signals.loc[book.index]
    realized_bp = (matched["us_bp"].shift(-1) - matched["us_bp"]).loc[book.index]
    forecast_bp = subset["base_forecast_bp"]
    train_mean_bp = subset["base_mean_change_bp"]
    correlation = float(forecast_bp.corr(realized_bp))
    r2 = float(
        1 - ((forecast_bp - realized_bp) ** 2).sum() / ((train_mean_bp - realized_bp) ** 2).sum()
    )
    decisions = pd.DatetimeIndex(matched.index)
    offsets = decisions.get_indexer(book.index)
    assert (offsets >= 0).all()
    next_observed = gsw_dates.take(offsets + 1)
    days_early = (days(book.index) - next_observed).days
    futures_move_bp = -market.loc[book.index, "long_bp"]
    event = market.loc[book.index, list(EVENT_HOURS)].mul(book["w"], axis=0)
    remainder = book["gross_bp"] - event.sum(axis=1)
    total = float(book["gross_bp"].sum())
    contributions = {str(hour): float(v) for hour, v in event.sum().items() if hour != "10:00"}
    contributions["other_or_uncatalogued"] = float(remainder.sum())
    np.testing.assert_allclose(sum(contributions.values()), total, atol=1e-9)
    return {
        "position_correlation_with_us_yield_minus_prior_expanding_mean": float(
            book["w"].corr(subset["level_bp"])
        ),
        "walk_forward_gsw_forecast_correlation": correlation,
        "walk_forward_gsw_r2_vs_expanding_mean": r2,
        "walk_forward_forecast_correlation_with_forward_zn_yield_proxy": float(
            forecast_bp.corr(futures_move_bp)
        ),
        "gsw_next_row_observed_before_trade_weeks": int((days_early > 0).sum()),
        "gsw_next_row_calendar_days_before_trade": {
            "min": int(days_early.min()),
            "median": float(np.median(days_early)),
            "max": int(days_early.max()),
        },
        "gross_zn_pnl_event_hours": {
            key: {
                "gross_bp_per_week": contribution / len(book),
                "signed_share_of_gross": contribution / total if total != 0 else None,
            }
            for key, contribution in contributions.items()
        }
        | {"10:00": None},
    }


def known_answers() -> None:
    """Check equality boundaries and a single-contract roll against hand calculations."""
    observations = pd.DataFrame({"available_at": pd.date_range("2000", periods=4, tz="UTC")})
    check = pd.DatetimeIndex(["2000-01-02T00:00:00Z", "2000-01-03T00:00:00Z"])
    np.testing.assert_array_equal(
        asof_rows(check, observations, np.array([1.0, 2.0, np.nan, 4.0])), [1, 1]
    )
    friday = days(["2022-03-11"])
    assert clock_at(friday + pd.offsets.BDay(), 15 * HOUR)[0] == pd.Timestamp(
        "2022-03-14T19:00:00Z"
    )
    np.testing.assert_array_equal(
        held_weights(np.array([0.24, 0.25, 0.49, 0.50, -0.50, -0.30])),
        [0.0, 0.25, 0.25, 0.50, -0.50, -0.50],
    )
    tape = pd.DataFrame(
        {
            "session_date": [date(2022, 3, 3)] * 3 + [date(2022, 3, 4)] * 2,
            "instrument_id": [1, 2, 1, 2, 2],
            "symbol": ["OLD", "NEW", "OLD", "NEW", "NEW"],
            "is_front": [True, False, True, True, True],
        }
    )
    stamps = pd.DatetimeIndex(
        [
            "2022-03-03T19:59:00Z",
            "2022-03-03T20:00:00Z",
            "2022-03-03T20:01:00Z",
            "2022-03-04T20:00:00Z",
            "2022-03-04T20:01:00Z",
        ]
    )
    marks = mark_rows(tape, stamps)
    np.testing.assert_array_equal(marks.front, [0, 3])
    np.testing.assert_array_equal(marks.outgoing, [1, 3])
    np.testing.assert_array_equal(marks.rolls, [True, False])
    prices = np.zeros((len(tape), len(OHLC)))
    prices[:, CLOSE] = [100, 200, 900, 202, 800]
    np.testing.assert_allclose(daily_long_bp("ZN", marks, prices), [0, 100 / 6.3])

    # Buy half a unit, pay an intervening roll, then reverse by 0.75 units.
    book_at = pd.DatetimeIndex(["2022-03-04T20:00:00Z", "2022-03-11T20:00:00Z"])
    toy = pd.DataFrame(
        {
            "long_bp": [2.0, -1.0],
            "rolls": [1, 0],
            "roll_stress_bp": [0.5, 0.0],
            "entry_stress_bp": [0.2, 0.4],
        },
        index=book_at,
    )
    cost = desk_cost.DeskCost("fixture", 0.1, 0.0, 0.0, 3.0)
    scored = score(RULES[0], {"ZN": toy}, pd.Series([0.5, -0.25], index=book_at), {"ZN": cost})
    np.testing.assert_allclose(scored["order_units"], [1.5, 0.75])
    np.testing.assert_allclose(scored["gross_bp"], [1.0, 0.25])
    np.testing.assert_allclose(scored["desk_bp"], [0.85, 0.175])
    np.testing.assert_allclose(scored["stress_bp"], [0.65, -0.05])


def trial_rows(candidate: str, sample: str, net: Estimate, code: str) -> list[Trial]:
    """Serialize the decision metrics with the exact study.py content hash."""
    note = "Retrospective benchmark; rolls only" if candidate == BENCHMARK.candidate_id else ""
    return [
        {
            "candidate_id": candidate,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": value,
            "unit": unit,
            "n_obs": net.weeks,
            "cost_id": "desk-v1",
            "code": code,
            "status": "ok",
            "note": note,
        }
        for metric, value, unit in (
            ("net_bp_per_week", net.mean_bp_per_week, "bp/week"),
            ("nw_t", net.nw_t, "dimensionless"),
        )
    ]


def load_windows(manifest: Summary) -> dict[str, Bounds]:
    """Require exact agreement of the registered windows and the extract manifest."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["intl1"]
    assert win == manifest["windows"]
    assert manifest["study"] == "INTL-1"
    return {
        name: (date.fromisoformat(win[name][0]), date.fromisoformat(win[name][1]))
        for name in ("development", "validation", "holdout")
    }


def evaluate(
    markets: dict[str, pd.DataFrame],
    live: pd.DatetimeIndex,
    weights: pd.DataFrame,
    windows: dict[str, Bounds],
    qar: ResearchStats,
) -> tuple[Summary, list[Trial], pd.DataFrame, dict[str, pd.DatetimeIndex]]:
    """Score H1, the benchmark and the five development-only secondary rules."""
    costs = desk_cost.load(intl1.study_dir() / "desk_cost.toml")
    base = score(RULES[0], markets, weights["base"], costs)
    index = pd.DatetimeIndex(base.index)
    samples = {
        name: index[(index.date >= bounds[0]) & (index.date <= bounds[1])]
        for name, bounds in windows.items()
        if name != "holdout"
    }
    counts = {name: week_counts(live, idx, windows[name]) for name, idx in samples.items()}
    assert len(base) == sum(len(idx) for idx in samples.values())
    dev, val = samples["development"], samples["validation"]
    assert dev.intersection(val).empty
    base_dev = base.loc[dev]
    # The benchmark is retrospective in development. Freeze that exposure for validation.
    static_w = float(base_dev["w"].abs().mean())
    benchmark = score(BENCHMARK, markets, pd.Series(static_w, index=live), costs, benchmark=True)
    delta = base[list(PNL.values())] - benchmark[list(PNL.values())]
    dev_markets = {root: market.loc[dev] for root, market in markets.items()}
    secondary = {
        rule.candidate_id: score(rule, dev_markets, weights[rule.target], costs)
        for rule in RULES[1:]
    }
    assert all(table.index.equals(dev) for table in secondary.values())
    trial_sr = [
        estimate(table["desk_bp"], qar).annualized_sharpe / math.sqrt(52)
        for table in (base_dev, *secondary.values())
    ]
    sr_dispersion = float(np.std(trial_sr, ddof=1))
    n_trials = len(trial_sr)
    secondary_t = [estimate(table["desk_bp"], qar).nw_t for table in secondary.values()]
    raw_p = [float(student_t.sf(value, df=len(dev) - 1)) for value in secondary_t]
    adjusted = qar.adjust_pvalues(raw_p, "holm")
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    h1 = {}
    benchmark_result = {}
    trials = []
    for name, idx in samples.items():
        frame = base.loc[idx]
        stand = benchmark.loc[idx]
        h1[name] = {
            **exposure(frame),
            **pnl_summary(frame, qar),
            "deflated_sharpe": qar.dsr(
                frame["desk_bp"].to_numpy(dtype=np.float64), n_trials, sr_dispersion
            ),
            "week_accounting": counts[name],
        }
        benchmark_result[name] = {
            **exposure(stand),
            **pnl_summary(stand, qar),
            "h1_minus_benchmark": pnl_summary(delta.loc[idx], qar),
        }
        trials.extend(
            trial_rows(RULES[0].candidate_id, name, estimate(frame["desk_bp"], qar), code)
        )
        trials.extend(
            trial_rows(BENCHMARK.candidate_id, name, estimate(stand["desk_bp"], qar), code)
        )

    secondary_result = {}
    for (candidate, frame), p_value, holm in zip(secondary.items(), raw_p, adjusted, strict=True):
        secondary_result[candidate] = {
            **exposure(frame),
            **pnl_summary(frame, qar),
            "p_one_sided": p_value,
            "p_holm": holm,
            "deflated_sharpe": qar.dsr(
                frame["desk_bp"].to_numpy(dtype=np.float64), n_trials, sr_dispersion
            ),
        }
        trials.extend(trial_rows(candidate, "development", estimate(frame["desk_bp"], qar), code))

    final_dev = estimate(base_dev["desk_bp"], qar)
    final_val = estimate(base.loc[val, "desk_bp"], qar)
    passed_dev = final_dev.mean_bp_per_week > 0 and final_dev.nw_t >= 1.5
    passed_val = final_val.mean_bp_per_week > 0
    output = {
        "code_sha256": code,
        "n_secondary_tests": len(secondary),
        "verdict": "eligible_for_blind_replication" if passed_dev and passed_val else "rejected",
        "H1": h1,
        "benchmark": benchmark_result,
        "secondary_development": secondary_result,
        "kill_criteria": {
            "development": {
                "pass": passed_dev,
                "mean_gt_zero": final_dev.mean_bp_per_week > 0,
                "nw_t_ge_1_5": final_dev.nw_t >= 1.5,
            },
            "validation": {"pass": passed_val, "mean_gt_zero": final_val.mean_bp_per_week > 0},
            "L1_to_L2": {
                "status": "eligible" if passed_dev and passed_val else "not_applicable",
                "holdout": "unrun",
                "cycle1_merge": "unassessed",
            },
        },
    }
    return output, trials, base, samples


def run() -> tuple[Summary, list[Trial]]:
    """Build the frozen study, check causality, and score the seven registered candidates."""
    qar = toolkit()
    known_answers()
    manifest = intl1.manifest()
    windows = load_windows(manifest)
    start, _ = windows["development"]
    holdout = windows["holdout"][0]
    inputs = read_inputs(pd.Timestamp(holdout, tz="UTC"))
    sessions = clock_at(days(intl1.sessions()["session_date"]), 15 * HOUR)
    assert sessions.is_unique
    assert sessions.is_monotonic_increasing
    assert sessions[0].date() == start
    assert sessions[-1].date() < holdout
    # Before the futures extract, the valid US Treasury observation dates proxy the
    # trading calendar. Treat that fixed list as calendar metadata in the value perturbations.
    supported = zero_yield(inputs.gsw, 10.0).notna()
    labels = days(inputs.gsw.loc[supported, "date"])
    labels = labels[(labels.year >= 2000) & (labels < pd.Timestamp(start, tz="UTC"))]
    burn_in = last_weekly(clock_at(labels, 15 * HOUR))
    assert week_id(burn_in).equals(
        pd.period_range(burn_in[0].date(), burn_in[-1].date(), freq=WEEK)
    )

    schedule = event_schedule()
    forbidden = clock_at(pd.DatetimeIndex([pd.Timestamp(holdout, tz="UTC")]), 0 * HOUR)[0]
    markets, market_audit = {}, {}
    live = pd.DatetimeIndex([], tz="UTC")
    for root in DURATION:
        market, decisions, audit = weekly_market(
            root, sessions, burn_in, manifest, forbidden=forbidden, schedule=schedule
        )
        if root == "ZN":
            live = decisions
        assert decisions.equals(live)
        markets[root] = market
        market_audit[root] = audit

    at = pd.DatetimeIndex(burn_in.append(live))
    matched, dates = decision_inputs(at, inputs)
    signals = signal_frame(matched)
    weights = weights_at(signals, live)
    causal = audit_macro(inputs, at, live, matched, signals=signals, weights=weights)
    summary, trials, base, samples = evaluate(markets, live, weights, windows, qar)
    session_weekly = last_weekly(sessions)
    assert week_id(session_weekly).equals(week_id(live))
    signs = np.sign(signals.loc[live[:-1], "base_forecast_bp"].to_numpy(dtype=np.float64))
    weekly_values = base[["w", "gross_bp", "desk_bp", "stress_bp"]].to_numpy(dtype=np.float64)
    weekly = [
        {
            "decision_date": t.date().isoformat(),
            "exit_date": end.date().isoformat(),
            "w": float(w),
            "forecast_yield_change_sign": int(sign),
            "gross_bp": float(gross),
            "desk_net_bp": float(net),
            "tick_stress_net_bp": float(stress),
        }
        for t, end, sign, (w, gross, net, stress) in zip(
            live[:-1], live[1:], signs, weekly_values, strict=True
        )
    ]
    results = {
        "signal": "INTL-1",
        "run_id": RUN_ID,
        "cost_id": "desk-v1",
        "decision_size_dv01_usd": int(US_DV01),
        "n_variants_evaluated": len(RULES),
        "n_candidates_logged_including_benchmark": len(RULES) + 1,
        **summary,
        "beta_path": beta_path(matched, signals, qar),
        "diagnostics": {
            name: diagnostics(base.loc[idx], markets["ZN"], signals, matched, dates["gsw"])
            for name, idx in samples.items()
        },
        "data": {
            "extract": manifest["source_extract"],
            "coverage": {
                "burn_in_decisions": len(burn_in),
                "live_decisions": len(live),
                "first_burn_in_date": burn_in[0].date().isoformat(),
                "last_burn_in_date": burn_in[-1].date().isoformat(),
                "cme_sessions": len(sessions),
                "weekly_c1_shifts": [
                    {
                        "last_cme_session": planned.date().isoformat(),
                        "last_marked_session": effective.date().isoformat(),
                    }
                    for planned, effective in zip(session_weekly, live, strict=True)
                    if planned != effective
                ],
            },
            "observation_age_calendar_days": {
                name: {
                    "median": float(np.median(age)),
                    "max": int(age.max()),
                    "repeat_observation_weeks": int((picked[1:] == picked[:-1]).sum()),
                }
                for name, picked in dates.items()
                if len(age := (days(at) - picked).days)
            },
            "markets": market_audit,
        },
        "causality": causal,
        "weekly_H1": weekly,
    }
    return results, trials


def main() -> None:
    """Write public aggregate study evidence and the two decision metrics per scored trial."""
    results, trials = run()
    (OUT / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
