"""Replay the registered TAIL-1 L1 study against the frozen pre-holdout extract."""

import hashlib
import json
import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy import stats
from statsmodels.stats.multitest import multipletests

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import tail1
from ustalpha.units import spec

OUT = Path(__file__).resolve().parent
RUN_ID = "codex-r1-20261205"
NY = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
DAY = pd.Timedelta(days=1)
OHLC = ["open", "high", "low", "close"]
KEY = ["instrument_id", "symbol"]
DURATION = {"ZN": 6.3, "ZF": 4.1}  # TAIL-1 section 1, fixed years of duration.
HISTORY = 12
DV01_USD = 1_000 * desk_cost.DECISION_K
SAMPLES = ("development", "validation")
H1 = "TAIL-1/H1/base"
ALWAYS = "TAIL-1/B/always-long"
ATM = "TAIL-1/B/atm-iv"
NO_ES = "The frozen extract contains ES option snapshots and no ES daily or intraday price series."
NO_CPI = "The extract has GSW yields and lacks the core CPI history required by CYCLE-1."

type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]
type Bools = NDArray[np.bool_]
type JsonObject = dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Measure:
    """Panel value, its flag prefix, and minimum usable strikes per selected expiry."""

    column: str
    key: str
    min_strikes: int
    positive: bool = True


MEASURES = (
    Measure(column="ljv_30d", key="ljv", min_strikes=5),
    Measure(column="atm_iv_30d_ann", key="atm", min_strikes=1),
    Measure(column="put25_skew_30d_iv_ann", key="put25", min_strikes=1, positive=False),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One registered candidate, including its futures root and position column."""

    candidate_id: str
    note: str
    target: str
    root: str = "ZN"
    short_month: bool = False


SECONDARY = (
    Rule(candidate_id="TAIL-1/S1/zf", note="ZF instead of ZN.", target="ljv", root="ZF"),
    Rule(
        candidate_id="TAIL-1/S2/noeom",
        note="Flatten at the fourth-last C1-marked session.",
        target="ljv",
        short_month=True,
    ),
    Rule(candidate_id="TAIL-1/S3/skew", note="Roll the same rule on put skew.", target="put25"),
    Rule(candidate_id="TAIL-1/S4/sign", note="Sign around the earlier median.", target="sign"),
    Rule(candidate_id="TAIL-1/S5/safehaven", note=NO_ES, target="safehaven"),
)
RULES = (
    Rule(candidate_id=H1, note="Expanding LJV z-score clipped to one ZN unit.", target="ljv"),
    Rule(candidate_id=ALWAYS, note="One ZN unit on the common H1 calendar.", target="always"),
    Rule(candidate_id=ATM, note="Expanding 30-day ATM IV instead of LJV.", target="atm"),
    *SECONDARY,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Daily NY 15:00 clocks, paired bar indices and dated rolls for a futures root."""

    root: str
    marks: pd.DatetimeIndex
    before_rows: Ints
    after_rows: Ints
    roll: Bools
    before_ticks: Floats
    after_ticks: Floats
    audit: JsonObject


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Tradable marks and same-contract daily returns available at those marks."""

    clock: Clock
    returns_bp: Floats
    stress_before_bp: Floats
    stress_after_bp: Floats
    decisions: pd.DataFrame
    inputs: pd.DataFrame
    weights: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Options:
    """Validated 30-day measures and their UTC availability, by ES calendar month."""

    months: pd.PeriodIndex
    available: pd.DatetimeIndex
    estimates: Floats
    chosen_tenor_days: Floats
    extrapolated: Bools


class Trial(TypedDict):
    """One canonical candidate, sample and metric at the desk decision cost."""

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


def _days(values: Any) -> pd.DatetimeIndex:
    """Interpret vendor session dates as UTC-midnight labels, without changing their dates."""
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True)).normalize()


def _at_mark(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    local = days.tz_localize(None) + pd.Timedelta(hours=15)
    return local.tz_localize(NY).tz_convert("UTC")


def _date_strings(days: pd.DatetimeIndex) -> list[str]:
    return days.strftime("%Y-%m-%d").tolist()


def _validate_measure(raw: pd.DataFrame, measure: Measure) -> Floats:
    key = measure.key
    value = raw[measure.column].to_numpy(dtype=np.float64)
    low, high = (raw[f"{key}_tenor_{bound}_days"].astype(float) for bound in ("low", "high"))
    n = raw[f"{key}_expiries_used"]
    no_bracket = raw[f"no_{key}_bracket"]
    extrapolated = raw[f"{key}_extrapolated"]
    single = n.eq(1) & low.eq(high) & extrapolated.eq(low.ne(30))
    bracket = n.eq(2) & low.lt(30) & high.gt(30) & ~extrapolated
    anchored = raw["put25_atm_strikes_used"].ge(n) if key == "put25" else True
    valid = (
        (single | bracket)
        & no_bracket.eq(extrapolated)
        & low.between(8, 100)
        & high.between(8, 100)
        & raw[f"{key}_strikes_used"].ge(n * measure.min_strikes)
        & anchored
        & ~raw["no_option_expiries"]
    )
    empty = n.eq(0) & low.isna() & high.isna() & no_bracket & ~extrapolated
    if not (valid | empty).all() or not np.array_equal(valid.to_numpy(), np.isfinite(value)):
        raise ValueError(f"Contradictory TAIL-1 panel validity metadata for {key}")
    if not np.isnan(value[empty]).all():
        raise ValueError(f"Non-null estimate marked invalid for {key}")
    if measure.positive and np.any(value[valid] <= 0):
        raise ValueError(f"Nonpositive estimate marked valid for {key}")
    return value


def _load_options(raw: pd.DataFrame, months: pd.PeriodIndex, cutoff: pd.Timestamp) -> Options:
    available = pd.DatetimeIndex(raw["available_at"])
    valuation = pd.DatetimeIndex(raw["valuation_at"])
    dates = _days(raw["trade_date"])
    panel_months = dates.tz_localize(None).to_period("M")
    if not panel_months.equals(months) or available.tz is None or valuation.tz is None:
        raise ValueError("Expected one option snapshot per pre-holdout month with UTC timestamps")
    if not ((_at_mark(dates) < valuation) & (valuation <= available) & (available < cutoff)).all():
        raise ValueError("ES snapshots violate the registered settlement or extract clock")
    low = raw["ljv_tenor_low_days"].to_numpy(dtype=np.float64, na_value=np.nan)
    high = raw["ljv_tenor_high_days"].to_numpy(dtype=np.float64, na_value=np.nan)
    return Options(
        months=panel_months,
        available=available.tz_convert("UTC").as_unit("ns"),
        estimates=np.column_stack([_validate_measure(raw, measure) for measure in MEASURES]),
        chosen_tenor_days=np.where(30 - low <= high - 30, low, high),
        extrapolated=raw["ljv_extrapolated"].to_numpy(dtype=bool),
    )


def _month_inputs(options: Options, decisions: pd.DatetimeIndex) -> pd.DataFrame:
    """Standardize the previous month's available value using strictly earlier valid month ends."""
    source_months = decisions.tz_convert(NY).tz_localize(None).to_period("M") - 1
    known = options.available.asi8[None, :] <= decisions.as_unit("ns").asi8[:, None]
    historical = known & (options.months.asi8[None, :] < source_months.asi8[:, None])
    current = known & (options.months.asi8[None, :] == source_months.asi8[:, None])
    out = pd.DataFrame(index=decisions)
    for column, measure in enumerate(MEASURES):
        values = options.estimates[:, column]
        valid = np.isfinite(values)
        history = historical & valid
        count = history.sum(axis=1)
        value = np.where(current & valid, values, 0.0).sum(axis=1)
        mean = np.where(history, values, 0.0).sum(axis=1) / np.maximum(count, 1)
        squared = np.where(history, (values - mean[:, None]) ** 2, 0.0).sum(axis=1)
        sd = np.sqrt(squared / np.maximum(count - 1, 1))
        usable = (current & valid).any(axis=1) & (count >= HISTORY)
        z = np.full(len(decisions), np.nan)
        np.divide(value - mean, sd, out=z, where=usable & (sd > 0))
        out[f"{measure.key}_z"] = z
        out[f"{measure.key}_history"] = count
        out[f"{measure.key}_valid"] = (current & valid).any(axis=1)
        if measure.key == "ljv":
            rows = np.flatnonzero(usable)
            signs = np.full(len(decisions), np.nan)
            for row in rows:
                signs[row] = 1.0 if value[row] > np.median(values[history[row]]) else -1.0
            out["sign"] = signs
    out["previous_snapshot"] = current.any(axis=1)
    out["tenor_days"] = np.where(
        out["ljv_valid"], np.where(current, options.chosen_tenor_days, 0.0).sum(axis=1), np.nan
    )
    out["extrapolated"] = (current & options.extrapolated).any(axis=1)
    return out


def _targets(inputs: pd.DataFrame) -> pd.DataFrame:
    """Map signals into signed DV01 units with a one-decision carry and common benchmark start."""
    targets = inputs[["ljv_z", "atm_z", "put25_z", "sign"]].rename(
        columns={"ljv_z": "ljv", "atm_z": "atm", "put25_z": "put25"}
    )
    ready = inputs["ljv_z"].notna().cummax()
    targets = targets.clip(-1.0, 1.0).ffill(limit=1).fillna(0.0).mul(ready, axis=0)
    return targets.assign(always=ready.astype(float))


def _dated_ticks(legs: pd.DataFrame, definitions: pd.DataFrame) -> Floats:
    """Match tick size in contract points on instrument ID, symbol and trade date."""
    requested = legs[[*KEY, "day"]].reset_index(drop=True).assign(leg=np.arange(len(legs)))
    dated = requested.merge(definitions, on=KEY, how="left")
    # Publication-date tolerances follow ustalpha.data.reference.expiry_asof.
    dated = dated.loc[
        dated["first_seen"].le(dated["day"] + DAY)
        & dated["last_seen"].ge(dated["day"] - 3 * DAY)
        & dated["expiration"].gt(dated["day"])
    ].sort_values("leg")
    ticks = dated["min_price_increment"].to_numpy(dtype=np.float64)
    if (
        not np.array_equal(dated["leg"].to_numpy(), np.arange(len(legs)))
        or not np.isfinite(ticks).all()
        or np.any(ticks <= 0)
    ):
        raise ValueError("Missing or ambiguous dated outright tick definition")
    return ticks


def _roll_volume_audit(
    bars: pd.DataFrame,
    starts: pd.DatetimeIndex,
    outgoing: pd.DataFrame,
    incoming: pd.DataFrame,
) -> list[str]:
    """List roll dates whose incoming contract trails or ties the old at the 15:00 mark."""
    days = _days(outgoing["day"])
    use = bars["session_date"].isin(days.date)
    volume = bars.loc[use, ["session_date", *KEY, "volume"]].assign(
        day=_days(bars.loc[use, "session_date"]), completed=starts[use] + MINUTE
    )
    by_mark = pd.Series(_at_mark(_days(volume["day"])), index=volume.index)
    known = volume.loc[volume["completed"].le(by_mark)].groupby(["day", *KEY])["volume"].sum()
    old = known.reindex(pd.MultiIndex.from_frame(outgoing[["day", *KEY]]))
    new = known.reindex(pd.MultiIndex.from_frame(incoming[["day", *KEY]]))
    if old.isna().any() or new.isna().any():
        raise AssertionError("C1 roll legs lack known volume by their mark")
    return _date_strings(days[new.to_numpy() <= old.to_numpy()])


def _clock(
    root: str,
    bars: pd.DataFrame,
    starts: pd.DatetimeIndex,
    *,
    calendar: pd.DatetimeIndex,
    fronts: pd.DataFrame,
    definitions: pd.DataFrame,
) -> Clock:
    local = starts.tz_convert(NY)
    within_hour = local.hour == 14
    candidates = bars.loc[within_hour, [*KEY, "session_date", "is_front"]].assign(
        day=_days(bars.loc[within_hour, "session_date"]), ts=starts[within_hour]
    )
    local_days = pd.Series(_days(local[within_hour].tz_localize(None)), index=candidates.index)
    candidates = candidates.loc[candidates["day"].eq(local_days)].assign(
        row=lambda frame: frame.index
    )
    if candidates.duplicated(["ts", *KEY]).any():
        raise ValueError(f"Duplicate {root} C1 bars")
    marks = candidates.drop_duplicates(["day", *KEY], keep="last")
    front = marks.loc[marks["is_front"]].set_index("day", drop=False)
    days = pd.DatetimeIndex(front.index)
    if not days.is_unique or not days.is_monotonic_increasing or len(days.difference(calendar)):
        raise ValueError(f"Unexpected {root} front-mark calendar")

    selection = fronts.loc[fronts["root"].eq(root)].set_index("day").sort_index()
    mapped = selection.reindex(days)[["front_id", "front_symbol"]]
    if not np.array_equal(mapped.to_numpy(), front[KEY].to_numpy()):
        raise ValueError(f"{root} C1 front marks disagree with the supplied rolling schedule")
    later = front.iloc[np.minimum(np.arange(len(days)) + 1, len(days) - 1)][KEY]
    after_keys = later.set_axis(days).assign(day=days)
    roll = np.any(front[KEY].to_numpy() != after_keys[KEY].to_numpy(), axis=1)
    planned = selection[["front_id", "front_symbol"]]
    switch = planned.ne(planned.shift()).any(axis=1).iloc[1:]
    switch_days = pd.DatetimeIndex(switch.index[switch])
    switch_days = switch_days[(switch_days > days[0]) & (switch_days <= days[-1])]
    planned_rows = days.searchsorted(switch_days, side="left") - 1
    if not np.array_equal(planned_rows, np.flatnonzero(roll)):
        raise ValueError(f"{root} front schedule has an unresolved switch between C1 marks")

    after = after_keys.reset_index(drop=True).merge(
        marks[["day", *KEY, "row", "ts"]], on=["day", *KEY], how="left", validate="one_to_one"
    )
    if after["row"].isna().any():
        raise ValueError(f"{root} incoming roll contract lacks a C1 mark on the roll date")
    before_rows = front["row"].to_numpy(dtype=np.int64)
    after_rows = after["row"].to_numpy(dtype=np.int64)
    if not np.array_equal(
        bars.iloc[after_rows[:-1]][KEY].to_numpy(), bars.iloc[before_rows[1:]][KEY].to_numpy()
    ):
        raise AssertionError(f"{root} return crosses a contract switch")
    before_ticks = _dated_ticks(front, definitions)
    after_ticks = before_ticks.copy()
    after_ticks[roll] = _dated_ticks(after.loc[roll], definitions)
    return Clock(
        root=root,
        marks=_at_mark(days),
        before_rows=before_rows,
        after_rows=after_rows,
        roll=roll,
        before_ticks=before_ticks,
        after_ticks=after_ticks,
        audit={
            "bars": len(bars),
            "scheduled_sessions": len(calendar),
            "marked_sessions": len(days),
            "missing_mark_dates": _date_strings(calendar.difference(days)),
            "fallback_front_marks": int(front["ts"].dt.minute.ne(59).sum()),
            "fallback_roll_in_marks": int(after.loc[roll, "ts"].dt.minute.ne(59).sum()),
            "rolls": int(roll.sum()),
            "roll_dates": _date_strings(days[roll]),
            "roll_dates_incoming_not_ahead_by_mark": _roll_volume_audit(
                bars, starts, front.loc[roll], after.loc[roll]
            ),
            "same_contract_return_segments": len(days) - 1,
        },
    )


def _schedule(marks: pd.DatetimeIndex, months: pd.PeriodIndex) -> pd.DataFrame:
    marked_months = marks.tz_convert(NY).tz_localize(None).to_period("M")
    first = np.flatnonzero(~marked_months.duplicated())
    last = np.flatnonzero(~marked_months.duplicated(keep="last"))
    if not marked_months[first].equals(months) or np.any(last - first < 3):
        raise ValueError("Expected every registered month and at least four C1 marks each")
    return pd.DataFrame(
        {"start": first, "full_stop": np.r_[first[1:], -1], "short_stop": last - 3},
        index=marks[first],
    )


def _daily_bp(clock: Clock, prices: Floats) -> Floats:
    before = prices[clock.before_rows, -1]
    after = prices[clock.after_rows, -1]
    returns_bp = (before[1:] / after[:-1] - 1.0) * 10_000 / DURATION[clock.root]
    return np.concatenate((np.array([np.nan]), returns_bp))


def _stress_per_order_bp(root: str, prices: Floats, ticks: Floats) -> Floats:
    point_usd = spec(root).point_usd
    contract_dv01_usd = prices * point_usd * DURATION[root] / 10_000
    return np.asarray((ticks * point_usd + 2.50) / (2.0 * contract_dv01_usd), dtype=np.float64)


def _inventory(weights: Floats, schedule: pd.DataFrame, n: int, *, short: bool) -> Floats:
    """Replay daily post-mark exposure, including the S2 exit to cash."""
    updates = np.full(n, np.nan)
    updates[schedule["start"].to_numpy(dtype=np.int64)] = weights
    if short:
        updates[schedule["short_stop"].to_numpy(dtype=np.int64)] = 0.0
    return pd.Series(updates).ffill().fillna(0.0).to_numpy(dtype=np.float64)


def _corrupt_options(raw: pd.DataFrame, template: pd.Series[Any], unusable: Bools) -> pd.DataFrame:
    # The timestamp keys stay fixed, while the whole unpublished payload is replaced.
    timestamps = {"trade_date", "valuation_at", "available_at"}
    payload = {c: raw[c].mask(unusable, template[c]) for c in map(str, raw) if c not in timestamps}
    for i, measure in enumerate(MEASURES, start=1):
        column = measure.column
        payload[column] = payload[column].mask(unusable, template[column] * (i + 9) + i)
    return raw.assign(**payload)


def _assert_future_corruption(
    clock: Clock,
    completed: pd.DatetimeIndex,
    prices: Floats,
    *,
    raw_options: pd.DataFrame,
    options: Options,
    schedule: pd.DataFrame,
    cutoff: pd.Timestamp,
    inputs: pd.DataFrame,
) -> JsonObject:
    """Stress all future raw OHLC and ES payloads at every monthly 15:00 cutoff."""
    rng = np.random.default_rng(1205)
    altered = prices.copy()
    entries = pd.DatetimeIndex(schedule.index)
    baseline_returns = _daily_bp(clock, prices)
    baseline_targets = _targets(inputs)
    root_rules = [r for r in RULES if r.root == clock.root and r.target != "safehaven"]
    original_inventory = {
        r.candidate_id: _inventory(
            baseline_targets[r.target].to_numpy(dtype=np.float64),
            schedule,
            len(clock.marks),
            short=r.short_month,
        )
        for r in root_rules
    }
    template = raw_options.iloc[np.flatnonzero(np.isfinite(options.estimates).all(axis=1))[0]]
    right = len(prices)
    price_pairs = 0
    option_pairs = 0
    for cut in reversed(entries):
        left = int(completed.searchsorted(cut, side="right"))
        # At each earlier cutoff the suffix already perturbed at later cutoffs stays perturbed.
        altered[left:right] *= rng.uniform(1.25, 3.75, size=(right - left, 1))
        right = left
        price_pairs += (len(prices) - left) * len(OHLC)
        through = int(clock.marks.searchsorted(cut, side="right"))
        np.testing.assert_array_equal(
            _daily_bp(clock, altered)[:through], baseline_returns[:through]
        )

        unusable = np.asarray(options.available > cut, dtype=bool)
        option_pairs += int(unusable.sum())
        altered_raw = _corrupt_options(raw_options, template, unusable)
        new_options = _load_options(altered_raw, options.months, cutoff)
        new_inputs = _month_inputs(new_options, entries)
        pd.testing.assert_frame_equal(new_inputs.loc[:cut], inputs.loc[:cut], check_exact=True)
        altered_targets = _targets(new_inputs)
        pd.testing.assert_frame_equal(
            altered_targets.loc[:cut], baseline_targets.loc[:cut], check_exact=True
        )
        for rule in root_rules:
            replay = _inventory(
                altered_targets[rule.target].to_numpy(dtype=np.float64),
                schedule,
                len(clock.marks),
                short=rule.short_month,
            )
            np.testing.assert_array_equal(
                replay[:through], original_inventory[rule.candidate_id][:through]
            )
    return {
        "cutoffs_checked": len(entries),
        "future_ohlc_cell_cutoff_pairs": price_pairs,
        "unavailable_option_row_cutoff_pairs": option_pairs,
        "rule_ids": [r.candidate_id for r in root_rules],
        "status": "passed",
    }


def _load_market(
    root: str,
    *,
    calendar: pd.DatetimeIndex,
    fronts: pd.DataFrame,
    definitions: pd.DataFrame,
    options: Options,
    raw_options: pd.DataFrame,
    cutoff: pd.Timestamp,
    expected_rows: int,
) -> tuple[Market, JsonObject]:
    bars = tail1.bars_1m(root)
    starts = pd.DatetimeIndex(bars["ts"])
    if (
        len(bars) != expected_rows
        or starts.tz is None
        or not starts.is_monotonic_increasing
        or starts.hasnans
        or starts[-1] >= cutoff
    ):
        raise ValueError(f"{root} minute bars disagree with the frozen manifest or clock")
    clock = _clock(
        root,
        bars,
        starts,
        calendar=calendar,
        fronts=fronts,
        definitions=definitions.loc[definitions["root"].eq(root)],
    )
    prices = bars[OHLC].to_numpy(dtype=np.float64, copy=True)
    del bars
    if not np.isfinite(prices).all() or np.any(prices <= 0):
        raise ValueError(f"Invalid OHLC in {root} extract")
    schedule = _schedule(clock.marks, options.months)
    inputs = _month_inputs(options, pd.DatetimeIndex(schedule.index))
    assert_causal(_targets, inputs, cut_points=12)
    causality = _assert_future_corruption(
        clock,
        starts + MINUTE,
        prices,
        raw_options=raw_options,
        options=options,
        schedule=schedule,
        cutoff=cutoff,
        inputs=inputs,
    )
    return Market(
        clock=clock,
        returns_bp=_daily_bp(clock, prices),
        stress_before_bp=_stress_per_order_bp(
            root, prices[clock.before_rows, -1], clock.before_ticks
        ),
        stress_after_bp=_stress_per_order_bp(root, prices[clock.after_rows, -1], clock.after_ticks),
        decisions=schedule,
        inputs=inputs,
        weights=_targets(inputs),
    ), causality


def _order_costs(
    postmark_units: Floats,
    roll: Bools,
    stress_before_bp: Floats,
    stress_after_bp: Floats,
    desk_one_order_bp: float,
) -> tuple[Floats, Floats]:
    premark_units = np.r_[0.0, postmark_units[:-1]]
    delta = np.abs(postmark_units - premark_units)
    ordinary_stress_bp = delta * stress_before_bp
    roll_stress_bp = (
        np.abs(premark_units) * stress_before_bp + np.abs(postmark_units) * stress_after_bp
    )
    order_units = np.where(roll, np.abs(premark_units) + np.abs(postmark_units), delta)
    return order_units * desk_one_order_bp, np.where(roll, roll_stress_bp, ordinary_stress_bp)


def _monthly_book(
    market: Market, rule: Rule, desk_one_order_bp: float, decision_bounds: list[str] | None
) -> pd.DataFrame:
    decisions = market.decisions
    if decision_bounds is not None:
        decisions = _window(decisions, decision_bounds)
    inputs = market.inputs.loc[decisions.index]
    weights = market.weights.loc[decisions.index, rule.target].to_numpy(dtype=np.float64)
    start_rows = decisions["start"].to_numpy(dtype=np.int64)
    stop_rows = decisions["short_stop" if rule.short_month else "full_stop"].to_numpy(
        dtype=np.int64
    )
    n_marks = int(max(start_rows.max(), stop_rows.max())) + 1
    held = _inventory(weights, decisions, n_marks, short=rule.short_month)
    desk_bp, stress_bp = _order_costs(
        held,
        market.clock.roll[:n_marks],
        market.stress_before_bp[:n_marks],
        market.stress_after_bp[:n_marks],
        desk_one_order_bp,
    )
    eligible = inputs["ljv_z"].notna().cummax().to_numpy(dtype=bool)
    lagged = inputs["previous_snapshot"].to_numpy(dtype=bool)
    history = inputs["ljv_history"].to_numpy(dtype=np.int64)
    reasons = np.select(
        [~eligible & ~lagged, ~eligible & (history < HISTORY), ~eligible, stop_rows < 0],
        [
            "preceding_ES_month_end_absent",
            "fewer_than_12_earlier_valid_ES_month_ends",
            "initial_LJV_signal_unavailable",
            "next_first_session_mark_outside_extract",
        ],
        default="",
    )
    gross = np.full(len(weights), np.nan)
    net = gross.copy()
    stressed = gross.copy()
    for row in np.flatnonzero(reasons == ""):
        start, stop = start_rows[row], stop_rows[row]
        path = market.returns_bp[start + 1 : stop + 1]
        if stop <= start or not np.isfinite(path).all():
            raise AssertionError("A registered monthly return path is incomplete")
        cost_end = stop + int(rule.short_month)
        gross[row] = weights[row] * path.sum()
        net[row] = gross[row] - desk_bp[start:cost_end].sum()
        stressed[row] = gross[row] - stress_bp[start:cost_end].sum()
    if not np.array_equal(np.isfinite(net), reasons == ""):
        raise AssertionError("Every month must be scored or have a recorded exclusion")
    signal_key = "sign" if rule.target == "sign" else f"{rule.target}_z"
    exits = market.clock.marks.take(np.maximum(stop_rows, 0)).where(stop_rows >= 0)
    return pd.DataFrame(
        {
            "exit_at": exits,
            "weight": weights,
            "signal": inputs.get(signal_key, np.nan),
            "tenor_days": inputs["tenor_days"],
            "extrapolated": inputs["extrapolated"],
            "gross_bp": gross,
            "net_bp": net,
            "stress_bp": stressed,
            "exclusion": reasons,
        },
        index=decisions.index,
    )


def _window(book: pd.DataFrame, bounds: list[str]) -> pd.DataFrame:
    begin, end = (pd.Timestamp(x, tz="UTC") for x in bounds)
    values = book.loc[(book.index >= begin) & (book.index < end + DAY)]
    if len(values) != len(pd.period_range(begin.date(), end.date(), freq="M")):
        raise AssertionError("Window does not account for every calendar month")
    return values


def _number(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _hac(series: pd.Series[float]) -> tuple[int, float, float]:
    n = len(series)
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    if n < 3:
        return lag, math.nan, math.nan
    months = pd.DatetimeIndex(series.index).tz_localize(None).to_period("M").asi8
    span = np.zeros(months[-1] - months[0] + 1)
    values = series.to_numpy(dtype=np.float64)
    mean = float(values.mean())
    # A missing month contributes no score rather than compacting calendar time for HAC.
    span[months - months[0]] = values - mean
    variance = float(span @ span)
    for k in range(1, min(lag, len(span) - 1) + 1):
        variance += 2 * (1 - k / (lag + 1)) * float(span[k:] @ span[:-k])
    se = math.sqrt(variance) / n if variance > 0 else math.nan
    return lag, se, mean / se


def _concentration(series: pd.Series[float]) -> JsonObject:
    dates = pd.DatetimeIndex(series.index)
    years = dates.year
    omitted = {str(year): _number(_hac(series.loc[years != year])[2]) for year in years.unique()}
    finite = [t for t in omitted.values() if t is not None]
    by_year = {
        str(year): {"months": len(group), "mean_bp": float(group.mean())}
        for year, group in series.groupby(years)
    }
    extremes: JsonObject = dict.fromkeys(("best_month", "worst_month"))
    if not series.empty:
        total_bp = float(series.sum())
        for key, position in (
            ("best_month", int(series.argmax())),
            ("worst_month", int(series.argmin())),
        ):
            bp = float(series.iloc[position])
            extremes[key] = {
                "decision_date": str(dates[position].date()),
                "net_bp": bp,
                "mean_without_bp": (total_bp - bp) / (len(series) - 1) if len(series) > 1 else None,
            }
    return {
        **extremes,
        "leave_one_year_out_nw_t": omitted,
        "leave_one_year_out_nw_t_range": [min(finite), max(finite)] if finite else None,
        "by_year": by_year,
    }


def _metrics(series: pd.Series[float]) -> JsonObject:
    n = len(series)
    mean_bp = float(series.mean()) if n else math.nan
    sd_bp = float(series.std(ddof=1)) if n > 1 else math.nan
    lag, se, t = _hac(series)
    width = float(stats.norm.ppf(0.975)) * se
    return {
        "mean_bp": _number(mean_bp),
        "mean_usd_at_3k_dv01": _number(mean_bp * DV01_USD),
        "sd_bp": _number(sd_bp),
        "nw_lag_months": lag,
        "nw_t": _number(t),
        "nw_se_bp": _number(se),
        "nw_95_ci_bp": [mean_bp - width, mean_bp + width] if math.isfinite(width) else None,
        "annualized_sharpe": _number(mean_bp / sd_bp * math.sqrt(12)) if sd_bp > 0 else None,
        "hit_rate": float(series.gt(0).mean()) if n else None,
    }


def _summary(scored: pd.DataFrame) -> JsonObject:
    n = len(scored)
    weight = scored["weight"]
    by_year = {
        str(year): {
            "months": len(rows),
            "mean_abs_w": float(rows["weight"].abs().mean()),
            "long_share": float(rows["weight"].gt(0).mean()),
            "short_share": float(rows["weight"].lt(0).mean()),
            "gross": _metrics(rows["gross_bp"]),
            "desk_net": _metrics(rows["net_bp"]),
            "stress_net": _metrics(rows["stress_bp"]),
        }
        for year, rows in scored.groupby(pd.DatetimeIndex(scored.index).year)
    }
    return {
        "months": n,
        "mean_abs_w": float(weight.abs().mean()) if n else None,
        "long_share": float(weight.gt(0).mean()) if n else None,
        "short_share": float(weight.lt(0).mean()) if n else None,
        "flat_share": float(weight.eq(0).mean()) if n else None,
        "gross": _metrics(scored["gross_bp"]),
        "desk_net": _metrics(scored["net_bp"]),
        "stress_net": _metrics(scored["stress_bp"]),
        "concentration": _concentration(scored["net_bp"]),
        "by_year": by_year,
    }


def _summary_with_coverage(book: pd.DataFrame) -> JsonObject:
    scored = book.loc[book["exclusion"].eq("")]
    excluded = book.loc[book["exclusion"].ne("")]
    assert len(book) == len(scored) + len(excluded)
    return {
        **_summary(scored),
        "calendar_months": len(book),
        "exclusions": [
            {"decision_date": str(day.date()), "reason": reason}
            for day, reason in zip(
                pd.DatetimeIndex(excluded.index), excluded["exclusion"], strict=True
            )
        ],
        "monthly": [
            {
                "decision_at": day.isoformat(),
                "exit_at": end.isoformat(),
                "weight": float(weight),
                "signal_z_or_sign": _number(signal),
                "desk_net_bp": float(net_bp),
            }
            for day, end, weight, signal, net_bp in scored[
                ["exit_at", "weight", "signal", "net_bp"]
            ].itertuples()
        ],
    }


def _paired_tail_minus_atm(h1: pd.DataFrame, atm: pd.DataFrame) -> JsonObject:
    h1_net, atm_net = h1["net_bp"], atm["net_bp"]
    if not h1_net.isna().equals(atm_net.isna()) or not h1_net.index.equals(atm_net.index):
        raise AssertionError("ATM benchmark must use the same months as H1")
    difference = (h1_net - atm_net).dropna()
    return {
        "months": len(difference),
        "desk_net": _metrics(difference),
        "concentration": _concentration(difference),
    }


def _tenor_diagnostics(book: pd.DataFrame) -> JsonObject:
    scored = book.loc[book["exclusion"].eq("")]
    selected = scored.loc[scored["tenor_days"].notna()]
    tenor = selected["tenor_days"]
    if selected.empty:
        raise ValueError("No valid chosen tenor in the H1 sample")
    low, high = np.quantile(tenor.to_numpy(dtype=np.float64), [1 / 3, 2 / 3], method="linear")
    buckets = {
        "low": tenor.le(low),
        "middle": tenor.gt(low) & tenor.le(high),
        "high": tenor.gt(high),
    }
    no_fresh = scored.loc[scored["tenor_days"].isna()]
    assert sum(int(mask.sum()) for mask in buckets.values()) + len(no_fresh) == len(scored)
    return {
        "definition": (
            "Closest LJV input tenor to 30 days, choosing the shorter input on a tie. "
            "Tercile cutoffs use valid scored months in each window, with ties in the lower bin. "
            "Reported subsets reuse realized strategy returns and costs."
        ),
        "valid_current_ljv_months": len(selected),
        "single_expiry_extrapolation_months": int(selected["extrapolated"].sum()),
        "missing_current_ljv_months": len(no_fresh),
        "missing_current_ljv_months_with_nonzero_carry": int(no_fresh["weight"].ne(0).sum()),
        "no_current_ljv_tenor": _summary(no_fresh),
        "chosen_tenor_8_to_45_days": _summary(selected.loc[tenor.between(8, 45)]),
        "tercile_cutoffs_days": [float(low), float(high)],
        "terciles": {key: _summary(selected.loc[mask]) for key, mask in buckets.items()},
    }


def _secondaries(development: dict[str, JsonObject]) -> JsonObject:
    result: JsonObject = {}
    for rule in SECONDARY:
        summary = development.get(rule.candidate_id)
        t = summary["desk_net"]["nw_t"] if summary is not None else None
        p = float(stats.norm.sf(t)) if t is not None else None
        result[rule.candidate_id] = {
            "status": "ok" if p is not None else "unavailable",
            "definition": rule.note,
            "development": summary,
            "p_one_sided": p,
        }
    # Keep an unavailable test's slot in the frozen family without assigning it an observed p-value.
    padding = [1.0 if row["p_one_sided"] is None else row["p_one_sided"] for row in result.values()]
    adjusted = multipletests(padding, method="holm")[1]
    for row, p_holm in zip(result.values(), adjusted, strict=True):
        row["p_holm"] = float(p_holm) if row["p_one_sided"] is not None else None
    return result


def _deflated_sharpe(books: dict[str, pd.DataFrame], windows: dict[str, list[str]]) -> JsonObject:
    """Bailey and Lopez de Prado diagnostic on monthly desk-net returns with a dev-only hurdle."""
    dev = {
        name: _window(book, windows["development"])["net_bp"].dropna().to_numpy(dtype=np.float64)
        for name, book in books.items()
    }
    monthly_sharpes = np.array([r.mean() / r.std(ddof=1) for r in dev.values()])
    cross_trial_sd = float(monthly_sharpes.std(ddof=1))
    n_trials = len(RULES)
    gamma = 0.5772156649015329
    sr0 = cross_trial_sd * (
        (1.0 - gamma) * stats.norm.ppf(1.0 - 1.0 / n_trials)
        + gamma * stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e))
    )
    deflated: JsonObject = {sample: {} for sample in SAMPLES}
    for sample in SAMPLES:
        ids = books if sample == "development" else (H1, ALWAYS, ATM)
        for name in ids:
            returns = _window(books[name], windows[sample])["net_bp"].dropna().to_numpy()
            sr = float(returns.mean() / returns.std(ddof=1))
            skew = float(stats.skew(returns))
            kurtosis = float(stats.kurtosis(returns, fisher=False))
            variance_factor = 1.0 - skew * sr + (kurtosis - 1.0) * sr**2 / 4.0
            if math.isfinite(variance_factor) and variance_factor > 0:
                deflated[sample][name] = float(
                    stats.norm.cdf((sr - sr0) * math.sqrt((len(returns) - 1) / variance_factor))
                )
            else:
                deflated[sample][name] = None
    return {
        "n_registered_candidate_ids_including_benchmarks_and_unavailable_s5": n_trials,
        "n_distinct_development_sharpes": len(dev),
        "development_cross_trial_monthly_sharpe_sd": cross_trial_sd,
        "expected_max_null_monthly_sharpe": float(sr0),
        "probability_above_expected_max": deflated,
    }


def _kills(h1: dict[str, JsonObject]) -> JsonObject:
    dev, val = (h1[sample]["desk_net"] for sample in SAMPLES)
    dev_pass = (
        dev["mean_bp"] is not None
        and dev["mean_bp"] > 0
        and (dev["nw_t"] is not None and dev["nw_t"] >= 1.5)
    )
    val_pass = val["mean_bp"] is not None and val["mean_bp"] > 0
    l2_eligible = dev_pass and val_pass
    return {
        "development": {
            "status": "pass" if dev_pass else "reject",
            "requirement": "Mean monthly desk net > 0 bp and Newey-West t >= 1.5.",
            "net_bp_per_month": dev["mean_bp"],
            "nw_t": dev["nw_t"],
        },
        "validation": {
            "status": "pass" if val_pass else "reject",
            "requirement": "Mean monthly desk net > 0 bp.",
            "net_bp_per_month": val["mean_bp"],
            "nw_t": val["nw_t"],
        },
        "l1_to_l2": {
            "status": "eligible_for_blind_replication" if l2_eligible else "not_applicable",
            "condition": "Both pre-holdout gates pass.",
            "holdout": "Unrun. After blind L2 replications, the owner's single holdout rejects at "
            "net <= 0 bp, validates at positive net and t >= 1.0, and otherwise yields watch.",
        },
        "verdict": "eligible_for_l2" if l2_eligible else "reject",
    }


def _trial_rows(summaries: dict[str, dict[str, JsonObject]], code: str) -> list[Trial]:
    rows: list[Trial] = []
    for rule in RULES:
        for sample in SAMPLES if rule not in SECONDARY else ("development",):
            result = summaries[sample].get(rule.candidate_id)
            metrics = result["desk_net"] if result is not None else {}
            rows.extend(
                {
                    "candidate_id": rule.candidate_id,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": metrics.get(key),
                    "unit": unit,
                    "n_obs": result["months"] if result is not None else 0,
                    "cost_id": "desk-v1",
                    "code": code,
                    "status": "ok" if metrics.get(key) is not None else "failed",
                    "note": rule.note,
                }
                for metric, key, unit in (
                    ("net_bp_per_month", "mean_bp", "bp"),
                    ("nw_t", "nw_t", "t"),
                )
            )
    return rows


def _known_mark_clock() -> tuple[Clock, Floats]:
    """Build a four-session market with a hard boundary, fallback, roll and unmarked day."""
    days = pd.date_range("2018-01-02", periods=4, freq="D", tz="UTC")
    marks = _at_mark(days)
    starts = pd.DatetimeIndex(
        [
            marks[0] - MINUTE,
            marks[0],
            marks[1] - 2 * MINUTE,
            marks[1] - MINUTE,
            marks[2] - 61 * MINUTE,
            marks[3] - MINUTE,
        ]
    )
    bars = pd.DataFrame(
        {
            "session_date": days.date[[0, 0, 1, 1, 2, 3]],
            "instrument_id": [7] * 6,
            "symbol": ["OLD", "OLD", "NEW", "OLD", "NEW", "NEW"],
            "is_front": [True, True, False, True, True, True],
            "volume": [10, 2, 50, 10, 10, 10],
        }
    )
    fronts = pd.DataFrame(
        {"root": "ZN", "day": days, "front_id": 7, "front_symbol": ["OLD", "OLD", "NEW", "NEW"]}
    )
    definitions = pd.DataFrame(
        {
            "instrument_id": 7,
            "symbol": ["OLD", "NEW", "NEW"],
            "min_price_increment": [1 / 64, 1 / 128, 1 / 32],
            "first_seen": days[0] - pd.to_timedelta([30, 30, 200], "D"),
            "last_seen": days[-1] + pd.to_timedelta([30, 30, -100], "D"),
            "expiration": days[-1] + pd.to_timedelta([30, 30, -100], "D"),
        }
    )
    clock = _clock("ZN", bars, starts, calendar=days, fronts=fronts, definitions=definitions)
    np.testing.assert_array_equal(clock.before_rows, [0, 3, 5])
    np.testing.assert_array_equal(clock.after_rows, [0, 2, 5])
    np.testing.assert_array_equal(clock.after_ticks, [1 / 64, 1 / 128, 1 / 128])
    return clock, np.tile(np.array([100.0, 130.0, 110.0, 101.0, 150.0, 112.0])[:, None], (1, 4))


def _known_answers() -> JsonObject:
    """Exercise toy examples with exact clock, expansion, roll and cost answers."""
    months = pd.period_range("2018-01", periods=17, freq="M")
    available = pd.date_range("2018-02-01", periods=len(months), freq="MS", tz="UTC")
    available = available + pd.to_timedelta([20 if k == 15 else 0 for k in range(len(months))], "D")
    values = np.r_[np.arange(1.0, 13.0), 30.0, np.nan, np.nan, 40.0, 7.5]
    options = Options(
        months=months,
        available=available.as_unit("ns"),
        estimates=np.tile(values[:, None], (1, 3)),
        chosen_tenor_days=np.where(np.isfinite(values), 30.0, np.nan),
        extrapolated=np.zeros(len(months), dtype=bool),
    )
    decisions = _at_mark(pd.date_range("2019-01-01", periods=6, freq="MS", tz="UTC"))
    inputs = _month_inputs(options, decisions)
    np.testing.assert_array_equal(_targets(inputs)["ljv"].iloc[:5], [0, 1, 1, 0, 0])
    assert inputs["ljv_history"].iloc[-1] == 14  # Includes the delayed April observation.
    assert inputs["sign"].iloc[-1] == -1  # Exact tie on the earlier median.
    synthetic_sd = np.arange(1.0, 13.0).std(ddof=1)
    assert math.isclose(inputs["ljv_z"].iloc[1], (30.0 - 6.5) / synthetic_sd)

    clock, toy_prices = _known_mark_clock()
    np.testing.assert_allclose(
        _daily_bp(clock, toy_prices)[1:], np.array([1 / 100, 2 / 110]) * 10_000 / 6.3
    )
    desk_bp, stress_bp = _order_costs(
        np.array([0.6, -0.2, 0.0]), clock.roll, np.ones(3), 2 * np.ones(3), 0.5
    )
    np.testing.assert_allclose(desk_bp, [0.3, 0.4, 0.1])
    np.testing.assert_allclose(stress_bp, [0.6, 1.0, 0.2])
    np.testing.assert_allclose(
        _stress_per_order_bp("ZN", np.array([100.0]), np.array([1 / 64])),
        [(15.625 + 2.50) / (2 * 63.0)],
    )
    lag, se, t = _hac(pd.Series([1.0, 2, 3, 4], index=decisions[:4]))
    assert lag == 2
    assert math.isclose(se, math.sqrt(17 / 3) / 4)
    assert math.isclose(t, 2.5 / se)
    return {
        "status": "passed",
        "checks": [
            "12 prior observations and sample standard deviation",
            "carry exactly one decision and flatten",
            "publication delay with later historical eligibility",
            "strict sign above the earlier median",
            "14:59 close, 15:00-start exclusion, fallback and completely unmarked session",
            "ticks by instrument ID, symbol and trade date",
            "same-contract returns on both sides of a roll",
            "same-mark roll and resize order accounting",
            "contract tick plus fee in yield bp",
            "Newey-West lag floor and Bartlett variance",
        ],
    }


def main() -> None:
    """Read the sealed inputs and emit deterministic JSON evidence and metric trials."""
    known_answers = _known_answers()
    manifest = tail1.manifest()
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["tail1"]
    begin, end = windows["development"][0], windows["holdout"][0]
    cutoff = pd.Timestamp(end, tz="UTC")
    if (
        manifest["study"] != "TAIL-1"
        or manifest["windows"] != windows
        or manifest["span"] != [begin, end]
    ):
        raise ValueError("Expected the TAIL-1 extract matching the registered windows")
    months = pd.period_range(begin, windows["validation"][1], freq="M")
    raw_options = tail1.es_tail()
    options = _load_options(raw_options, months, cutoff)
    if len(raw_options) != manifest["counts"]["es_tail/monthly"] or (
        int(np.isfinite(options.estimates[:, 0]).sum()) != manifest["es_tail_valid_ljv_months"]
    ):
        raise ValueError("ES panel coverage disagrees with the extract manifest")
    directory = tail1.study_dir()
    calendar = _days(tail1.sessions()["session_date"])
    if not calendar.is_unique or not calendar.is_monotonic_increasing or calendar[-1] >= cutoff:
        raise ValueError("Unexpected TAIL-1 session calendar")
    fronts = pd.read_parquet(directory / "rolls.parquet")
    fronts = fronts.assign(day=_days(fronts["session_date"]))
    definitions = pd.read_parquet(
        directory / "instruments.parquet",
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "min_price_increment",
            "first_seen",
            "last_seen",
            "expiration",
        ],
        filters=[("root", "in", list(DURATION)), ("instrument_class", "==", "F")],
    ).rename(columns={"raw_symbol": "symbol"})
    definition_dates = ("first_seen", "last_seen", "expiration")
    definitions = definitions.assign(
        **{c: pd.to_datetime(definitions[c], utc=True) for c in definition_dates}
    )
    loaded = {
        root: _load_market(
            root,
            calendar=calendar,
            fronts=fronts,
            definitions=definitions,
            options=options,
            raw_options=raw_options,
            cutoff=cutoff,
            expected_rows=manifest["counts"][f"bars_1m/{root}"],
        )
        for root in DURATION
    }
    desk = desk_cost.load(directory / "desk_cost.toml")
    books = {
        rule.candidate_id: _monthly_book(
            loaded[rule.root][0],
            rule,
            desk[rule.root].order_cost_bp(desk_cost.DECISION_K),
            windows["development"] if rule in SECONDARY else None,
        )
        for rule in RULES
        if rule.target != "safehaven"
    }
    summary = {
        sample: {
            rule.candidate_id: _summary_with_coverage(
                _window(books[rule.candidate_id], windows[sample])
            )
            for rule in RULES
            if rule.candidate_id in books and (sample == "development" or rule not in SECONDARY)
        }
        for sample in SAMPLES
    }
    h1 = {sample: summary[sample][H1] for sample in SAMPLES}
    paired = {
        sample: _paired_tail_minus_atm(
            _window(books[H1], windows[sample]), _window(books[ATM], windows[sample])
        )
        for sample in SAMPLES
    }
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    n_secondary = sum(rule.candidate_id in books for rule in SECONDARY)
    zn = loaded["ZN"][0]
    nominal = _schedule(_at_mark(calendar), months)
    primary_exits = zn.clock.marks.take(zn.decisions["short_stop"].to_numpy(dtype=np.int64))
    nominal_exits = _at_mark(calendar).take(nominal["short_stop"].to_numpy(dtype=np.int64))
    data_audit = {
        "ES_month_ends": len(raw_options),
        "valid_ES_month_ends": {
            measure.key: int(np.isfinite(options.estimates[:, i]).sum())
            for i, measure in enumerate(MEASURES)
        },
        "market": {root: market.clock.audit for root, (market, _) in loaded.items()},
        "C1_shifted_first_marks": _date_strings(
            pd.DatetimeIndex(nominal.index)[nominal.index != zn.decisions.index]
        ),
        "C1_shifted_fourth_last_marks": _date_strings(
            nominal_exits[nominal_exits != primary_exits]
        ),
    }
    results = {
        "study": "TAIL-1",
        "run_id": RUN_ID,
        "registered_windows": windows,
        "code_sha256": code,
        "decision_cost_id": "desk-v1",
        "decision_size_dv01_usd": DV01_USD,
        "stress_cost_id": "tick-v1",
        "n_variants_evaluated": 1 + n_secondary,
        "n_secondary_evaluated": n_secondary,
        "n_secondary_registered": len(SECONDARY),
        "n_distinct_scored_candidate_ids_including_benchmarks": len(books),
        "h1": h1,
        "benchmarks": {
            "always_long": {sample: summary[sample][ALWAYS] for sample in SAMPLES},
            "atm_iv": {sample: summary[sample][ATM] for sample in SAMPLES},
            "h1_minus_atm_iv": paired,
        },
        "diagnostics": {
            "xmom1_es_12_month_sign_position_correlation": {
                "status": "unavailable",
                "reason": NO_ES,
            },
            "cycle1_z_position_correlation": {"status": "unavailable", "reason": NO_CPI},
            "trailing_63_session_es_zn_correlation_by_year": {
                "status": "unavailable",
                "reason": NO_ES,
            },
            "h1_by_chosen_tenor": {
                sample: _tenor_diagnostics(_window(books[H1], windows[sample]))
                for sample in SAMPLES
            },
        },
        "secondary": _secondaries(summary["development"]),
        "deflated_sharpe": _deflated_sharpe(books, windows),
        "kill_criteria": _kills(h1),
        "data_audit": data_audit,
        "self_checks": {
            "known_answers": known_answers,
            "future_corruption": {root: check for root, (_, check) in loaded.items()},
        },
    }
    trials = _trial_rows(summary, code)
    (OUT / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(trial, allow_nan=False) + "\n" for trial in trials)
    )


if __name__ == "__main__":
    main()
