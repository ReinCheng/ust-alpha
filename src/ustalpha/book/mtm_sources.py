"""Price paths for replaying frozen ledger trades from their one-minute extracts."""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import pandas as pd

from ustalpha.book.mtm import MarkUnavailableError, fixed_gross
from ustalpha.data._duckdb import connect_utc

NY: Final = "America/New_York"
CLOSE_MINUTE: Final = 15 * 60
# The fixed CTD duration proxies used in the original ledger's study conversions.
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}

type Row = Mapping[Hashable, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """A study fill at a New York minute, with its original price-field and search rule."""

    minute: int = CLOSE_MINUTE
    lookback: int = 60
    field: Literal["open", "close", "open_or_close"] = "close"

    @property
    def first_minute(self) -> int:
        """Earliest eligible bar start, in New York minutes after midnight."""
        return self.minute if self.field == "open" else self.minute - self.lookback

    @property
    def last_minute(self) -> int:
        """Latest eligible bar start, with the close available one minute later."""
        return self.minute - 1 if self.field == "close" else self.minute


C1: Final = Fill()
SESSION_CLOSE: Final = Fill(lookback=CLOSE_MINUTE)
OPEN_OR_CLOSE: Final = Fill(field="open_or_close", lookback=CLOSE_MINUTE)


@dataclass(frozen=True, slots=True, kw_only=True)
class PricePath:
    """One trade's daily gross yield bp and the number of missing held-session marks."""

    gross: pd.Series[float]
    missing_marks: int = 0
    weight_rounding_bp: float = 0.0


def clock_minute(clock: str) -> int:
    """New York HH:MM as minutes after midnight."""
    hour, minute = map(int, clock.split(":"))
    return 60 * hour + minute


@cache
def _quotes(directory: Path, root: str, fill: Fill, day: date | None) -> pd.DataFrame:
    """Read only the last eligible own-date bar of each dated contract and session."""
    path = directory / "bars_1m" / f"root={root}"
    if not any(path.rglob("*.parquet")):
        msg = f"the study extract has no one-minute {root} bars"
        raise MarkUnavailableError(msg)
    with connect_utc() as con:
        rows = con.execute(
            """
            SELECT CAST(session_date AS DATE) AS session_date, symbol, instrument_id,
                   arg_max(CASE WHEN $use_open AND local_minute = $last
                                THEN open ELSE close END, ts) AS price
            FROM (
                SELECT *, hour(local_ts) * 60 + minute(local_ts) AS local_minute
                FROM (
                    SELECT session_date, symbol, instrument_id, ts, open, close,
                           timezone($tz, ts) AS local_ts
                    FROM read_parquet($path, hive_partitioning = false)
                    WHERE CAST(session_date AS DATE) = coalesce($day, CAST(session_date AS DATE))
                )
            )
            WHERE CAST(local_ts AS DATE) = CAST(session_date AS DATE)
              AND local_minute BETWEEN $first AND $last
            GROUP BY ALL ORDER BY session_date, symbol, instrument_id
            """,
            {
                "use_open": fill.field != "close",
                "tz": NY,
                "path": str(path / "**" / "*.parquet"),
                "day": day,
                "first": fill.first_minute,
                "last": fill.last_minute,
            },
        ).df()
    rows = rows.assign(session_date=rows["session_date"].dt.date).set_index(
        ["session_date", "symbol"]
    )
    if not rows.index.is_unique:
        msg = f"the extract has ambiguous dated {root} contracts"
        raise MarkUnavailableError(msg)
    return rows


@cache
def _fronts(directory: Path, root: str) -> pd.Series[str]:
    path = directory / "rolls.parquet"
    if not path.is_file():
        msg = "the study extract has no front-contract schedule"
        raise MarkUnavailableError(msg)
    rows = pd.read_parquet(
        path, columns=["root", "session_date", "front_symbol"], filters=[("root", "=", root)]
    )
    index = pd.Index(pd.to_datetime(rows["session_date"]).dt.date)
    if rows.empty or not index.is_unique:
        msg = f"the study extract has no unique {root} front schedule"
        raise MarkUnavailableError(msg)
    return pd.Series(rows["front_symbol"].to_numpy(), index=index, dtype="str").sort_index()


@dataclass(frozen=True, slots=True, kw_only=True)
class Extract:
    """Study-specific fills and daily marks. Quotes are native contract points."""

    directory: Path

    def quotes(self, root: str, fill: Fill = C1, *, day: date | None = None) -> pd.DataFrame:
        """Eligible prices and IDs keyed by own-date session and contract symbol."""
        return _quotes(self.directory, root, fill, day)

    def front(self, root: str) -> pd.Series[str]:
        """The study's dated front contract per session."""
        return _fronts(self.directory, root)

    def contract(self, root: str, day: date) -> str:
        """The front symbol on one session from the study's roll table."""
        symbol = self.front(root).get(day)
        if not isinstance(symbol, str):
            msg = f"no dated {root} front contract at a fill"
            raise MarkUnavailableError(msg)
        return symbol

    def fill_price(self, root: str, symbol: str, day: date, fill: Fill) -> float:
        """Native price from the study's original fill clock and field."""
        # The standard price tables are reused across holds. Event clocks are date-specific.
        common = fill in (C1, SESSION_CLOSE) or fill.field != "close"
        quotes = self.quotes(root, fill, day=None if common else day)
        value = float(quotes["price"].get((day, symbol), np.nan))
        if not np.isfinite(value):
            msg = f"no {root} bar at a study fill clock"
            raise MarkUnavailableError(msg)
        return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One unchanged contract and signed DV01 weight between two study fills."""

    root: str
    symbol: str
    weight: float
    entry: Fill = C1
    exit: Fill = C1
    rate_future: bool = False  # 100 times the price change in rate bp, denominator is constant


def fixed_path(extract: Extract, sessions: pd.Index[date], legs: Sequence[Leg]) -> PricePath:
    """Gross in yield bp from the study fills and causal 15:00 marks of the held contracts."""
    gross = pd.Series(0.0, index=sessions)
    missing = np.zeros(len(sessions), dtype=bool)
    for leg in legs:
        first = extract.fill_price(leg.root, leg.symbol, sessions[0], leg.entry)
        last = extract.fill_price(leg.root, leg.symbol, sessions[-1], leg.exit)
        quotes = extract.quotes(leg.root, SESSION_CLOSE)
        held = quotes.reindex(pd.MultiIndex.from_product([sessions, [leg.symbol]]))
        ids = held["instrument_id"]
        if ids.gt(ids.min()).any() or min(first, last) <= 0:
            msg = f"a held {leg.root} contract has inconsistent ID or nonpositive fill price"
            raise MarkUnavailableError(msg)
        prices = held["price"].set_axis(sessions)
        missing |= prices.isna().to_numpy()
        if leg.entry.minute >= CLOSE_MINUTE:
            prices.iloc[0] = np.nan
        scale = 100.0 if leg.rate_future else 1e4 / first / DURATION[leg.root]
        gross += fixed_gross(prices, entry_px=first, exit_px=last, bp_per_point=leg.weight * scale)
    return PricePath(gross=gross, missing_marks=int(missing[1:-1].sum()))


def relative_path(
    extract: Extract, root: str, grid: pd.Index[date], *, allow_earlier: bool = False,
    quotes: pd.DataFrame | None = None,
) -> pd.Series[float]:  # fmt: skip
    """One-unit long close-to-close yield-bp returns ending on the study's marked grid.

    On a roll, both marks are of the contract that is front on the interval's end date. Some
    studies explicitly use that contract's last earlier mark when it is absent on the grid's
    preceding date. Other studies require the preceding date's mark.
    """
    marks = extract.quotes(root) if quotes is None else quotes
    symbols = extract.front(root).reindex(grid)
    current = marks.reindex(pd.MultiIndex.from_arrays([grid[1:], symbols.iloc[1:]]))
    previous = marks.reindex(pd.MultiIndex.from_arrays([grid[:-1], symbols.iloc[1:]]))
    start_px = previous["price"].to_numpy(dtype=float, copy=True)
    start_id, end_id = previous["instrument_id"].to_numpy(), current["instrument_id"].to_numpy()
    start_px[start_id != end_id] = np.nan
    if allow_earlier:
        for i in np.flatnonzero(~np.isfinite(start_px) & np.isfinite(end_id)):
            other = marks.xs(symbols.iloc[i + 1], level="symbol")
            earlier = other.loc[
                (other.index < grid[int(i) + 1]) & other["instrument_id"].eq(end_id[i])
            ]
            if not earlier.empty:
                start_px[i] = earlier["price"].iloc[-1]
    change = current["price"].to_numpy(dtype=float) / start_px - 1.0
    return pd.Series(np.r_[0.0, change * (1e4 / DURATION[root])], index=grid).astype(float)


def marked_grid(extract: Extract, roots: Sequence[str], fill: Fill = C1) -> pd.Index[date]:
    """Study sessions where every requested root has an eligible front contract C1 mark."""
    grid: pd.Index[date] | None = None
    for root in roots:
        front = extract.front(root).dropna()
        marks = extract.quotes(root, fill).index
        keys = pd.MultiIndex.from_arrays([front.index, front])
        dates = front.index[keys.isin(marks)]
        grid = dates if grid is None else grid.intersection(dates)
    if grid is None or grid.empty:
        msg = "the study has no common marked sessions"
        raise MarkUnavailableError(msg)
    return grid
