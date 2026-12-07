#!/usr/bin/env python3
"""Replicate the TREND-1 preregistration on the frozen development and validation extract."""

import argparse
import hashlib
import json
import math
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypedDict, cast

import matplotlib
import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib import pyplot as plt

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import trend1
from ustalpha.ta.stats import nw_se, nw_t, stationary_bootstrap
from ustalpha.units import FuturesSpec, spec

type Floats = npt.NDArray[np.float64]
type Bools = npt.NDArray[np.bool_]
type Json = bool | int | float | str | Sequence[Json] | Mapping[str, Json] | None
type Record = dict[str, Json]
type QuoteKey = tuple[pd.Timestamp, int, str]

OUTPUT: Final = Path(__file__).resolve().parent
HOLDOUTS: Final = OUTPUT.parents[3] / "configs" / "holdouts.toml"
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.4, "ZN": 6.3, "TN": 8.0, "ZB": 15.0, "UB": 22.0}
SPEEDS: Final = ((8, 32), (16, 64), (32, 128), (64, 256))
SPEED_NAMES: Final = tuple(f"ewmac{fast}_{slow}" for fast, slow in SPEEDS)
NEW_YORK: Final = "America/New_York"
START: Final = "2010-06-07"
TN_START: Final = "2016-01-11"
DEV_END: Final = "2018-12-31"
VAL_START: Final = "2019-01-01"
VAL_END: Final = "2022-12-31"
HOLDOUT_START: Final = "2023-01-01"
ZT_TICK_CHANGE: Final = pd.Timestamp("2019-01-14", tz="UTC")
WINDOWS: Final = {"development": (START, DEV_END), "validation": (VAL_START, VAL_END)}
REGIMES: Final = {"2010-15": (2010, 2015), "2016-18": (2016, 2018),
                  "2019-21": (2019, 2021), "2022": (2022, 2022)}  # fmt: skip
WARMUP: Final = 256
SESSIONS_PER_YEAR: Final = 252
DV01_USD: Final = 3000.0
COST_ID: Final = "desk-v1"
STRESS_ID: Final = "tick-v1"
RUN_ID: Final = "codex-r1-20261207"
KEYS: Final = ("session_date", "instrument_id", "symbol")
PRICES: Final = ("open", "high", "low", "close")
QUOTE_COLUMNS: Final = ("mark", "next_mark", "held_fill", "desired_fill")
H1: Final = "TREND-1/H1/zn"
BENCH: Final = "TREND-1/B/always_long"
BASKET: Final = "TREND-1/S5/equal_risk"


@dataclass(frozen=True, slots=True, kw_only=True)
class Calibration:
    """Development-only constants for the four speed forecasts and position sizing."""

    k_fs: tuple[float, ...]
    sigma_ref_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """Exact 15:00 bar close and per-order stress for one contract on one date."""

    points: float
    stress_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class FillTape:
    """Fixed clock and executed roll schedule, independent of the strategy's positions."""

    quotes: pd.DataFrame
    rolled: Bools
    close_stress_bp: Floats
    open_stress_bp: Floats
    deferred_rolls: tuple[str, ...]
    missed_fills: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Chronological same-contract signal and execution inputs for one root."""

    root: str
    tape: FillTape
    all_calendar_dates: pd.DatetimeIndex
    audit: Record

    @property
    def quotes(self) -> pd.DataFrame:
        """Return the selected close inputs indexed by the UTC fill deadline."""
        return self.tape.quotes


@dataclass(frozen=True, slots=True, kw_only=True)
class Targets:
    """An absolute target in 3k DV01 units, with NaN meaning carry the current position."""

    forecast: Floats
    units: Floats
    force: Bools


class Trial(TypedDict):
    """One trial per candidate and window with the gross register alongside net statistics."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: Json
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str
    metrics: Record


def day_strings(index: pd.DatetimeIndex) -> list[str]:
    """Format UTC session labels or same-date fill instants as ISO session dates."""
    return index.strftime("%Y-%m-%d").tolist()


def window_mask(index: pd.DatetimeIndex, sample: str) -> Bools:
    """Select inclusive session dates for one registered window."""
    start, end = WINDOWS[sample]
    days = index.normalize()
    return np.asarray((days >= pd.Timestamp(start, tz="UTC")) &
                      (days <= pd.Timestamp(end, tz="UTC")))  # fmt: skip


def fill_clock(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Convert session labels to 15:01 New York, when the 15:00 close becomes known in UTC."""
    wall_time = days.tz_localize(None) + pd.Timedelta(hours=15, minutes=1)
    return wall_time.tz_localize(NEW_YORK).tz_convert("UTC")


def outright_tick_points(days: pd.DatetimeIndex, terms: FuturesSpec) -> Floats:
    """Apply the 2019-01-14 ZT outright tick change on its CME session date."""
    # Current specs are in ustalpha.units. The 2019 change is documented in
    # research/lit/gemini_app/passive_execution_2026-12-01.md and visible in the extract.
    return np.where((terms.root == "ZT") & (days < ZT_TICK_CHANGE), 2 * terms.tick, terms.tick)


def audit_ticks(rows: pd.DataFrame, dates: pd.Series, terms: FuturesSpec) -> Record:
    """Record off-grid outright OHLC bars and count on-tick ranges under the dated spec."""
    outright = rows["symbol"].str.fullmatch(terms.root + r"[HMUZ]\d{1,2}", na=False)
    days = pd.DatetimeIndex(dates.loc[outright])
    tick = outright_tick_points(days, terms)
    bad = np.zeros(len(tick), dtype=bool)
    for field in PRICES:
        counts = rows.loc[outright, field].to_numpy(dtype=float) / tick
        bad |= ~np.isclose(counts, np.rint(counts), atol=1e-8, rtol=0)
    ranges = (rows.loc[outright, "high"] - rows.loc[outright, "low"]).to_numpy(dtype=float)
    observed_ticks = pd.Series(np.isclose(ranges, tick, atol=1e-8, rtol=0), index=days)
    year_has_tick = observed_ticks.groupby(days.year).any()
    return {
        "raw_outright_ohlc_rows_off_grid": int(bad.sum()),
        "raw_off_grid_dates": day_strings(days[bad].unique()),
        "years_without_an_observed_one_tick_range": year_has_tick.index[~year_has_tick].tolist(),
    }


def dated_fills(minutes: pd.DataFrame, terms: FuturesSpec, duration: float) -> dict[QuoteKey, Fill]:
    """Key outright fills and tick checks by session date, instrument ID and raw symbol."""
    rows = minutes.loc[minutes["minute"].eq(900) & minutes["symbol"].str.fullmatch(
        terms.root + r"[HMUZ]\d{1,2}", na=False
    )].set_index(list(KEYS))  # fmt: skip
    if not rows.index.is_unique:
        raise ValueError(f"{terms.root}: duplicate dated contract fills")
    ohlc = rows[list(PRICES)].to_numpy(dtype=float)
    days = pd.DatetimeIndex(rows.index.get_level_values("session_date"))
    tick = outright_tick_points(days, terms)
    ticks = ohlc / tick[:, None]
    if (
        not np.isfinite(ticks).all()
        or (ohlc <= 0).any()
        or not np.allclose(ticks, np.rint(ticks), atol=1e-8, rtol=0)
    ):
        raise ValueError(f"{terms.root}: an exact-clock outright fill is off its dated tick grid")
    per_order_usd = (tick * terms.point_usd + 2.50) / 2
    stress_per_order_bp = per_order_usd / (rows["close"] * terms.point_usd * duration / 1e4)
    return {
        (day, int(instrument_id), symbol): Fill(points=float(points), stress_bp=float(stress))
        for (day, instrument_id, symbol), points, stress in zip(
            rows.index, rows["close"], stress_per_order_bp, strict=True
        )
    }


def build_fill_tape(
    calendar: pd.DataFrame,
    marks: pd.DataFrame,
    fills: Mapping[QuoteKey, Fill],
) -> FillTape:
    """Apply the scheduled roll when both exact fills exist, retaining inventory on a miss."""
    index = cast("pd.DatetimeIndex", calendar.index)
    ids = calendar["front_id"].to_numpy(dtype=np.int64)
    symbols = calendar["front_symbol"].to_numpy(dtype=str)
    contracts = list(zip(ids.tolist(), symbols.tolist(), strict=True))
    desired = [*contracts[1:], contracts[-1]]
    held = contracts[0]
    quote = np.full((len(index), len(QUOTE_COLUMNS)), np.nan)
    for column, legs in enumerate((contracts, desired)):
        keys = pd.MultiIndex.from_tuples(
            [(day, *leg) for day, leg in zip(index, legs, strict=True)], names=list(KEYS)
        )
        quote[:, column] = marks["close"].reindex(keys).to_numpy(dtype=float)
    rolled = np.zeros(len(index), dtype=bool)
    close_stress = np.zeros(len(index))
    open_stress = np.zeros(len(index))
    deferrals: list[str] = []
    missed: list[str] = []
    empty = Fill(points=math.nan, stress_bp=0.0)
    for i, (day, destination) in enumerate(zip(index, desired, strict=True)):
        held_quote = fills.get((day, *held), empty)
        desired_quote = fills.get((day, *destination), empty)
        quote[i, 2:] = held_quote.points, desired_quote.points
        close_stress[i], open_stress[i] = held_quote.stress_bp, desired_quote.stress_bp
        if math.isfinite(held_quote.points) and math.isfinite(desired_quote.points):
            rolled[i] = held != destination
            held = destination
        elif held != destination:
            deferrals.append(day.date().isoformat())
        else:
            missed.append(day.date().isoformat())
    if held != contracts[-1]:
        raise ValueError("A scheduled roll is still incomplete at the end of the extract")
    if not np.isfinite(quote[:, :2]).all() or (quote[:, :2] <= 0).any():
        raise ValueError("A selected mark has a nonpositive or nonfinite close")
    return FillTape(
        quotes=pd.DataFrame(quote, columns=list(QUOTE_COLUMNS), index=fill_clock(index)),
        rolled=rolled,
        close_stress_bp=close_stress,
        open_stress_bp=open_stress,
        deferred_rolls=tuple(deferrals),
        missed_fills=tuple(missed),
    )


def select_marks_and_fills(
    root: str, rows: pd.DataFrame, rolls: pd.DataFrame
) -> tuple[FillTape, Record]:
    """Select front marks and exact fills without using prices to choose eligible bar times."""
    start = pd.Timestamp(TN_START if root == "TN" else START, tz="UTC")
    dates = pd.to_datetime(rows["session_date"], utc=True)
    ts = rows["ts"]
    if str(ts.dt.tz) != "UTC" or (dates >= pd.Timestamp(HOLDOUT_START, tz="UTC")).any():
        raise ValueError(f"{root}: invalid timestamp or outside registered data dates")
    if ts.isna().any() or dates.isna().any() or not ts.is_monotonic_increasing:
        raise ValueError(f"{root}: missing dates or out-of-order bar timestamps")
    local = ts.dt.tz_convert(NEW_YORK)
    minute = local.dt.hour * 60 + local.dt.minute
    active_rows = dates.ge(start)
    cut = active_rows & minute.between(840, 900)
    minutes = rows.loc[cut, [*KEYS, "ts", *PRICES]].assign(
        session_date=dates.loc[cut], minute=minute.loc[cut]
    )
    if minutes.duplicated([*KEYS, "ts"]).any():
        raise ValueError(f"{root}: duplicate minute within a dated contract")
    starts = minutes["ts"].dt
    if (starts.second.ne(0) | starts.microsecond.ne(0) | starts.nanosecond.ne(0)).any():
        raise ValueError(f"{root}: a selected minute does not start on the minute")
    ny_date = starts.tz_convert(NEW_YORK).dt.tz_localize(None).dt.normalize().dt.tz_localize("UTC")
    if ny_date.ne(minutes["session_date"]).any():
        raise ValueError(f"{root}: selected bar time disagrees with its New York session date")

    marks = (
        minutes.loc[minutes["minute"].lt(900)]
        .sort_values("ts")
        .drop_duplicates(list(KEYS), keep="last")
        .set_index(list(KEYS))
    )
    calendar = rolls.loc[rolls.index >= start]
    front_keys = pd.MultiIndex.from_arrays(
        [calendar.index, calendar["front_id"], calendar["front_symbol"]], names=list(KEYS)
    )
    front_marks = marks["minute"].reindex(front_keys).to_numpy(dtype=float)
    has_mark = np.isfinite(front_marks)
    if not has_mark.any() or calendar[["front_id", "front_symbol"]].isna().any().any():
        raise ValueError(f"{root}: the dated front calendar is missing required information")
    calendar_days = cast("pd.DatetimeIndex", calendar.index)
    raw_days = pd.DatetimeIndex(dates.loc[active_rows].unique()).sort_values()
    audit: Record = {
        "calendar_sessions": len(calendar),
        "raw_rows": len(rows),
        "prelaunch_bar_rows_excluded": int((~active_rows).sum()),
        "prelaunch_calendar_sessions_excluded": len(rolls) - len(calendar),
        "raw_sessions_without_front": day_strings(raw_days.difference(calendar_days)),
        "calendar_sessions_without_bars": day_strings(calendar_days.difference(raw_days)),
        "calendar_dates_without_mark": day_strings(calendar_days[~has_mark]),
        "fallback_mark_dates": day_strings(calendar_days[front_marks < 899]),
        "marked_sessions": int(has_mark.sum()),
    }
    selected = calendar.loc[has_mark]
    validate_incoming_marks(selected, marks, root)
    terms = spec(root)
    tape = build_fill_tape(selected, marks, dated_fills(minutes, terms, DURATION[root]))
    marked_days = pd.DatetimeIndex(tape.quotes.index).normalize()
    mark_ticks = (
        tape.quotes[["mark", "next_mark"]].to_numpy(dtype=float)
        / outright_tick_points(marked_days, terms)[:, None]
    )
    if not np.allclose(mark_ticks, np.rint(mark_ticks), atol=1e-8, rtol=0):
        raise ValueError(f"{root}: a selected outright mark is off its dated tick grid")
    audit["scheduled_rolls"] = int(selected[["front_id", "front_symbol"]]
                                    .ne(selected[["front_id", "front_symbol"]].shift(-1))
                                    .any(axis=1).iloc[:-1].sum())  # fmt: skip
    audit["executed_rolls"] = int(tape.rolled.sum())
    audit["deferred_roll_dates"] = list(tape.deferred_rolls)
    audit["marked_dates_without_exact_nonroll_fill"] = list(tape.missed_fills)
    audit["tick_grid"] = audit_ticks(rows.loc[active_rows], dates.loc[active_rows], terms)
    audit["roll_volume_at_decision"] = roll_volume_check(selected, rows, dates)
    return tape, audit


def validate_incoming_marks(calendar: pd.DataFrame, marks: pd.DataFrame, root: str) -> None:
    """Verify a same-contract return bridge exists before every change of front."""
    front = calendar[["front_id", "front_symbol"]]
    following = front.shift(-1)
    arrivals = following.loc[front.ne(following).any(axis=1)].iloc[:-1]
    keys = pd.MultiIndex.from_arrays(
        [arrivals.index, arrivals["front_id"], arrivals["front_symbol"]], names=list(KEYS)
    )
    if marks["close"].reindex(keys).isna().any():
        raise ValueError(f"{root}: missing mark on an incoming roll leg")


def roll_volume_check(calendar: pd.DataFrame, rows: pd.DataFrame, dates: pd.Series) -> Record:
    """Compare the two roll legs' volume already visible by 15:00 on scheduled roll dates."""
    front = calendar[["front_id", "front_symbol"]]
    next_front = front.shift(-1)
    switches = front.ne(next_front).any(axis=1).iloc[:-1]
    roll_days = cast("pd.DatetimeIndex", switches.index[switches])
    mark_clock = pd.Series(fill_clock(roll_days) - pd.Timedelta(minutes=1), index=roll_days)
    relevant = dates.isin(roll_days)
    early = rows.loc[relevant, "ts"].lt(dates.loc[relevant].map(mark_clock))
    pick = early.index[early]
    volume = (
        rows.loc[pick, [*KEYS, "volume"]].assign(session_date=dates.loc[pick])
        .groupby(list(KEYS))["volume"].sum()
    )  # fmt: skip
    keys = [
        pd.MultiIndex.from_arrays(
            [roll_days, series.loc[roll_days, "front_id"], series.loc[roll_days, "front_symbol"]],
            names=list(KEYS),
        )
        for series in (front, next_front)
    ]
    old, new = (volume.reindex(key, fill_value=0).to_numpy() for key in keys)
    return {
        "roll_dates_checked": len(roll_days),
        "incoming_did_not_lead_by_decision_dates": day_strings(roll_days[new <= old]),
    }


def load_market(root: str, all_rolls: pd.DataFrame, row_count: int) -> Market:
    """Load the authorized root and assert its pre-holdout roll calendar and extract size."""
    raw = trend1.bars_1m(root)
    if len(raw) != row_count:
        raise ValueError(f"{root}: row count does not match the frozen extract manifest")
    rolls = all_rolls.loc[all_rolls["root"].eq(root)].assign(
        session_date=lambda frame: pd.to_datetime(frame["session_date"], utc=True)
    ).set_index("session_date").sort_index()  # fmt: skip
    index = cast("pd.DatetimeIndex", rolls.index)
    if not index.is_unique or (index >= pd.Timestamp(HOLDOUT_START, tz="UTC")).any():
        raise ValueError(f"{root}: repeated or out-of-window roll session")
    tape, audit = select_marks_and_fills(root, raw, rolls)
    retained = index[index >= pd.Timestamp(TN_START if root == "TN" else START, tz="UTC")]
    return Market(root=root, tape=tape, all_calendar_dates=retained, audit=audit)


def mark_features(quotes: pd.DataFrame, duration: float) -> pd.DataFrame:
    """Build mark returns (yield bp, long price positive) and causal, uncapped EWMACs."""
    mark_bp = (quotes["mark"] / quotes["next_mark"].shift() - 1.0) * (1e4 / duration)
    trend_bp = mark_bp.fillna(0.0).cumsum()
    ewma_bp = mark_bp.ewm(span=36, adjust=False).std(bias=False)
    floor_bp = 0.5 * ewma_bp.rolling(252, min_periods=1).median()
    sigma_bp = ewma_bp.clip(lower=floor_bp).where(lambda s: s.gt(0))
    raw = {
        name: (trend_bp.ewm(span=fast, adjust=False).mean()
               - trend_bp.ewm(span=slow, adjust=False).mean()) / sigma_bp
        for name, (fast, slow) in zip(SPEED_NAMES, SPEEDS, strict=True)
    }  # fmt: skip
    return pd.DataFrame({"mark_bp": mark_bp, "trend_bp": trend_bp, "sigma_bp": sigma_bp, **raw})


def fit_calibration(features: pd.DataFrame) -> Calibration:
    """Fit inverse mean absolute raw forecast and median sigma on development only."""
    dev = features.loc[window_mask(cast("pd.DatetimeIndex", features.index), "development")]
    levels = dev[list(SPEED_NAMES)].abs().mean().to_numpy(dtype=float)
    median = float(dev["sigma_bp"].median())
    if not np.isfinite(levels).all() or (levels <= 0).any() or not median > 0:
        raise ValueError("Development has insufficient nonzero forecasts for calibration")
    return Calibration(k_fs=tuple((1.0 / levels).tolist()), sigma_ref_bp=median)


def fit_panels(features: Mapping[str, pd.DataFrame]) -> tuple[dict[str, Calibration], float, int]:
    """Fit five roots in development and transfer ZN constants to TN by overlap sigma ratio."""
    fitted = {root: fit_calibration(frame) for root, frame in features.items() if root != "TN"}
    sigma = pd.concat(
        [features["TN"]["sigma_bp"], features["ZN"]["sigma_bp"]], axis=1, join="inner"
    )
    overlap = sigma.loc[window_mask(cast("pd.DatetimeIndex", sigma.index), "development")].dropna()
    medians = overlap.median().to_numpy(dtype=float)
    if not np.isfinite(medians).all() or (medians <= 0).any():
        raise ValueError("TN scaling needs positive paired development volatility")
    ratio = float(medians[0] / medians[1])
    zn = fitted["ZN"]
    fitted["TN"] = Calibration(
        k_fs=tuple(k * ratio for k in zn.k_fs), sigma_ref_bp=zn.sigma_ref_bp * ratio
    )
    return fitted, ratio, len(overlap)


def blend_forecasts(features: pd.DataFrame, calibration: Calibration) -> tuple[Floats, Floats]:
    """Return capped H1 and four capped speed forecasts in risk units."""
    raw = features[list(SPEED_NAMES)].to_numpy(dtype=float)
    speeds = np.clip(raw * np.asarray(calibration.k_fs), -2.0, 2.0)
    return np.clip(1.2 * speeds.mean(axis=1), -2.0, 2.0), speeds


def risk_targets(
    forecast: Floats,
    sigma_bp: Floats,
    calibration: Calibration,
    *,
    force: Bools | None = None,
) -> Targets:
    """Convert a same-session forecast into capped 3k-unit targets after the warm-up."""
    requested = np.clip(forecast * calibration.sigma_ref_bp / sigma_bp, -3.0, 3.0)
    requested[:WARMUP] = 0.0
    unconditional = np.zeros(len(requested), dtype=bool) if force is None else force
    return Targets(forecast=forecast, units=requested, force=unconditional)


def confirm_targets(target: Targets) -> Targets:
    """Permit a target update only after five consecutive nonzero forecasts of the same sign."""
    sign = pd.Series(np.sign(target.forecast))
    five = sign.rolling(5).sum().abs().eq(5).to_numpy(dtype=bool)
    return Targets(forecast=target.forecast, units=np.where(five, target.units, np.nan),
                   force=target.force)  # fmt: skip


def donchian_targets(trend_bp: pd.Series, entry: int, exit_: int) -> Targets:
    """Use prior closing trend levels for one-unit, symmetric Donchian entry and exit."""
    previous = trend_bp.shift()
    entry_up = trend_bp.gt(previous.rolling(entry).max()).to_numpy(dtype=bool)
    entry_down = trend_bp.lt(previous.rolling(entry).min()).to_numpy(dtype=bool)
    exit_long = trend_bp.lt(previous.rolling(exit_).min()).to_numpy(dtype=bool)
    exit_short = trend_bp.gt(previous.rolling(exit_).max()).to_numpy(dtype=bool)
    units = np.zeros(len(trend_bp))
    current = 0.0
    for i in range(WARMUP, len(units)):
        if entry_up[i]:
            current = 1.0
        elif entry_down[i]:
            current = -1.0
        elif (current > 0 and exit_long[i]) or (current < 0 and exit_short[i]):
            current = 0.0
        units[i] = current
    return Targets(forecast=units, units=units, force=np.ones(len(units), dtype=bool))


def registered_targets(
    root: str, features: pd.DataFrame, calibration: Calibration
) -> dict[str, Targets]:
    """Build the registered per-root target arrays on the marked-session timeline."""
    blend, speeds = blend_forecasts(features, calibration)
    sigma = features["sigma_bp"].to_numpy(dtype=float)
    base = risk_targets(blend, sigma, calibration)
    match root:
        case "TN":
            return {"TREND-1/S1/tn": base}
        case "ZN":
            speed_targets = {
                f"TREND-1/S2/{name}": risk_targets(speeds[:, i], sigma, calibration)
                for i, name in enumerate(SPEED_NAMES)
            }
            return {
                H1: base,
                **speed_targets,
                "TREND-1/S3/donchian20_10": donchian_targets(features["trend_bp"], 20, 10),
                "TREND-1/S3/donchian55_20": donchian_targets(features["trend_bp"], 55, 20),
                "TREND-1/S4/longonly": risk_targets(
                    np.maximum(blend, 0), sigma, calibration, force=blend <= 0
                ),
                "TREND-1/S6/confirm5": confirm_targets(base),
            }
        case _:
            return {f"TREND-1/S5/{root.lower()}": base}


def fill_available(quotes: pd.DataFrame) -> Bools:
    """Return dates where all necessary legs have an exact fill."""
    return np.isfinite(quotes[["held_fill", "desired_fill"]].to_numpy(dtype=float)).all(axis=1)


def apply_buffer(target: Targets, can_trade: Bools, initial: float = 0.0) -> Floats:
    """Apply the strict half-unit buffer to the actually executed inventory."""
    weights = np.empty(len(can_trade))
    current = initial
    for i, (allowed, goal, force) in enumerate(
        zip(can_trade, target.units, target.force, strict=True)
    ):
        if allowed and math.isfinite(goal) and (force or abs(goal - current) > 0.5):
            current = goal
        weights[i] = current
    return weights


def fill_returns_bp(tape: FillTape, duration: float) -> Floats:
    """Book each fill return in the held contract, bridging missed valuation dates."""
    old = tape.quotes["held_fill"].to_numpy(dtype=float)
    new = tape.quotes["desired_fill"].to_numpy(dtype=float)
    anchor = pd.Series(np.where(tape.rolled, new, old)).ffill().shift().to_numpy(dtype=float)
    result = np.zeros(len(old))
    exists = np.isfinite(old) & np.isfinite(anchor)
    result[exists] = (old[exists] / anchor[exists] - 1.0) * (1e4 / duration)
    return result


def trade_ledger(
    market: Market, target: Targets, order_bp: float, *, initial: float = 0.0
) -> pd.DataFrame:
    """Return daily P&L in yield bp per USD 3k DV01 unit with exact-clock orders and rolls."""
    tape = market.tape
    w = apply_buffer(target, fill_available(tape.quotes), initial)
    held = np.r_[initial, w[:-1]]
    delta = w - held
    # On a roll, close the old inventory and open the new target as two orders. Net same-side
    # resizing into the leg order, including when a resize crosses zero.
    traded = np.where(tape.rolled, np.abs(held) + np.abs(w), np.abs(delta))
    stress_bp = np.where(
        tape.rolled,
        np.abs(held) * tape.close_stress_bp + np.abs(w) * tape.open_stress_bp,
        np.abs(delta) * tape.close_stress_bp,
    )
    ret_bp = fill_returns_bp(tape, DURATION[market.root])
    gross_bp = held * ret_bp
    net_bp = gross_bp - order_bp * traded
    if not np.isfinite(net_bp).all() or not np.isfinite(stress_bp).all():
        raise ValueError("Non-finite P&L in the execution ledger")
    return pd.DataFrame(
        {
            "forecast": target.forecast,
            "position_units": w,
            "held_units": held,
            "traded_units": traded,
            "return_bp": ret_bp,
            "gross_bp": gross_bp,
            "net_bp": net_bp,
            "stress_net_bp": gross_bp - stress_bp,
        },
        index=tape.quotes.index,
    )


def delay_target(target: Targets) -> Targets:
    """Delay the frozen target and its order instruction by one C1-marked session."""
    return Targets(
        forecast=np.r_[np.nan, target.forecast[:-1]],
        units=np.r_[np.nan, target.units[:-1]],
        force=np.r_[False, target.force[:-1]],
    )


def assert_market_causal(market: Market, calibration: Calibration) -> Record:
    """Perturb every price input after each calendar session's fill with scaling frozen."""
    duration = DURATION[market.root]

    def decisions(tape: pd.DataFrame) -> pd.DataFrame:
        features = mark_features(tape, duration)
        can_trade = fill_available(tape)
        targets = registered_targets(market.root, features, calibration)
        return pd.DataFrame(
            {key: series for name, target in targets.items() for key, series in (
                (f"{name}/forecast", target.forecast),
                (f"{name}/position", apply_buffer(target, can_trade)),
            )},
            index=tape.index,
        )  # fmt: skip

    quotes = market.quotes
    assert_causal(decisions, quotes, cut_points=5)
    baseline = decisions(quotes).to_numpy(dtype=float)
    prices = quotes.to_numpy(dtype=float)
    rng = np.random.default_rng(3107)
    future = prices * rng.uniform(1.3, 3.7, size=prices.shape) + 0.125
    fill_index = cast("pd.DatetimeIndex", quotes.index)
    cutoffs = fill_index.searchsorted(fill_clock(market.all_calendar_dates), side="right")
    # Session dates without eligible marks can share the same cutoff in the input tape.
    stops = np.unique(cutoffs)
    for stop in stops:
        if stop == 0 or stop == len(quotes):
            continue
        disrupted = np.concatenate((prices[:stop], future[stop:]), axis=0)
        replay = decisions(pd.DataFrame(disrupted, index=quotes.index, columns=quotes.columns))
        if not np.array_equal(baseline[:stop], replay.iloc[:stop].to_numpy(), equal_nan=True):
            raise AssertionError(f"{market.root}: decision changed as of {quotes.index[stop - 1]}")
    counts_after = np.r_[np.isfinite(prices).sum(axis=1)[::-1].cumsum()[::-1], 0]
    return {
        "status": "passed",
        "calendar_cutoffs": len(cutoffs),
        "distinct_nonempty_prefix_and_suffix_checks": int(((stops > 0) &
                                                          (stops < len(quotes))).sum()),
        "candidate_forecasts_and_positions_checked": baseline.shape[1] // 2,
        "usable_future_price_cells_corrupted": int(counts_after[stops[(stops > 0)]].sum()),
        "library_assert_causal_cutoffs": 5,
    }  # fmt: skip


def isolated(series: pd.Series, use: Bools) -> tuple[Floats, Floats]:
    """Return selected values and date-aligned mean scores with gaps left in place."""
    values = series.to_numpy(dtype=float)
    subset = values[use]
    scores = np.zeros(len(values))
    if len(subset):
        scores[use] = subset - subset.mean()
    return subset, scores


def masked_nw_t(series: pd.Series, use: Bools, lag: int) -> float:
    """Compute a Bartlett NW t for a subset, measuring lags on the original session grid."""
    values, errors = isolated(series, use)
    if len(values) < 3:
        return math.nan
    if use.all():
        return nw_t(values, lag)
    # The scores on excluded dates are zero; the HAC sum is divided by n_selected squared.
    long_run_sum = float(errors @ errors) + sum(
        2 * (1 - k / (lag + 1)) * float(errors[k:] @ errors[:-k]) for k in range(1, lag + 1)
    )
    return float(values.sum() / math.sqrt(long_run_sum)) if long_run_sum > 0 else math.nan


def pnl_stats(series: pd.Series, use: Bools | None = None) -> Record:
    """Summarize additive per-session yield bp at the decision size."""
    keep = np.ones(len(series), dtype=bool) if use is None else use
    values = series.to_numpy(dtype=float)[keep]
    if not len(values):
        return {"n_obs": 0}
    bp = float(values.mean())
    sd = float(values.std(ddof=1)) if len(values) > 1 else math.nan
    return {
        "n_obs": len(values),
        "mean_bp_per_day": bp,
        "mean_usd_per_day": bp * DV01_USD,
        "total_bp": float(values.sum()),
        "total_usd": float(values.sum()) * DV01_USD,
        "sd_bp_per_day": sd,
        "nw_t_lag10": masked_nw_t(series, keep, 10),
        "nw_t_lag20": masked_nw_t(series, keep, 20),
        "sharpe_annual": math.sqrt(SESSIONS_PER_YEAR) * bp / sd if sd > 0 else math.nan,
    }


def window_rows(frame: pd.DataFrame, sample: str) -> pd.DataFrame:
    """Split an already continuous strategy replay by P&L booking session."""
    return frame.loc[window_mask(cast("pd.DatetimeIndex", frame.index), sample)]


def signed_share(part: float, total: float) -> float | None:
    """Express a share of a positive overall gain, allowing offsets to produce shares above one."""
    return part / total if total > 0 else None


def ledger_summary(frame: pd.DataFrame) -> Record:
    """Report risk, inventory, turnover, gross, net, and stress over a fixed window."""
    net = frame["net_bp"].to_numpy(dtype=float)
    gross = float(frame["gross_bp"].sum())
    paid = float((frame["gross_bp"] - frame["net_bp"]).sum())
    growth = np.r_[0.0, net.cumsum()]
    drawdown = growth - np.maximum.accumulate(growth)
    holds = frame["net_bp"].rolling(20).sum().dropna()
    pos = frame["position_units"]
    return {
        "first_session": day_strings(cast("pd.DatetimeIndex", frame.index[:1]))[0],
        "last_session": day_strings(cast("pd.DatetimeIndex", frame.index[-1:]))[0],
        "n_obs": len(frame),
        "desk_net": pnl_stats(frame["net_bp"]),
        "gross": pnl_stats(frame["gross_bp"]),
        "stress_net": pnl_stats(frame["stress_net_bp"]),
        "long_share": float(pos.gt(0).mean()),
        "short_share": float(pos.lt(0).mean()),
        "flat_share": float(pos.eq(0).mean()),
        "mean_abs_position_units": float(pos.abs().mean()),
        "turnover_units_per_year": float(frame["traded_units"].mean()) * SESSIONS_PER_YEAR,
        "max_drawdown_bp": float(drawdown.min()),
        "max_drawdown_usd": float(drawdown.min()) * DV01_USD,
        "worst_rolling_20_bp": float(holds.min()) if len(holds) else None,
        "hit_rate_rolling_20": float(holds.gt(0).mean()) if len(holds) else None,
        "n_rolling_20": len(holds),
        "cost_share_of_positive_gross": signed_share(paid, gross),
        "gross_cost_ratio": gross / paid if paid > 0 else None,
    }


def by_year(frame: pd.DataFrame) -> Record:
    """Tabulate each calendar year's gross, desk net and stressed net by session."""
    idx = cast("pd.DatetimeIndex", frame.index)
    return {
        str(year): {
            "gross": pnl_stats(group["gross_bp"]),
            "desk_net": pnl_stats(group["net_bp"]),
            "stress_net": pnl_stats(group["stress_net_bp"]),
        }
        for year, group in frame.groupby(idx.year)
    }


def by_direction(frame: pd.DataFrame) -> Record:
    """Attribute the day's gross and costs to the inventory entering its fill interval."""
    held = frame["held_units"].to_numpy(dtype=float)
    return {
        label: {
            "gross": pnl_stats(frame["gross_bp"], mask),
            "desk_net": pnl_stats(frame["net_bp"], mask),
            "stress_net": pnl_stats(frame["stress_net_bp"], mask),
        }
        for label, mask in (("long", held > 0), ("short", held < 0), ("flat", held == 0))
    }


def concentration(frame: pd.DataFrame) -> Record:
    """Measure daily, calendar-month, holding-episode and annual P&L concentration."""
    index = cast("pd.DatetimeIndex", frame.index)
    net = frame["net_bp"]
    vals = net.to_numpy(dtype=float)
    total = float(vals.sum())
    sign = np.sign(frame["held_units"].to_numpy(dtype=float))
    episode = np.r_[0, (sign[1:] != sign[:-1]).cumsum()]
    active = sign != 0
    episode_pnl = (
        net.loc[active].groupby(episode[active]).sum().sort_values(ascending=False, kind="stable")
    )
    best_months = net.groupby(index.strftime("%Y-%m")).sum()
    highest_days = np.argsort(-vals, kind="stable")
    best_day = int(highest_days[0])
    trim_day = np.ones(len(frame), dtype=bool)
    drop_days = math.ceil(0.01 * len(frame))
    trim_day[highest_days[:drop_days]] = False
    drop_episodes = math.ceil(0.01 * len(episode_pnl))
    trim_episode = ~np.isin(episode, episode_pnl.index[:drop_episodes])
    years = index.year.to_numpy(dtype=int)
    return {
        "best_day": {"date": day_strings(index[[best_day]])[0], "net_bp": float(vals[best_day]),
                     "share_of_positive_net": signed_share(float(vals[best_day]), total)},
        "best_month": {"month": str(best_months.idxmax()), "net_bp": float(best_months.max()),
                       "share_of_positive_net": signed_share(float(best_months.max()), total)},
        "best_event": best_episode(index, episode_pnl, episode, sign, total),
        "positive_pnl_episodes": int(episode_pnl.gt(0).sum()),
        "active_episodes": len(episode_pnl),
        "without_top_1pct_sessions": {"days_removed": drop_days, **pnl_stats(net, trim_day)},
        "without_top_1pct_episodes": {"episodes_removed": drop_episodes,
                                     **pnl_stats(net, trim_episode)},
        "leave_one_year_out": {
            str(year): pnl_stats(net, years != year) for year in np.unique(years).tolist()
        },
    }  # fmt: skip


def best_episode(
    index: pd.DatetimeIndex,
    pnl: pd.Series,
    episode: npt.NDArray[np.int64],
    sign: Floats,
    total: float,
) -> Record | None:
    """Describe the most profitable contiguous nonzero held-side interval in the window."""
    if pnl.empty:
        return None
    which = np.flatnonzero(episode == pnl.index[0])
    dates = day_strings(index[which[[0, -1]]])
    value = float(pnl.iloc[0])
    return {
        "first_session": dates[0],
        "last_session": dates[1],
        "side": "long" if sign[which[0]] > 0 else "short",
        "net_bp": value,
        "share_of_positive_net": signed_share(value, total),
    }


def regression(y: Floats, predictors: Floats, names: Sequence[str]) -> tuple[Record, Floats]:
    """Fit OLS with Bartlett NW t statistics at lags 10 and 20 and report coefficients."""
    matrix = np.column_stack((np.ones(len(y)), predictors))
    coefficients, _, rank, _ = np.linalg.lstsq(matrix, y, rcond=None)
    if rank != len(coefficients):
        raise ValueError("Exposure regression does not have full column rank")
    scores = matrix * (y - matrix @ coefficients)[:, None]
    bread = np.linalg.inv(matrix.T @ matrix)
    t_stats = [hac_coefficients(scores, bread, coefficients, lag) for lag in (10, 20)]
    return {
        "n_obs": len(y),
        "terms": {
            name: {
                "value": float(coefficients[i]),
                "nw_t_lag10": float(t_stats[0][i]),
                "nw_t_lag20": float(t_stats[1][i]),
            }
            for i, name in enumerate(("alpha_bp_per_day", *names))
        },
    }, coefficients


def hac_coefficients(scores: Floats, bread: Floats, coefficients: Floats, lag: int) -> Floats:
    """Return the regression coefficient t vector with Bartlett weights and no df correction."""
    meat = scores.T @ scores
    for k in range(1, min(lag, len(scores) - 1) + 1):
        cov = scores[k:].T @ scores[:-k]
        meat += (1 - k / (lag + 1)) * (cov + cov.T)
    se = np.sqrt(np.maximum(0.0, np.diag(bread @ meat @ bread)))
    return np.divide(coefficients, se, out=np.full_like(coefficients, np.nan), where=se > 0)


def aligned_returns(weights_by_root: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Align six return streams onto the common C1 calendar, leaving gaps in the core sleeves."""
    return pd.concat(
        {root: weights_by_root[root]["return_bp"] for root in ROOTS}, axis=1, join="inner"
    ).sort_index()


def equal_risk_ledger(
    root_ledgers: Mapping[str, pd.DataFrame], calibrations: Mapping[str, Calibration]
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Average six sleeves after all launch, carrying individual holdings across missed marks."""
    starts, ends = zip(*[(f.index[0], f.index[-1]) for f in root_ledgers.values()], strict=True)
    start, end = max(starts), min(ends)
    dates = pd.DatetimeIndex(
        sorted(
            {day for ledger in root_ledgers.values() for day in ledger.index if start <= day <= end}
        )
    )
    inverse = {root: 1.0 / calibrations[root].sigma_ref_bp for root in ROOTS}
    weights = {root: inverse[root] / sum(inverse.values()) for root in ROOTS}
    cols = ["position_units", "held_units", "traded_units", "gross_bp", "net_bp", "stress_net_bp"]
    basket = pd.DataFrame(0.0, index=dates, columns=cols)
    for root in ROOTS:
        leg = root_ledgers[root]
        pos = leg["position_units"].reindex(dates, method="ffill")
        aligned = leg[cols].reindex(dates)
        aligned = aligned.assign(position_units=pos, held_units=aligned["held_units"].fillna(pos))
        aligned = aligned.fillna(0.0)
        basket = basket + aligned * weights[root]
    return basket, weights


def rolling_slope(returns: pd.DataFrame) -> pd.Series:
    """Project onto a past-252-session covariance PCA2, signed long-end minus short-end."""
    vals = returns[list(ROOTS)].to_numpy(dtype=float)
    slope = np.full(len(vals), np.nan)
    orientation = np.array([-1.0, -0.5, 0.0, 0.0, 0.5, 1.0])
    for i in range(SESSIONS_PER_YEAR, len(vals)):
        _, eigvecs = np.linalg.eigh(np.cov(vals[i - SESSIONS_PER_YEAR : i], rowvar=False))
        vector = eigvecs[:, -2]
        vector = vector * (1.0 if vector @ orientation >= 0 else -1.0)
        slope[i] = vals[i] @ vector
    return pd.Series(slope, index=returns.index)


def basket_exposure(basket: pd.DataFrame, root_ledgers: Mapping[str, pd.DataFrame]) -> Record:
    """Estimate ZN level and causal PCA2 slope exposure in each basket evaluation window."""
    rates = aligned_returns(root_ledgers)
    assert_causal(rolling_slope, rates, cut_points=5)
    factors = rates.assign(slope_bp=rolling_slope(rates))
    out: Record = {}
    for sample in WINDOWS:
        panel = window_rows(factors.assign(net_bp=basket["net_bp"]), sample)
        qualified = panel.dropna(subset=["slope_bp"])
        y = qualified["net_bp"].to_numpy(dtype=float)
        risk = qualified[["ZN", "slope_bp"]].to_numpy(dtype=float)
        both, _ = regression(y, risk, ("zn_level_beta", "causal_pca2_beta"))
        level, level_coefficients = regression(y, risk[:, :1], ("zn_level_beta",))
        hedged = pd.Series(y - risk[:, 0] * level_coefficients[1], index=qualified.index)
        out[sample] = {
            "shared_sessions": len(panel),
            "basket_sessions_without_all_root_marks": len(window_rows(basket, sample)) - len(panel),
            "pca_warmup_sessions_excluded": len(panel) - len(qualified),
            "level_and_slope": both,
            "level_only": level,
            "level_residual_preserving_intercept": pnl_stats(hedged),
        }
    return out


def secondary_family(
    ledgers: Mapping[str, pd.DataFrame],
) -> Record:
    """Bonferroni within the multi-variant groups, then Holm across six development tests."""
    rows: dict[str, Record] = {}
    p_values: dict[str, float] = {}
    for group in range(1, 7):
        family = f"S{group}"
        candidates = {name: window_rows(ledger, "development") for name, ledger in ledgers.items()
                      if name.split("/")[1] == family}  # fmt: skip
        raw: dict[str, float] = {}
        for name, frame in candidates.items():
            t = nw_t(frame["net_bp"].to_numpy(dtype=float), 10)
            raw[name] = 0.5 * math.erfc(t / math.sqrt(2)) if math.isfinite(t) else 1.0
        p_values[family] = min(1.0, len(raw) * min(raw.values()))
        rows[family] = {"candidate_p_one_sided": dict(raw), "family_p_raw": p_values[family]}
    for name, p in holm(p_values).items():
        rows[name]["family_p_holm"] = p
        rows[name]["reject_family_at_0_05"] = p <= 0.05
    return dict(rows)


def holm(values: Mapping[str, float]) -> dict[str, float]:
    """Return step-down Holm-adjusted p values, enforcing monotonicity in sorted order."""
    adjusted: dict[str, float] = {}
    running = 0.0
    for i, (name, p) in enumerate(sorted(values.items(), key=lambda pair: pair[1])):
        running = max(running, min(1.0, (len(values) - i) * p))
        adjusted[name] = running
    return adjusted


@dataclass(frozen=True, slots=True, kw_only=True)
class Impulse:
    """Signed 121-session mark-return path and pointwise uncertainty around forecast flips."""

    events: tuple[str, ...]
    cross_up_count: int
    mean_bp: Floats
    lo_bp: Floats
    hi_bp: Floats
    unsigned_mean_bp: Floats

    def json_record(self) -> Record:
        """Serialize the mean path, both bands and eligible dates without price levels."""
        return {
            "n_events": len(self.events),
            "event_dates": list(self.events),
            "negative_to_positive": self.cross_up_count,
            "positive_to_negative": len(self.events) - self.cross_up_count,
            "signed_mean_bp": self.mean_bp.tolist(),
            "unsigned_mean_bp": self.unsigned_mean_bp.tolist(),
            "pointwise_95_lo_bp": self.lo_bp.tolist(),
            "pointwise_95_hi_bp": self.hi_bp.tolist(),
        }


def impulse_response(
    frame: pd.DataFrame, sample: str, years: tuple[int, int], rng_seed: int
) -> Impulse:
    """Use complete +/-60-session paths and a stationary bootstrap on each window's clock."""
    active = window_rows(frame, sample)
    index = cast("pd.DatetimeIndex", active.index)
    signal = np.sign(active["forecast"].to_numpy(dtype=float))
    offsets = np.arange(-60, 61)
    loc = np.arange(len(active))
    year = index.year.to_numpy(dtype=int)
    change = signal * np.r_[np.nan, signal[:-1]] < 0
    event = loc[change & active["warmed"].to_numpy(dtype=bool) & (loc >= 60)
                & (loc + 60 < len(active)) & (year >= years[0]) & (year <= years[1])]  # fmt: skip
    level = active["trend_bp"].to_numpy(dtype=float)
    raw_paths = level[event[:, None] + offsets] - level[event, None]
    signed = raw_paths * signal[event, None]
    missing_band = np.full(len(offsets), np.nan)
    lower, upper = missing_band, missing_band
    if len(event) >= 2:
        draws = stationary_bootstrap(len(active), draws=2000, mean_block=120, seed=rng_seed)
        counts = np.stack([np.bincount(a, minlength=len(active))[event] for a in draws])
        total = counts.sum(axis=1)
        simulated = (counts[total > 0] @ signed) / total[total > 0, None]
        lower, upper = np.quantile(simulated, [0.025, 0.975], axis=0)
    return Impulse(
        events=tuple(day_strings(index[event])),
        cross_up_count=int((signal[event] > 0).sum()),
        mean_bp=signed.mean(axis=0) if len(event) else missing_band,
        lo_bp=lower,
        hi_bp=upper,
        unsigned_mean_bp=raw_paths.mean(axis=0) if len(event) else missing_band,
    )


def impulse_paths(h1: pd.DataFrame, features: pd.DataFrame) -> dict[str, Impulse]:
    """Return whole-window and regime-centered H1 sign-change paths."""
    inp = h1.assign(trend_bp=features["trend_bp"], warmed=np.arange(len(h1)) >= WARMUP)
    groups = {
        "development": ("development", (2010, 2018)),
        "validation": ("validation", (2019, 2022)),
        **{name: ("development" if bounds[1] <= 2018 else "validation", bounds)
           for name, bounds in REGIMES.items()},
    }  # fmt: skip
    return {
        name: impulse_response(inp, sample, bounds, 21712 + i)
        for i, (name, (sample, bounds)) in enumerate(groups.items())
    }


def h1_diagnostics(h1: pd.DataFrame, benchmark: pd.DataFrame, delayed: pd.DataFrame) -> Record:
    """Report concentration, window-specific benchmark alpha, regimes and delayed execution."""
    out: Record = {}
    for sample in WINDOWS:
        frame = window_rows(h1, sample)
        x = benchmark.loc[frame.index, "net_bp"].to_numpy(dtype=float)
        y = frame["net_bp"].to_numpy(dtype=float)
        fit, coeff = regression(y, x[:, None], ("always_long_beta",))
        adjusted = pd.Series(y - x * coeff[1], index=frame.index)
        lagged = window_rows(delayed, sample)
        out[sample] = {
            "alpha_vs_always_long": fit,
            "level_residual_preserving_intercept": pnl_stats(adjusted),
            "concentration": concentration(frame),
            "one_marked_session_later": ledger_summary(lagged),
            "one_session_later_change_in_mean_bp": float(
                (lagged["net_bp"] - frame["net_bp"]).mean()
            ),
        }
    regimes: Record = {}
    years = cast("pd.DatetimeIndex", h1.index).year.to_numpy(dtype=int)
    for regime, (start, end) in REGIMES.items():
        use = (years >= start) & (years <= end)
        regimes[regime] = {
            "h1": ledger_summary(h1.loc[use]),
            "always_long": ledger_summary(benchmark.loc[use]),
        }
    out["regimes"] = regimes
    return out


def kill_criteria(h1: pd.DataFrame, benchmark: pd.DataFrame) -> tuple[Record, str]:
    """Evaluate section 7 at the desk cost. Pool windows only for criterion 4."""
    dev, val = (window_rows(h1, sample) for sample in WINDOWS)
    dev_net = dev["net_bp"].to_numpy(dtype=float)
    dev_mean, val_mean = float(dev_net.mean()), float(val["net_bp"].mean())
    dev_t = nw_t(dev_net, 10)
    bench_net = benchmark.loc[dev.index, "net_bp"].to_numpy(dtype=float)
    _, coeff = regression(dev_net, bench_net[:, None], ("always_long_beta",))
    alpha = float(coeff[0])
    pre_2022 = cast("pd.DatetimeIndex", val.index).year < 2022
    val_without_2022 = float(val.loc[pre_2022, "net_bp"].mean())
    years = cast("pd.DatetimeIndex", h1.index).year
    totals = h1["net_bp"].groupby(years).sum()
    highest = float(totals.max())
    pooled = float(totals.sum())
    share = signed_share(highest, pooled)
    pass_1 = dev_mean > 0 and dev_t >= 1
    pass_2 = alpha > 0
    pass_3 = val_mean > 0 and val_without_2022 > 0
    pass_4 = share is not None and share <= 0.5
    eligible = pass_1 and pass_2 and pass_3 and pass_4
    return {
        "1_development": {"mean_net_bp_per_day": dev_mean, "nw_t_lag10": dev_t,
                          "verdict": "pass" if pass_1 else "reject"},
        "2_development_alpha": {"alpha_bp_per_day": alpha,
                                "verdict": "pass" if pass_2 else "reject"},
        "3_validation": {"mean_net_bp_per_day": val_mean,
                         "without_2022": pnl_stats(val["net_bp"], np.asarray(pre_2022)),
                         "mean_net_bp_per_day_without_2022": val_without_2022,
                         "verdict": "pass" if pass_3 else "reject"},
        "4_concentration": {"best_year": int(cast("int", totals.idxmax())),
                            "best_year_net_bp": highest,
                            "total_net_bp": pooled, "share": share,
                            "verdict": "not_applicable" if share is None
                            else ("pass" if pass_4 else "reject")},
        "5_sleeve_candidate": {
            "all_four_passed": eligible,
            "verdict": "pending_book_checks" if eligible else "ineligible",
            "book_checks": ("The brief limits pooling to criterion 4. EOM-1 daily returns are "
                            "absent from the TREND-1 extract." if eligible
                            else "Conditional on passing criteria 1 through 4."),
            "book_nw_t": None,
            "eom1_correlation": None,
        },
    }, "watch" if eligible else "rejected"  # fmt: skip


def trial_record(name: str, sample: str, frame: pd.DataFrame, summary: Record, code: str) -> Trial:
    """Keep one object per variant and window, with primary gross and nested register metrics."""
    gross = frame["gross_bp"].to_numpy(dtype=float)
    net = frame["net_bp"].to_numpy(dtype=float)
    sd = float(net.std(ddof=1))
    gross_mean = float(gross.mean())
    return {
        "candidate_id": name,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": "gross_bp_per_day",
        "value": gross_mean,
        "unit": "yield_bp_per_session_per_3k_dv01_unit",
        "n_obs": len(frame),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": "Registered replay completed.",
        "metrics": {
            "gross_bp_per_day": gross_mean,
            "gross_nw_t": nw_t(gross, 10),
            "gross_nw_t_lag20": nw_t(gross, 20),
            "gross_cost_ratio": summary["gross_cost_ratio"],
            "net_bp_per_day": float(net.mean()),
            "nw_t": nw_t(net, 10),
            "nw_t_lag20": nw_t(net, 20),
            "sharpe": math.sqrt(SESSIONS_PER_YEAR) * float(net.mean()) / sd if sd > 0 else None,
        },
    }


def score_ledgers(
    ledgers: Mapping[str, pd.DataFrame], code: str
) -> tuple[dict[str, Record], list[Trial]]:
    """Summarize and log the complete registered variant-by-window grid."""
    summary: dict[str, Record] = {}
    trials: list[Trial] = []
    for name, ledger in ledgers.items():
        summary[name] = {}
        for sample in WINDOWS:
            frame = window_rows(ledger, sample)
            stats = ledger_summary(frame)
            trials.append(trial_record(name, sample, frame, stats, code))
            summary[name][sample] = {**stats, "by_year": by_year(frame),
                                     "by_held_direction": by_direction(frame)}  # fmt: skip
    return summary, trials


def impulse_figure(paths: Mapping[str, Impulse], out: Path) -> None:
    """Plot regime paths with 95% pointwise bands and a zero at the sign change."""
    fig, axes = plt.subplots(
        2, 2, figsize=(10.0, 6.4), sharex=True, sharey=True, layout="constrained"
    )
    x = np.arange(-60, 61)
    palette = ("#185a7d", "#287c71", "#8b4d26", "#893d56")
    for ax, name, color in zip(axes.flat, REGIMES, palette, strict=True):
        row = paths[name]
        ax.axvline(0, color="#7a8188", linewidth=0.8, linestyle="--")
        ax.axhline(0, color="#7a8188", linewidth=0.8)
        ax.fill_between(x, row.lo_bp, row.hi_bp, color=color, alpha=0.2, linewidth=0)
        ax.plot(x, row.mean_bp, color=color, linewidth=1.9)
        ax.set_title(f"{name}  ·  {len(row.events)} flips", loc="left", fontsize=11)
        ax.grid(axis="y", alpha=0.2)
        ax.spines[["right", "top"]].set_visible(False)
    fig.suptitle("ZN mark returns around a change in forecast direction", fontsize=15)
    fig.supxlabel("Marked sessions from forecast sign change")
    fig.supylabel("Direction-aligned cumulative return (yield bp)")
    fig.savefig(out, dpi=170, metadata={"Software": "TREND-1"})
    plt.close(fig)


def equity_figure(h1: pd.DataFrame, benchmark: pd.DataFrame, out: Path) -> None:
    """Plot separate within-window net equity paths for H1 and always-long ZN."""
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.4), sharey=True, layout="constrained")
    for ax, sample in zip(axes, WINDOWS, strict=True):
        frame = window_rows(h1, sample)
        bench = benchmark.loc[frame.index]
        ax.axhline(0, color="#7a8188", linewidth=0.8)
        ax.plot(
            bench.index,
            bench["net_bp"].cumsum(),
            color="#826150",
            linewidth=1.3,
            label="Always long",
        )
        ax.plot(
            frame.index, frame["net_bp"].cumsum(), color="#185a7d", linewidth=1.7, label="TREND-1"
        )
        if sample == "validation":
            ax.axvspan(
                pd.Timestamp("2022-01-01", tz="UTC"),
                frame.index[-1],
                color="#e8dcca",
                alpha=0.5,
                zorder=0,
                label="2022",
            )
        ax.set_title(sample.capitalize(), loc="left", fontsize=11)
        ax.grid(axis="y", alpha=0.2)
        ax.spines[["right", "top"]].set_visible(False)
        ax.legend(loc="upper left", frameon=False, ncols=3)
    fig.suptitle("Cumulative ZN P&L after desk costs", fontsize=15)
    fig.supylabel("Net yield bp per 3k DV01 unit")
    fig.supxlabel("Session date")
    fig.savefig(out, dpi=170, metadata={"Software": "TREND-1"})
    plt.close(fig)


def json_ready(value: Json) -> Json:
    """Convert undefined numeric statistics to standard JSON null."""
    match value:
        case float() if not math.isfinite(value):
            return None
        case list():
            return [json_ready(item) for item in value]
        case dict():
            return {key: json_ready(item) for key, item in value.items()}
        case _:
            return value


def toy_market() -> Market:
    """Construct a synthetic close, fallback, skipped session and two-sided roll retry."""
    days = pd.DatetimeIndex(pd.date_range("2018-01-02", periods=5, tz="UTC"))
    trade_rows = (
        (0, "H", 899, 100.0), (0, "H", 900, 101.0), (0, "H", 901, 111.0),
        (1, "M", -360, 197.0), (1, "H", 898, 102.0), (1, "M", 899, 200.0),
        (1, "H", 900, 103.0), (1, "H", 902, 103.0),
        (2, "H", 839, 149.0), (2, "H", 900, 151.0),
        (3, "M", 899, 204.0), (3, "H", 900, 104.0), (3, "M", 900, 205.0),
        (4, "M", 899, 206.0), (4, "M", 900, 207.0),
    )  # fmt: skip
    ids = {"H": 11, "M": 22}
    minutes = [
        {
            "session_date": days[i],
            "instrument_id": ids[month],
            "symbol": f"ZN{month}8",
            "ts": fill_clock(days[[i]])[0] + pd.Timedelta(minutes=minute - 901),
            "volume": 1,
            **dict.fromkeys(PRICES, points),
        }
        for i, month, minute, points in trade_rows
    ]
    calendar = pd.DataFrame(
        {"front_id": [11, 11, 11, 22, 22], "front_symbol": ["ZNH8"] * 3 + ["ZNM8"] * 2}, index=days
    )
    tape, audit = select_marks_and_fills("ZN", pd.DataFrame(minutes), calendar)
    return Market(root="ZN", tape=tape, all_calendar_dates=days, audit=audit)


def check_known_answers() -> None:
    """Reconcile the hand ledger, verify clocks, buffer, fee, warm-up and Holm on known answers."""
    market = toy_market()
    scale = 1e4 / DURATION["ZN"]
    assert market.audit["calendar_dates_without_mark"] == ["2018-01-04"]
    assert market.audit["fallback_mark_dates"] == ["2018-01-03"]
    assert market.audit["roll_volume_at_decision"] == {
        "roll_dates_checked": 1,
        "incoming_did_not_lead_by_decision_dates": [],
    }
    assert market.tape.deferred_rolls == ("2018-01-03",)
    np.testing.assert_array_equal(market.tape.rolled, [False, False, True, False])
    np.testing.assert_array_equal(fill_available(market.quotes), [True, False, True, True])
    features = mark_features(market.quotes, DURATION["ZN"])
    np.testing.assert_allclose(
        features["mark_bp"], np.array([np.nan, 102 / 100 - 1, 204 / 200 - 1, 206 / 204 - 1]) * scale
    )
    forecast = np.array([1.0, 2.0, 1.5, -0.5])
    target = Targets(forecast=forecast, units=forecast, force=np.zeros(4, dtype=bool))
    trace = trade_ledger(market, target, order_bp=0.125)
    np.testing.assert_allclose(trace["position_units"], [1, 1, 1, -0.5])
    np.testing.assert_allclose(trace["traded_units"], [1, 0, 2, 1.5])
    gross_bp = np.array([0.0, 103 / 101 - 1, 104 / 103 - 1, 207 / 205 - 1]) * scale
    np.testing.assert_allclose(trace["gross_bp"], gross_bp)
    np.testing.assert_allclose(trace["net_bp"], gross_bp - np.array([1, 0, 2, 1.5]) * 0.125)
    zn = spec("ZN")
    roll_stress = (zn.tick_usd + 2.50) / 2 * (1 / 104 + 1 / 205) * scale / zn.point_usd
    np.testing.assert_allclose(trace["stress_net_bp"].iloc[2], gross_bp[2] - roll_stress)
    sizing = Calibration(k_fs=(1.0, 1.0, 1.0, 1.0), sigma_ref_bp=1.0)
    sized = risk_targets(np.full(258, 2.0), np.full(258, 0.25), sizing)
    np.testing.assert_array_equal(sized.units[:256], np.zeros(256))
    np.testing.assert_array_equal(sized.units[256:], [3.0, 3.0])
    assert holm({"a": 0.01, "b": 0.04, "c": 0.05}) == {"a": 0.03, "b": 0.08, "c": 0.08}
    zt_dates = pd.DatetimeIndex(["2019-01-11", "2019-01-14"], tz="UTC")
    np.testing.assert_array_equal(outright_tick_points(zt_dates, spec("ZT")), [1 / 128, 1 / 256])
    # Bar starts are stored in UTC. New York remains fixed across the DST change.
    dst = pd.DatetimeIndex(["2018-03-09", "2018-03-12"], tz="UTC")
    np.testing.assert_array_equal(fill_clock(dst).hour, [20, 19])


def read_frozen_extract() -> dict[str, Market]:
    """Verify the preregistration and read only the six registered Treasury roots."""
    with HOLDOUTS.open("rb") as fp:
        registered = tomllib.load(fp)["trend1"]
    if (tuple(registered["development"]) != WINDOWS["development"]
        or tuple(registered["validation"]) != WINDOWS["validation"]
        or registered["holdout"][0] != HOLDOUT_START):  # fmt: skip
        raise ValueError("TREND-1 windows differ from the locked configuration")
    manifest = trend1.manifest()
    if manifest["span"] != [START, HOLDOUT_START] or not set(ROOTS) <= set(
        manifest["all_contracts"]
    ):
        raise ValueError("Extract span or all-contract universe differs from the registration")
    rolls = trend1.rolls()
    return {root: load_market(root, rolls, int(manifest["counts"][root])) for root in ROOTS}


def replay_all(
    markets: Mapping[str, Market],
    targets: Mapping[str, Mapping[str, Targets]],
    calibration: Mapping[str, Calibration],
    order_costs: Mapping[str, float],
) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], dict[str, float]]:
    """Replay each rule once using the fixed desk decision cost, plus the equal-risk breadth."""
    ledgers = {
        name: trade_ledger(markets[root], target, order_costs[root])
        for root in ROOTS
        for name, target in targets[root].items()
    }
    root_ledgers = {
        root: ledgers[H1 if root == "ZN" else (
            "TREND-1/S1/tn" if root == "TN" else f"TREND-1/S5/{root.lower()}"
        )]
        for root in ROOTS
    }  # fmt: skip
    basket, weights = equal_risk_ledger(root_ledgers, calibration)
    ledgers[BASKET] = basket
    n = len(markets["ZN"].quotes)
    one = np.ones(n)
    ledgers[BENCH] = trade_ledger(
        markets["ZN"], Targets(forecast=one, units=one, force=np.ones(n, dtype=bool)),
        order_costs["ZN"], initial=1.0,
    )  # fmt: skip
    return ledgers, root_ledgers, weights


def decision_trace(h1: pd.DataFrame) -> Record:
    """Record H1 dates, forecasts, positions and derived gross returns for reconciliation."""
    return {
        "session_dates": day_strings(cast("pd.DatetimeIndex", h1.index)),
        "forecast": h1["forecast"].to_list(),
        "position_units": h1["position_units"].to_list(),
        "held_contract_return_bp": h1["return_bp"].to_list(),
        "gross_bp": h1["gross_bp"].to_list(),
    }


def evidence(
    markets: Mapping[str, Market], order_costs: Mapping[str, float]
) -> tuple[Record, list[Trial], dict[str, Impulse], pd.DataFrame, pd.DataFrame]:
    """Assemble research evidence from the frozen market inputs and single decision-cost view."""
    features = {root: mark_features(market.quotes, DURATION[root])
                for root, market in markets.items()}  # fmt: skip
    calib, transfer_ratio, overlap_count = fit_panels(features)
    checked = {root: assert_market_causal(market, calib[root]) for root, market in markets.items()}
    targets = {root: registered_targets(root, features[root], calib[root]) for root in ROOTS}
    ledgers, root_ledgers, weights = replay_all(markets, targets, calib, order_costs)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    summaries, trials = score_ledgers(ledgers, code)
    h1, benchmark = ledgers[H1], ledgers[BENCH]
    delayed = trade_ledger(markets["ZN"], delay_target(targets["ZN"][H1]), order_costs["ZN"])
    impulses = impulse_paths(h1, features["ZN"])
    criteria, verdict = kill_criteria(h1, benchmark)
    val_net = window_rows(h1, "validation")["net_bp"].to_numpy(dtype=float)
    results: Record = {
        "study_id": "TREND-1",
        "run_id": RUN_ID,
        "verdict": verdict,
        "code_sha256": code,
        "windows": {key: list(bounds) for key, bounds in WINDOWS.items()},
        "holdout_run": False,
        "cost_id": COST_ID,
        "stress_cost_id": STRESS_ID,
        "decision_dv01_usd_per_order": DV01_USD,
        "n_variants_evaluated": len(ledgers),
        "n_secondary_variants": len(ledgers) - 2,
        "n_secondary_families": 6,
        "n_trial_records": len(trials),
        "normalizers": {
            root: {
                "k_fs": dict(zip(SPEED_NAMES, config.k_fs, strict=True)),
                "sigma_ref_bp": config.sigma_ref_bp,
            }
            for root, config in calib.items()
        },
        "tn_transfer": {
            "ratio_tn_to_zn_sigma_medians": transfer_ratio,
            "paired_development_sessions": overlap_count,
        },
        "coverage": {root: market.audit for root, market in markets.items()},
        "causality": dict(checked),
        "equity_and_risk_by_variant": dict(summaries),
        "h1_diagnostics": h1_diagnostics(h1, benchmark, delayed),
        "secondary_family": secondary_family(ledgers),
        "breadth_exposure": basket_exposure(ledgers[BASKET], root_ledgers),
        "breadth_weights": dict(weights),
        "impulse_response": {
            "session_offsets": list(range(-60, 61)),
            "paths": {key: path.json_record() for key, path in impulses.items()},
        },
        "kill_criteria": criteria,
        "validation_detectable_mean_bp_approx_2se_lag10": 2 * nw_se(val_net, 10),
        "h1_daily_trace": decision_trace(h1),
    }
    return results, trials, impulses, h1, benchmark


def write_evidence(
    results: Record,
    trials: Sequence[Trial],
    impulses: Mapping[str, Impulse],
    h1: pd.DataFrame,
    benchmark: pd.DataFrame,
) -> None:
    """Write reproducible JSON, JSONL and two figures in the assigned directory."""
    (OUTPUT / "results.json").write_text(
        json.dumps(json_ready(results), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (OUTPUT / "trials.jsonl").write_text(
        "\n".join(
            json.dumps(json_ready(cast("Record", dict(row))), allow_nan=False) for row in trials
        )
        + "\n",
        encoding="utf-8",
    )
    matplotlib.use("Agg")
    impulse_figure(impulses, OUTPUT / "impulse.png")
    equity_figure(h1, benchmark, OUTPUT / "equity.png")


def main() -> None:
    """Check known answers, then run the independent L1 replay without a holdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="Run the synthetic ledger only.")
    args = parser.parse_args()
    check_known_answers()
    if args.self_test:
        return
    markets = read_frozen_extract()
    models = desk_cost.load(trend1.study_dir() / "desk_cost.toml")
    order_costs = {root: models[root].order_cost_bp(DV01_USD / 1000.0) for root in ROOTS}
    write_evidence(*evidence(markets, order_costs))


if __name__ == "__main__":
    main()
