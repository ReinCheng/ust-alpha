"""INTRA-1 development-only build and scoring. Run with USTALPHA_DATA_DIR set to the extract."""

import hashlib
import json
import logging
import math
import os
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import date, time, timedelta
from itertools import islice
from multiprocessing import get_context
from pathlib import Path
from typing import Final, Literal, Protocol, TypedDict, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from ustalpha.eval import desk_cost
from ustalpha.ta import bars as ta_bars
from ustalpha.ta.engine import DURATION
from ustalpha.ta.stats import nw_t
from ustalpha.units import TREASURY_FUTURES

type FloatArray = npt.NDArray[np.float64]
type FeatureMatrix = npt.NDArray[np.float32]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type ModelName = Literal["M1", "M2"]

START: Final = date(2010, 6, 7)
END: Final = date(2018, 12, 31)
YEARS: Final = (2016, 2017, 2018)
HORIZONS: Final = (15, 30)
TREASURIES: Final = ("ZN", "ZT", "ZF", "ZB")
CROSS_ASSETS: Final = ("ES", "NQ", "CL", "GC", "6E", "6J")
TRADED_ROOTS: Final = ("ZN", "ZF", "ZB")
DURATIONS: Final = {**DURATION, "ZT": 1.9}
ANCHOR: Final = 8 * 60 + 20
FIRST_MINUTE: Final = 7 * 60 + 30
MARK: Final = 15 * 60
LAST_MINUTE: Final = 16 * 60  # for the descriptive post-exit path
FLAT: Final = 14 * 60 + 55
LATENCY: Final = 1
GRID_STEP: Final = 5
DECISIONS: Final = np.arange(8 * 60 + 30, 14 * 60 + 26, GRID_STEP, dtype=np.int64)
N_SLOTS: Final = len(DECISIONS)
SLOT_COLS: Final = DECISIONS - FIRST_MINUTE
SEED: Final = 20261207
RUN_ID: Final = "codex-r1-20261207-step2"
BOOT_DRAWS: Final = 2000
BLOCK_SESSIONS: Final = 5
PERMUTATIONS: Final = 3
WORKERS: Final = 4
DV01_USD: Final = 3_000.0
EVENT_TYPES: Final = ("bls", "auction", "fomc", "fedop")
EVENT_CAP: Final = 480
STATE_FEATURES: Final = ("rv30_rel", "vol30_rel", "pos_on_range", "pos_day_range", "on_range_bp")
HISTORY_FEATURES: Final = ("prev_target_h", "sum_ret5_session")
OPTION_FEATURES: Final = ("zn_call_minus_put_oi_near", "zn_oi_gamma_near")
OPTION_SERIES: Final = ("option_root", "series", "expiry_at", "underlying_id")


@dataclass(frozen=True, slots=True, kw_only=True)
class MinuteTape:
    """Weekday front-contract rows with as-of close slots and observed bar coverage."""

    sessions: tuple[date, ...]
    prices: FloatArray
    rolled: BoolArray
    last_close: IntArray
    coverage_count: IntArray
    prior_mark: FloatArray
    state: StateTape | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class StateTape:
    """OHLCV used by the state features for the instrument traded in each replication."""

    highs: FloatArray
    lows: FloatArray
    volume: FloatArray
    overnight_high: FloatArray
    overnight_low: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Scheduled event clocks in New York minutes and refunding weeks keyed by Monday."""

    minutes: Mapping[str, Mapping[date, tuple[float, ...]]]
    refund_weeks: frozenset[date]


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """The traded root's date universe, eligibility statuses and as-of minute closes."""

    root: str
    dates: tuple[date, ...]
    all_dates: tuple[date, ...]
    status: pd.Series
    times: pd.DatetimeIndex
    prices: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Raw and forward-filled decision inputs, and as-of-close labels in yield bp."""

    grid: Grid
    horizon: int
    raw: pd.DataFrame
    filled: pd.DataFrame
    target_bp: FloatArray


def _dates(values: pd.Series) -> pd.Series:
    return pd.to_datetime(values).dt.date


def _local_times(dates: Sequence[date], minutes: IntArray) -> pd.DatetimeIndex:
    days = pd.DatetimeIndex(np.asarray(dates, dtype="datetime64[D]")).repeat(len(minutes))
    offsets = pd.to_timedelta(np.tile(minutes, len(dates)), unit="min")
    return (days + offsets).tz_localize(ta_bars.NY).tz_convert("UTC").as_unit("ns")


def _weekday_mask(dates: Sequence[date]) -> BoolArray:
    return np.asarray([day.weekday() < 5 for day in dates], dtype=bool)


def load_rolls(extract: Path) -> dict[str, pd.DataFrame]:
    """Read only development front schedules, preserving the extract's dated roll information."""
    rolls = pd.read_parquet(
        extract / "rolls.parquet",
        columns=["session_date", "root", "front_id", "second_id", "rolled"],
        filters=[
            ("session_date", ">=", pd.Timestamp(START)),
            ("session_date", "<=", pd.Timestamp(END)),
        ],
    )
    out = {
        str(root): group.assign(session_date=_dates(group["session_date"]))
        .set_index("session_date")
        .sort_index()
        for root, group in rolls.groupby("root", sort=False)
    }
    for root in (*TREASURIES, *CROSS_ASSETS):
        if (
            root not in out
            or not out[root].index.is_unique
            or out[root][["front_id", "rolled"]].isna().any().any()
        ):
            raise ValueError(f"{root}: incomplete front schedule")
    return out


def load_tape(extract: Path, root: str, schedule: pd.DataFrame) -> MinuteTape:
    """Load a root's development bars with TA-SCAN front and UTC close conventions."""
    raw = pd.read_parquet(
        extract / "bars_1m" / f"root={root}" / "part.parquet",
        columns=list(ta_bars.RAW_COLS),
        filters=[("session_date", ">=", START), ("session_date", "<=", END)],
    )
    front = dict(
        zip(
            cast("Sequence[date]", schedule.index.to_list()),
            schedule["front_id"].astype("int64"),
            strict=True,
        )
    )
    minutes = ta_bars.minute_bars(ta_bars.front_only(raw, front))
    return pack_tape(minutes, schedule, with_state=root in TRADED_ROOTS)


def pack_tape(minutes: pd.DataFrame, schedule: pd.DataFrame, *, with_state: bool) -> MinuteTape:
    """Carry the last finished close in each dated front session to every minute endpoint.

    Bars before the first tape minute can seed the carry. Prices are missing until the first
    observation. The 15:00 reference comes from the immediately preceding weekday front session
    only when the dated contract is unchanged. The session screen uses observed bars.
    """
    dates = tuple(schedule.index)
    weekday_rows = np.flatnonzero(_weekday_mask(dates))
    weekday_schedule = schedule.iloc[weekday_rows]
    sessions = tuple(weekday_schedule.index)
    ids = weekday_schedule["front_id"].to_numpy(dtype=np.int64)
    rolled = weekday_schedule["rolled"].to_numpy(dtype=bool).copy()
    rolled[1:] |= ids[1:] != ids[:-1]
    row = weekday_schedule.index.get_indexer(pd.Index(minutes["session_date"]))
    tod = minutes["tod_ny"].to_numpy(dtype=np.int64)
    on_date = minutes["on_day"].to_numpy(dtype=bool)
    seen = (row >= 0) & on_date
    in_tape = seen & (tod >= FIRST_MINUTE) & (tod <= LAST_MINUTE)
    pair = (row[in_tape], tod[in_tape] - FIRST_MINUTE)
    shape = (len(sessions), LAST_MINUTE - FIRST_MINUTE + 1)
    prices = _scatter(minutes, "close", shape, pair, in_tape)
    before_tape = (row >= 0) & ((on_date & (tod < FIRST_MINUTE)) | (~on_date & (tod > 18 * 60)))
    seed = (
        minutes.loc[before_tape, ["session_date", "close"]]
        .sort_index()
        .groupby("session_date")["close"]
        .last()
        .reindex(weekday_schedule.index)
        .to_numpy(dtype=float)
    )
    prices[:, 0] = np.where(np.isnan(prices[:, 0]), seed, prices[:, 0])
    observed = prices[np.isfinite(prices)]
    if np.any(observed <= 0) or np.isinf(prices).any():
        raise ValueError("Invalid minute close in the development tape")
    prices = pd.DataFrame(prices).ffill(axis=1).to_numpy(dtype=float)
    prior_mark = np.full(len(sessions), np.nan)
    prior_mark[1:] = np.where(~rolled[1:], prices[:-1, MARK - FIRST_MINUTE], np.nan)
    coverage = seen & (tod > ANCHOR) & (tod <= MARK)
    last_close = np.full(len(sessions), -1, dtype=np.int64)
    np.maximum.at(last_close, row[seen], tod[seen])
    state = (
        _pack_state(minutes, row, tod, keep=in_tape, pair=pair, shape=shape) if with_state else None
    )
    return MinuteTape(
        sessions=sessions,
        prices=prices,
        rolled=rolled,
        coverage_count=np.bincount(row[coverage], minlength=len(sessions)),
        last_close=last_close,
        prior_mark=prior_mark,
        state=state,
    )


def _scatter(
    minutes: pd.DataFrame,
    column: str,
    shape: tuple[int, int],
    pair: tuple[IntArray, IntArray],
    keep: BoolArray,
) -> FloatArray:
    result = np.full(shape, np.nan)
    result[pair] = minutes[column].to_numpy(dtype=float)[keep]
    return result


def _pack_state(
    minutes: pd.DataFrame,
    row: IntArray,
    tod: IntArray,
    *,
    keep: BoolArray,
    pair: tuple[IntArray, IntArray],
    shape: tuple[int, int],
) -> StateTape:
    on_date = minutes["on_day"].to_numpy(dtype=bool)
    overnight = (row >= 0) & ((on_date & (tod <= ANCHOR)) | (~on_date & (tod > 18 * 60)))
    height = np.full(shape[0], np.nan)
    floor = np.full(shape[0], np.nan)
    np.fmax.at(height, row[overnight], minutes["high"].to_numpy(dtype=float)[overnight])
    np.fmin.at(floor, row[overnight], minutes["low"].to_numpy(dtype=float)[overnight])
    return StateTape(
        highs=_scatter(minutes, "high", shape, pair, keep),
        lows=_scatter(minutes, "low", shape, pair, keep),
        volume=_scatter(minutes, "volume", shape, pair, keep),
        overnight_high=height,
        overnight_low=floor,
    )


def make_grid(root: str, tape: MinuteTape, schedule: pd.DataFrame) -> Grid:
    """Apply the registered target-root screen and retain all 72 slots per eligible day."""
    coverage_min = math.ceil(0.90 * (MARK - ANCHOR))
    reason = np.select(
        [
            tape.rolled,
            tape.last_close < 0,
            tape.last_close < MARK,
            tape.coverage_count < coverage_min,
        ],
        ["roll", "no_day_bars", "half_day", "low_coverage"],
        default="kept",
    )
    eligible = reason == "kept"
    dates = tuple(day for day, keep in zip(tape.sessions, eligible, strict=True) if keep)
    all_dates = tuple(schedule.index)
    status = pd.Series(reason, index=pd.Index(tape.sessions)).reindex(all_dates)
    status = status.fillna("non_weekday")
    return Grid(
        root=root,
        dates=dates,
        all_dates=tape.sessions,
        status=status,
        times=_local_times(dates, DECISIONS),
        prices=tape.prices[eligible],
    )


def _read_calendar(path: Path, date_column: str) -> pd.DataFrame:
    csv = pd.read_csv(path, comment="#", dtype=str)
    dates = _dates(csv[date_column])
    return csv.loc[dates.between(START, END)].assign(day=dates)


def _minute(text: str) -> float:
    timestamp = text.strip()
    clock = (
        time.strptime(timestamp, "%I:%M %p")
        if timestamp.upper().endswith(("AM", "PM"))
        else time.fromisoformat(timestamp)
    )
    return clock.hour * 60 + clock.minute + (clock.second + clock.microsecond / 1e6) / 60


def _scheduled_minutes(frame: pd.DataFrame, column: str) -> dict[date, tuple[float, ...]]:
    return {
        cast("date", day): tuple(sorted({_minute(value) for value in clocks}))
        for day, clocks in frame.groupby("day")[column]
    }


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def load_calendar(extract: Path) -> Calendar:
    """Read each development event's scheduled New York clock from its frozen calendar."""
    folder = extract / "calendars"
    bls = _read_calendar(folder / "us_bls_0830.csv", "date")
    auctions = _read_calendar(folder / "coupon_auctions_to_2018.csv", "auction_date")
    fomc = _read_calendar(folder / "fomc_events.csv", "date")
    ops = _read_calendar(folder / "fed_tsy_ops.csv", "operationDate")
    coupon = auctions.loc[
        auctions["security_type"].isin(("Note", "Bond")) & auctions["floating_rate"].ne("Yes")
    ]
    nominal = coupon.loc[
        (coupon["security_type"] == "Note")
        & (coupon["security_term"] == "10-Year")
        & (coupon["inflation_index_security"] == "No"),
        "day",
    ]
    categories = ("Outright Coupon", "Outright TIPS", "Outright Bill")
    fed = ops.loc[ops["operationType"].str.startswith(categories)]
    return Calendar(
        minutes={
            "bls": _scheduled_minutes(bls, "time_et"),
            "auction": _scheduled_minutes(coupon, "closing_time_comp"),
            "fomc": _scheduled_minutes(fomc.loc[fomc["scheduled"] == "1"], "statement_et"),
            "fedop": _scheduled_minutes(fed, "closeTime"),
        },
        refund_weeks=frozenset(_monday(day) for day in nominal if day.month in (2, 5, 8, 11)),
    )


def price_up_bp(exit_price: FloatArray, entry_price: FloatArray, root: str) -> FloatArray:
    """TA-SCAN duration conversion of a simple price return to price-up yield bp."""
    return (exit_price / entry_price - 1.0) * 1e4 / DURATIONS[root]


def _on_grid(values: FloatArray, sessions: tuple[date, ...], grid: Grid) -> FloatArray:
    idx = pd.Index(sessions).get_indexer(pd.Index(grid.dates))
    selected = values[np.maximum(idx, 0)].copy()
    selected[idx < 0] = np.nan
    return selected


def _return_features(
    tapes: Mapping[str, MinuteTape],
    grid: Grid,
    roots: Sequence[str],
) -> dict[str, FloatArray]:
    columns: dict[str, FloatArray] = {}
    for root in roots:
        tape = tapes[root]
        p = _on_grid(tape.prices, tape.sessions, grid)
        current = p[:, SLOT_COLS]
        anchor = p[:, [ANCHOR - FIRST_MINUTE]]
        for width in (1, 5, 15, 60) if root in TREASURIES else (5, 15, 60):
            baseline = p[:, SLOT_COLS - width]
            columns[f"ret_{root}_{width}m"] = _input_return(current, baseline, root)
        columns[f"ret_{root}_s0820"] = _input_return(current, anchor, root)
        if root in TREASURIES:
            previous = _on_grid(tape.prior_mark[:, None], tape.sessions, grid)
            columns[f"ret_{root}_sprev15"] = price_up_bp(current, previous, root)
    return columns


def _input_return(current: FloatArray, baseline: FloatArray, root: str) -> FloatArray:
    if root in TREASURIES:
        return price_up_bp(current, baseline, root)
    return np.log(current / baseline) * 1e4


def trailing_curve_betas(zn: FloatArray, zf: FloatArray, zb: FloatArray) -> FloatArray:
    """Return ZF and ZB slopes from complete 5m rows in exactly 60 previous grid sessions."""
    y = zn.reshape(-1)
    x = np.column_stack([np.ones(len(y)), zf.reshape(-1), zb.reshape(-1)])
    complete = np.isfinite(y) & np.isfinite(x).all(axis=1)
    width = zn.shape[1]
    beta = np.full((len(zn), 2), np.nan)
    for day in range(60, len(zn)):
        window = slice((day - 60) * width, day * width)
        valid = complete[window]
        coefficients, _, rank, _ = np.linalg.lstsq(x[window][valid], y[window][valid], rcond=None)
        if rank == 3:
            beta[day] = coefficients[1:]
    return beta


def _curve_residuals(returns: Mapping[str, FloatArray]) -> dict[str, FloatArray]:
    beta = trailing_curve_betas(returns["ret_ZN_5m"], returns["ret_ZF_5m"], returns["ret_ZB_5m"])
    return {
        f"resid_zn_{width}m": returns[f"ret_ZN_{width}m"]
        - beta[:, [0]] * returns[f"ret_ZF_{width}m"]
        - beta[:, [1]] * returns[f"ret_ZB_{width}m"]
        for width in (15, 60)
    }


def _relative_to_20(values: FloatArray) -> FloatArray:
    lagged: FloatArray = (
        pd.DataFrame(values)
        .shift(1)
        .rolling(20, min_periods=1)
        .median()
        .to_numpy(dtype=float, copy=True)
    )
    lagged[:20] = np.nan
    lagged[lagged <= 0] = np.nan
    return values / lagged


def _range_position(price: FloatArray, lo: FloatArray, hi: FloatArray) -> FloatArray:
    span = hi - lo
    position = np.full(price.shape, np.nan)
    np.divide(price - lo, span, out=position, where=span > 0)
    np.clip(position, 0.0, 1.0, out=position)
    return position


def _state_features(tape: MinuteTape, grid: Grid) -> dict[str, FloatArray]:
    if tape.state is None:
        raise ValueError(f"{grid.root}: no state OHLCV")
    state = tape.state
    idx = pd.Index(tape.sessions).get_indexer(pd.Index(grid.dates))
    one_min_bp = price_up_bp(grid.prices[:, 1:], grid.prices[:, :-1], grid.root)
    view = np.lib.stride_tricks.sliding_window_view
    rv = np.sqrt(np.square(view(one_min_bp, 30, axis=1)[:, SLOT_COLS - 30]).sum(axis=2))
    volume = state.volume[idx]
    volume[np.isnan(volume)] = 0.0
    vol = view(volume, 30, axis=1)[:, SLOT_COLS - 29].sum(axis=2)
    after_anchor = ANCHOR - FIRST_MINUTE + 1
    cum_high = np.fmax.accumulate(state.highs[idx, after_anchor:], axis=1)
    cum_low = np.fmin.accumulate(state.lows[idx, after_anchor:], axis=1)
    intraday = SLOT_COLS - after_anchor
    price = grid.prices[:, SLOT_COLS]
    on_hi, on_lo = state.overnight_high[idx, None], state.overnight_low[idx, None]
    return dict(
        zip(
            STATE_FEATURES,
            (
                _relative_to_20(rv),
                _relative_to_20(vol),
                _range_position(price, on_lo, on_hi),
                _range_position(price, cum_low[:, intraday], cum_high[:, intraday]),
                np.broadcast_to(price_up_bp(on_hi, on_lo, grid.root), price.shape),
            ),
            strict=True,
        )
    )


def _event_offsets(
    dates: tuple[date, ...],
    events: Mapping[date, tuple[float, ...]],
    horizon: int,
) -> tuple[FloatArray, FloatArray, BoolArray]:
    future = np.full((len(dates), N_SLOTS), EVENT_CAP, dtype=float)
    past = future.copy()
    flag = np.zeros(future.shape, dtype=bool)
    for i, day in enumerate(dates):
        for minute in events.get(day, ()):
            delta = minute - DECISIONS
            future[i] = np.minimum(future[i], np.where(delta >= 0, delta, EVENT_CAP))
            past[i] = np.minimum(past[i], np.where(delta <= 0, -delta, EVENT_CAP))
            flag[i] |= (delta > 0) & (delta <= horizon)
    return future, past, flag


def _clock_features(grid: Grid, calendar: Calendar, horizon: int) -> dict[str, FloatArray]:
    shape = (len(grid.dates), N_SLOTS)
    features = {"min_since_0820": np.broadcast_to((DECISIONS - ANCHOR).astype(float), shape)}
    any_event = np.zeros(shape, dtype=bool)
    for name in EVENT_TYPES:
        future, past, flag = _event_offsets(grid.dates, calendar.minutes.get(name, {}), horizon)
        features[f"to_{name}"] = future
        features[f"since_{name}"] = past
        any_event |= flag
    month_last = {(day.year, day.month): i for i, day in enumerate(grid.all_dates)}
    by_day = {day: month_last[day.year, day.month] - i for i, day in enumerate(grid.all_dates)}
    features["evt_in_h"] = any_event.astype(float)
    for name, values in (
        ("dow", [day.weekday() for day in grid.dates]),
        ("days_to_me", [by_day[day] for day in grid.dates]),
        ("refund_wk", [_monday(day) in calendar.refund_weeks for day in grid.dates]),
    ):
        features[name] = np.broadcast_to(np.asarray(values, dtype=float)[:, None], shape)
    return features


def _target(grid: Grid, horizon: int, latency: int = LATENCY) -> FloatArray:
    return price_up_bp(
        grid.prices[:, SLOT_COLS + latency + horizon],
        grid.prices[:, SLOT_COLS + latency],
        grid.root,
    )


def _history(grid: Grid, target: FloatArray, horizon: int) -> dict[str, FloatArray]:
    lag = (horizon + LATENCY) // GRID_STEP + 1
    previous = np.full(target.shape, np.nan)
    previous[:, lag:] = target[:, :-lag]
    slots = np.arange(ANCHOR - FIRST_MINUTE, SLOT_COLS[-1] + 1, GRID_STEP)
    returns = price_up_bp(grid.prices[:, slots[1:]], grid.prices[:, slots[:-1]], grid.root)
    cumulative = np.where(
        np.isfinite(returns).cumsum(axis=1) > 0, np.nancumsum(returns, axis=1), np.nan
    )
    return dict(zip(HISTORY_FEATURES, (previous, cumulative[:, 1:]), strict=True))


def _features_frame(columns: Mapping[str, FloatArray], grid: Grid) -> pd.DataFrame:
    return pd.DataFrame(
        {name: values.reshape(-1) for name, values in columns.items()}, index=grid.times
    )


def _fill_sessions(raw: pd.DataFrame, grid: Grid) -> pd.DataFrame:
    raw = raw.replace([np.inf, -np.inf], np.nan)
    return raw.groupby(np.repeat(np.arange(len(grid.dates)), N_SLOTS), sort=False).ffill()


def build_panels(
    tapes: Mapping[str, MinuteTape],
    grid: Grid,
    calendar: Calendar,
) -> dict[int, Panel]:
    """Build blocks A through E from finished bars on a fixed eligible decision grid."""
    returns = _return_features(tapes, grid, TREASURIES)
    common = returns | _curve_residuals(returns) | _return_features(tapes, grid, CROSS_ASSETS)
    common |= _state_features(tapes[grid.root], grid)
    panels = {}
    for horizon in HORIZONS:
        target = _target(grid, horizon)
        raw = _features_frame(
            common | _clock_features(grid, calendar, horizon) | _history(grid, target, horizon),
            grid,
        )
        panels[horizon] = Panel(
            grid=grid, horizon=horizon, raw=raw, filled=_fill_sessions(raw, grid), target_bp=target
        )
    return panels


def _option_parts(
    folder: Path, columns: Sequence[str], *, mixed_roots: bool = False
) -> pd.DataFrame:
    cutoff = pd.Timestamp(END + timedelta(days=1), tz=ta_bars.NY).tz_convert("UTC")
    filters: list[tuple[str, str, str | date]] = [
        ("trade_date", ">=", START),
        ("trade_date", "<=", END),
        ("available_at", "<", cutoff),
    ]
    if mixed_roots:
        filters.append(("family", "==", "ZN"))
    parts = [
        pd.read_parquet(
            folder / f"year={year}" / "part.parquet", columns=list(columns), filters=filters
        )
        for year in range(START.year, END.year + 1)
    ]
    return pd.concat(parts, ignore_index=True)


def load_options(extract: Path, schedule: pd.DataFrame) -> pd.DataFrame | None:
    """Read the extract's dated ZN option OI and expiry IV available during development."""
    folder = extract / "options"
    if not folder.is_dir():
        return None
    oi = _option_parts(
        folder / "oi",
        (
            "trade_date",
            *OPTION_SERIES,
            "side",
            "strike_px",
            "open_interest",
            "available_at",
            "definition_at",
            "future_settle_px",
            "future_settle_at",
        ),
        mixed_roots=True,
    )
    iv = _option_parts(
        folder / "iv_expiries", ("trade_date", *OPTION_SERIES, "available_at", "atm_iv_ann")
    )
    return option_snapshots(oi, iv, schedule)


def _live_near_options(oi: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    weekday = schedule.loc[_weekday_mask(cast("Sequence[date]", schedule.index.to_list()))]
    dates = cast("Sequence[date]", weekday.index.to_list())
    cutoff = _local_times(dates[1:], np.array([ANCHOR], dtype=np.int64))
    front = pd.DataFrame(
        {
            "trade_date": dates[:-1],
            "session_date": dates[1:],
            "anchor_utc": cutoff,
            "front_id": weekday["front_id"].iloc[:-1].to_numpy(),
            "next_id": weekday["second_id"].iloc[:-1].to_numpy(),
        }
    )
    rows = oi.merge(front, on="trade_date", validate="many_to_one")
    anchor = rows["anchor_utc"]
    live = rows.loc[
        rows["available_at"].le(anchor)
        & rows["definition_at"].le(anchor)
        & rows["future_settle_at"].le(anchor)
        & rows["expiry_at"].gt(anchor)
        & rows["side"].isin(["C", "P"])
        & rows["open_interest"].gt(0)
        & rows["strike_px"].gt(0)
        & rows["future_settle_px"].gt(0)
    ]
    on_front = live["underlying_id"].eq(live["front_id"])
    has_front = on_front.groupby(live["session_date"]).transform("any")
    use_next = ~has_front & live["underlying_id"].eq(live["next_id"]).fillna(False)
    at_money = live["strike_px"].sub(live["future_settle_px"]).abs().le(1.0)
    near = live.loc[(on_front | use_next) & at_money]
    return near.assign(
        used_next_contract=use_next.loc[near.index],
        expiry_at=pd.DatetimeIndex(near["expiry_at"]).as_unit("ns"),
    )


def _with_option_volatility(near: pd.DataFrame, iv: pd.DataFrame) -> pd.DataFrame:
    valid = iv.loc[
        iv["atm_iv_ann"].gt(0) & np.isfinite(iv["atm_iv_ann"]) & iv["available_at"].notna()
    ]
    if near.empty or valid.empty:
        return near.assign(iv_ann=np.nan, used_earlier_expiry_iv=False, used_median_iv=False)
    valid = valid.rename(columns={"trade_date": "iv_date"}).assign(
        iv_available_at=pd.DatetimeIndex(valid["available_at"]).as_unit("ns"),
        expiry_at=pd.DatetimeIndex(valid["expiry_at"]).as_unit("ns"),
        underlying_id=valid["underlying_id"].astype(near["underlying_id"].dtype),
    )
    keys = ["session_date", *OPTION_SERIES]
    wanted = near.loc[:, [*keys, "anchor_utc"]].drop_duplicates().sort_values("anchor_utc")
    expiry = pd.merge_asof(
        wanted,
        valid.sort_values(["iv_available_at", "iv_date"]),
        by=list(OPTION_SERIES),
        left_on="anchor_utc",
        right_on="iv_available_at",
    )
    medians = (
        valid.groupby("iv_date", as_index=False)
        .agg(iv_ready_at=("iv_available_at", "max"), median_iv_ann=("atm_iv_ann", "median"))
        .sort_values(["iv_ready_at", "iv_date"])
        .drop(columns="iv_date")
    )
    expiry = pd.merge_asof(expiry, medians, left_on="anchor_utc", right_on="iv_ready_at")
    matched = near.merge(
        expiry[[*keys, "iv_date", "atm_iv_ann", "median_iv_ann"]], on=keys, validate="many_to_one"
    )
    return matched.assign(
        used_earlier_expiry_iv=matched["iv_date"].fillna(date.max).lt(matched["trade_date"]),
        used_median_iv=matched["atm_iv_ann"].isna() & matched["median_iv_ann"].notna(),
        iv_ann=matched["atm_iv_ann"].fillna(matched["median_iv_ann"]),
    )


def option_snapshots(oi: pd.DataFrame, iv: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    """Build two 08:20 NY snapshots from timely prior OI and as-of ATM IV.

    Calls less puts is in contracts. Unsigned Black-76 gamma times OI uses the same options,
    with time to expiration measured from the cutoff and zero discounting. A missing series IV
    uses the median of the latest fully published IV date, if available.
    """
    near = _with_option_volatility(_live_near_options(oi, schedule), iv)
    years_to_expiry = (near["expiry_at"] - near["anchor_utc"]) / pd.Timedelta(days=365)
    sqrt_variance = near["iv_ann"] * np.sqrt(years_to_expiry)
    futures = near["future_settle_px"]
    d1 = np.log(futures / near["strike_px"]) / sqrt_variance + 0.5 * sqrt_variance
    gamma_oi = near["open_interest"] * np.exp(-0.5 * d1**2)
    gamma_oi /= np.sqrt(2 * np.pi) * futures * sqrt_variance
    imbalance, gamma = OPTION_FEATURES
    values = near.assign(
        signed_oi=near["open_interest"].where(near["side"].eq("C"), -near["open_interest"]),
        gamma_oi=gamma_oi,
        missing_gamma=gamma_oi.isna(),
    )
    totals = values.groupby("session_date", as_index=False).agg(
        **{
            imbalance: ("signed_oi", "sum"),
            gamma: ("gamma_oi", "sum"),
            "available_at": ("anchor_utc", "first"),
            "missing_gamma": ("missing_gamma", "any"),
            "used_next_contract": ("used_next_contract", "any"),
            "used_earlier_expiry_iv": ("used_earlier_expiry_iv", "any"),
            "used_median_iv": ("used_median_iv", "any"),
        },
    )
    totals[gamma] = totals[gamma].mask(totals.pop("missing_gamma"))
    return totals


def with_options(panel: Panel, daily: pd.DataFrame) -> Panel:
    """Join the point-in-time Block F snapshot keyed by its decision session.

    Require its UTC availability by 08:20 NY. Missing or late snapshots stay missing for the day.
    The two model columns are near-ATM call-minus-put OI and the OI-weighted gamma proxy.
    """
    data = daily.assign(session_date=_dates(daily["session_date"])).set_index("session_date")
    if not data.index.is_unique:
        raise ValueError("Block F requires one snapshot per session_date")
    if not isinstance(data["available_at"].dtype, pd.DatetimeTZDtype):
        raise ValueError("Block F requires a timezone-aware available_at")
    joined = data.reindex(panel.grid.dates)
    ready = pd.DatetimeIndex(joined["available_at"]) <= _local_times(
        panel.grid.dates,
        np.array([ANCHOR], dtype=np.int64),
    )
    values = joined.loc[:, list(OPTION_FEATURES)].to_numpy(dtype=float, copy=True)
    values[~ready] = np.nan
    options = pd.DataFrame(
        np.repeat(values, N_SLOTS, axis=0), index=panel.raw.index, columns=list(OPTION_FEATURES)
    )
    raw = pd.concat([panel.raw, options], axis=1)
    return Panel(
        grid=panel.grid,
        horizon=panel.horizon,
        raw=raw,
        filled=_fill_sessions(raw, panel.grid),
        target_bp=panel.target_bp,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Normalizer:
    """Bounds and population moments of clipped training-only inputs."""

    low: FloatArray
    high: FloatArray
    mean: FloatArray
    sd: FloatArray

    def transform(self, values: FloatArray) -> FeatureMatrix:
        """Winsorise and z-score with training constants, then map missing values to zero."""
        standardized = (np.clip(values, self.low, self.high) - self.mean) / self.sd
        matrix = np.ascontiguousarray(standardized, dtype=np.float32)
        return np.nan_to_num(matrix, copy=False, nan=0.0, posinf=0.0, neginf=0.0)


class FitAudit(TypedDict):
    """Chronological provenance of one annual train/test split."""

    predicted_year: int
    training_first: str
    training_last: str
    label_ready_last_utc: str
    cutoff_utc: str
    n_train: int
    n_predict: int
    n_scored: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Fold:
    """One expanding window, with train-fitted transforms applied to both arrays."""

    audit: FitAudit
    train_x: FeatureMatrix
    train_y: FloatArray
    test_x: FeatureMatrix
    test_rows: IntArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """A ridge penalty multiplier or maximum number of boosting iterations."""

    model: ModelName
    value: int


RIDGE_VALUES: Final = (1, 10, 100, 1000, 10000)
BOOST_VALUES: Final = (100, 300, 1000)
SPECS: Final = tuple(Spec(model="M1", value=value) for value in RIDGE_VALUES) + tuple(
    Spec(model="M2", value=value) for value in BOOST_VALUES
)


class Predictor(Protocol):
    """Fitted regressor returning price-up yield bp for standardized inputs."""

    def predict(self, values: FeatureMatrix) -> FloatArray:
        """Predict one target per input row."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Forecast:
    """Prior-years-fitted forecasts and training absolute-forecast thresholds on the full grid."""

    bp: FloatArray
    threshold_bp: FloatArray
    annual_fits: tuple[FitAudit, ...]


def _normalize(train: FloatArray) -> Normalizer:
    frame = pd.DataFrame(train)
    bounds = frame.quantile([0.01, 0.99]).to_numpy(dtype=float)
    clipped = pd.DataFrame(np.clip(train, bounds[0], bounds[1]))
    mean = clipped.mean().to_numpy(dtype=float)
    sd = clipped.std(ddof=0).to_numpy(dtype=float)
    return Normalizer(low=bounds[0], high=bounds[1], mean=mean, sd=np.where(sd > 0, sd, 1.0))


def annual_fold(panel: Panel, year: int) -> Fold:
    """Fit transforms on complete labels known before Jan 1 NY, then transform predicted year."""
    dates = np.repeat(np.asarray(panel.grid.dates, dtype=object), N_SLOTS)
    first = date(year, 1, 1)
    following = date(year + 1, 1, 1)
    cutoff = pd.Timestamp(first, tz=ta_bars.NY).tz_convert("UTC")
    exits = panel.grid.times + pd.Timedelta(minutes=LATENCY + panel.horizon)
    y = panel.target_bp.reshape(-1)
    has_label = np.isfinite(y)
    before = (dates < first) & (exits < cutoff) & has_label
    test = (dates >= first) & (dates < following)
    if not before.any() or not test.any():
        raise ValueError(f"{panel.grid.root} {year}: empty train or test slice")
    x = panel.filled.to_numpy(dtype=float)
    normalizer = _normalize(x[before])
    train_dates = dates[before]
    audit: FitAudit = {
        "predicted_year": year,
        "training_first": train_dates[0].isoformat(),
        "training_last": train_dates[-1].isoformat(),
        "label_ready_last_utc": exits[before][-1].isoformat(),
        "cutoff_utc": cutoff.isoformat(),
        "n_train": int(before.sum()),
        "n_predict": int(test.sum()),
        "n_scored": int((test & has_label).sum()),
    }
    return Fold(
        audit=audit,
        train_x=normalizer.transform(x[before]),
        train_y=y[before],
        test_x=normalizer.transform(x[test]),
        test_rows=np.flatnonzero(test),
    )


def _booster(iterations: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=iterations,
        max_depth=3,
        learning_rate=0.05,
        l2_regularization=1.0,
        early_stopping=False,
        min_samples_leaf=2000,
        random_state=SEED,
    )


def fit_model(spec: Spec, fold: Fold) -> Predictor:
    """Fit the registered estimator, with the ridge penalty multiplied by train-row count."""
    if spec.model == "M1":
        model = Ridge(alpha=spec.value * len(fold.train_y))
    else:
        model = _booster(spec.value)
    return cast("Predictor", model.fit(fold.train_x, fold.train_y))


def _matrix_hash(fold: Fold, times: pd.DatetimeIndex) -> dict[str, str]:
    matrix = np.array(fold.test_x, dtype="<f4", order="C", copy=True)
    matrix[matrix == 0.0] = 0.0
    rounded = np.round(matrix.astype("<f8"), decimals=6)
    rounded[rounded == 0.0] = 0.0
    utc = times[fold.test_rows].asi8.astype("<i8")
    return {
        "float32_sha256": hashlib.sha256(matrix.tobytes()).hexdigest(),
        "round6_sha256": hashlib.sha256(rounded.tobytes()).hexdigest(),
        "utc_ns_sha256": hashlib.sha256(utc.tobytes()).hexdigest(),
    }


def grid_forecasts(folds: Sequence[Fold], size: int) -> FloatArray:
    """Predict each registered variant from its prior-year fold; reuse identical boost stages."""
    forecasts = np.full((size, len(SPECS)), np.nan)
    for fold in folds:
        ridge = np.column_stack(
            [fit_model(spec, fold).predict(fold.test_x) for spec in SPECS if spec.model == "M1"]
        )
        forecasts[fold.test_rows, : len(RIDGE_VALUES)] = ridge
        model = _booster(BOOST_VALUES[-1]).fit(fold.train_x, fold.train_y)
        stage_predictions = model.staged_predict(fold.test_x)
        for j, (before, stage) in enumerate(
            zip((0, *BOOST_VALUES[:-1]), BOOST_VALUES, strict=True)
        ):
            forecasts[fold.test_rows, len(RIDGE_VALUES) + j] = next(
                islice(stage_predictions, stage - before - 1, None),
            )
    return forecasts


def chosen_forecast(
    folds: Sequence[Fold],
    spec: Spec,
    size: int,
) -> tuple[Forecast, tuple[Predictor, ...]]:
    """Refit one configuration, keeping its training thresholds and OOS predictions."""
    bp, threshold = np.full(size, np.nan), np.full(size, np.nan)
    models = tuple(fit_model(spec, fold) for fold in folds)
    for fold, model in zip(folds, models, strict=True):
        bp[fold.test_rows] = model.predict(fold.test_x)
        threshold[fold.test_rows] = np.quantile(np.abs(model.predict(fold.train_x)), 0.90)
    return Forecast(
        bp=bp, threshold_bp=threshold, annual_fits=tuple(fold.audit for fold in folds)
    ), models


@dataclass(frozen=True, slots=True, kw_only=True)
class RankOrder:
    """Stable sort and each row's exact tie group bounds in that sort."""

    order: IntArray
    start: IntArray
    stop: IntArray


class ICScore(TypedDict):
    """Pooled decision-level Spearman IC and fixed-session-block bootstrap inference."""

    n: int
    sessions: int
    ic: float
    bootstrap_se: float
    bootstrap_t: float
    valid_draws: int


def _rank_order(values: FloatArray) -> RankOrder:
    order = np.argsort(values, kind="stable")
    ordered = values[order]
    breaks = np.r_[0, np.flatnonzero(ordered[1:] != ordered[:-1]) + 1, len(values)]
    count = np.diff(breaks)
    inverse = np.empty(len(values), dtype=np.int64)
    inverse[order] = np.arange(len(values))
    return RankOrder(
        order=order,
        start=np.repeat(breaks[:-1], count)[inverse],
        stop=np.repeat(breaks[1:], count)[inverse],
    )


def session_block_counts(n_days: int, draws: int = BOOT_DRAWS) -> npt.NDArray[np.int32]:
    """Noncircular, overlapping five-session moving blocks, truncated to original day count."""
    if n_days < 1:
        raise ValueError("Bootstrap requires at least one session")
    rng = np.random.default_rng(SEED)
    width = min(n_days, BLOCK_SESSIONS)
    starts = rng.integers(0, n_days - width + 1, size=(draws, math.ceil(n_days / width)))
    members = (starts[:, :, None] + np.arange(width)).reshape(draws, -1)[:, :n_days]
    counts = np.zeros((draws, n_days), dtype=np.int32)
    np.add.at(counts, (np.arange(draws)[:, None], members), 1)
    return counts


def _centered_ranks(order: RankOrder, weights: npt.NDArray[np.int32]) -> FloatArray:
    prefix = np.zeros((len(weights), weights.shape[1] + 1), dtype=np.int32)
    np.cumsum(weights[:, order.order], axis=1, dtype=np.int32, out=prefix[:, 1:])
    # Twice the centered midrank, using ranks of the resampled rows including repetitions.
    ranks = np.take(prefix, order.stop, axis=1).astype(float)
    ranks += np.take(prefix, order.start, axis=1)
    ranks -= prefix[:, [-1]]
    return ranks


def bootstrap_rank_correlations(
    y: FloatArray,
    forecasts: FloatArray,
    session_ids: IntArray,
    counts: npt.NDArray[np.int32],
) -> FloatArray:
    """Re-rank each Spearman draw, exactly as if session rows were physically repeated."""
    target = _rank_order(y)
    orders = tuple(_rank_order(forecasts[:, i]) for i in range(forecasts.shape[1]))
    result = np.full((len(counts), len(orders)), np.nan)
    for start in range(0, len(counts), 32):
        stop = start + 32
        weights = counts[start:stop, session_ids]
        yrank = _centered_ranks(target, weights)
        weighted_y = yrank * weights
        yss = np.einsum("ij,ij->i", weighted_y, yrank)
        for j, order in enumerate(orders):
            xrank = _centered_ranks(order, weights)
            xss = np.einsum("ij,ij,ij->i", weights, xrank, xrank)
            covariance = np.einsum("ij,ij->i", weighted_y, xrank)
            denominator = np.sqrt(xss * yss)
            np.divide(covariance, denominator, out=result[start:stop, j], where=denominator > 0.0)
    return result


def _ic_score(ic: float, bootstrap: FloatArray, n: int, sessions: int) -> ICScore:
    draws = bootstrap[np.isfinite(bootstrap)]
    se = float(draws.std(ddof=1)) if len(draws) > 1 else math.nan
    return {
        "n": n,
        "sessions": sessions,
        "ic": ic,
        "bootstrap_se": se,
        "bootstrap_t": ic / se if se > 1e-15 else math.nan,
        "valid_draws": len(draws),
    }


def score_ic(panel: Panel, forecasts: FloatArray) -> tuple[dict[str, ICScore], ...]:
    """Score each annual and pooled 2016-18 window at exact marked decision rows."""
    scores: tuple[dict[str, ICScore], ...] = tuple({} for _ in range(forecasts.shape[1]))
    year = np.fromiter((day.year for day in panel.grid.dates), dtype=np.int64)
    windows = {str(y): year == y for y in YEARS} | {"pooled": np.isin(year, YEARS)}
    for name, mask in windows.items():
        ys = panel.target_bp[mask].reshape(-1)
        fs = forecasts[np.repeat(mask, N_SLOTS)]
        ids = np.repeat(np.arange(int(mask.sum()), dtype=np.int64), N_SLOTS)
        valid = np.isfinite(ys) & np.isfinite(fs).all(axis=1)
        y, x, ids = ys[valid], fs[valid], ids[valid]
        if not len(y):
            raise ValueError(f"{panel.grid.root} {name}: no scored decisions")
        n_days = int(mask.sum())
        counts = session_block_counts(n_days)
        point = np.ones((1, n_days), dtype=np.int32)
        observed = bootstrap_rank_correlations(y, x, ids, point)[0]
        boot = bootstrap_rank_correlations(y, x, ids, counts)
        for j, result in enumerate(scores):
            result[name] = _ic_score(float(observed[j]), boot[:, j], len(y), n_days)
    return scores


@dataclass(frozen=True, slots=True, kw_only=True)
class Ledger:
    """Selected entries, as-of-close gross yield bp, and missing entry attempts."""

    rows: IntArray
    side: FloatArray
    gross_bp: FloatArray
    entry_price: FloatArray
    missing_entry: int


def trade_ledger(
    panel: Panel,
    forecast_bp: FloatArray,
    threshold_bp: FloatArray,
    *,
    latency: int = LATENCY,
) -> Ledger:
    """Apply the threshold at decision t, entering/exiting at scheduled closes within the cutoff.

    Both endpoints use the last available close in the session. An entry without a prior close
    is skipped. An unavailable exit leaves the trade unpriced and disables later trades that day.
    """
    exits = DECISIONS + latency + panel.horizon
    qualifies = (np.abs(forecast_bp) >= threshold_bp) & (forecast_bp != 0.0)
    qualifies = qualifies.reshape(-1, N_SLOTS) & (exits <= FLAT)
    entered: list[int] = []
    missing_entry = 0
    active_day, busy_until = -1, -1
    for row in np.flatnonzero(qualifies):
        day, slot = divmod(int(row), N_SLOTS)
        if active_day == day and DECISIONS[slot] < busy_until:
            continue
        entry, exit_ = SLOT_COLS[slot] + latency, exits[slot] - FIRST_MINUTE
        if not np.isfinite(panel.grid.prices[day, entry]):
            missing_entry += 1
            continue
        entered.append(int(row))
        active_day = day
        busy_until = int(exits[slot]) if np.isfinite(panel.grid.prices[day, exit_]) else FLAT
    rows = np.asarray(entered, dtype=np.int64)
    days, slots = np.divmod(rows, N_SLOTS)
    prices = panel.grid.prices[days, SLOT_COLS[slots] + latency]
    side = np.sign(forecast_bp[rows])
    gross = side * price_up_bp(
        panel.grid.prices[days, exits[slots] - FIRST_MINUTE], prices, panel.grid.root
    )
    return Ledger(
        rows=rows, side=side, gross_bp=gross, entry_price=prices, missing_entry=missing_entry
    )


class Money(TypedDict):
    """Trading results in root-specific round trips at the registered DV01."""

    sessions: int
    pnl_sessions: int
    trades: int
    priced_trades: int
    missed_entries: int
    unpriced_exits: int
    trades_per_day: float
    order_turnover_dv01_usd_per_day: float
    gross_per_trade_rt: float
    net_per_trade_rt: float
    daily_gross_mean_rt: float
    daily_gross_nw_t: float
    daily_net_mean_rt: float
    daily_net_nw_t: float
    net_hit_rate: float


class HourPnL(TypedDict):
    """Net and gross sums of priced trades whose decision fell in one local hour."""

    hour_ny: int
    trades: int
    gross_sum_rt: float
    net_sum_rt: float


class Decile(TypedDict):
    """One forecast bucket, with realised targets in yield bp."""

    decile: int
    decisions: int
    realized_mean_bp: float


class PathRow(TypedDict):
    """Descriptive signed trade-aligned cumulative return at a single minute offset."""

    minutes_from_entry: int
    trades: int
    gross_mean_rt: float
    ci_lo_rt: float
    ci_hi_rt: float


class Importance(TypedDict):
    """Loss in pooled Spearman IC after shuffling an input in each prediction year."""

    feature: str
    mean_ic_drop: float
    sd_ic_drop: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Diagnostics:
    """Non-selection diagnostics for the chosen configuration."""

    deciles: list[Decile]
    hours: list[HourPnL]
    worst_day: str | None
    worst_day_net_rt: float
    best_day: str | None
    best_day_share_of_positive_daily_net: float
    best_event_overlap_trade_net_rt: float
    best_event_overlap_trade_share_of_positive_net: float
    daily_net_own_return_correlation: float
    net_mean_without_best_1pct_trades_rt: float
    leave_one_year_out_daily_net_mean_rt: dict[str, float]
    impulse_response_2016_2018: list[PathRow]


@dataclass(frozen=True, slots=True, kw_only=True)
class Chosen:
    """OOS metrics of one fixed specification for the main rule and declared diagnostics."""

    ic: dict[str, ICScore]
    annual_fits: tuple[FitAudit, ...]
    primary: Money
    secondary_3rt: Money
    later_entry: Money
    tick_v1_stress: Money
    diagnostics: Diagnostics


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One pre-registered numerical trial, before selection."""

    spec: Spec
    ic: dict[str, ICScore]


@dataclass(frozen=True, slots=True, kw_only=True)
class HorizonStudy:
    """A horizon's tuning candidates, chosen model and supplementary evaluations."""

    variants: tuple[Variant, ...]
    choice: Spec
    zn: Chosen
    hashes: dict[str, dict[str, str]]
    importance: list[Importance]
    block_f: Chosen | None
    replications: dict[str, Chosen]


def _mean(values: FloatArray) -> float:
    clean = values[np.isfinite(values)]
    return float(clean.mean()) if len(clean) else math.nan


def _daily(values: FloatArray, ledger: Ledger, n_sessions: int) -> FloatArray:
    days = ledger.rows // N_SLOTS
    marked = np.isfinite(values)
    totals = np.bincount(days[marked], weights=values[marked], minlength=n_sessions).astype(float)
    totals[days[~marked]] = np.nan
    return totals


def _tuning(grid: Grid) -> BoolArray:
    return np.asarray([day.year in YEARS for day in grid.dates], dtype=bool)


def money_statistics(
    panel: Panel, ledger: Ledger, rt_bp: float, trade_cost_bp: float | FloatArray
) -> Money:
    """Summarise priced trades, and complete tuning sessions including zero-trade days."""
    gross = ledger.gross_bp / rt_bp
    net = (ledger.gross_bp - trade_cost_bp) / rt_bp
    tuning = _tuning(panel.grid)
    n = int(tuning.sum())
    daily_net = _daily(net, ledger, len(tuning))[tuning]
    daily_gross = _daily(gross, ledger, len(tuning))[tuning]
    priced = np.isfinite(net)
    trades = len(net)
    return {
        "sessions": n,
        "pnl_sessions": int(np.isfinite(daily_net).sum()),
        "trades": trades,
        "priced_trades": int(priced.sum()),
        "missed_entries": ledger.missing_entry,
        "unpriced_exits": int((~priced).sum()),
        "trades_per_day": trades / n,
        "order_turnover_dv01_usd_per_day": 2.0 * DV01_USD * trades / n,
        "gross_per_trade_rt": _mean(gross),
        "net_per_trade_rt": _mean(net),
        "daily_gross_mean_rt": _mean(daily_gross),
        "daily_gross_nw_t": nw_t(daily_gross, lag=5),
        "daily_net_mean_rt": _mean(daily_net),
        "daily_net_nw_t": nw_t(daily_net, lag=5),
        "net_hit_rate": _mean((net[priced] > 0.0).astype(float)),
    }


def _forecast_deciles(bp: FloatArray, target_bp: FloatArray) -> list[Decile]:
    keep = np.isfinite(bp) & np.isfinite(target_bp)
    sorted_rows = np.argsort(bp[keep], kind="stable")
    realized = target_bp[keep]
    return [
        {"decile": i, "decisions": len(rows), "realized_mean_bp": _mean(realized[rows])}
        for i, rows in enumerate(np.array_split(sorted_rows, 10), start=1)
    ]


def _hours(ledger: Ledger, rt_bp: float) -> list[HourPnL]:
    gross = ledger.gross_bp / rt_bp
    hour = DECISIONS[ledger.rows % N_SLOTS] // 60
    out: list[HourPnL] = []
    for h in range(8, 15):
        priced = (hour == h) & np.isfinite(gross)
        total = float(gross[priced].sum())
        n = int(priced.sum())
        out.append({"hour_ny": h, "trades": n, "gross_sum_rt": total, "net_sum_rt": total - n})
    return out


def _impulse_response(panel: Panel, ledger: Ledger, rt_bp: float) -> list[PathRow]:
    grid = panel.grid
    days, slots = np.divmod(ledger.rows, N_SLOTS)
    offsets = np.arange(-30, panel.horizon + 31, GRID_STEP)
    path = grid.prices[days[:, None], (SLOT_COLS[slots] + LATENCY)[:, None] + offsets]
    signed = (
        ledger.side[:, None] * price_up_bp(path, ledger.entry_price[:, None], grid.root) / rt_bp
    )
    keep = np.isfinite(signed)
    batch = np.zeros((len(grid.dates), len(offsets)))
    numbers = np.zeros_like(batch)
    np.add.at(batch, days, np.where(keep, signed, 0.0))
    np.add.at(numbers, days, keep)
    tuning = _tuning(grid)
    weights = session_block_counts(int(tuning.sum())).astype(float)
    boot_n = weights @ numbers[tuning]
    draws = np.full(boot_n.shape, np.nan)
    np.divide(weights @ batch[tuning], boot_n, out=draws, where=boot_n > 0)
    out: list[PathRow] = []
    for j, offset in enumerate(offsets):
        boot = draws[np.isfinite(draws[:, j]), j]
        band = np.quantile(boot, [0.025, 0.975]) if len(boot) else (math.nan, math.nan)
        out.append(
            {
                "minutes_from_entry": int(offset),
                "trades": int(keep[:, j].sum()),
                "gross_mean_rt": _mean(signed[:, j]),
                "ci_lo_rt": float(band[0]),
                "ci_hi_rt": float(band[1]),
            }
        )
    return out


def _paired_corr(x: FloatArray, y: FloatArray) -> float:
    keep = np.isfinite(x) & np.isfinite(y)
    x, y = x[keep], y[keep]
    if len(x) < 2 or x.std() <= 0.0 or y.std() <= 0.0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


def _rank_correlations(x: FloatArray, y: FloatArray) -> float:
    return _paired_corr(cast("FloatArray", rankdata(x)), cast("FloatArray", rankdata(y)))


def _best_share(value: float, sample: FloatArray) -> float:
    positive = float(sample[sample > 0.0].sum())
    return value / positive if value > 0.0 and positive > 0.0 else math.nan


def _extreme_day(
    dates: tuple[date, ...],
    daily: FloatArray,
    *,
    worst: bool,
) -> tuple[str | None, float]:
    if not np.isfinite(daily).any():
        return None, math.nan
    idx = int(np.nanargmin(daily) if worst else np.nanargmax(daily))
    return dates[idx].isoformat(), float(daily[idx])


def _trimmed_daily(net: FloatArray, ledger: Ledger, tuning: BoolArray) -> float:
    priced = np.flatnonzero(np.isfinite(net))
    order = np.argsort(-net[priced], kind="stable")
    remove = priced[order[: math.ceil(0.01 * len(priced))]]
    trimmed = net.copy()
    trimmed[remove] = 0.0
    return _mean(_daily(trimmed, ledger, len(tuning))[tuning])


def _diagnostics(panel: Panel, forecast: Forecast, ledger: Ledger, rt_bp: float) -> Diagnostics:
    grid = panel.grid
    net = ledger.gross_bp / rt_bp - 1.0
    tuning = _tuning(grid)
    daily = _daily(net, ledger, len(tuning))
    daily[~tuning] = np.nan
    years = np.asarray([day.year for day in grid.dates])
    worst_day, worst = _extreme_day(grid.dates, daily, worst=True)
    best_day, best = _extreme_day(grid.dates, daily, worst=False)
    event = panel.raw["evt_in_h"].to_numpy(dtype=bool)[ledger.rows] & np.isfinite(net)
    top_event = float(net[event].max()) if event.any() else math.nan
    own = price_up_bp(
        grid.prices[:, MARK - FIRST_MINUTE], grid.prices[:, ANCHOR - FIRST_MINUTE], grid.root
    )
    return Diagnostics(
        deciles=_forecast_deciles(forecast.bp, panel.target_bp.reshape(-1)),
        hours=_hours(ledger, rt_bp),
        worst_day=worst_day,
        worst_day_net_rt=worst,
        best_day=best_day,
        best_day_share_of_positive_daily_net=_best_share(best, daily),
        best_event_overlap_trade_net_rt=top_event,
        best_event_overlap_trade_share_of_positive_net=_best_share(top_event, net),
        daily_net_own_return_correlation=_paired_corr(daily, own),
        net_mean_without_best_1pct_trades_rt=_trimmed_daily(net, ledger, tuning),
        leave_one_year_out_daily_net_mean_rt={str(y): _mean(daily[years != y]) for y in YEARS},
        impulse_response_2016_2018=_impulse_response(panel, ledger, rt_bp),
    )


def evaluate_rules(
    panel: Panel,
    forecast: Forecast,
    rt_bp: float,
    scores: dict[str, ICScore],
) -> Chosen:
    """Score trading rules and fixed execution sensitivities without changing the predictions."""
    primary = trade_ledger(panel, forecast.bp, forecast.threshold_bp)
    secondary = trade_ledger(panel, forecast.bp, np.full(len(forecast.bp), 3.0 * rt_bp))
    slower = trade_ledger(panel, forecast.bp, forecast.threshold_bp, latency=LATENCY + 1)
    spec = TREASURY_FUTURES[panel.grid.root]
    # One price tick plus USD 2.50 per contract; divide by actual entry price using the same proxy.
    stress_points = spec.tick + 2.50 / spec.point_usd
    tick_bp = stress_points / primary.entry_price * 1e4 / DURATIONS[panel.grid.root]
    return Chosen(
        ic=scores,
        annual_fits=forecast.annual_fits,
        primary=money_statistics(panel, primary, rt_bp, rt_bp),
        secondary_3rt=money_statistics(panel, secondary, rt_bp, rt_bp),
        later_entry=money_statistics(panel, slower, rt_bp, rt_bp),
        tick_v1_stress=money_statistics(panel, primary, rt_bp, tick_bp),
        diagnostics=_diagnostics(panel, forecast, primary, rt_bp),
    )


def permutation_importance(
    panel: Panel,
    folds: Sequence[Fold],
    models: Sequence[Predictor],
    forecast: Forecast,
) -> list[Importance]:
    """Return the top 15 pooled IC drops from three seeded shuffles within each prediction year."""
    rng = np.random.default_rng(SEED)
    y = panel.target_bp.reshape(-1)
    score_rows = np.isfinite(y) & np.isfinite(forecast.bp)
    base = _rank_correlations(forecast.bp[score_rows], y[score_rows])
    shuffle_index = [
        tuple(rng.permutation(len(fold.test_x)) for fold in folds) for _ in range(PERMUTATIONS)
    ]
    complete = tuple(np.isfinite(y[fold.test_rows]) for fold in folds)
    predict = tuple(
        _permutation_predictor(model, fold.test_x, valid)
        for fold, model, valid in zip(folds, models, complete, strict=True)
    )
    importance: list[Importance] = []
    for col, name in enumerate(panel.raw.columns):
        drops = [
            base
            - _rank_correlations(
                np.concatenate(
                    [score(col, order) for score, order in zip(predict, orders, strict=True)]
                ),
                y[score_rows],
            )
            for orders in shuffle_index
        ]
        importance.append(
            {
                "feature": str(name),
                "mean_ic_drop": _mean(np.asarray(drops)),
                "sd_ic_drop": float(np.std(drops, ddof=1)),
            }
        )
    return sorted(importance, key=lambda row: -row["mean_ic_drop"])[:15]


def _permutation_predictor(
    model: Predictor,
    matrix: FeatureMatrix,
    valid: BoolArray,
) -> Callable[[int, IntArray], FloatArray]:
    if isinstance(model, HistGradientBoostingRegressor):
        return _boost_permutation_predictor(model, matrix, valid)
    x = matrix[valid]

    def predict(feature: int, order: IntArray) -> FloatArray:
        changed = x.copy()
        changed[:, feature] = matrix[order[valid], feature]
        return model.predict(changed)

    return predict


def _boost_permutation_predictor(
    model: HistGradientBoostingRegressor,
    matrix: FeatureMatrix,
    valid: BoolArray,
) -> Callable[[int, IntArray], FloatArray]:
    # With numerical inputs and squared error, a tree is affected only by its split features.
    # Cache the other predictions and add every tree in sklearn's order to preserve tied ranks.
    x = matrix[valid].astype(np.float64, order="C")
    trees = [stage[0] for stage in model._predictors]
    baseline = float(model._baseline_prediction.item())
    categories, feature_map = model._bin_mapper.make_known_categories_bitsets()
    splits = [frozenset(tree.nodes["feature_idx"][tree.nodes["is_leaf"] == 0]) for tree in trees]
    original = [tree.predict(x, categories, feature_map, 1) for tree in trees]

    def predict(feature: int, order: IntArray) -> FloatArray:
        changed = x.copy()
        changed[:, feature] = matrix[order[valid], feature]
        forecast = np.full(len(changed), baseline)
        for tree, uses, base in zip(trees, splits, original, strict=True):
            forecast += (
                tree.predict(changed, categories, feature_map, 1) if feature in uses else base
            )
        return forecast

    np.testing.assert_array_equal(predict(0, np.arange(len(matrix))), model.predict(matrix[valid]))
    return predict


def _input_summary(panel: Panel) -> pd.DataFrame:
    years = np.repeat([d.year for d in panel.grid.dates], N_SLOTS)
    rows = []
    for year in range(START.year, END.year + 1):
        take = years == year
        values = panel.raw.loc[take]
        count = values.count()
        n_grid = len(values)
        share_missing = 1.0 - count / n_grid if n_grid else np.nan
        post_fill_count = panel.filled.loc[take].count()
        rows.append(
            pd.DataFrame(
                {
                    "horizon": panel.horizon,
                    "year": year,
                    "input": values.columns,
                    "n_grid": n_grid,
                    "n": count,
                    "mean": values.mean(),
                    "sd": values.std(ddof=1),
                    "share_missing": share_missing,
                    "n_after_ffill": post_fill_count,
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def _grid_summary(panels: Mapping[int, Panel]) -> pd.DataFrame:
    rows = []
    for horizon, panel in panels.items():
        grid = panel.grid
        status_years = pd.Index(grid.status.index).map(lambda day: day.year)
        kept_years = np.asarray([day.year for day in grid.dates])
        for year in range(START.year, END.year + 1):
            status = grid.status.loc[status_years == year].value_counts()
            counts = {
                f"sessions_{k}": int(status.get(k, 0))
                for k in (
                    "kept",
                    "roll",
                    "no_day_bars",
                    "half_day",
                    "low_coverage",
                    "non_weekday",
                )
            }
            targets = panel.target_bp[kept_years == year]
            scored = int(np.isfinite(targets).sum())
            rows.append(
                {
                    "root": grid.root,
                    "horizon": horizon,
                    "year": year,
                    "sessions_total": int(status.sum()),
                    **counts,
                    "decisions": targets.size,
                    "scored_decisions": scored,
                    "missing_target": targets.size - scored,
                }
            )
    return pd.DataFrame(rows)


def _evaluate_fixed(panel: Panel, spec: Spec, cost_bp: float) -> Chosen:
    logging.getLogger(__name__).info(
        "%s %sm: frozen %s/%s with %d inputs",
        panel.grid.root,
        panel.horizon,
        spec.model,
        spec.value,
        len(panel.raw.columns),
    )
    folds = tuple(annual_fold(panel, year) for year in YEARS)
    forecast, _ = chosen_forecast(folds, spec, len(panel.raw))
    scores = score_ic(panel, forecast.bp[:, None])[0]
    return evaluate_rules(panel, forecast, cost_bp, scores)


def _tune(panel: Panel, cost_bp: float) -> HorizonStudy:
    logger = logging.getLogger(__name__)
    folds = tuple(annual_fold(panel, year) for year in YEARS)
    forecasts = grid_forecasts(folds, len(panel.raw))
    logger.info("ZN %sm: annual fits complete, bootstrapping the eight variants", panel.horizon)
    scores = score_ic(panel, forecasts)
    variants = tuple(
        Variant(spec=spec, ic=score) for spec, score in zip(SPECS, scores, strict=True)
    )
    comparable = [i for i, score in enumerate(scores) if math.isfinite(score["pooled"]["ic"])]
    if not comparable:
        raise ValueError(f"ZN {panel.horizon}m: all pooled ICs are undefined")
    winner = max(comparable, key=lambda i: scores[i]["pooled"]["ic"])
    choice = SPECS[winner]
    forecast, models = chosen_forecast(folds, choice, len(panel.raw))
    np.testing.assert_allclose(forecast.bp, forecasts[:, winner], rtol=1e-12, atol=1e-12)
    zn = evaluate_rules(panel, forecast, cost_bp, scores[winner])
    logger.info(
        "ZN %sm: scoring permutation importance for %s/%s",
        panel.horizon,
        choice.model,
        choice.value,
    )
    importance = permutation_importance(panel, folds, models, forecast)
    return HorizonStudy(
        variants=variants,
        choice=choice,
        zn=zn,
        hashes={
            str(fold.audit["predicted_year"]): _matrix_hash(fold, panel.grid.times)
            for fold in folds
        },
        importance=importance,
        block_f=None,
        replications={},
    )


type JsonValue = str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None


def _json_safe(value: object) -> JsonValue:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is None or isinstance(value, str | int | bool):
        return value
    raise TypeError(f"Unsupported result type: {type(value).__name__}")


def _json(value: object, *, indent: int | None = None) -> str:
    return json.dumps(_json_safe(value), indent=indent, allow_nan=False)


def _num(value: float, places: int = 4) -> str:
    return f"{value:.{places}f}" if math.isfinite(value) else "n/a"


def _ic_cell(value: ICScore) -> str:
    return f"{_num(value['ic'], 5)} ({_num(value['bootstrap_t'], 2)})"


def _table(head: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    return [
        "| " + " | ".join(head) + " |",
        "|" + "|".join(" --- " for _ in head) + "|",
        *("| " + " | ".join(str(x) for x in row) + " |" for row in rows),
    ]


def _money_row(label: str, money: Money) -> tuple[object, ...]:
    return (
        label,
        money["trades"],
        f"{money['pnl_sessions']}/{money['sessions']}",
        _num(money["trades_per_day"], 3),
        _num(money["gross_per_trade_rt"]),
        _num(money["net_per_trade_rt"]),
        _num(money["daily_net_mean_rt"]),
        _num(money["daily_net_nw_t"], 2),
        _num(money["daily_gross_nw_t"], 2),
        _num(money["net_hit_rate"]),
        _num(money["order_turnover_dv01_usd_per_day"], 0),
        money["missed_entries"],
        money["unpriced_exits"],
    )


READINGS: Final = (
    "**Bars and sample.** TA-SCAN front IDs use prior-session volume. Vendor timestamps are bar "
    "starts, so the close becomes available one minute later. For each traded root, session "
    "screening uses the roll flag or a changed front ID, then missing daytime data, last observed "
    "daytime close before 15:00 New York, then fewer than 360 of the 400 bars starting at "
    "08:20-14:59. The early-close classification uses observed bars and could also flag an "
    "outage. Weekends are excluded from the calendar, including the extract's Sunday row. The "
    "first front session in the extract is 2010-06-08. Session screening defines the research "
    "sample with full-day coverage information. It would require a separately specified live "
    "eligibility rule.",
    "**Grid and flat cutoff.** The registration specifies both a 14:25 decision and 14:55 flat. "
    "At 30 minutes the 14:25 target ends at 14:56 after the required one-minute fill delay. "
    "That decision remains on the forecast grid and is ineligible for trades. The 30-minute "
    "rule's last eligible decision is 14:20. Positions are busy from the scheduled entry until "
    "the exit close and decisions during that interval are skipped. The entry and exit prices "
    "are the last completed closes as of their scheduled endpoints. The P&L diagnostics use "
    "priced trades. Turnover counts two orders of USD 3k DV01 per accepted entry and is averaged "
    "over all eligible days.",
    "**A and B.** Take the last completed close at or before each return endpoint. The "
    "registered `sprev15` is "
    "the explicit prior-session mark comparison, using the immediately preceding weekday "
    "front session's 15:00 as-of close and requiring the same front ID. All intraday returns "
    "and targets stay in one session and contract. Auxiliary-root rolls do not exclude the "
    "traded root's session. OLS uses an intercept and listwise-complete 5-minute rows pooled "
    "over the 60 prior eligible grid sessions. The residual subtracts the two slopes only. "
    "Parquet columns are in Databento price units. Treasury inputs use the registered durations "
    "and cross-asset inputs are log price bp.",
    "**C and E.** RV is the square root of the sum of 30 squared one-minute yield-bp returns. "
    "Volume sums the same 30 minutes. A minute without a bar carries the price and contributes "
    "zero volume. Both divide by the same-slot median of finite values over the preceding 20 "
    "eligible sessions. The range "
    "uses bar highs and lows, with 18:00-08:20 New York overnight and 08:20 to the decision "
    "during the day. Position is clipped to [0, 1] and a zero-width range gives a missing "
    "position. The overnight width is high/low - 1 in yield bp. The previous target is the "
    "most recent grid label whose scheduled exit is strictly before t. The session sum begins "
    "at 08:20 and accumulates as-of-close 5-minute returns.",
    "**D.** Read `time_et` for BLS, `closing_time_comp` for Note and Bond auctions with "
    "floating-rate notes excluded, `statement_et` for scheduled FOMC, and `closeTime` for "
    "outright Treasury bill, coupon and TIPS operations. A coincident event gives both distances "
    "zero. The event flag covers (t, t+h]. Month end counts intervening weekday Treasury "
    "front sessions, including screened-out dates and excluding the decision date. Refunding "
    "weeks start Monday and use nominal 10-year auctions in February, May, August and November. "
    "Historical schedules are treated as known. The extract does not carry vintage "
    "timestamps for announcements or changes.",
    "**F and replication.** Use timely OI from the preceding Treasury session's ZN front, "
    "or from the next contract in the dated volume schedule when the front has no live "
    "options. OI, definitions and the futures settlement must be available by 08:20 New York. "
    "Both inputs use the same live strikes within one point of that settlement. Gamma sums "
    "unsigned OI times Black-76 gamma from the latest timely IV for the series and the time "
    "from 08:20 to expiry. A series with no timely IV uses the latest fully published date's "
    "median ATM IV. Gamma is missing when there is no timely IV for the proxy. ZF and ZB "
    "refit the ZN-selected estimator and parameter with their own grid screen, target, C-state "
    "and E-history. A and B retain their registered roots and the curve residual remains a ZN "
    "input. Each replication uses its own root's desk round trip.",
    "**Transforms and inference.** CSV `n` counts finite raw inputs before imputation and "
    "`sd` is sample SD. Forward-filling happens on the decision grid within each session. "
    "Fit moments use only rows with available, matured training labels. The registered expanding "
    "train-fit winsor limits and population-SD z-scores avoid learning the distribution of "
    "the test year. Remaining missing z-scores are zero. Hashes use the canonical input order "
    "in `feature_order` and the entire standardised year grid in UTC order. The arrays are "
    "little-endian float32 in row-major order, with positive zero. A second hash encodes the "
    "same values rounded to six decimals as little-endian float64. A third hashes little-endian "
    "int64 decision UTC nanoseconds. Pooled IC "
    "is computed over all scored decisions. Bootstrap draws sample noncircular overlapping "
    "five-session blocks with replacement, truncating to the original session count and "
    "re-ranking all sampled observations with midranks. Bootstrap t is IC divided by the "
    "sample SD of 2,000 draws. Maximum pooled IC chooses the model. An exact tie takes the "
    "first registered grid entry. Decile ties are ordered by decision time to keep counts "
    "balanced. Permutation importance shuffles one standardised column within a predicted "
    "year, three times with a fixed seed and without refitting. It measures model reliance "
    "under these shuffles.",
    "**Economics and diagnostics.** Round-trip multiples use desk-v1 at USD 3k DV01 per "
    "order. The five-lag Newey-West t uses daily net with zero-trade sessions included. "
    "Hourly P&L is a sum attributed to the decision hour. Concentration shares use positive "
    "net P&L in the stated day or trade denominator. The later-entry sensitivity moves both "
    "fills by one bar and keeps the horizon, forecasts and thresholds fixed. The tick-v1 "
    "stress charges one contract tick from the library's static contracts table and USD 2.50 "
    "per contract, converted with the entry price and duration proxy. The trade-aligned path "
    "uses completed entries and as-of "
    "closes, with pointwise five-session-block 95% bands. Book-sleeve P&L and intraminute "
    "spread and depth are absent from the extract. Daily own-return correlations use the "
    "08:20-15:00 move. The only OOS regime available in this round is 2016-2018.",
)


def _diagnostic_lines(diag: Diagnostics) -> list[str]:
    return [
        f"Worst day {diag.worst_day or 'n/a'}, {_num(diag.worst_day_net_rt)} RT. "
        f"Best day {diag.best_day or 'n/a'}, "
        f"{_num(100.0 * diag.best_day_share_of_positive_daily_net, 2)}% of positive daily net. "
        f"Best event-overlap trade {_num(diag.best_event_overlap_trade_net_rt)} RT, "
        f"{_num(100.0 * diag.best_event_overlap_trade_share_of_positive_net, 2)}% "
        "of positive trade net.",
        f"Daily net mean without the best 1% of trades "
        f"{_num(diag.net_mean_without_best_1pct_trades_rt)} RT. Daily net P&L correlation with "
        f"the root's daily return {_num(diag.daily_net_own_return_correlation)}.",
        "",
        "Daily net mean in RT after omitting each tuning year.",
        "",
        *_table(
            ("Omitted year", "Net/day"),
            [
                (year, _num(value))
                for year, value in diag.leave_one_year_out_daily_net_mean_rt.items()
            ],
        ),
        "",
        "Forecast deciles on all scored ZN decisions.",
        "",
        *_table(
            ("Decile", "Decisions", "Realized mean (yield bp)"),
            [(r["decile"], r["decisions"], _num(r["realized_mean_bp"])) for r in diag.deciles],
        ),
        "",
        "Priced primary trades by decision hour, New York time.",
        "",
        *_table(
            ("Hour", "Trades", "Gross RT", "Net RT"),
            [
                (
                    f"{r['hour_ny']:02d}:00",
                    r["trades"],
                    _num(r["gross_sum_rt"]),
                    _num(r["net_sum_rt"]),
                )
                for r in diag.hours
            ],
        ),
        "",
        "Primary trade-aligned signed cumulative move in 2016-2018.",
        "",
        *_table(
            ("Minutes from entry", "Trades with mark", "Gross mean RT", "95% lower", "95% upper"),
            [
                (
                    r["minutes_from_entry"],
                    r["trades"],
                    _num(r["gross_mean_rt"]),
                    _num(r["ci_lo_rt"]),
                    _num(r["ci_hi_rt"]),
                )
                for r in diag.impulse_response_2016_2018
            ],
        ),
        "",
    ]


def _horizon_lines(horizon: int, study: HorizonStudy) -> list[str]:
    periods = (*map(str, YEARS), "pooled")
    choices = {"ZN": study.zn} | study.replications
    if study.block_f is not None:
        choices["ZN + F"] = study.block_f
    return [
        f"## {horizon}-minute target",
        "",
        f"Maximum pooled IC selects **{study.choice.model}, {study.choice.value}**. "
        "Cells show Spearman IC (bootstrap t). M1 values are penalty multipliers of training "
        "row count. M2 values are iteration counts.",
        "",
        *_table(
            ("Model", "Value", *periods),
            [
                (trial.spec.model, trial.spec.value, *(_ic_cell(trial.ic[y]) for y in periods))
                for trial in study.variants
            ],
        ),
        "",
        "Selected pipeline by target. The ZF and ZB rows use the same selected configuration.",
        "",
        *_table(
            ("Target", *periods),
            [
                (root, *(_ic_cell(result.ic[y]) for y in periods))
                for root, result in choices.items()
            ],
        ),
        "",
        "RT is one round trip for the target root. P&L days are complete daily P&L observations "
        "over eligible tuning days. Turnover is USD DV01 of orders per eligible day.",
        "",
        *_table(
            (
                "Rule",
                "Trades",
                "P&L days",
                "Trades/day",
                "Gross/trade RT",
                "Net/trade RT",
                "Net/day RT",
                "Net NW t",
                "Gross NW t",
                "Net hit rate",
                "Turnover",
                "Missed entries",
                "Unpriced exits",
            ),
            [
                _money_row(f"{root} {label}", value)
                for root, result in choices.items()
                for label, value in (
                    ("primary", result.primary),
                    ("3 RT", result.secondary_3rt),
                    ("later entry", result.later_entry),
                    ("tick-v1", result.tick_v1_stress),
                )
            ],
        ),
        "",
        *_diagnostic_lines(study.zn.diagnostics),
        "Top 15 inputs by loss in ZN pooled IC after permutation.",
        "",
        *_table(
            ("Input", "Mean IC drop", "SD across shuffles"),
            [
                (r["feature"], _num(r["mean_ic_drop"], 6), _num(r["sd_ic_drop"], 6))
                for r in study.importance
            ],
        ),
        "",
        "Standardised ZN matrix hashes.",
        "",
        *_table(
            ("Year", "SHA-256, float32", "SHA-256, rounded to six decimals"),
            [
                (y, f"`{v['float32_sha256']}`", f"`{v['round6_sha256']}`")
                for y, v in study.hashes.items()
            ],
        ),
        "",
    ]


def _reconciliation_lines(
    studies: Mapping[int, HorizonStudy],
    grid_counts: pd.DataFrame,
    matrix_summary: pd.DataFrame,
    f_coverage: Mapping[str, int],
    f_usage: Mapping[str, int],
) -> list[str]:
    raw_n = (
        matrix_summary.loc[matrix_summary["year"].isin(YEARS) & matrix_summary["horizon"].eq(15)]
        .groupby("input")["n"]
        .sum()
    )
    missing = (
        grid_counts.loc[grid_counts["root"].eq("ZN") & grid_counts["year"].isin(YEARS)]
        .groupby("horizon")["missing_target"]
        .sum()
    )
    # The comparison is to the initial codex-r1-20261207 run of this frozen extract.
    prior = (
        (15, "A-E", 0.01972, -0.61, studies[15].zn),
        (30, "A-E", 0.02706, 0.27, studies[30].zn),
        (15, "A-F", 0.02265, -0.64, studies[15].block_f),
        (30, "A-F", 0.02678, 0.99, studies[30].block_f),
    )
    return [
        "## Reconciliation with Claude, step 2",
        "",
        "The comparison uses the original Codex run on the same frozen extract. A-E selects "
        "one model per horizon by pooled tuning IC. The Block F refits use those selections.",
        "",
        "- **R4, scheduled clocks.** FOMC uses 12:30 and 14:15 where recorded in training. "
        "Coupon auctions use their recorded close, including 11:30. The extract labels some "
        "FRNs `Note`, so the floating-rate flag also filters them. In tuning, 792 minutes-to "
        "and 378 minutes-since auction values changed, along with 63 event flags at 15 minutes "
        "and 126 at 30. Fed Treasury operations use their recorded close times.",
        "- **R6, as-of returns and labels.** The last close within each endpoint's session "
        "and front contract feeds A-E returns, targets and the simulated fills. Finite raw "
        f"`ret_ZT_1m` rose from 41,851 to {raw_n['ret_ZT_1m']:,} tuning rows. Missing ZN "
        f"tuning labels fell from 323 to {missing[15]:,} at 15 minutes and from 325 to "
        f"{missing[30]:,} at 30 minutes. Eligibility still uses observed bar coverage.",
        "- **R8, sparse state windows.** An absent bar carries the close and contributes "
        "zero volume. Finite raw tuning rows rose from "
        f"49,464 to {raw_n['rv30_rel']:,} for `rv30_rel` and from "
        f"49,541 to {raw_n['vol30_rel']:,} for `vol30_rel`.",
        *(
            [
                "- **F3, registered columns.** Dropping total near-ATM OI reduced Block F "
                "from three inputs to two, calls less puts and OI-weighted gamma.",
                "- **F4, next contract.** The dated volume schedule supplied the next "
                f"contract for {f_usage['used_next_contract']:,} tuning sessions. Calls less "
                f"puts coverage rose from 681 to {f_coverage[OPTION_FEATURES[0]]:,} sessions.",
                "- **F2 and F5, timely IV and common option set.** "
                f"{f_usage['used_earlier_expiry_iv']:,} tuning sessions used an earlier "
                "published IV for at least one series. "
                f"{f_usage['used_median_iv']:,} used the timely median for at least one "
                "series with no published IV of its own. Measuring time to expiry at 08:20 "
                "and computing unsigned gamma for the same options as calls less puts raised "
                f"gamma coverage from 121 to {f_coverage[OPTION_FEATURES[1]]:,} sessions. "
                "Calls and puts both contributed positive gamma in the original build as well.",
            ]
            if f_coverage
            else []
        ),
        "- **Retained conventions.** IC uses the non-circular five-session bootstrap. "
        "The 30-minute trade rule stops decisions at 14:20. ZF and ZB keep the ZN curve "
        "residual inputs.",
        "",
        *_table(
            (
                "Horizon",
                "Inputs",
                "Pooled IC before → after",
                "Primary daily net NW t before → after",
            ),
            [
                (
                    f"{horizon}m",
                    inputs,
                    f"{ic:.5f} → {result.ic['pooled']['ic']:.5f}",
                    f"{net_t:.2f} → {result.primary['daily_net_nw_t']:.2f}",
                )
                for horizon, inputs, ic, net_t, result in prior
                if result is not None
            ],
        ),
        "",
    ]


def _report(
    studies: Mapping[int, HorizonStudy],
    grid_counts: pd.DataFrame,
    matrix_summary: pd.DataFrame,
    *,
    block_status: str,
    f_coverage: Mapping[str, int],
    f_usage: Mapping[str, int],
) -> str:
    totals = grid_counts.loc[grid_counts["horizon"] == HORIZONS[0]]
    totals = totals.groupby("root").sum(numeric_only=True)
    grid_columns = (
        "sessions_total",
        "sessions_kept",
        "sessions_roll",
        "sessions_half_day",
        "sessions_low_coverage",
        "sessions_non_weekday",
        "sessions_no_day_bars",
    )
    return "\n".join(
        [
            "# INTRA-1 round 1 development results",
            "",
            "**2016-2018 is the seen tuning sample.** The run used the frozen development "
            "extract. Model choices are provisional pending independent matrix reconciliation. "
            "[INTRA-1 pre-registration](../README.md)",
            "",
            block_status,
            "",
            *(
                _table(
                    ("Block F input", "2016-2018 sessions with a value"), list(f_coverage.items())
                )
                if f_coverage
                else []
            ),
            "",
            "## Session screen",
            "",
            *_table(
                (
                    "Root",
                    "Extract sessions",
                    "Kept",
                    "Roll",
                    "Half day",
                    "Low coverage",
                    "Weekend",
                    "No daytime bars",
                ),
                [
                    (root, *totals.loc[root, list(grid_columns)].to_numpy(dtype=np.int64))
                    for root in TRADED_ROOTS
                ],
            ),
            "",
            "`grid_counts.csv` gives the annual decision and label counts. `matrix_summary.csv` "
            "gives ZN raw-input summaries for each horizon and year.",
            "",
            *_reconciliation_lines(studies, grid_counts, matrix_summary, f_coverage, f_usage),
            *(
                line
                for horizon, study in studies.items()
                for line in _horizon_lines(horizon, study)
            ),
            "## Readings",
            "",
            *(line for bullet in READINGS for line in (f"- {bullet}", "")),
            "Event calendar provenance comes from the frozen extract metadata. "
            "[BLS release archive](https://www.bls.gov/bls/news-release/empsit.htm), "
            "[Treasury auction query]"
            "(https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/), "
            "[FRBSF monetary policy event database]"
            "(https://www.frbsf.org/research-and-insights/data-and-indicators/"
            "us-monetary-policy-event-study-database/), "
            "[New York Fed Treasury operations]"
            "(https://www.newyorkfed.org/markets/desk-operations/treasury-securities).",
            "",
            "Reproduce from the worktree with `USTALPHA_DATA_DIR` set to the development extract.",
            "",
            "```sh",
            "OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 uv run --locked python \\",
            "  research/signals/INTRA-1/codex/intra1.py",
            "```",
            "",
        ]
    )


def _trials(studies: Mapping[int, HorizonStudy], sha: str) -> str:
    rows = []
    for h, study in studies.items():
        for v in study.variants:
            selected = v.spec == study.choice
            row = {
                "candidate_id": f"INTRA-1/ZN/{h}m/{v.spec.model}/{v.spec.value}",
                "run_id": RUN_ID,
                "sample": "development",
                "window": "tuning_seen_2016_2018",
                "horizon": h,
                "model": v.spec.model,
                "hyperparameter": v.spec.value,
                "selected": selected,
                "ic": v.ic,
                "code": sha[:16],
                "cost_id": "desk-v1",
                "status": "ok" if math.isfinite(v.ic["pooled"]["ic"]) else "undefined_ic",
            }
            if selected:
                diagnostics = {"ZN": study.zn} | study.replications
                if study.block_f is not None:
                    diagnostics["ZN+F"] = study.block_f
                row["fixed_configuration_ic"] = {
                    root: result.ic for root, result in diagnostics.items() if root != "ZN"
                }
                row["gross_register"] = {
                    root: {
                        rule: {key: value for key, value in money.items() if "gross" in key}
                        for rule, money in (
                            ("primary", result.primary),
                            ("secondary_3rt", result.secondary_3rt),
                            ("later_entry", result.later_entry),
                        )
                    }
                    for root, result in diagnostics.items()
                }
            rows.append(_json(row))
    return "\n".join(rows) + "\n"


def _run_studies(
    primary: Mapping[int, Panel],
    replications: Mapping[str, Mapping[int, Panel]],
    options: Mapping[int, Panel],
    rt_bp: Mapping[str, float],
) -> dict[int, HorizonStudy]:
    with ProcessPoolExecutor(
        max_workers=WORKERS,
        mp_context=get_context("spawn"),
        initializer=_configure_logging,
    ) as pool:
        tunes = {h: pool.submit(_tune, panel, rt_bp["ZN"]) for h, panel in primary.items()}
        studies = {h: job.result() for h, job in tunes.items()}
        replicas = {
            h: {
                root: pool.submit(_evaluate_fixed, panels[h], study.choice, rt_bp[root])
                for root, panels in replications.items()
            }
            for h, study in studies.items()
        }
        option_fits = {
            h: pool.submit(_evaluate_fixed, panel, studies[h].choice, rt_bp["ZN"])
            for h, panel in options.items()
        }
        return {
            h: replace(
                studies[h],
                replications={root: job.result() for root, job in replicas[h].items()},
                block_f=option_fits[h].result() if h in option_fits else None,
            )
            for h in HORIZONS
        }


def run(extract: Path, output: Path) -> None:
    """Run and write the five aggregate artifacts beneath the worker folder."""
    logger = logging.getLogger(__name__)
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    manifest_sha = hashlib.sha256((extract / "MANIFEST.json").read_bytes()).hexdigest()
    schedule = load_rolls(extract)
    tapes = {
        root: load_tape(extract, root, schedule[root]) for root in (*TREASURIES, *CROSS_ASSETS)
    }
    calendar = load_calendar(extract)
    costs = desk_cost.load(extract / "desk_cost.toml")
    rt_bp = {root: costs[root].round_trip_bp(DV01_USD / 1000.0) for root in TRADED_ROOTS}
    if not all(math.isfinite(cost) and cost > 0.0 for cost in rt_bp.values()):
        raise ValueError("The development extract has an invalid decision-size cost")
    daily = load_options(extract, schedule["ZN"])
    block_status = (
        "Block F was unavailable because the extract lacks the options payload."
        if daily is None
        else "Block F is a secondary refit at the ZN-selected configuration."
    )

    panels = {
        root: build_panels(tapes, make_grid(root, tapes[root], schedule[root]), calendar)
        for root in TRADED_ROOTS
    }
    del tapes
    grid_counts = pd.concat([_grid_summary(group) for group in panels.values()], ignore_index=True)
    primary = panels.pop("ZN")
    logger.info(
        "ZN grid ready with %d kept sessions and %d inputs",
        len(primary[15].grid.dates),
        len(primary[15].raw.columns),
    )
    options = (
        {} if daily is None else {h: with_options(panel, daily) for h, panel in primary.items()}
    )
    studies = _run_studies(primary, panels, options, rt_bp)
    matrix_summary = pd.concat(
        [_input_summary(panel) for panel in (options or primary).values()], ignore_index=True
    )
    f_coverage = (
        {
            name: int(
                options[15]
                .raw.loc[np.repeat(_tuning(primary[15].grid), N_SLOTS), name]
                .iloc[::N_SLOTS]
                .count()
            )
            for name in OPTION_FEATURES
        }
        if options
        else {}
    )
    f_usage = {}
    if daily is not None:
        tuning_dates = [day for day in primary[15].grid.dates if day.year in YEARS]
        snapshots = daily.loc[daily["session_date"].isin(tuning_dates)]
        f_usage = {
            flag: int(snapshots[flag].sum())
            for flag in ("used_next_contract", "used_earlier_expiry_iv", "used_median_iv")
        }
    summary = {
        "sample": "development only, 2016-2018 tuning is seen and supplies no evidence",
        "development_window": [START.isoformat(), END.isoformat()],
        "seed": SEED,
        "bootstrap_draws": BOOT_DRAWS,
        "bootstrap_block_sessions": BLOCK_SESSIONS,
        "nw_daily_lags": 5,
        "cost_id": "desk-v1",
        "dv01_usd_per_order": DV01_USD,
        "block_f_status": block_status,
        "live_sleeve_correlation": "unavailable in development extract",
        "feature_order": list(primary[15].raw.columns),
        "code_sha256": sha,
        "extract_manifest_sha256": manifest_sha,
        "block_f_tuning_sessions_with_value": f_coverage,
        "block_f_tuning_sessions_by_iv_and_contract": f_usage,
        "horizons": {str(h): asdict(study) for h, study in studies.items()},
    }
    matrix_summary.to_csv(
        output / "matrix_summary.csv",
        index=False,
        float_format="%.12g",
    )
    grid_counts.to_csv(output / "grid_counts.csv", index=False)
    (output / "results.json").write_text(_json(summary, indent=2) + "\n")
    (output / "REPORT.md").write_text(
        _report(
            studies,
            grid_counts,
            matrix_summary,
            block_status=block_status,
            f_coverage=f_coverage,
            f_usage=f_usage,
        )
    )
    trials = output / "trials.jsonl"
    previous = trials.read_text().splitlines() if trials.is_file() else []
    history = "".join(f"{line}\n" for line in previous if json.loads(line)["run_id"] != RUN_ID)
    trials.write_text(history + _trials(studies, sha))
    logger.info("Wrote the development artifacts")


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")


def main() -> None:
    """Run with the explicit development extract from USTALPHA_DATA_DIR."""
    _configure_logging()
    run(Path(os.environ["USTALPHA_DATA_DIR"]), Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
