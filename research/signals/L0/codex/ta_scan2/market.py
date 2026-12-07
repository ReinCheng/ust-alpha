"""Development-only market inputs and causal bar aggregates for TA-SCAN wave 2."""

import csv
from dataclasses import dataclass
from datetime import date, datetime, time
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

type Floats = npt.NDArray[np.float64]
type Ints = npt.NDArray[np.int64]

NY = ZoneInfo("America/New_York")
LONDON = ZoneInfo("Europe/London")
FIRST = date(2010, 6, 7)
LAST = date(2018, 12, 31)
TN_FIRST = date(2016, 1, 11)
RTH_OPEN = 8 * 60 + 20
RTH = 400
OVERNIGHT = 860
END = 395
ENTRY_END = 370
IB = 60
OR15 = 15
OPEN, HIGH, LOW, CLOSE, VOLUME = range(5)
NAN = float("nan")
ROOTS = ("ZF", "ZN", "TN", "ZB", "UB")
DURATION = dict(zip(ROOTS, (4.4, 6.3, 8.0, 15.0, 22.0), strict=True))
# Outright minimum increments in price points, as in the UST instrument reference.
TICK = dict(zip(ROOTS, (1 / 128, 1 / 64, 1 / 64, 1 / 32, 1 / 32), strict=True))


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    """One front-contract session, with a dense minute clock and NaNs for unprinted bars."""

    day: date
    segment: int
    tick: float
    overnight: Floats
    rth: Floats
    post_rth: Floats


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """New York release dates and minutes relative to the RTH open."""

    release_0830: frozenset[date]
    statements: dict[date, int]
    auctions: frozenset[date]

    def quiet_windows(self, day: date) -> tuple[tuple[int, int], ...]:
        """Return half-open quiet windows in minutes relative to the RTH open."""
        windows = [(-20, 40), (95, 105)]
        if day in self.auctions:
            windows.append((250, 310))
        if day in self.statements:
            windows.append((min(310, self.statements[day] - 30), END))
        return tuple(sorted(windows))


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _minute(clock: str) -> int:
    parsed = time.fromisoformat(clock)
    return parsed.hour * 60 + parsed.minute - RTH_OPEN


def read_calendar(path: Path) -> Calendar:
    """Read event dates from the extract, with a 13:30 quiet start if a time is missing."""
    statements = {
        date.fromisoformat(row["date"]): 340
        for row in _rows(path / "fomc_dates.csv")
        if row["kind"] in {"statement", "unscheduled_statement"}
    }
    for row in _rows(path / "fomc_events.csv"):
        if row["statement_et"]:
            statements[date.fromisoformat(row["date"])] = _minute(row["statement_et"])
    return Calendar(
        release_0830=frozenset(
            date.fromisoformat(row["date"])
            for row in _rows(path / "us_bls_0830.csv")
            if row["time_et"] == "08:30"
        ),
        statements=statements,
        auctions=frozenset(
            date.fromisoformat(row["auction_date"])
            for row in _rows(path / "coupon_auctions_to_2018.csv")
        ),
    )


def _minute_grid(size: int, offsets: Ints, values: Floats, start: int) -> Floats:
    grid = np.full((size, 5), np.nan)
    valid = (offsets >= start) & (offsets < start + size)
    grid[offsets[valid] - start] = values[valid]
    return grid


def _validated_bars(frame: pd.DataFrame, root: str, columns: list[str]) -> tuple[Ints, Floats]:
    ts = pd.DatetimeIndex(frame["ts"])
    if str(ts.tz) != "UTC" or ts.hasnans or not ts.is_unique or not ts.is_monotonic_increasing:
        raise ValueError(f"{root}: expected unique, sorted UTC minute starts")
    if not (ts == ts.floor("min")).all():
        raise ValueError(f"{root}: timestamps are not aligned to minutes")
    local = ts.tz_convert(NY)
    minutes = np.asarray(local.hour * 60 + local.minute, dtype=np.int64)
    offsets = np.where(minutes >= 18 * 60, minutes - 1440, minutes) - RTH_OPEN
    values = np.asarray(frame[columns].to_numpy(), dtype=np.float64)
    if (
        not np.isfinite(values).all()
        or np.any(values[:, :4] <= 0)
        or np.any(values[:, VOLUME] < 0)
        or np.any(values[:, HIGH] < np.maximum(values[:, OPEN], values[:, CLOSE]))
        or np.any(values[:, LOW] > np.minimum(values[:, OPEN], values[:, CLOSE]))
    ):
        raise ValueError(f"{root}: invalid OHLCV")
    return offsets, values


def read_sessions(path: Path, root: str) -> list[Session]:
    """Validate UTC front-contract bars and return development RTH sessions in date order."""
    rolls = pd.read_parquet(path / "rolls.parquet", filters=[("root", "=", root)])
    front_days = pd.to_datetime(rolls["session_date"]).dt.date
    front_contracts = zip(rolls["front_id"], rolls["front_symbol"], strict=True)
    fronts = dict(zip(front_days, front_contracts, strict=True))
    if len(fronts) != len(rolls):
        raise ValueError(f"{root}: duplicate front-contract dates")
    columns = ["open", "high", "low", "close", "volume"]
    frame = pd.read_parquet(
        path / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "symbol", *columns],
    )
    if frame.empty:
        raise ValueError(f"{root}: empty extract")
    days = np.asarray(pd.to_datetime(frame["session_date"]).dt.date)
    if days.min() < FIRST or days.max() > LAST:
        raise ValueError(f"{root}: a date is outside the development window")
    offsets, values = _validated_bars(frame, root, columns)
    ids, symbols = frame["instrument_id"].to_numpy(), frame["symbol"].to_numpy()
    boundaries = np.r_[0, np.flatnonzero(days[1:] != days[:-1]) + 1, len(days)]
    sessions: list[Session] = []
    segment = 0
    previous = None
    for start, end in pairwise(boundaries):
        day = days[start]
        if root == "TN" and day < TN_FIRST:
            continue
        front = fronts[day]
        if previous != front:
            segment += 1
            previous = front
        if not (np.all(ids[start:end] == front[0]) and np.all(symbols[start:end] == front[1])):
            raise ValueError(f"{root}: bars disagree with front-contract record for {day}")
        clock = offsets[start:end]
        if np.any(np.diff(clock) <= 0):
            raise ValueError(f"{root}: minute clock is not increasing on {day}")
        prices = values[start:end]
        rth = _minute_grid(RTH, clock, prices, 0)
        if np.isfinite(rth[:, CLOSE]).any():
            sessions.append(
                Session(
                    day=day,
                    segment=segment,
                    tick=TICK[root],
                    overnight=_minute_grid(OVERNIGHT, clock, prices, -OVERNIGHT),
                    rth=rth,
                    post_rth=_minute_grid(120, clock, prices, RTH),
                )
            )
    if not sessions:
        raise ValueError(f"{root}: no eligible RTH sessions")
    return sessions


def aggregate(bars: Floats, size: int) -> Floats:
    """Reduce aligned minute groups to OHLCV, preserving empty bars as absent prices."""
    grouped = bars.reshape(-1, size, 5)
    present = np.isfinite(grouped[:, :, CLOSE])
    rows = np.arange(grouped.shape[0])
    first = present.argmax(axis=1)
    last = size - 1 - present[:, ::-1].argmax(axis=1)
    return np.column_stack(
        (
            grouped[rows, first, OPEN],
            np.fmax.reduce(grouped[:, :, HIGH], axis=1),
            np.fmin.reduce(grouped[:, :, LOW], axis=1),
            grouped[rows, last, CLOSE],
            np.nansum(grouped[:, :, VOLUME], axis=1),
        )
    )


def band(bars: Floats, start: int, end: int) -> tuple[float, float]:
    """Return low and high of a half-open interval, or NaNs if there are no prints."""
    return (
        float(np.fmin.reduce(bars[start:end, LOW], initial=np.nan)),
        float(np.fmax.reduce(bars[start:end, HIGH], initial=np.nan)),
    )


def touches(bars: Floats, level: float) -> npt.NDArray[np.bool_]:
    """Identify bars whose observed range contains a price level."""
    return (bars[:, LOW] <= level) & (bars[:, HIGH] >= level)


def vwap_bands(bars: Floats, anchor: int = 0) -> tuple[Floats, Floats]:
    """Return HLC3 VWAP and volume-weighted population sigma known at each bar close."""
    vwap = np.full(len(bars), np.nan)
    sigma = np.full(len(bars), np.nan)
    if anchor >= len(bars):
        return vwap, sigma
    hlc3 = bars[anchor:, [HIGH, LOW, CLOSE]].mean(axis=1)
    weight = bars[anchor:, VOLUME]
    positive = np.isfinite(hlc3) & (weight > 0)
    if positive.any():
        origin = hlc3[positive.argmax()]
        relative = np.where(positive, hlc3 - origin, 0.0)
        weights = np.where(positive, weight, 0.0)
        cumulative = np.cumsum(weights)
        mean = np.divide(
            np.cumsum(weights * relative), cumulative, out=vwap[anchor:], where=cumulative > 0
        )
        second = np.divide(
            np.cumsum(weights * relative**2), cumulative, out=sigma[anchor:], where=cumulative > 0
        )
        sigma[anchor:] = np.sqrt(np.maximum(second - mean**2, 0.0))
        vwap[anchor:] += origin
    return vwap, sigma


def anchored_vwap(bars: Floats, anchor: int) -> Floats:
    """Return the causal VWAP from the selected bar, with no line before the anchor."""
    return vwap_bands(bars, anchor)[0]


def profile(bars: Floats, tick: float) -> tuple[int, Floats]:
    """Return the origin tick and volume per tick, allocating each minute uniformly."""
    printed = np.isfinite(bars[:, LOW]) & (bars[:, VOLUME] > 0)
    if not printed.any():
        return 0, np.empty(0)
    low = np.rint(bars[printed, LOW] / tick).astype(np.int64)
    high = np.rint(bars[printed, HIGH] / tick).astype(np.int64)
    ordered = high >= low
    low, high = low[ordered], high[ordered]
    if not len(low):
        return 0, np.empty(0)
    origin = int(low.min())
    high, low = high - origin, low - origin
    allocation = bars[printed, VOLUME][ordered] / (high - low + 1)
    size = int(high.max()) + 2
    added = np.bincount(low, weights=allocation, minlength=size)
    removed = np.bincount(high + 1, weights=allocation, minlength=size)
    return origin, np.cumsum(added - removed)[:-1]


def _poc_index(volume: Floats) -> int:
    return int(np.flatnonzero(np.isclose(volume, volume.max(), rtol=1e-12, atol=1e-12))[0])


def point_of_control(bars: Floats, tick: float) -> float:
    """Return the lower price in a tie for the highest volume bin."""
    origin, volume = profile(bars, tick)
    return (origin + _poc_index(volume)) * tick if len(volume) else NAN


def value_area(bars: Floats, tick: float) -> tuple[float, float, float]:
    """Return VAL, POC and VAH in price points using the contiguous 70% area."""
    origin, volume = profile(bars, tick)
    if not len(volume):
        return NAN, NAN, NAN
    low = high = poc = _poc_index(volume)
    included = volume[poc]
    total = 0.70 * volume.sum()
    while included < total and (low > 0 or high < len(volume) - 1):
        down = volume[low - 1] if low else -1.0
        up = volume[high + 1] if high < len(volume) - 1 else -1.0
        if down >= up or np.isclose(down, up, rtol=1e-12, atol=1e-12):
            low -= 1
            included += down
        else:
            high += 1
            included += up
    return (origin + low) * tick, (origin + poc) * tick, (origin + high) * tick


def london_start(day: date) -> int:
    """Return 08:00 London on the New York RTH-relative minute clock."""
    local = datetime.combine(day, time(8), tzinfo=LONDON).astimezone(NY)
    return local.hour * 60 + local.minute - RTH_OPEN
