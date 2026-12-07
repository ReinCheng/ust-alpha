"""Read the frozen development extract and build the New York decision clock."""

from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

NY = ZoneInfo("America/New_York")
BAR_SIZES = (5, 15, 30, 60)
OPEN_MINUTE = 8 * 60 + 20
LAST_ENTRY = 14 * 60 + 30
CLOSE_MINUTE = 14 * 60 + 55
RTH_END = 15 * 60
TAPE_START = 8 * 60
OHLCV = ("open", "high", "low", "close", "volume")
DURATION = {"ZF": 4.4, "ZN": 6.3, "TN": 8.0, "ZB": 15.0, "UB": 22.0}
# CME Treasury futures outright MPIs, in price points. Source in REPORT.md.
TICK = {"ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Front minute bars, UTC session labels, and roll spell for every session."""

    minutes: pd.DataFrame
    dates: pd.DatetimeIndex
    spells: IntArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Session date flags used by the quiet rule."""

    fomc_dates: pd.DatetimeIndex
    auction_dates: pd.DatetimeIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class MinuteTape:
    """Observed NY 08:00-15:00 opens and closes indexed by session and wall minute."""

    opens: FloatArray
    closes: FloatArray
    last_close_minute: IntArray

    def open_at(self, minute: int) -> FloatArray:
        """Return observed opens in price points at this minute start."""
        return self.opens[:, minute - TAPE_START]

    def close_at(self, minute: int) -> FloatArray:
        """Return observed closes in price points available at this minute end."""
        return self.closes[:, minute - TAPE_START]


def wall_minutes(times: pd.DatetimeIndex) -> IntArray:
    """Return the New York wall-clock minute for each UTC timestamp."""
    local = times.tz_convert(NY)
    return np.asarray(local.hour * 60 + local.minute, dtype=np.int64)


def _dates(values: pd.Series) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True))


def load_calendar(extract: Path) -> Calendar:
    """Load the quiet-window date flags from the extract's calendars."""
    directory = extract / "calendars"
    fomc = pd.read_csv(directory / "fomc_dates.csv", usecols=["date"])
    auctions = pd.read_csv(directory / "coupon_auctions_to_2018.csv", usecols=["auction_date"])
    return Calendar(fomc_dates=_dates(fomc["date"]), auction_dates=_dates(auctions["auction_date"]))


def load_market(extract: Path, root: str, rolls: pd.DataFrame) -> Market:
    """Load and validate one root's development minute starts, with prices in points."""
    frame = pd.read_parquet(extract / "bars_1m" / f"root={root}" / "part.parquet")
    schedule = rolls.loc[rolls["root"].eq(root)].sort_values("session_date")
    start = pd.Timestamp("2010-06-07", tz="UTC")
    end = pd.Timestamp("2019-01-01", tz="UTC")
    days = _dates(frame["session_date"])
    roll_days = _dates(schedule["session_date"])
    if (
        len(days) == 0
        or len(roll_days) == 0
        or days.min() < start
        or days.max() >= end
        or roll_days.min() < start
        or roll_days.max() >= end
    ):
        raise ValueError(f"{root}: empty extract or session outside development")
    if root == "TN":
        launch = pd.Timestamp("2016-01-11", tz="UTC")
        frame = frame.loc[days >= launch]
        days = days[days >= launch]
        schedule = schedule.loc[roll_days >= launch]
        roll_days = roll_days[roll_days >= launch]
    index = pd.DatetimeIndex(frame["ts"])
    if (
        len(index) == 0
        or str(index.tz) != "UTC"
        or not index.is_monotonic_increasing
        or not index.is_unique
        or not index.equals(index.floor("min"))
        or not days.is_monotonic_increasing
        or not roll_days.is_unique
    ):
        raise ValueError(f"{root}: expected sorted, unique UTC minute starts and unique roll dates")
    session = roll_days.get_indexer(days)
    if (session < 0).any() or len(np.unique(session)) != len(roll_days):
        raise ValueError(f"{root}: minute and roll session dates disagree")
    front_id = schedule["front_id"].to_numpy()
    front_symbol = schedule["front_symbol"].to_numpy()
    if not (
        np.array_equal(frame["instrument_id"].to_numpy(), front_id[session])
        and np.array_equal(frame["symbol"].to_numpy(), front_symbol[session])
    ):
        raise ValueError(f"{root}: extract contains a bar outside its dated front")
    spells = np.cumsum(
        np.r_[True, (front_id[1:] != front_id[:-1]) | (front_symbol[1:] != front_symbol[:-1])],
        dtype=np.int64,
    )
    prices = frame.loc[:, list(OHLCV)].to_numpy(dtype=np.float64)
    open_, high, low, close, volume = prices.T
    if (
        not np.isfinite(prices).all()
        or (low <= 0).any()
        or (low > np.minimum(open_, close)).any()
        or (high < np.maximum(open_, close)).any()
        or (volume <= 0).any()
    ):
        raise ValueError(f"{root}: invalid OHLCV data")
    minutes = (
        frame.loc[:, list(OHLCV)]
        .set_axis(index)
        .assign(session=session, spell=spells[session], minute=wall_minutes(index))
    )
    return Market(minutes=minutes, dates=roll_days, spells=spells)


def aggregate(market: Market, size: int) -> pd.DataFrame:
    """Aggregate observed minutes to disjoint hourly-aligned bins indexed by UTC close."""
    if size not in BAR_SIZES:
        raise ValueError(f"unregistered bar size {size}")
    minute = market.minutes
    starts = pd.DatetimeIndex(minute.index)
    ends = starts.floor(f"{size}min") + pd.Timedelta(minutes=size)
    bars = minute.groupby([minute["session"], minute["spell"], ends], sort=False).agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    )
    bars.index.names = ["session", "spell", "end"]
    bars = bars.reset_index(level=["session", "spell"]).sort_index()
    index = pd.DatetimeIndex(bars.index)
    if not index.is_unique:
        raise ValueError("a bar bin contains multiple sessions or roll spells")
    return bars.assign(minute=wall_minutes(index))


def minute_tape(market: Market) -> MinuteTape:
    """Build the observed open/close arrays and causal cutoff mark lookup."""
    minute = market.minutes
    mask = minute["minute"].between(TAPE_START, RTH_END, inclusive="left")
    rth = minute.loc[mask]
    day = rth["session"].to_numpy(dtype=np.int64)
    time = rth["minute"].to_numpy(dtype=np.int64) - TAPE_START
    shape = (len(market.dates), RTH_END - TAPE_START + 1)
    opens = np.full(shape, np.nan)
    closes = np.full(shape, np.nan)
    opens[day, time] = rth["open"].to_numpy()
    closes[day, time + 1] = rth["close"].to_numpy()
    observed = np.where(np.isfinite(closes), np.arange(TAPE_START, RTH_END + 1), -1)
    return MinuteTape(
        opens=opens, closes=closes, last_close_minute=np.maximum.accumulate(observed, axis=1)
    )
