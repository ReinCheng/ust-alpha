"""Reproduce the AUC-2 round-one study using the sealed development/validation extract."""

import csv
import hashlib
import importlib.util
import json
import math
import sys
from bisect import bisect_right
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from enum import StrEnum
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as scipy_stats
from statsmodels.api import OLS, add_constant

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import auc2

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NEW_YORK = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
CUT = date(2023, 1, 1)
DV01_USD = 3000
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
LONG_END = {30: "UB", 20: "ZB"}
SWAPPED_LONG_END = {30: "ZB", 20: "UB"}
LAUNCH = {30: date(2010, 6, 7), 20: date(2020, 5, 1)}
RUN_ID = "codex-r1-20261205"

type Contract = tuple[int, str]
type MarkKey = tuple[str, date, Contract]
type EventKey = tuple[date, int]
type Floats = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class Sample:
    """Inclusive auction-date bounds, with a calendar-year annualization denominator."""

    start: date
    end: date

    def contains(self, day: date) -> bool:
        """Return whether a calendar date belongs to the registered sample."""
        return self.start <= day <= self.end

    @property
    def years(self) -> float:
        """Elapsed inclusive calendar days in years."""
        return ((self.end - self.start).days + 1) / 365.2425


SAMPLES = {
    "development": Sample(start=LAUNCH[30], end=date(2018, 12, 31)),
    "validation": Sample(start=date(2019, 1, 1), end=date(2022, 12, 31)),
}
DEV_HALVES = {
    "2010-2014": Sample(start=LAUNCH[30], end=date(2014, 12, 31)),
    "2015-2018": Sample(start=date(2015, 1, 1), end=SAMPLES["development"].end),
}


class Reason(StrEnum):
    """First exclusion in the order in the AUC-2 registration."""

    OFFERING = "offering below USD 1bn"
    CLOSE = "competitive close is not 01:00 PM"
    GRID = "no ZN mark on auction day"
    FOMC = "FOMC"
    MONTH_END = "month-end"
    QUALITY = "quality"
    MARK = "no mark"


@dataclass(frozen=True, slots=True, kw_only=True)
class Auction:
    """Fields used by the fixed auction rule and the reopening audit field."""

    day: date
    tenor: int
    offering_usd: int
    close_ny: str
    reopening: bool

    @property
    def key(self) -> EventKey:
        """One nominal auction per date and original tenor."""
        return self.day, self.tenor


@dataclass(frozen=True, slots=True, kw_only=True)
class Quality:
    """A scoped exclusion from the daily data quality ledger."""

    start: date
    end: date
    root: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """A C1 source bar, with its definition matched on root, ID, symbol and date."""

    row: int
    end_utc: pd.Timestamp
    expiry_utc: pd.Timestamp | None
    tick_points: float | None

    @property
    def fallback(self) -> bool:
        """Whether the selected bar closed before 15:00 New York."""
        return self.end_utc.tz_convert(NEW_YORK).minute != 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Date and contract metadata, separate from the C1 closes in futures points."""

    grid: tuple[date, ...]
    grid_index: Mapping[date, int]
    last_three: frozenset[date]
    front: Mapping[tuple[str, date], Contract]
    marks: Mapping[MarkKey, Mark]
    close_points: Floats
    round_trip_bp: Mapping[str, float]
    fomc: tuple[date, ...]
    quality: tuple[Quality, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One signed DV01 exposure held in one dated contract."""

    root: str
    contract: Contract
    position_dv01_usd: int
    entry: Mark
    exit: Mark
    yield_change_bp: float
    stress_cost_bp: float

    @property
    def gross_bp(self) -> float:
        """Position P&L in yield bp per USD 3k DV01."""
        return -self.position_dv01_usd / DV01_USD * self.yield_change_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """All legs entered at one C1 session and exited at another."""

    entry: date
    exit: date
    legs: tuple[Leg, ...]
    desk_cost_bp: float

    @property
    def gross_bp(self) -> float:
        """Spread P&L in yield bp before execution costs."""
        return sum(leg.gross_bp for leg in self.legs)

    @property
    def stress_cost_bp(self) -> float:
        """Tick-and-fee round-trip cost summed across legs in yield bp."""
        return sum(leg.stress_cost_bp for leg in self.legs)


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """Exactly one trade or first reason for every auction evaluated."""

    auction: Auction
    roots: tuple[str, ...]
    entry: date | None
    exit: date | None
    trade: Trade | None = None
    reason: Reason | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Score:
    """One dated observation for event or benchmark inference, in yield bp."""

    day: date
    tenor: int
    gross_bp: float
    cost_bp: float
    stress_cost_bp: float
    reopening: bool | None = None

    @property
    def net_bp(self) -> float:
        """Return after the total desk cost at the registered order size."""
        return self.gross_bp - self.cost_bp

    @property
    def stress_net_bp(self) -> float:
        """Return under the replacement tick-and-fee cost model."""
        return self.gross_bp - self.stress_cost_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Prices:
    """C1 rows plus replay closes after all future OHLC fields were perturbed."""

    frame: pd.DataFrame
    shocked: Floats
    bar_count: int
    shocks_by_cut: tuple[int, ...]


def deadline(day: date) -> pd.Timestamp:
    """Return the date's 15:00 New York deadline as a tz-aware UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(15), tzinfo=NEW_YORK)).tz_convert("UTC")


def load_auctions(frame: pd.DataFrame, launches: Mapping[int, date]) -> list[Auction]:
    """Select nominal fixed-coupon auctions using only announced fields and tags."""
    term_map = {f"{tenor}-Year": tenor for tenor in launches}
    nominal = (frame["inflation_index_security"] == "No") & (frame["floating_rate"] == "No")
    columns = ["auction_date", "original_security_term", "offering_amt", "closing_time_comp"]
    rows = frame.loc[
        nominal & frame["original_security_term"].isin(term_map), [*columns, "reopening"]
    ]
    events = [
        Auction(
            day=day, tenor=tenor, offering_usd=int(amount), close_ny=close, reopening=flag == "Yes"
        )
        for day_s, term, amount, close, flag in rows.itertuples(index=False, name=None)
        if (day := date.fromisoformat(day_s)) >= launches[tenor := term_map[term]]
    ]
    if len({event.key for event in events}) != len(events):
        raise ValueError("duplicate nominal auction date and tenor")
    return sorted(events, key=lambda event: event.key)


def load_quality(path: Path) -> tuple[Quality, ...]:
    """Read only the daily quality exclusions applicable to 1-minute marks before the cut."""
    with path.open(newline="", encoding="utf-8") as file:
        return tuple(
            Quality(start=start, end=date.fromisoformat(row["date_to"]), root=row["root"])
            for row in csv.DictReader(file)
            if row["action"] == "exclude"
            and row["schema"] in {"*", "ohlcv-1m"}
            and (start := date.fromisoformat(row["date_from"])) < CUT
        )


def c1_rows(bars: pd.DataFrame) -> pd.DataFrame:
    """Select the last 14:00 to 14:59 NY minute per CME session and exact contract."""
    starts = pd.DatetimeIndex(bars["ts"])
    if starts.tz is None or not starts.is_monotonic_increasing:
        raise ValueError("bar starts must be sorted and timezone aware")
    in_hour = np.flatnonzero(starts.tz_convert(NEW_YORK).hour == 14)
    fields = ["ts", "session_date", "instrument_id", "symbol", "is_front"]
    rows = bars.loc[:, fields].iloc[in_hour].assign(source_row=in_hour)
    if rows.empty or rows["is_front"].isna().any():
        raise ValueError("empty C1 source or undefined front flag")
    session = pd.to_datetime(rows["session_date"], errors="raise").dt.date
    local = pd.DatetimeIndex(rows["ts"]).tz_convert(NEW_YORK)
    if not (local.date == session.to_numpy()).all() or not (local == local.floor("min")).all():
        raise ValueError("bar session or minute boundary does not match the New York clock")
    key = ["session_date", "instrument_id", "symbol"]
    if rows.duplicated([*key, "ts"]).any():
        raise ValueError("duplicate C1 minute for the same dated contract")
    return rows.assign(session_date=session, bar_end=rows["ts"] + MINUTE).drop_duplicates(
        key, keep="last"
    )


def load_prices(root: str, cuts: Sequence[pd.Timestamp], scale: float) -> Prices:
    """Shock every later OHLC field at each cutoff, reusing the same physical suffix."""
    bars = auc2.bars_1m(root)
    if bars.empty or pd.Timestamp(bars["session_date"].max()).date() >= CUT:
        raise ValueError(f"{root}: empty bar file or session outside the extract cutoff")
    marks = c1_rows(bars).assign(root=root)
    source_rows = marks["source_row"].to_numpy(dtype=np.intp)
    starts = pd.DatetimeIndex(bars["ts"]).as_unit("ns").asi8
    if starts[-1] >= pd.Timestamp(CUT, tz="UTC").value:
        raise ValueError(f"{root}: bar timestamp outside the extract cutoff")
    limits = np.searchsorted(starts, [cut.value - MINUTE.value for cut in cuts], side="right")
    prices: Floats = bars[["open", "high", "low", "close"]].to_numpy(dtype=np.float64)
    closes = prices[source_rows, 3]
    if not np.all(np.isfinite(closes) & (closes > 0)):
        raise ValueError(f"{root}: invalid selected close")
    corrupted = prices * scale + 0.375
    replays = np.empty((len(cuts), len(marks)), dtype=np.float64)
    previous = 0
    for i, limit in enumerate(limits):
        # Restore the newly completed bars. Every bar finishing after this cut is still shocked.
        corrupted[previous:limit] = prices[previous:limit]
        replays[i] = corrupted[source_rows, 3]
        previous = limit
    return Prices(
        frame=marks.assign(close_points=closes),
        shocked=replays,
        bar_count=len(bars),
        shocks_by_cut=tuple(int(4 * (len(bars) - limit)) for limit in limits),
    )


def definitions_on_bar_dates(frame: pd.DataFrame, definitions: pd.DataFrame) -> pd.DataFrame:
    """Locate the published, unexpired outright definition of each exact C1 bar."""
    keys = ["root", "instrument_id", "symbol"]
    dates = ["first_seen", "activation", "expiration"]
    fields = ["root", "instrument_id", "raw_symbol", "min_price_increment", *dates]
    defs = definitions.loc[
        definitions["root"].isin(auc2.ROOTS) & (definitions["instrument_class"] == "F"), fields
    ].rename(columns={"raw_symbol": "symbol"})
    defs = defs.merge(frame[keys].drop_duplicates(), on=keys, how="inner", validate="many_to_one")
    defs = defs.assign(**{field: pd.to_datetime(defs[field], utc=True) for field in dates})
    link = frame[[*keys, "bar_end"]].rename_axis("mark_row").reset_index()
    joined = link.merge(defs, on=keys, how="inner")
    end = joined["bar_end"]
    usable = (
        (joined["first_seen"] <= end)
        & (joined["activation"].isna() | (joined["activation"] <= end))
        & (end < joined["expiration"])
        & (joined["min_price_increment"] > 0)
    )
    candidates = joined.loc[usable, ["mark_row", "min_price_increment", "expiration"]]
    linked = candidates.drop_duplicates().set_index("mark_row")
    if not linked.index.is_unique:
        raise ValueError("ambiguous dated contract definition")
    return linked


def make_mark_index(frame: pd.DataFrame, definitions: pd.DataFrame) -> dict[MarkKey, Mark]:
    """Build the price-free index for C1 availability and dated instrument metadata."""
    fields = ["root", "session_date", "instrument_id", "symbol", "bar_end"]
    linked = frame[fields].join(definitions)
    return {
        (root, session, (int(instrument_id), symbol)): Mark(
            row=int(row),
            end_utc=end,
            expiry_utc=None if pd.isna(expiry) else expiry,
            tick_points=None if pd.isna(tick) else float(tick),
        )
        for row, root, session, instrument_id, symbol, end, tick, expiry in linked.itertuples(
            name=None
        )
    }


def load_front(rolls: pd.DataFrame, frame: pd.DataFrame) -> dict[tuple[str, date], Contract]:
    """Cross-check both front and deferred C1 rows against the frozen roll reference."""
    rolls = rolls.assign(session_date=pd.to_datetime(rolls["session_date"]).dt.date)
    keys = ["root", "session_date"]
    for expected_front, col in ((True, "front"), (False, "second")):
        left = frame.loc[frame["is_front"] == expected_front]
        check = left.merge(rolls, on=keys, how="left", validate="many_to_one")
        valid = (check["instrument_id"] == check[f"{col}_id"]) & (
            check["symbol"] == check[f"{col}_symbol"]
        )
        if not valid.fillna(False).all():
            raise ValueError(f"C1 bars disagree with the {col} roll reference")
    if rolls.empty or rolls["session_date"].max() >= CUT:
        raise ValueError("empty roll reference or session outside the extract cutoff")
    return {
        (root, session): (int(instrument_id), symbol)
        for root, session, instrument_id, symbol in rolls[
            [*keys, "front_id", "front_symbol"]
        ].itertuples(index=False, name=None)
    }


def month_ends(grid: Sequence[date]) -> frozenset[date]:
    """Last three marked ZN sessions in each New York calendar month."""
    return frozenset(
        day
        for i, day in enumerate(grid)
        if i + 3 >= len(grid) or (grid[i + 3].year, grid[i + 3].month) != (day.year, day.month)
    )


def load_market(
    cuts: Sequence[pd.Timestamp], expected_counts: Mapping[str, int]
) -> tuple[Market, Floats, dict[str, object]]:
    """Read the authorized extract and build its price-independent C1 session grid."""
    by_root = {root: load_prices(root, cuts, 2.5 + i / 4) for i, root in enumerate(auc2.ROOTS)}
    counts = {root: data.bar_count for root, data in by_root.items()}
    if any(count != expected_counts[f"bars_1m/{root}"] for root, count in counts.items()):
        raise ValueError("1-minute bar counts differ from the sealed extract manifest")
    frame = pd.concat([data.frame for data in by_root.values()], ignore_index=True)
    rolls = auc2.rolls()
    if len(rolls) != expected_counts["rolls"]:
        raise ValueError("roll row count differs from the sealed extract manifest")
    front = load_front(rolls, frame)
    grid = tuple(sorted(frame.loc[(frame["root"] == "ZN") & frame["is_front"], "session_date"]))
    sessions = set(pd.to_datetime(auc2.sessions()["session_date"]).dt.date)
    if len(set(grid)) != len(grid) or not set(grid) <= sessions or max(sessions) >= CUT:
        raise ValueError("ZN C1 grid conflicts with the sealed CME session table")
    definitions = definitions_on_bar_dates(frame, auc2.instruments())
    fomc = auc2.fomc_dates()
    if (
        len(fomc) != expected_counts["calendars/fomc_dates"]
        or fomc["date"].max() >= CUT.isoformat()
    ):
        raise ValueError("FOMC row count or date differs from the sealed extract manifest")
    statements = fomc["kind"].isin({"statement", "unscheduled_statement"})
    models = desk_cost.load(auc2.study_dir() / "desk_cost.toml")
    market = Market(
        grid=grid,
        grid_index={day: i for i, day in enumerate(grid)},
        last_three=month_ends(grid),
        front=front,
        marks=make_mark_index(frame, definitions),
        close_points=frame["close_points"].to_numpy(dtype=np.float64),
        round_trip_bp={root: 2 * models[root].order_cost_bp(3.0) for root in auc2.ROOTS},
        fomc=tuple(sorted({date.fromisoformat(value) for value in fomc.loc[statements, "date"]})),
        quality=load_quality(REPO / "configs" / "data_quality.csv"),
    )
    audit = {
        "minute_rows_by_root": counts,
        "cme_sessions": len(sessions),
        "zn_grid_sessions": len(grid),
        "sessions_without_front_zn_c1": sorted(sessions - set(grid)),
        "c1_fallbacks_by_root": dict(
            Counter(frame.loc[frame["bar_end"].dt.tz_convert(NEW_YORK).dt.minute != 0, "root"])
        ),
        "c1_rows_without_active_definition_by_root": dict(
            Counter(frame.loc[~frame.index.isin(definitions.index), "root"])
        ),
        "ohlc_values_corrupted_at_all_cutoffs": sum(
            sum(data.shocks_by_cut) for data in by_root.values()
        ),
    }
    return market, np.concatenate([data.shocked for data in by_root.values()], axis=1), audit


def window_exclusion(
    market: Market, a: int, b: int, roots: tuple[str, ...], *, quality_on_entry: bool
) -> tuple[Reason | None, str]:
    """Apply the registered FOMC, month-end and quality rules in order."""
    if a < 0 or b >= len(market.grid):
        return Reason.MARK, "entry or exit grid session outside extract coverage"
    entry, exit_ = market.grid[a], market.grid[b]
    i = bisect_right(market.fomc, entry)
    if i < len(market.fomc) and market.fomc[i] <= exit_:
        return Reason.FOMC, market.fomc[i].isoformat()
    for day in market.grid[a + 1 : b + 1]:
        if day in market.last_three:
            return Reason.MONTH_END, day.isoformat()
    first_quality_index = a if quality_on_entry else a + 1
    for day in market.grid[first_quality_index : b + 1]:
        for flag in market.quality:
            if (flag.root == "*" or flag.root in roots) and flag.start <= day <= flag.end:
                return Reason.QUALITY, f"{day} ({flag.root})"
    return None, ""


def yield_move_bp(start_points: float, end_points: float, root: str) -> float:
    """Fixed-duration change in futures-implied yield bp between two C1 closes."""
    return -10_000 * (end_points - start_points) / start_points / DURATION[root]


def open_window(
    market: Market, entry: date, exit_: date, roots: tuple[str, ...], direction: int
) -> Trade | str:
    """Use the exit-session front for both marks and return the missing-mark detail if absent."""
    legs: list[Leg] = []
    for root, side in zip(roots, (-direction, direction)[: len(roots)], strict=True):
        contract = market.front.get((root, exit_))
        if contract is None:
            return f"{root} front undefined on {exit_}"
        start = market.marks.get((root, entry, contract))
        end = market.marks.get((root, exit_, contract))
        if start is None or end is None:
            absent = ", ".join(
                str(day) for day, mark in ((entry, start), (exit_, end)) if mark is None
            )
            return f"{root} {contract[1]} on {absent}"
        if (
            start.expiry_utc is None
            or start.expiry_utc != end.expiry_utc
            or start.tick_points is None
        ):
            raise ValueError(
                f"unresolved dated instrument definition for {root} {contract[1]} {entry}..{exit_}"
            )
        price_a = float(market.close_points[start.row])
        price_b = float(market.close_points[end.row])
        stress = 10_000 * (start.tick_points + 2.50 / 1000) / price_a / DURATION[root]
        legs.append(
            Leg(
                root=root,
                contract=contract,
                position_dv01_usd=side * DV01_USD,
                entry=start,
                exit=end,
                yield_change_bp=yield_move_bp(price_a, price_b, root),
                stress_cost_bp=stress,
            )
        )
    return Trade(
        entry=entry,
        exit=exit_,
        legs=tuple(legs),
        desk_cost_bp=sum(market.round_trip_bp[root] for root in roots),
    )


def score_auction(
    market: Market,
    auction: Auction,
    roots: tuple[str, ...],
    *,
    start_offset: int = -5,
    end_offset: int = 0,
    direction: int = 1,
) -> Outcome:
    """Apply the ordered auction and window rules and keep the first failure."""
    t = market.grid_index.get(auction.day)
    a, b = (t + start_offset, t + end_offset) if t is not None else (-1, -1)
    base = Outcome(
        auction=auction,
        roots=roots,
        entry=market.grid[a] if 0 <= a < len(market.grid) else None,
        exit=market.grid[b] if 0 <= b < len(market.grid) else None,
    )
    if auction.offering_usd < 1_000_000_000:
        return replace(base, reason=Reason.OFFERING)
    if auction.close_ny != "01:00 PM":
        return replace(base, reason=Reason.CLOSE)
    if t is None:
        return replace(base, reason=Reason.GRID)
    reason, detail = window_exclusion(market, a, b, roots, quality_on_entry=start_offset != 0)
    if reason is not None:
        return replace(base, reason=reason, detail=detail)
    trade = open_window(market, market.grid[a], market.grid[b], roots, direction)
    if isinstance(trade, str):
        return replace(base, reason=Reason.MARK, detail=trade)
    return replace(base, trade=trade)


def base_outcomes(market: Market, auctions: Sequence[Auction]) -> list[Outcome]:
    """Apply H1 and confirm every in-scope auction has one reconciliation row."""
    rows = [score_auction(market, auction, (LONG_END[auction.tenor], "ZN")) for auction in auctions]
    assert len(rows) == len({row.auction.key for row in rows}) == len(auctions)
    assert all((row.trade is None) != (row.reason is None) for row in rows)
    return rows


def scored(auction: Auction, trade: Trade) -> Score:
    """Book a trade on its auction date for event-series inference."""
    return Score(
        day=auction.day,
        tenor=auction.tenor,
        gross_bp=trade.gross_bp,
        cost_bp=trade.desk_cost_bp,
        stress_cost_bp=trade.stress_cost_bp,
        reopening=auction.reopening,
    )


def trade_scores(rows: Sequence[Outcome]) -> list[Score]:
    """Extract the eligible event series in calendar order."""
    return [scored(row.auction, row.trade) for row in rows if row.trade is not None]


def needs_future_front(market: Market, trade: Trade) -> bool:
    """Flag a window whose exit-front contract differs from the known entry front."""
    return any(market.front.get((leg.root, trade.entry)) != leg.contract for leg in trade.legs)


def assert_h1_rolls(market: Market, kept: Sequence[Outcome]) -> None:
    """Verify the exit front was already front at H1 entry and stayed front until exit."""
    for row in kept:
        assert row.trade is not None
        trade = row.trade
        assert not needs_future_front(market, trade), (
            f"H1 exit front is later for {row.auction.key}"
        )
        for leg in trade.legs:
            scheduled = (
                contract
                for (root, day), contract in market.front.items()
                if root == leg.root and trade.entry <= day <= trade.exit
            )
            assert set(scheduled) == {leg.contract}, (
                f"H1 crosses a front switch for {row.auction.key}"
            )


S1 = "AUC-2/S1/post-rebound"
S2 = "AUC-2/S2/inverted-v"
S3 = "AUC-2/S3/zf-hedge"
S4 = "AUC-2/S4/swap-map"
S5 = "AUC-2/S5/outright"
S6 = "AUC-2/S6/pre-day"
H1 = "AUC-2/H1/base"
B = "AUC-2/B/matched-weeks"
C = "AUC-2/B/static-carry"
D = "AUC-2/B/zf-zn"
SECONDARY = (S1, S2, S3, S4, S5, S6)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Scores and exit-front-selection audit for one scheduled rule."""

    scores: list[Score]
    later_front_dates: tuple[date, ...]


def variant_outcomes(market: Market, rows: Sequence[Outcome]) -> Variant:
    """Build scores and flag hindsight in non-H1 windows using the exit front."""
    return Variant(
        scores=trade_scores(rows),
        later_front_dates=tuple(
            row.auction.day
            for row in rows
            if row.trade is not None and needs_future_front(market, row.trade)
        ),
    )


def pre_auction(market: Market, kept: Sequence[Outcome]) -> list[Outcome]:
    """Shorten H1 through T-1, preserving every H1 event and its exclusions."""

    def shorten(row: Outcome) -> Outcome:
        assert row.trade is not None
        exit_ = market.grid[market.grid_index[row.auction.day] - 1]
        trade = open_window(market, row.trade.entry, exit_, row.roots, 1)
        if isinstance(trade, str):
            raise ValueError(f"S6 cannot retain the H1 event {row.auction.key}: {trade}")
        return replace(row, exit=exit_, trade=trade)

    return [shorten(row) for row in kept]


def secondary_rules(market: Market, rows: list[Outcome], sample_name: str) -> dict[str, Variant]:
    """Run six fixed alternatives on development, and S6 on validation."""
    kept = [row for row in rows if row.trade is not None]
    pre_only = variant_outcomes(market, pre_auction(market, kept))
    if sample_name != "development":
        return {S6: pre_only}
    rebound = [
        score_auction(market, row.auction, row.roots, start_offset=0, end_offset=5, direction=-1)
        for row in rows
    ]
    post = variant_outcomes(market, rebound)
    pre_by_key = {(score.day, score.tenor): score for score in trade_scores(kept)}
    both = [
        replace(
            before,
            gross_bp=before.gross_bp + after.gross_bp,
            cost_bp=before.cost_bp + after.cost_bp,
            stress_cost_bp=before.stress_cost_bp + after.stress_cost_bp,
        )
        for after in post.scores
        if (before := pre_by_key.get((after.day, after.tenor))) is not None
    ]
    post_later = set(post.later_front_dates)
    inverted = Variant(
        scores=both, later_front_dates=tuple(row.day for row in both if row.day in post_later)
    )
    replacements: dict[str, list[tuple[str, ...]]] = {
        S3: [(row.roots[0], "ZF") for row in rows],
        S4: [(SWAPPED_LONG_END[row.auction.tenor], "ZN") for row in rows],
        S5: [(row.roots[0],) for row in rows],
    }
    return {
        S1: post,
        S2: inverted,
        **{
            candidate: variant_outcomes(
                market,
                [
                    score_auction(market, row.auction, legs)
                    for row, legs in zip(rows, roots, strict=True)
                ],
            )
            for candidate, roots in replacements.items()
        },
        S6: pre_only,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Match:
    """One H1 event aligned to zero, one or two shifted control windows."""

    event: Score
    controls: tuple[Trade, ...]
    unavailable: dict[str, str]


def auction_spans(market: Market, auctions: Sequence[Auction]) -> frozenset[date]:
    """Union of all in-scope auction return sessions, including excluded auctions."""
    return frozenset(
        day
        for auction in auctions
        if (i := market.grid_index.get(auction.day)) is not None
        for day in market.grid[max(0, i - 4) : i + 1]
    )


def matched_week(market: Market, sample: Sample, row: Outcome, spans: frozenset[date]) -> Match:
    """Match the two fixed shifts subject to their own filters and occupancy screen."""
    assert row.trade is not None
    t = market.grid_index[row.auction.day]
    controls: list[Trade] = []
    unavailable: dict[str, str] = {}
    for offset in (-10, 10):
        b, a = t + offset, t + offset - 5
        tag = f"{offset:+d}"
        if a < 0 or b >= len(market.grid):
            unavailable[tag] = "outside grid"
        elif not (sample.contains(market.grid[a]) and sample.contains(market.grid[b])):
            unavailable[tag] = "outside sample"
        elif spans.intersection(market.grid[a + 1 : b + 1]):
            unavailable[tag] = "overlaps an in-scope auction span"
        else:
            reason, detail = window_exclusion(market, a, b, row.roots, quality_on_entry=True)
            if reason is not None:
                unavailable[tag] = f"{reason}: {detail}"
            else:
                trade = open_window(market, market.grid[a], market.grid[b], row.roots, 1)
                if isinstance(trade, str):
                    unavailable[tag] = f"{Reason.MARK}: {trade}"
                else:
                    controls.append(trade)
    return Match(
        event=scored(row.auction, row.trade), controls=tuple(controls), unavailable=unavailable
    )


def control_score(match: Match) -> Score:
    """Average all valid controls within an event, giving the matched events equal weight."""
    n = len(match.controls)
    return replace(
        match.event,
        gross_bp=sum(row.gross_bp for row in match.controls) / n,
        cost_bp=sum(row.desk_cost_bp for row in match.controls) / n,
        stress_cost_bp=sum(row.stress_cost_bp for row in match.controls) / n,
    )


def score_delta(left: Score, right: Score) -> Score:
    """Subtract two bp observations before measuring any paired statistic."""
    return replace(
        left,
        gross_bp=left.gross_bp - right.gross_bp,
        cost_bp=left.cost_bp - right.cost_bp,
        stress_cost_bp=left.stress_cost_bp - right.stress_cost_bp,
    )


def static_carry(market: Market, sample: Sample, tenor: int) -> Variant:
    """Score every fully within-sample five-session window for the given mapping."""
    roots = (LONG_END[tenor], "ZN")
    day_scores: list[Score] = []
    later_dates: list[date] = []
    for b in range(5, len(market.grid)):
        a = b - 5
        entry, exit_ = market.grid[a], market.grid[b]
        if not (sample.contains(entry) and sample.contains(exit_)):
            continue
        if window_exclusion(market, a, b, roots, quality_on_entry=True)[0] is not None:
            continue
        trade = open_window(market, entry, exit_, roots, 1)
        if isinstance(trade, Trade):
            day_scores.append(
                Score(
                    day=exit_,
                    tenor=tenor,
                    gross_bp=trade.gross_bp,
                    cost_bp=trade.desk_cost_bp,
                    stress_cost_bp=trade.stress_cost_bp,
                )
            )
            if needs_future_front(market, trade):
                later_dates.append(exit_)
    return Variant(scores=day_scores, later_front_dates=tuple(later_dates))


class QuantTools(Protocol):
    """Subset of the repository's tested quantitative research toolkit used here."""

    def long_run_var(self, x: Floats, lags: int) -> float:
        """Return the Bartlett long-run variance of the input series."""
        ...

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Return corrected p-values in input order."""
        ...

    def dsr(self, r: Floats, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Return the event Sharpe and its deflated probability."""
        ...


@cache
def quant_tools() -> QuantTools:
    """Load the local research skill's deterministic inference routines."""
    path = REPO / ".claude" / "skills" / "quant-alpha-research" / "scripts" / "qar.py"
    spec = importlib.util.spec_from_file_location("auc2_qar", path)
    if spec is None or spec.loader is None:
        raise ImportError("quantitative research toolkit unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast(QuantTools, module)


def nw_lag(n: int) -> int:
    """Registered event-order Newey-West lag with a lower bound of two."""
    return max(math.floor(4 * math.pow(n / 100, 2 / 9)), 2)


class Distribution(TypedDict):
    """Summary of one chronologically ordered yield-bp series."""

    n: int
    mean_bp: float | None
    mean_usd: float | None
    median_bp: float | None
    sd_bp: float | None
    hit_rate: float | None
    nw_lag: int
    nw_se_bp: float | None
    nw_t: float | None
    nw_ci95_bp: tuple[float, float] | None
    sharpe_per_event: float | None
    sharpe_annual: float | None


def distribution(values: Floats, years: float) -> Distribution:
    """Compute bp, USD and event-order HAC statistics without removing any observations."""
    n = len(values)
    lag = nw_lag(n)
    if n == 0:
        return Distribution(
            n=0,
            mean_bp=None,
            mean_usd=None,
            median_bp=None,
            sd_bp=None,
            hit_rate=None,
            nw_lag=lag,
            nw_se_bp=None,
            nw_t=None,
            nw_ci95_bp=None,
            sharpe_per_event=None,
            sharpe_annual=None,
        )
    if not np.isfinite(values).all() or years <= 0:
        raise ValueError("invalid inference sample")
    mean = float(values.mean())
    sd = float(values.std(ddof=1)) if n > 1 else None
    sharpe = mean / sd if sd else None
    lr_var = quant_tools().long_run_var(values, lag) if n >= 3 else 0.0
    se = math.sqrt(lr_var / n) if lr_var > 0 else None
    return Distribution(
        n=n,
        mean_bp=mean,
        mean_usd=mean * DV01_USD,
        median_bp=float(np.median(values)),
        sd_bp=sd,
        hit_rate=float((values > 0).mean()),
        nw_lag=lag,
        nw_se_bp=se,
        nw_t=mean / se if se else None,
        nw_ci95_bp=(mean - 1.959964 * se, mean + 1.959964 * se) if se else None,
        sharpe_per_event=sharpe,
        sharpe_annual=sharpe * math.sqrt(n / years) if sharpe is not None else None,
    )


def net_values(scores: Sequence[Score]) -> Floats:
    """Event scores after the desk model at the fixed 3k decision size."""
    return np.fromiter((row.net_bp for row in scores), dtype=np.float64, count=len(scores))


def summary(scores: Sequence[Score], sample: Sample) -> dict[str, object]:
    """Gross, desk and stress distributions, each in bp and USD per observation."""
    n = len(scores)
    gross = np.fromiter((row.gross_bp for row in scores), dtype=np.float64, count=n)
    cost = np.fromiter((row.cost_bp for row in scores), dtype=np.float64, count=n)
    stress = np.fromiter((row.stress_cost_bp for row in scores), dtype=np.float64, count=n)
    desk_mean = float(cost.mean()) if n else None
    stress_mean = float(stress.mean()) if n else None
    return {
        "n_events": n,
        "events_per_year": n / sample.years,
        "events_by_tenor": dict(sorted(Counter(row.tenor for row in scores).items())),
        "new_issues": sum(row.reopening is False for row in scores),
        "reopenings": sum(row.reopening is True for row in scores),
        "mean_cost_bp": desk_mean,
        "mean_cost_usd": desk_mean * DV01_USD if desk_mean is not None else None,
        "mean_stress_cost_bp": stress_mean,
        "mean_stress_cost_usd": stress_mean * DV01_USD if stress_mean is not None else None,
        "gross": distribution(gross, sample.years),
        "net": distribution(gross - cost, sample.years),
        "stress_net": distribution(gross - stress, sample.years),
    }


def concentration(scores: Sequence[Score], sample: Sample, values: Floats) -> dict[str, object]:
    """Name the extremes and rerun inference omitting each event or year."""
    if len(scores) == 0:
        return {}
    dates = np.array([row.day.year for row in scores])
    by_year = {
        int(year): distribution(values[dates != year], sample.years)["nw_t"]
        for year in np.unique(dates)
    }
    finite = [value for value in by_year.values() if value is not None]
    extremes = {}
    for label, i in (("best", int(np.argmax(values))), ("worst", int(np.argmin(values)))):
        row = scores[i]
        extremes[label] = {
            "date": row.day,
            "tenor": row.tenor,
            "bp": float(values[i]),
            "mean_without_bp": float(np.delete(values, i).mean()) if len(values) > 1 else None,
        }
    return {
        **extremes,
        "leave_one_year_out_nw_t": by_year,
        "leave_one_year_out_nw_t_range": [min(finite), max(finite)] if finite else None,
    }


def full_summary(scores: Sequence[Score], sample: Sample) -> dict[str, object]:
    """Add calendar-year and tenor breakdowns, and concentration by cost basis."""
    by_year = {}
    for year in sorted({row.day.year for row in scores}):
        bounds = Sample(
            start=max(sample.start, date(year, 1, 1)), end=min(sample.end, date(year, 12, 31))
        )
        by_year[year] = summary([row for row in scores if row.day.year == year], bounds)
    return {
        **summary(scores, sample),
        "concentration": {
            "net": concentration(scores, sample, net_values(scores)),
            "gross": concentration(scores, sample, np.array([row.gross_bp for row in scores])),
            "stress_net": concentration(
                scores, sample, np.array([row.stress_net_bp for row in scores])
            ),
        },
        "by_year": by_year,
        "by_tenor": {
            tenor: summary([row for row in scores if row.tenor == tenor], sample)
            for tenor in sorted({row.tenor for row in scores})
        },
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Trial:
    """One evaluated candidate/sample result for trial accounting."""

    net_bp: float | None
    gross_bp: float | None
    nw_t: float | None
    sharpe: float | None
    n_obs: int
    note: str = ""


def trial(scores: Sequence[Score], sample: Sample, note: str = "") -> Trial:
    """Record the equal-observation trial estimand and event-order HAC statistic."""
    net = distribution(net_values(scores), sample.years)
    return Trial(
        net_bp=net["mean_bp"],
        gross_bp=float(np.mean([row.gross_bp for row in scores])) if scores else None,
        nw_t=net["nw_t"],
        sharpe=net["sharpe_per_event"],
        n_obs=len(scores),
        note=note,
    )


def matched_statistics(
    market: Market, sample: Sample, kept: Sequence[Outcome], spans: frozenset[date]
) -> tuple[dict[str, object], Trial, Trial]:
    """Summarize the matched controls and the chronological paired differences."""
    matches = [matched_week(market, sample, row, spans) for row in kept]
    valid = [match for match in matches if match.controls]
    controls = [control_score(match) for match in valid]
    paired = [
        score_delta(match.event, control) for match, control in zip(valid, controls, strict=True)
    ]
    use = Counter((trade.entry, trade.exit) for match in valid for trade in match.controls)
    return (
        {
            "control": full_summary(controls, sample),
            "h1_on_matched_events": full_summary([match.event for match in valid], sample),
            "h1_minus_control": full_summary(paired, sample),
            "events_by_valid_control_count": dict(
                Counter(len(match.controls) for match in matches)
            ),
            "n_distinct_control_windows": len(use),
            "max_uses_of_one_control_window": max(use.values(), default=0),
            "control_windows_using_later_front": sum(
                needs_future_front(market, trade) for match in valid for trade in match.controls
            ),
            "matching_ledger": [
                {
                    "date": match.event.day,
                    "tenor": match.event.tenor,
                    "accepted": [{"entry": tr.entry, "exit": tr.exit} for tr in match.controls],
                    "rejected": match.unavailable,
                }
                for match in matches
            ],
        },
        trial(controls, sample, "Mean of valid controls within each matched H1 event."),
        trial(paired, sample),
    )


def carry_statistics(
    market: Market, sample: Sample, events: Sequence[Score]
) -> tuple[dict[str, object], Trial]:
    """Report static carry by mapping and a benchmark weighted by H1's tenor mix."""
    event_counts = Counter(row.tenor for row in events)
    carries = {tenor: static_carry(market, sample, tenor) for tenor in sorted(event_counts)}
    trials = {tenor: trial(carry.scores, sample) for tenor, carry in carries.items()}
    rows = {}
    gross, net = 0.0, 0.0
    for tenor, stats in trials.items():
        assert stats.gross_bp is not None
        assert stats.net_bp is not None
        weight = event_counts[tenor] / len(events)
        tenor_events = [row for row in events if row.tenor == tenor]
        gross += stats.gross_bp * weight
        net += stats.net_bp * weight
        rows[tenor] = {
            **full_summary(carries[tenor].scores, sample),
            "h1_tenor_weight": weight,
            "windows_using_later_front": len(carries[tenor].later_front_dates),
            "h1_minus_carry_gross_bp": float(np.mean([e.gross_bp for e in tenor_events]))
            - stats.gross_bp,
            "h1_minus_carry_net_bp": float(np.mean([e.net_bp for e in tenor_events]))
            - stats.net_bp,
        }
    only = next(iter(trials.values())) if len(trials) == 1 else None
    rolled_up = Trial(
        net_bp=net,
        gross_bp=gross,
        nw_t=only.nw_t if only else None,
        sharpe=only.sharpe if only else None,
        n_obs=sum(sub.n_obs for sub in trials.values()),
        note="All in-sample five-session windows per mapping, weighted by H1 tenor share.",
    )
    return (
        {
            "by_tenor": rows,
            "n_spread_windows": rolled_up.n_obs,
            "tenor_weighted_mean_gross_bp": gross,
            "tenor_weighted_mean_net_bp": net,
            "h1_minus_carry_gross_bp": float(np.mean([e.gross_bp for e in events])) - gross,
            "h1_minus_carry_net_bp": float(np.mean([e.net_bp for e in events])) - net,
        },
        rolled_up,
    )


def decomposition(market: Market, kept: Sequence[Outcome]) -> dict[str, object]:
    """Attribute the H1 gross P&L to steps in the same contracts with fixed entry denominators."""
    contributions: list[list[float]] = [[] for _ in range(5)]
    prior_mark_returns: list[list[float]] = [[] for _ in range(5)]
    unallocated = []
    for row in kept:
        assert row.trade is not None
        trade = row.trade
        end = market.grid_index[trade.exit]
        days = market.grid[end - 5 : end + 1]
        allocated = 0.0
        fully_observed = True
        for step, (a, b) in enumerate(pairwise(days)):
            day_marks = [
                (
                    market.marks.get((leg.root, a, leg.contract)),
                    market.marks.get((leg.root, b, leg.contract)),
                )
                for leg in trade.legs
            ]
            fixed, local = 0.0, 0.0
            for leg, (start, stop) in zip(trade.legs, day_marks, strict=True):
                if start is None or stop is None:
                    fully_observed = False
                    break
                base = market.close_points[leg.entry.row]
                start_points, stop_points = (
                    market.close_points[start.row],
                    market.close_points[stop.row],
                )
                side = -leg.position_dv01_usd / DV01_USD
                fixed -= float(
                    side * 10_000 * (stop_points - start_points) / base / DURATION[leg.root]
                )
                local += side * yield_move_bp(float(start_points), float(stop_points), leg.root)
            else:
                contributions[step].append(fixed)
                prior_mark_returns[step].append(local)
                allocated += fixed
        remainder = trade.gross_bp - allocated
        if fully_observed:
            assert abs(remainder) < 1e-9
        unallocated.append(remainder)
    return {
        "steps": [
            {
                "exit_offset_from_auction": step - 4,
                "n_with_both_legs": len(values),
                "mean_gross_bp_with_entry_denominator": float(np.mean(values)) if values else None,
                "contribution_bp_per_h1_event": sum(values) / len(kept),
                "mean_gross_bp_with_previous_mark_denominator": float(np.mean(local))
                if local
                else None,
            }
            for step, (values, local) in enumerate(
                zip(contributions, prior_mark_returns, strict=True)
            )
        ],
        "mean_unallocated_due_to_missing_internal_marks_bp": float(np.mean(unallocated)),
    }


def level_regression(kept: Sequence[Outcome]) -> dict[str, object]:
    """Diagnose level exposure with an intercept and event-order HAC errors."""
    trades = [row.trade for row in kept if row.trade is not None]
    zn_bp = np.array([trade.legs[1].yield_change_bp for trade in trades])
    gross_bp = np.array([trade.gross_bp for trade in trades])
    net_bp = np.array([trade.gross_bp - trade.desk_cost_bp for trade in trades])
    design = add_constant(zn_bp)
    lag = nw_lag(len(trades))
    fits = {
        label: OLS(values, design).fit(
            cov_type="HAC", cov_kwds={"maxlags": lag, "use_correction": False}
        )
        for label, values in (("gross", gross_bp), ("net", net_bp))
    }
    return {
        "n_events": len(trades),
        "nw_lag": lag,
        **{
            label: {
                "intercept_bp": float(fit.params[0]),
                "intercept_nw_t": float(fit.tvalues[0]),
                "beta_per_bp_of_zn_yield_change": float(fit.params[1]),
                "beta_nw_t": float(fit.tvalues[1]),
                "beta_ci95": [float(value) for value in fit.conf_int()[1]],
                "r_squared": float(fit.rsquared),
            }
            for label, fit in fits.items()
        },
    }


def diagnostics(
    market: Market, sample: Sample, kept: Sequence[Outcome], calendar: Sequence[Auction]
) -> dict[str, object]:
    """Report time path, nested auctions, residual level exposure and C1 fallback usage."""
    dates = {
        tenor: tuple(event.day for event in calendar if event.tenor == tenor) for tenor in (10, 30)
    }
    with_ten: list[Score] = []
    twenty: dict[bool, list[Score]] = {True: [], False: []}
    fallbacks: Counter[str] = Counter()
    for row in kept:
        assert row.trade is not None
        trade = row.trade
        event = scored(row.auction, trade)
        if any(trade.entry < day <= trade.exit for day in dates[10]):
            with_ten.append(event)
        if row.auction.tenor == 20:
            overlap = any(trade.entry < day < trade.exit for day in dates[30])
            twenty[overlap].append(event)
        for leg in trade.legs:
            fallbacks[f"{leg.root}_entry"] += int(leg.entry.fallback)
            fallbacks[f"{leg.root}_exit"] += int(leg.exit.fallback)
    ten_counts = Counter(row.tenor for row in with_ten)
    baseline_counts = Counter(row.auction.tenor for row in kept)
    return {
        "step_decomposition": decomposition(market, kept),
        "level_regression": level_regression(kept),
        "20_year_with_30_year_inside": full_summary(twenty[True], sample),
        "20_year_without_30_year_inside": full_summary(twenty[False], sample),
        "10_year_inside": {
            "n": len(with_ten),
            "share": len(with_ten) / len(kept),
            "by_h1_tenor": {
                tenor: {"n": ten_counts[tenor], "of": total, "share": ten_counts[tenor] / total}
                for tenor, total in sorted(baseline_counts.items())
            },
        },
        "h1_c1_fallback_legs": dict(fallbacks),
    }


class ExclusionTable(TypedDict):
    """Reconciliation counts and the dated ledger of first exclusions."""

    in_scope: int
    traded: int
    excluded: int
    by_reason: dict[Reason, int]
    by_tenor: dict[int, dict[str, object]]
    events: list[dict[str, object]]


def exclusion_table(rows: Sequence[Outcome]) -> ExclusionTable:
    """Reconcile the complete auction universe by tenor and first reason."""
    dropped = [row for row in rows if row.reason is not None]
    counts = Counter(row.reason for row in dropped)
    n_traded = sum(row.trade is not None for row in rows)
    assert len(rows) == n_traded + len(dropped)
    return {
        "in_scope": len(rows),
        "traded": n_traded,
        "excluded": len(dropped),
        "by_reason": {reason: counts[reason] for reason in Reason},
        "by_tenor": {
            tenor: {
                "in_scope": sum(row.auction.tenor == tenor for row in rows),
                "traded": sum(row.auction.tenor == tenor and row.trade is not None for row in rows),
                "by_reason": dict(
                    Counter(row.reason for row in dropped if row.auction.tenor == tenor)
                ),
            }
            for tenor in sorted({row.auction.tenor for row in rows})
        },
        "events": [
            {
                "date": row.auction.day,
                "tenor": row.auction.tenor,
                "reason": row.reason,
                "detail": row.detail,
            }
            for row in dropped
        ],
    }


def replay_signature(rows: Sequence[Outcome]) -> list[tuple[object, ...]]:
    """Extract every decision, exclusion and signed contract without marks or returns."""
    return [
        (
            row.auction.key,
            row.reason,
            row.detail,
            row.entry,
            row.exit,
            tuple(
                (leg.root, leg.contract, leg.position_dv01_usd, leg.entry.end_utc, leg.exit.end_utc)
                for leg in row.trade.legs
            )
            if row.trade
            else (),
        )
        for row in rows
    ]


def check_replays(
    market: Market, raw_auctions: pd.DataFrame, rows: list[Outcome], shocks: Floats
) -> dict[str, object]:
    """Prove H1 memberships and positions survive future prices and masked auction results."""
    signature = replay_signature(rows)
    keys = [row.auction for row in rows]
    entry_checks = 0
    for event, shock in zip(keys, shocks, strict=True):
        replay = base_outcomes(replace(market, close_points=shock), keys)
        assert replay_signature(replay) == signature
        cut = deadline(event.day)
        for old, new in zip(rows, replay, strict=True):
            if old.trade is None:
                continue
            assert new.trade is not None
            for leg in old.trade.legs:
                if leg.entry.end_utc <= cut:
                    assert market.close_points[leg.entry.row] == shock[leg.entry.row]
                    entry_checks += 1
            if old.auction.day <= event.day:
                assert old.trade == new.trade
    announcements = {
        "auction_date",
        "original_security_term",
        "inflation_index_security",
        "floating_rate",
        "offering_amt",
        "closing_time_comp",
        "reopening",
    }
    sealed = sorted(set(raw_auctions.columns) - announcements)
    assert {"total_accepted", "bid_to_cover_ratio", "high_yield", "primary_dealer_accepted"} <= set(
        sealed
    )
    changed = raw_auctions.assign(**{col: f"PERTURBED_{i}" for i, col in enumerate(sealed)})
    assert base_outcomes(market, load_auctions(changed, LAUNCH)) == rows
    flipped = raw_auctions.assign(
        reopening=np.where(raw_auctions["reopening"] == "Yes", "No", "Yes")
    )
    assert replay_signature(base_outcomes(market, load_auctions(flipped, LAUNCH))) == signature
    assert_h1_rolls(market, [row for row in rows if row.trade is not None])
    return {
        "price_replay_cutoffs": len(shocks),
        "date_contract_and_position_sets_unchanged": True,
        "entry_leg_values_rechecked": entry_checks,
        "completed_h1_returns_unchanged": True,
        "auction_columns_perturbed": sealed,
        "reopening_flag_flip_did_not_change_signals": True,
        "h1_exit_contracts_already_front_from_entry_through_exit": True,
        "synthetic_clock_stats_and_tick_checks": True,
    }


def synthetic_checks() -> None:
    """Check the C1 boundary, future-price truncation, signs and a known Newey-West result."""
    dates = [date(2018, 1, day) for day in range(2, 8)] + [
        date(2018, 7, day) for day in range(2, 8)
    ]
    index = pd.DatetimeIndex(
        [deadline(day) + offset * MINUTE for day in dates for offset in (-1, 0, 1)]
    )
    data = pd.DataFrame({"value": np.tile([1.0, 2.0, 999.0], len(dates))}, index=index)
    data = data.drop(deadline(dates[2]))

    def at_mark(values: pd.DataFrame) -> pd.Series:
        times = pd.DatetimeIndex(values.index)
        bars = values.assign(
            ts=times - MINUTE,
            session_date=times.tz_convert(NEW_YORK).date,
            instrument_id=7,
            symbol="TOY",
            is_front=True,
        )
        selected = c1_rows(bars)
        marks = values["value"].iloc[selected["source_row"].to_numpy(dtype=np.intp)]
        return marks.set_axis(pd.DatetimeIndex([deadline(day) for day in selected["session_date"]]))

    observed = at_mark(data)
    assert observed.loc[deadline(dates[2])] == 1.0
    assert int((observed == 2.0).sum()) == len(dates) - 1
    assert deadline(dates[0]).hour == 20
    assert deadline(dates[-1]).hour == 19
    assert_causal(at_mark, data, cut_points=8, seed=315)
    assert math.isclose(yield_move_bp(100, 99, "UB"), 100 / 18.5)
    assert math.isclose(yield_move_bp(100, 101, "ZN"), -100 / 6.3)
    measured = distribution(np.arange(1.0, 6.0), 1.0)["nw_t"]
    assert measured is not None
    assert math.isclose(measured, 3 / math.sqrt(44 / 75))
    synthetic_definition_check()


def synthetic_definition_check() -> None:
    """A reused `(instrument_id, symbol)` links to distinct ticks on its two dates."""
    session_1, session_2 = date(2011, 6, 1), date(2021, 6, 1)
    marks = pd.DataFrame(
        {
            "root": ["UB", "UB"],
            "instrument_id": [1, 1],
            "symbol": ["UBM1", "UBM1"],
            "bar_end": [deadline(session_1), deadline(session_2)],
        }
    )
    definitions = pd.DataFrame(
        {
            "root": ["UB", "UB"],
            "instrument_class": ["F", "F"],
            "instrument_id": [1, 1],
            "raw_symbol": ["UBM1", "UBM1"],
            "min_price_increment": [0.03125, 0.015625],
            "first_seen": ["2011-01-01", "2021-01-01"],
            "activation": ["2010-06-01", "2020-06-01"],
            "expiration": ["2011-06-21", "2021-06-21"],
        }
    )
    timed = definitions_on_bar_dates(marks, definitions)
    assert timed["min_price_increment"].tolist() == [0.03125, 0.015625]


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """Window-specific numerical evidence and the inputs to registered gates."""

    results: dict[str, object]
    trials: dict[str, Trial]
    candidate_scores: dict[str, list[Score]]
    matched_delta: Trial
    stress_net_mean_bp: float
    later_development_net_bp: float | None


def secondary_summaries(
    variants: Mapping[str, Variant], sample: Sample, trials: Mapping[str, Trial], sample_name: str
) -> dict[str, object]:
    """Apply the six-member, one-sided Holm correction to development NW p-values."""
    p_values = (
        {
            candidate: float(scipy_stats.norm.sf(t))
            if (t := trials[candidate].nw_t) is not None
            else None
            for candidate in variants
        }
        if sample_name == "development"
        else {}
    )
    adjusted = (
        quant_tools().adjust_pvalues(
            [p if p is not None else 1.0 for p in p_values.values()], "holm"
        )
        if p_values
        else []
    )
    holm = dict(zip(p_values, adjusted, strict=True))
    return {
        candidate: {
            **full_summary(variant.scores, sample),
            "one_sided_p": p_values.get(candidate),
            "holm_p": holm.get(candidate) if p_values.get(candidate) is not None else None,
            "events_using_later_front": variant.later_front_dates,
        }
        for candidate, variant in variants.items()
    }


def evaluate(
    market: Market,
    sample_name: str,
    h1: Sequence[Outcome],
    calendar: Sequence[Auction],
    spans: frozenset[date],
) -> Evaluation:
    """Evaluate only the frozen H1, benchmarks and registered alternatives in one sample."""
    sample = SAMPLES[sample_name]
    rows = [row for row in h1 if sample.contains(row.auction.day)]
    kept = [row for row in rows if row.trade is not None]
    events = trade_scores(kept)
    if not events:
        raise ValueError(f"no eligible auctions in {sample_name}")
    variants = secondary_rules(market, rows, sample_name)
    secondary_trials = {key: trial(value.scores, sample) for key, value in variants.items()}
    matched, matched_trial, matched_delta = matched_statistics(market, sample, kept, spans)
    carry, carry_trial = carry_statistics(market, sample, events)
    diagnostic = variant_outcomes(
        market, [score_auction(market, row.auction, ("ZF", "ZN")) for row in kept]
    )
    halves = (
        {
            name: full_summary([row for row in events if part.contains(row.day)], part)
            for name, part in DEV_HALVES.items()
        }
        if sample_name == "development"
        else {}
    )
    late = (
        [row.net_bp for row in events if DEV_HALVES["2015-2018"].contains(row.day)]
        if halves
        else []
    )
    return Evaluation(
        results={
            "dates": [sample.start, sample.end],
            "h1": full_summary(events, sample),
            "development_halves": halves,
            "benchmarks": {
                "a_zero_bp": 0.0,
                "b_matched_weeks": matched,
                "c_static_carry": carry,
                "d_zf_zn": {
                    **full_summary(diagnostic.scores, sample),
                    "events_using_later_front": diagnostic.later_front_dates,
                    "unscored_H1_events": sorted(
                        {row.auction.key for row in kept}
                        - {(e.day, e.tenor) for e in diagnostic.scores}
                    ),
                },
            },
            "secondary": secondary_summaries(variants, sample, secondary_trials, sample_name),
            "diagnostics": diagnostics(market, sample, kept, calendar),
        },
        trials={
            H1: trial(events, sample),
            **secondary_trials,
            B: matched_trial,
            C: carry_trial,
            D: trial(
                diagnostic.scores, sample, "ZF short, ZN long on the eligible H1 auction windows."
            ),
        },
        candidate_scores={H1: events, **{key: variant.scores for key, variant in variants.items()}},
        matched_delta=matched_delta,
        stress_net_mean_bp=float(np.mean([row.stress_net_bp for row in events])),
        later_development_net_bp=float(np.mean(late)) if late else None,
    )


def kill_criteria(development: Evaluation, validation: Evaluation) -> tuple[dict[str, object], str]:
    """Judge the five gates at the registered cost thresholds and in the registered order."""
    dev, val = development.trials[H1], validation.trials[H1]
    later, benchmark = development.later_development_net_bp, development.matched_delta.net_bp
    pass1 = dev.net_bp is not None and dev.net_bp > 0 and dev.nw_t is not None and dev.nw_t >= 1.5
    pass2 = later is not None and later > 0
    pass3 = benchmark is not None and benchmark > 0
    pass4 = val.net_bp is not None and val.net_bp > 0
    stress_applies = all((pass1, pass2, pass3, pass4))
    stress_positive = development.stress_net_mean_bp > 0
    criteria = {
        "1": {
            "rule": "Development desk net > 0 and Newey-West t >= 1.5",
            "net_bp": dev.net_bp,
            "nw_t": dev.nw_t,
            "verdict": "pass" if pass1 else "fail",
        },
        "2": {
            "rule": "2015-2018 development desk net > 0",
            "net_bp": later,
            "verdict": "pass" if pass2 else "fail",
        },
        "3": {
            "rule": "Development paired H1 minus matched control mean > 0",
            "h1_minus_control_bp": benchmark,
            "nw_t": development.matched_delta.nw_t,
            "verdict": "pass" if pass3 else "fail",
        },
        "4": {
            "rule": "Validation desk net > 0",
            "net_bp": val.net_bp,
            "verdict": "pass" if pass4 else "fail",
        },
        "5": {
            "rule": "If 1-4 pass, development tick stress net > 0 to advance beyond watch",
            "stress_net_bp": development.stress_net_mean_bp,
            "verdict": ("pass" if stress_positive else "watch")
            if stress_applies
            else "not applicable",
        },
    }
    verdict = (
        "rejected"
        if not stress_applies
        else ("passes round-one gates" if stress_positive else "watch")
    )
    return criteria, verdict


def deflation(evaluations: Mapping[str, Evaluation]) -> dict[str, object]:
    """Deflate Sharpe using observed trial dispersion on development and both candidate counts."""
    dev = evaluations["development"]
    candidates = (H1, *SECONDARY)
    groups = {"all_logged_candidates": tuple(dev.trials), "registered_rules_only": candidates}
    out: dict[str, object] = {}
    for label, ids in groups.items():
        ratios = [ratio for candidate in ids if (ratio := dev.trials[candidate].sharpe) is not None]
        assert len(ratios) == len(ids)
        dispersion = float(np.std(ratios, ddof=1))
        out[label] = {
            "candidate_ids": ids,
            "development_per_observation_sharpe_dispersion": dispersion,
            "samples": {
                name: {
                    candidate: quant_tools().dsr(net_values(scores), len(ids), dispersion)
                    for candidate, scores in measured.candidate_scores.items()
                }
                for name, measured in evaluations.items()
            },
        }
    return out


def date_json(value: object) -> str:
    """JSON default encoder for dates and timestamps, with no implicit object dumping."""
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"unsupported JSON data type: {type(value).__name__}")


def sample_of(day: date) -> str:
    """Name the development or validation sample for an in-scope event."""
    return next(name for name, sample in SAMPLES.items() if sample.contains(day))


def event_record(row: Outcome) -> dict[str, object]:
    """Emit only the allowed calendar, contract, position and derived H1 fields."""
    row_data = {
        "auction_date": row.auction.day,
        "tenor_years": row.auction.tenor,
        "window": sample_of(row.auction.day),
        "reopening": row.auction.reopening,
        "status": "kept" if row.trade is not None else "excluded",
        "reason": row.reason,
        "detail": row.detail,
        "entry_session": row.entry,
        "exit_session": row.exit,
    }
    trade = row.trade
    for i, label in enumerate(("long_end", "hedge")):
        leg = trade.legs[i] if trade else None
        row_data.update(
            {
                f"{label}_root": row.roots[i],
                f"{label}_contract": leg.contract[1] if leg else None,
                f"{label}_position_dv01_usd": leg.position_dv01_usd if leg else 0,
                f"{label}_entry_bar_end_utc": leg.entry.end_utc.isoformat() if leg else None,
                f"{label}_exit_bar_end_utc": leg.exit.end_utc.isoformat() if leg else None,
                f"{label}_yield_change_bp": leg.yield_change_bp if leg else None,
            }
        )
    return {
        **row_data,
        "gross_bp": trade.gross_bp if trade else None,
        "cost_bp": trade.desk_cost_bp if trade else None,
        "net_bp": trade.gross_bp - trade.desk_cost_bp if trade else None,
        "stress_cost_bp": trade.stress_cost_bp if trade else None,
        "stress_net_bp": trade.gross_bp - trade.stress_cost_bp if trade else None,
    }


def write_outputs(
    results: dict[str, object],
    rows: list[Outcome],
    evaluations: Mapping[str, Evaluation],
    code: str,
) -> None:
    """Write derived results, the accounting ledger and one trial row per sample and rule."""
    payload = json.dumps(results, indent=2, allow_nan=False, default=date_json) + "\n"
    (HERE / "results.json").write_text(payload, encoding="utf-8")
    events = [event_record(row) for row in rows]
    with (HERE / "events.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(events[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)
    lines = [
        json.dumps(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": "net_bp_per_event",
                "value": trial_stats.net_bp,
                "unit": "bp",
                "n_obs": trial_stats.n_obs,
                "cost_id": "desk-v1",
                "code": code,
                "status": "ok" if trial_stats.net_bp is not None else "failed",
                "note": trial_stats.note,
            },
            allow_nan=False,
        )
        for sample, evaluation in evaluations.items()
        for candidate, trial_stats in evaluation.trials.items()
    ]
    (HERE / "trials.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Run the causal audits and reproduce all AUC-2 round-one numerical artifacts locally."""
    synthetic_checks()
    manifest = auc2.manifest()
    actual = {name: manifest["windows"][name] for name in SAMPLES}
    declared = {
        name: [sample.start.isoformat(), sample.end.isoformat()] for name, sample in SAMPLES.items()
    }
    if (
        actual != declared
        or manifest["study"] != "AUC-2"
        or manifest["span"][-1] != CUT.isoformat()
    ):
        raise ValueError("the input is not the registered pre-2023 AUC-2 extract")
    raw = auc2.auctions()
    counts = manifest["counts"]
    if (
        len(raw) != counts["calendars/treasury_auctions_notes_bonds"]
        or raw["auction_date"].max() >= CUT.isoformat()
    ):
        raise ValueError("auction row count or date differs from the sealed extract manifest")
    calendar = load_auctions(raw, {**LAUNCH, 10: LAUNCH[30]})
    auctions = [auction for auction in calendar if auction.tenor in LAUNCH]
    market, shocked, audit = load_market([deadline(auction.day) for auction in auctions], counts)
    h1 = base_outcomes(market, auctions)
    causality = check_replays(market, raw, h1, shocked)
    spans = auction_spans(market, auctions)
    evaluations = {name: evaluate(market, name, h1, calendar, spans) for name in SAMPLES}
    gates, verdict = kill_criteria(evaluations["development"], evaluations["validation"])
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    exclusions = {
        name: exclusion_table([row for row in h1 if sample.contains(row.auction.day)])
        for name, sample in SAMPLES.items()
    }
    output = {
        "study": "AUC-2",
        "run_id": RUN_ID,
        "code_sha256": code,
        "units": "yield bp per eligible event and USD at the registered 3k DV01 per order",
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "decision_dv01_usd_per_order": DV01_USD,
        "n_variants_evaluated": 1 + len(SECONDARY),
        "n_secondary_tests": len(SECONDARY),
        "n_logged_candidates_including_benchmarks": len(evaluations["development"].trials),
        "n_candidate_sample_runs": sum(len(value.trials) for value in evaluations.values()),
        "windows": {name: value.results for name, value in evaluations.items()},
        "kill_criteria": gates,
        "round_one_verdict": verdict,
        "deflated_sharpe": deflation(evaluations),
        "causality": causality,
        "data_audit": audit,
        "exclusions": exclusions,
    }
    write_outputs(output, h1, evaluations, code)
    print("sample\tin_scope\tkept\texcluded\tfirst_reason\tcount")
    for name, table in exclusions.items():
        for reason, count in table["by_reason"].items():
            print(
                f"{name}\t{table['in_scope']}\t{table['traded']}\t{table['excluded']}\t{reason}\t{count}"
            )


if __name__ == "__main__":
    main()
