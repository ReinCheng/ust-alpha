"""Run the registered ROLL-2 and RREV-1 L1 study on the frozen extract.

All arithmetic is in points or bp of front-leg yield. Raw observations stay in memory.
Run from the repository root with ``uv run --locked python research/signals/ROLL-2/codex/study.py``.
"""

import csv
import hashlib
import importlib.util
import json
import math
import sys
import tomllib
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Literal, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import t as student_t

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import roll2

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[3]
NY = ZoneInfo("America/New_York")
USD_PER_BP = 3_000
SAFE_END = date(2023, 1, 1)
TN_START = date(2016, 2, 29)
SAMPLES = ("development", "validation")
ROOTS = roll2.PRIMARY_ROOTS
LEGS = ("front", "next", "spread")
ONE_MINUTE = pd.Timedelta(minutes=1)
RUN_ID = "codex-r1-20261206"
COST_ID = "spread-v1"
SECONDARIES = ("S1", "S2", "S3", "S4", "R1", "R2")
SECONDARY_IDS = {
    "S1": "ROLL-2/S1/peak",
    "S2": "ROLL-2/S2/oi-dose",
    "S3": "ROLL-2/S3/tn",
    "S4": "ROLL-2/S4/index-minute",
    "R1": "RREV-1/R1/sized",
    "R2": "RREV-1/R2/signal10",
}
C1_LEVELS = frozenset(("c1_1459", "c1_earlier"))
PRICE_COLUMNS = ["open", "high", "low", "close"]

type F64 = npt.NDArray[np.float64]
type DayKey = tuple[str, date]
type DateValues = list[tuple[date, float]]
type JsonScalar = str | int | float | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]


class StatTools(Protocol):
    """Functions of the repository's quantitative research toolkit used in this study."""

    def nw_lags(self, n: int, horizon: int = 1) -> int:
        """Return the sample-size and horizon lag rule."""
        ...

    def long_run_var(self, x: F64, lags: int) -> float:
        """Return the Bartlett long-run variance."""
        ...

    def nw_t_mean(self, x: F64, lags: int | None = None) -> float:
        """Return the Newey-West t-statistic of the mean."""
        ...

    def nw_slope(self, y: F64, x: F64, lags: int) -> tuple[float, float]:
        """Return the OLS slope and its Newey-West t-statistic."""
        ...

    def dsr(self, r: F64, n_trials: int, sr_trials_std: float | None = None) -> dict[str, float]:
        """Return the deflated Sharpe results at the observation frequency."""
        ...

    def adjust_pvalues(self, p: Sequence[float], method: str = "holm") -> list[float]:
        """Adjust p-values for the supplied family size."""
        ...


class ScheduleRow(Protocol):
    """Calendar columns of a checked roll schedule row."""

    root: str
    fnd: date
    start_session: date
    end_session: date
    delivery: date


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """A dated leg of a roll schedule, with its scheduled-entry tick in price points."""

    instrument_id: int
    symbol: str
    tick_points: float
    expiry_month: date
    instrument_class: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    """Contract identities and exchange-calendar sessions of one root's quarterly roll."""

    root: str
    fnd: date
    sample: str
    start: date
    end: date
    legs: Mapping[str, Contract]

    def day(self, offset: int) -> date:
        """Return the CBOT session at the given business-day offset from FND."""
        return roll2.add_business_days(self.fnd, offset)


@dataclass(frozen=True, slots=True, kw_only=True)
class Definition:
    """Instrument definition valid from first through last observation date, inclusive."""

    root: str
    contract: Contract
    first_day: date
    last_day: date


type Definitions = Mapping[tuple[int, str], Sequence[Definition]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """Price in points and source of a dated mark, with local bar-start clock if applicable."""

    price_points: float
    level: str
    bar_start_ny: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Daily:
    """One dated leg's settlement and open interest, with UTC publication timestamps."""

    settle_points: float | None = None
    settle_at: pd.Timestamp | None = None
    oi_contracts: float | None = None
    oi_at: pd.Timestamp | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """Change in settlement spread in points, with its actual dates and information cutoff."""

    change_points: float
    start: date
    end: date
    known_at: pd.Timestamp

    @property
    def position(self) -> float:
        """Return the signed reversal position in front-leg DV01 units."""
        return -float(np.sign(self.change_points)) if self.change_points else 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class InterestShare:
    """Front open-interest share and the source date and publication timestamp of each leg."""

    share: float
    front_date: date
    next_date: date
    front_at: pd.Timestamp
    next_at: pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Pair-local bars and settlements keyed by leg and CME session."""

    roll: Roll
    c1: Mapping[DayKey, Mark]
    daily: Mapping[DayKey, Daily]
    hour_counts: Mapping[DayKey, int]
    index_marks: Mapping[tuple[str, str], Mark]

    def settlement(self, session: date) -> tuple[float, pd.Timestamp] | None:
        """Return front minus next in points, ready at the later publication timestamp."""
        front, nxt = (self.daily.get((leg, session), Daily()) for leg in LEGS[:2])
        if front.settle_points is None or nxt.settle_points is None:
            return None
        assert front.settle_at is not None
        assert nxt.settle_at is not None
        return front.settle_points - nxt.settle_points, max(front.settle_at, nxt.settle_at)

    def spread_mark(self, session: date, orientation: int) -> Mark | None:
        """Return the registered settlement-time spread mark in front-minus-next points."""
        if listed := self.c1.get(("spread", session)):
            return replace(listed, price_points=orientation * listed.price_points)
        if settled := self.settlement(session):
            return Mark(price_points=settled[0], level="settlement")
        return None

    def front_mark(self, session: date) -> Mark | None:
        """Return the front's C1 mark or its settlement in points on the same session."""
        if front := self.c1.get(("front", session)):
            return front
        daily = self.daily.get(("front", session), Daily())
        if daily.settle_points is None:
            return None
        return Mark(price_points=daily.settle_points, level="settlement")


@dataclass(frozen=True, slots=True, kw_only=True)
class Holding:
    """A same-pair move between two marks, scaled by the front at entry."""

    entry: date
    exit: date
    entry_mark: Mark
    exit_mark: Mark
    front_entry: Mark

    @property
    def move_points(self) -> float:
        """Change in the long-spread price in points."""
        return self.exit_mark.price_points - self.entry_mark.price_points


@dataclass(frozen=True, slots=True, kw_only=True)
class Primary:
    """Available primary entry/exit, reversal signal and entry-time open interest for a pair."""

    roll: Roll
    holding: Holding | None
    holding_reason: str
    signal: Signal | None
    interest: InterestShare | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """One rule's realized bp at its signed number of 3k units and its gross spread ticks."""

    roll: Roll
    position: float | None = None
    gross_bp: float | None = None
    cost_bp: float | None = None
    stress_net_bp: float | None = None
    desk_net_bp: float | None = None
    gross_ticks: float | None = None
    reason: str = ""

    @property
    def net_bp(self) -> float | None:
        """Return decision-cost net bp, with unavailable outcomes left missing."""
        if self.gross_bp is None or self.cost_bp is None:
            return None
        return self.gross_bp - self.cost_bp

    @property
    def traded(self) -> bool:
        """Whether the rule held a nonzero position with defined entry and exit."""
        return self.net_bp is not None and bool(self.position)


@dataclass(frozen=True, slots=True, kw_only=True)
class Convention:
    """Development-only residual diagnostics in outright ticks and the chosen orientation."""

    matched_sessions: int
    native_median_ticks: float
    flipped_median_ticks: float
    native_median_abs_ticks: float
    flipped_median_abs_ticks: float
    chosen_abs_p90_ticks: float
    native_within_one_tick_share: float
    orientation: int


def _stats_tools() -> StatTools:
    path = REPO / ".claude/skills/quant-alpha-research/scripts/qar.py"
    spec = importlib.util.spec_from_file_location("_roll2_qar", path)
    if spec is None or spec.loader is None:
        msg = "Quantitative inference toolkit could not be loaded"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast(StatTools, module)


def _utc_at(session: date, hour: int = 15, minute: int = 0) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(session, time(hour, minute), tzinfo=NY).astimezone(UTC))


def _float_or_none(value: float) -> float | None:
    if pd.isna(value):
        return None
    if not math.isfinite(value):
        msg = "Nonfinite input value in the frozen extract"
        raise ValueError(msg)
    return float(value)


def _month(day: date, offset: int = 0) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def _check_scope(frame: pd.DataFrame, field: str, expected_rows: int) -> None:
    if len(frame) != expected_rows or frame[field].isna().any() or (frame[field] >= SAFE_END).any():
        msg = f"Frozen extract failed the row count or pre-2023 bound for {field}"
        raise ValueError(msg)


def _read_schedule(windows: Mapping[str, Sequence[str]], stored: pd.DataFrame) -> list[Roll]:
    start = date.fromisoformat(windows["development"][0])
    end = date.fromisoformat(windows["validation"][1])
    expected = pd.concat(
        [
            roll2.roll_schedule(root, TN_START if root == "TN" else start, end)
            for root in roll2.ROOTS
        ],
        ignore_index=True,
    )
    keys = ["root", "fnd"]
    calendar = expected.sort_values(keys, ignore_index=True)
    data = stored.sort_values(keys, ignore_index=True)
    pd.testing.assert_frame_equal(data[calendar.columns], calendar, check_dtype=False)
    assert len(data) == 278
    assert (data["end_session"] < SAFE_END).all()
    bounds = data[["fnd", "prev_fnd", "start_session", "end_session"]]
    sessions = cast(
        Iterable[tuple[date, date, date, date]], bounds.itertuples(index=False, name=None)
    )
    for fnd, prev_fnd, first, last in sessions:
        assert first == max(start, roll2.add_business_days(prev_fnd, 1))
        assert last == roll2.add_business_days(fnd, 2)
    sample_end = date.fromisoformat(windows["development"][1])
    return [
        Roll(
            root=row.root,
            fnd=row.fnd,
            sample="development" if row.fnd <= sample_end else "validation",
            start=row.start_session,
            end=row.end_session,
            legs={
                leg: Contract(
                    instrument_id=int(getattr(row, f"{leg}_id")),
                    symbol=getattr(row, f"{leg}_symbol"),
                    tick_points=float(getattr(row, f"{leg}_tick")),
                    expiry_month=_month(row.delivery, 3 if leg == "next" else 0),
                    instrument_class="S" if leg == "spread" else "F",
                )
                for leg in LEGS
            },
        )
        for row in cast(Iterable[ScheduleRow], data.itertuples(index=False))
    ]


def _instrument_definitions(frame: pd.DataFrame) -> Definitions:
    lookup: dict[tuple[int, str], list[Definition]] = defaultdict(list)
    columns = [
        "root",
        "instrument_id",
        "raw_symbol",
        "instrument_class",
        "expiration",
        "min_price_increment",
        "first_seen",
        "last_seen",
    ]
    records = cast(
        Iterable[tuple[str, int, str, str, pd.Timestamp, float, pd.Timestamp, pd.Timestamp]],
        frame[columns].itertuples(index=False, name=None),
    )
    for root, ident, symbol, klass, expiry, tick, first, last in records:
        if pd.isna(expiry):
            continue
        lookup[(ident, symbol)].append(
            Definition(
                root=root,
                contract=Contract(
                    instrument_id=ident,
                    symbol=symbol,
                    tick_points=tick,
                    expiry_month=_month(expiry.date()),
                    instrument_class=klass,
                ),
                first_day=first.date(),
                last_day=last.date(),
            )
        )
    return lookup


def _dated_tick(defs: Definitions, roll: Roll, leg: str, session: date) -> float:
    contract = roll.legs[leg]
    ticks = [
        d.contract.tick_points
        for d in defs.get((contract.instrument_id, contract.symbol), ())
        if d.root == roll.root
        and d.first_day <= session <= d.last_day
        and d.contract.expiry_month == contract.expiry_month
        and d.contract.instrument_class == contract.instrument_class
    ]
    if len(ticks) != 1 or not math.isfinite(ticks[0]) or ticks[0] <= 0:
        msg = f"No unique positive dated {leg} tick for {roll.root} {roll.fnd} at {session}"
        raise ValueError(msg)
    return ticks[0]


def _quality_exclusions(quality: pd.DataFrame, root: str) -> frozenset[date]:
    use = quality.loc[
        quality["root"].isin(("*", root))
        & quality["schema"].isin(("*", "ohlcv-1m"))
        & quality["action"].eq("exclude")
    ]
    return frozenset(
        first + timedelta(days=offset)
        for first, last in use[["date_from", "date_to"]].itertuples(index=False, name=None)
        for offset in range((last - first).days + 1)
    )


def _check_pair_keys(frame: pd.DataFrame, roll: Roll, session_col: str, key: str) -> None:
    seen = set(frame[["leg", "instrument_id", "symbol"]].itertuples(index=False, name=None))
    allowed = {(leg, v.instrument_id, v.symbol) for leg, v in roll.legs.items()}
    if (
        not seen.issubset(allowed)
        or not frame[session_col].between(roll.start, roll.end).all()
        or frame.duplicated(["leg", key]).any()
    ):
        msg = f"Unexpected instrument, session or duplicate in {roll.root} {roll.fnd}"
        raise ValueError(msg)


def _daily_table(settlements: pd.DataFrame) -> dict[DayKey, Daily]:
    columns = ["leg", "trade_date", "settle_px", "settle_at", "open_interest", "open_interest_at"]
    records = cast(
        Iterable[tuple[str, date, float, pd.Timestamp, float, pd.Timestamp]],
        settlements[columns].itertuples(index=False, name=None),
    )
    out = {
        (leg, session): Daily(
            settle_points=_float_or_none(settle),
            settle_at=None if pd.isna(settle_at) else settle_at,
            oi_contracts=_float_or_none(interest),
            oi_at=None if pd.isna(interest_at) else interest_at,
        )
        for leg, session, settle, settle_at, interest, interest_at in records
    }
    if any(
        (d.settle_points is None) != (d.settle_at is None)
        or (d.oi_contracts is None) != (d.oi_at is None)
        or (d.oi_contracts is not None and d.oi_contracts < 0)
        for d in out.values()
    ):
        msg = "A daily input lacks a matching publication timestamp or has invalid open interest"
        raise ValueError(msg)
    return out


def _c1_lookup(bars: pd.DataFrame, roll: Roll, clock: str = "14:59") -> dict[DayKey, Mark]:
    legs = {(v.instrument_id, v.symbol): leg for leg, v in roll.legs.items()}
    marks = roll2.c1_marks(bars, clock=clock)
    columns = ["instrument_id", "symbol", "session_date", "mark", "mark_minute", "fallback"]
    rows = cast(
        Iterable[tuple[int, str, date, float, str, bool]],
        marks[columns].itertuples(index=False, name=None),
    )
    return {
        (legs[(ident, symbol)], session): Mark(
            price_points=price,
            level="c1_earlier" if fallback else "c1_1459",
            bar_start_ny=start,
        )
        for ident, symbol, session, price, start, fallback in rows
    }


def _index_mark_lookup(bars: pd.DataFrame, roll: Roll) -> dict[tuple[str, str], Mark]:
    day = bars.loc[bars["session_date"].eq(roll.day(-3))]
    spread = day.loc[day["leg"].eq("spread") & day["minute_ny"].isin(("14:54", "15:04"))]
    prints = spread[["minute_ny", "close"]]
    rows = cast(Iterable[tuple[str, float]], prints.itertuples(index=False, name=None))
    exact = {
        ("spread", start): Mark(price_points=close, level="exact_minute", bar_start_ny=start)
        for start, close in rows
    }
    early_front = _c1_lookup(day.loc[day["leg"].eq("front")], roll, clock="14:54")
    if front := early_front.get(("front", roll.day(-3))):
        exact[("front", "14:54")] = replace(front, level="intraday_front")
    return exact


def _prepare_market(
    roll: Roll, bars: pd.DataFrame, daily: pd.DataFrame, excluded: frozenset[date]
) -> Market:
    ny = bars["ts"].dt.tz_convert(NY)
    if not ny.dt.date.eq(bars["session_date"]).all():
        msg = "Afternoon bar timestamps disagree with CME session dates"
        raise ValueError(msg)
    clean = bars.loc[~bars["session_date"].isin(excluded)].assign(minute_ny=ny.dt.strftime("%H:%M"))
    hour = clean.loc[clean["minute_ny"].between("14:00", "14:59")]
    counts = hour.groupby(["leg", "session_date"]).size().reset_index(name="n_bars")
    hours = cast(Iterable[tuple[str, date, int]], counts.itertuples(index=False, name=None))
    return Market(
        roll=roll,
        c1=_c1_lookup(clean, roll),
        daily=_daily_table(daily),
        hour_counts={(leg, session): count for leg, session, count in hours},
        index_marks=_index_mark_lookup(clean, roll),
    )


def _price_convention(markets: Sequence[Market]) -> Convention:
    native, flipped = [], []
    for market in markets:
        if market.roll.sample != "development":
            continue
        tick = market.roll.legs["front"].tick_points
        for (leg, session), mark in market.c1.items():
            if leg != "spread" or mark.level != "c1_1459":
                continue
            if settled := market.settlement(session):
                native.append((mark.price_points - settled[0]) / tick)
                flipped.append((-mark.price_points - settled[0]) / tick)
    if not native:
        msg = "No paired development 14:59 marks for the spread convention check"
        raise ValueError(msg)
    native_median, flipped_median = float(np.median(native)), float(np.median(flipped))
    orientation = 1 if abs(native_median) <= 1 else -1
    if orientation == -1 and abs(flipped_median) > 1:
        msg = "Neither listed spread orientation agrees with settlements within one outright tick"
        raise ValueError(msg)
    chosen = native if orientation == 1 else flipped
    return Convention(
        matched_sessions=len(native),
        native_median_ticks=native_median,
        flipped_median_ticks=flipped_median,
        native_median_abs_ticks=float(np.median(np.abs(native))),
        flipped_median_abs_ticks=float(np.median(np.abs(flipped))),
        chosen_abs_p90_ticks=float(np.quantile(np.abs(chosen), 0.9)),
        native_within_one_tick_share=float(np.mean(np.abs(native) <= 1)),
        orientation=orientation,
    )


def _preceding_days(day: date, bound: date) -> Iterable[date]:
    while day >= bound:
        yield day
        day = roll2.add_business_days(day, -1)


def _last_spread_mark(
    market: Market, day: date, bound: date, orientation: int
) -> tuple[date, Mark] | None:
    for session in _preceding_days(day, bound):
        if mark := market.spread_mark(session, orientation):
            return session, mark
    return None


def _holding(market: Market, orientation: int, offset: int) -> tuple[Holding | None, str]:
    roll = market.roll
    entry = _last_spread_mark(market, roll.day(offset), roll.start, orientation)
    if entry is None:
        return None, "no_entry_spread_mark_in_pair"
    entry_date, entry_mark = entry
    exit_mark = _last_spread_mark(
        market, roll.day(-2), roll2.add_business_days(entry_date, 1), orientation
    )
    if exit_mark is None:
        return None, "no_exit_spread_mark_after_entry"
    front_entry = market.front_mark(entry_date)
    if front_entry is None:
        return None, "no_front_reference_at_entry"
    assert front_entry.price_points > 0
    return (
        Holding(
            entry=entry_date,
            exit=exit_mark[0],
            entry_mark=entry_mark,
            exit_mark=exit_mark[1],
            front_entry=front_entry,
        ),
        "",
    )


def _known_settlement(
    market: Market, target: date, entry: date
) -> tuple[date, float, pd.Timestamp] | None:
    cutoff = _utc_at(entry)
    before_entry = roll2.add_business_days(entry, -1)
    for day in _preceding_days(min(target, before_entry), market.roll.start):
        if (settled := market.settlement(day)) and settled[1] < cutoff:
            return day, settled[0], settled[1]
    return None


def _signal(market: Market, anchor: date, entry: date, start_offset: int) -> Signal | None:
    first = _known_settlement(market, roll2.add_business_days(anchor, start_offset), entry)
    last = _known_settlement(market, roll2.add_business_days(anchor, -11), entry)
    if first is None or last is None:
        return None
    assert first[0] <= last[0] < entry
    return Signal(
        change_points=last[1] - first[1],
        start=first[0],
        end=last[0],
        known_at=max(first[2], last[2]),
    )


def _interest_share(front: tuple[date, Daily], nxt: tuple[date, Daily]) -> InterestShare | None:
    a, b = front[1], nxt[1]
    if a.oi_contracts is None or b.oi_contracts is None or a.oi_contracts + b.oi_contracts == 0:
        return None
    assert a.oi_at is not None
    assert b.oi_at is not None
    return InterestShare(
        share=a.oi_contracts / (a.oi_contracts + b.oi_contracts),
        front_date=front[0],
        next_date=nxt[0],
        front_at=a.oi_at,
        next_at=b.oi_at,
    )


def _entry_interest(market: Market, entry: date) -> InterestShare | None:
    cutoff = _utc_at(entry)
    known = [
        max(
            (
                (day, data)
                for (leg, day), data in market.daily.items()
                if leg == side and day <= entry and data.oi_at is not None and data.oi_at < cutoff
            ),
            key=lambda pair: pair[0],
            default=None,
        )
        for side in LEGS[:2]
    ]
    a, b = known
    return _interest_share(a, b) if a is not None and b is not None else None


def _primary(market: Market, orientation: int) -> Primary:
    bounds, reason = _holding(market, orientation, -10)
    entry = bounds.entry if bounds else market.roll.day(-10)
    return Primary(
        roll=market.roll,
        holding=bounds,
        holding_reason=reason,
        signal=_signal(market, market.roll.fnd, entry, -16),
        interest=_entry_interest(market, entry),
    )


def _bp(points: float, front_points: float, root: str) -> float:
    assert front_points > 0
    return float(roll2.points_to_bp(points, front_points, root).item())


def _movement(roll: Roll, holding: Holding) -> float:
    return _bp(holding.move_points, holding.front_entry.price_points, roll.root)


def _flat(roll: Roll, reason: str) -> Outcome:
    return Outcome(
        roll=roll,
        position=0.0,
        gross_bp=0.0,
        cost_bp=0.0,
        stress_net_bp=0.0,
        desk_net_bp=0.0,
        gross_ticks=0.0,
        reason=reason,
    )


def _trade(
    roll: Roll,
    holding: Holding,
    position: float,
    defs: Definitions,
    desk_round_trip_bp: float | None = None,
) -> Outcome:
    if position == 0:
        return _flat(roll, "zero_signal")
    front, nxt, spread = (_dated_tick(defs, roll, leg, holding.entry) for leg in LEGS)
    ref = holding.front_entry.price_points
    size = abs(position)
    gross = position * _movement(roll, holding)
    cost = size * float(roll2.spread_v1_bp(spread, ref, roll.root).item())
    stress = size * float(roll2.tick_v1_legs_bp(front, nxt, ref, roll.root).item())
    if desk_round_trip_bp is not None:
        assert size == 1
    return Outcome(
        roll=roll,
        position=position,
        gross_bp=gross,
        cost_bp=cost,
        stress_net_bp=gross - stress,
        desk_net_bp=None if desk_round_trip_bp is None else gross - desk_round_trip_bp,
        gross_ticks=position * holding.move_points / spread,
    )


def _base_h2(primary: Primary, defs: Definitions, desk_round_trip_bp: float | None) -> Outcome:
    if primary.holding is None:
        return Outcome(roll=primary.roll, reason=primary.holding_reason)
    if primary.signal is None:
        return Outcome(roll=primary.roll, reason="no_published_pre_entry_signal")
    return _trade(primary.roll, primary.holding, primary.signal.position, defs, desk_round_trip_bp)


def _oi_position(current: InterestShare | None, history: Sequence[InterestShare | None]) -> float:
    earlier = [v.share for v in history if v is not None]
    if current is None or len(earlier) < 8:
        return 0.0
    return -1.0 if current.share > float(np.median(earlier)) else 0.0


def _sized_position(signal: Signal | None, history: Sequence[Signal | None]) -> float:
    prior = [s.change_points for s in history[-8:] if s is not None]
    if signal is None or len(prior) != 8:
        return 0.0
    sd_points = float(np.std(prior, ddof=1))
    if sd_points == 0:
        return -2.0 * float(np.sign(signal.change_points))
    return signal.position * min(abs(signal.change_points) / sd_points, 2.0)


def _dose(primary: Primary, earlier: Sequence[Primary], defs: Definitions) -> Outcome:
    roll, hold = primary.roll, primary.holding
    if len(earlier) < 8:
        return Outcome(roll=roll, reason="eight_roll_warmup")
    if hold is None:
        return Outcome(roll=roll, reason=primary.holding_reason)
    if primary.interest is None:
        return _flat(roll, "no_published_entry_open_interest")
    history = [r.interest for r in earlier]
    if sum(v is not None for v in history) < 8:
        return _flat(roll, "fewer_than_eight_prior_open_interest_shares")
    position = _oi_position(primary.interest, history)
    return (
        _trade(roll, hold, position, defs) if position else _flat(roll, "at_or_below_prior_median")
    )


def _sized(primary: Primary, earlier: Sequence[Primary], defs: Definitions) -> Outcome:
    roll, hold = primary.roll, primary.holding
    if len(earlier) < 8:
        return Outcome(roll=roll, reason="eight_roll_warmup")
    if hold is None:
        return Outcome(roll=roll, reason=primary.holding_reason)
    past = [r.signal for r in earlier[-8:]]
    if primary.signal is None or any(signal is None for signal in past):
        return _flat(roll, "incomplete_signal_history")
    return _trade(roll, hold, _sized_position(primary.signal, past), defs)


def _index_trade(market: Market, orientation: int, defs: Definitions) -> Outcome:
    roll = market.roll
    first = market.index_marks.get(("spread", "14:54"))
    last = market.index_marks.get(("spread", "15:04"))
    if first is None or last is None:
        return _flat(roll, "missing_exact_spread_minute")
    front = market.index_marks.get(("front", "14:54"))
    if front is None:
        return _flat(roll, "no_front_reference_by_index_entry")
    session = roll.day(-3)
    hold = Holding(
        entry=session,
        exit=session,
        entry_mark=replace(first, price_points=orientation * first.price_points),
        exit_mark=replace(last, price_points=orientation * last.price_points),
        front_entry=front,
    )
    return _trade(roll, hold, -1.0, defs)


def _secondary_rules(
    market: Market,
    primary: Primary,
    earlier: Sequence[Primary],
    orientation: int,
    defs: Definitions,
) -> dict[str, Outcome]:
    roll, hold = primary.roll, primary.holding
    peak, reason = _holding(market, orientation, -5)
    s1 = _trade(roll, peak, -1.0, defs) if peak else Outcome(roll=roll, reason=reason)
    s4 = _index_trade(market, orientation, defs)
    signal = _signal(market, roll.fnd, hold.entry, -21) if hold else None
    if hold and signal is not None:
        r2 = _trade(roll, hold, signal.position, defs)
    else:
        r2 = Outcome(roll=roll, reason=primary.holding_reason or "no_published_pre_entry_signal")
    return {
        "S1": s1,
        "S2": _dose(primary, earlier, defs),
        "S4": s4,
        "R1": _sized(primary, earlier, defs),
        "R2": r2,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class NonRoll:
    """Gross bp for the two settlement-marked rules in one control month of the same pair."""

    month_end: date
    h1_bp: float | None = None
    h2_bp: float | None = None
    reason: str = ""
    h2_signal_fallbacks: tuple[tuple[date, date], ...] = ()


def _non_roll(market: Market, month_offset: int) -> NonRoll:
    month = _month(market.roll.fnd, month_offset)
    last = roll2.last_business_day(month.year, month.month)
    e, x = (roll2.add_business_days(last, i) for i in (-10, -2))
    a, b = market.settlement(e), market.settlement(x)
    front = market.daily.get(("front", e), Daily()).settle_points
    if a is None or b is None or front is None:
        return NonRoll(month_end=last, reason="missing_exact_control_settlement")
    move = _bp(b[0] - a[0], front, market.roll.root)
    signal = _signal(market, last, e, -16)
    fallbacks = (
        tuple(
            (target, used)
            for k, used in ((-16, signal.start), (-11, signal.end))
            if (target := roll2.add_business_days(last, k)) != used
        )
        if signal
        else ()
    )
    return NonRoll(
        month_end=last,
        h1_bp=-move,
        h2_bp=None if signal is None else signal.position * move,
        reason="no_control_signal" if signal is None else "",
        h2_signal_fallbacks=fallbacks,
    )


def _settle_move(market: Market, hold: Holding | None) -> float | None:
    if hold is None:
        return None
    a, b = market.settlement(hold.entry), market.settlement(hold.exit)
    if a is None or b is None:
        return None
    return _bp(b[0] - a[0], hold.front_entry.price_points, market.roll.root)


def _drift_neutral(primary: Primary, earlier: Sequence[Primary]) -> float | None:
    hold, signal = primary.holding, primary.signal
    if hold is None or signal is None:
        return None
    past = [_movement(r.roll, r.holding) for r in earlier if r.holding is not None]
    if len(past) < 8:
        return None
    return signal.position * (_movement(primary.roll, hold) - float(np.mean(past)))


def _spread_steps(market: Market, hold: Holding | None, orientation: int) -> list[float | None]:
    if hold is None:
        return [None] * 8
    sessions = [market.spread_mark(market.roll.day(i), orientation) for i in range(-10, -1)]
    moves = [
        None
        if a is None or b is None
        else _bp(b.price_points - a.price_points, hold.front_entry.price_points, market.roll.root)
        for a, b in pairwise(sessions)
    ]
    if hold.entry == market.roll.day(-10) and hold.exit == market.roll.day(-2):
        complete = [v for v in moves if v is not None]
        if len(complete) == 8:
            assert math.isclose(sum(complete), _movement(market.roll, hold), abs_tol=1e-12)
    return moves


def _outright_yield(market: Market, hold: Holding | None) -> float | None:
    if hold is None or (last := market.front_mark(hold.exit)) is None:
        return None
    first = hold.front_entry.price_points
    return -_bp(last.price_points - first, first, market.roll.root)


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """Primary and secondary scoring and diagnostic quantities for one schedule row."""

    primary: Primary
    h1: Outcome
    h2: Outcome | None
    secondary: Mapping[str, Outcome]
    non_roll: Sequence[NonRoll] = ()
    settle_move_bp: float | None = None
    drift_neutral_bp: float | None = None
    step_bp: Sequence[float | None] = ()
    zn_yield_bp: float | None = None

    @property
    def roll(self) -> Roll:
        """Return the exact dated contract pair of the event."""
        return self.primary.roll


def _evaluate(
    market: Market,
    orientation: int,
    defs: Definitions,
    earlier: Sequence[Primary],
    desk_round_trip_bp: float | None,
) -> Event:
    roll = market.roll
    p = _primary(market, orientation)
    hold = p.holding
    h1 = (
        _trade(roll, hold, -1.0, defs, desk_round_trip_bp)
        if hold
        else Outcome(roll=roll, reason=p.holding_reason)
    )
    h2 = _base_h2(p, defs, desk_round_trip_bp) if roll.root != "TN" else None
    variants = (
        _secondary_rules(market, p, earlier, orientation, defs)
        if roll.root in ROOTS and roll.sample == "development"
        else {"S3": h1}
        if roll.root == "TN"
        else {}
    )
    if roll.root not in ROOTS:
        return Event(primary=p, h1=h1, h2=h2, secondary=variants)
    return Event(
        primary=p,
        h1=h1,
        h2=h2,
        secondary=variants,
        non_roll=tuple(_non_roll(market, month) for month in (-2, -1)),
        settle_move_bp=_settle_move(market, hold),
        drift_neutral_bp=_drift_neutral(p, earlier),
        step_bp=_spread_steps(market, hold, orientation),
        zn_yield_bp=_outright_yield(market, hold) if roll.root == "ZN" else None,
    )


def _corrupt_settlements(daily: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
    out = daily.copy()
    prices = daily.loc[mask, "settle_px"].to_numpy(dtype=float)
    out.loc[mask, "settle_px"] = 3.7 * prices + 100.0 + np.arange(len(prices)) / 7
    return out


def _entry_signature(primary: Primary) -> tuple[object, ...]:
    hold = primary.holding
    entry = (hold.entry, hold.entry_mark, hold.front_entry, hold.exit) if hold else None
    sign = primary.signal.position if primary.signal else None
    return primary.roll, entry, primary.holding_reason, -1.0 if hold else None, sign, primary.signal


def _audit_pair(
    frame: pd.DataFrame,
    daily: pd.DataFrame,
    market: Market,
    orientation: int,
    *,
    primary: Primary,
    excluded: frozenset[date],
) -> Counter[str]:
    roll, hold = primary.roll, primary.holding
    entry = hold.entry if hold else roll.day(-10)
    exit_day = hold.exit if hold else roll.day(-2)
    exit_cut = _utc_at(exit_day)
    late_bar = frame["ts"].ge(exit_cut)
    late_date = daily["trade_date"].gt(exit_day)
    late_settlement = late_date | daily["settle_at"].gt(exit_cut)
    bars = frame.copy()
    noisy = bars.loc[late_bar, PRICE_COLUMNS].to_numpy(dtype=float)
    bars.loc[late_bar, PRICE_COLUMNS] = 2.3 * noisy + 300 + np.arange(len(noisy))[:, None] / 13
    after = _prepare_market(roll, bars, _corrupt_settlements(daily, late_date), excluded)
    assert _primary(after, orientation) == primary
    truncated = _prepare_market(roll, frame.loc[~late_bar], daily.loc[~late_date], excluded)
    assert _primary(truncated, orientation) == primary
    late_publication = replace(
        after, daily=_daily_table(_corrupt_settlements(daily, late_settlement))
    )
    assert _entry_signature(_primary(late_publication, orientation)) == _entry_signature(primary)
    new_enough = daily["trade_date"].ge(roll.day(-10))
    perturbed = replace(market, daily=_daily_table(_corrupt_settlements(daily, new_enough)))
    assert _signal(perturbed, roll.fnd, entry, -16) == primary.signal
    if primary.signal is not None:
        assert primary.signal.end < entry
        assert primary.signal.known_at < _utc_at(entry)
    cutoff = _utc_at(entry)
    if oi := primary.interest:
        assert max(oi.front_at, oi.next_at) < cutoff
        assert max(oi.front_date, oi.next_date) <= entry
    oi_future = daily["open_interest_at"].ge(cutoff)
    oi_noisy = daily.copy()
    values = daily.loc[oi_future, "open_interest"].to_numpy(dtype=float)
    oi_noisy.loc[oi_future, "open_interest"] = 3 * values + 1 + np.arange(len(values))
    oi_market = replace(market, daily=_daily_table(oi_noisy))
    assert _entry_interest(oi_market, entry) == primary.interest
    return Counter(
        rolls_checked=1,
        price_rows_after_exit=int(late_bar.sum()),
        settlement_values_after_exit_date=int((late_date & daily["settle_px"].notna()).sum()),
        settlement_values_after_exit_clock=int(
            (late_settlement & daily["settle_px"].notna()).sum()
        ),
        settlement_values_fnd_minus_10_onward=int((new_enough & daily["settle_px"].notna()).sum()),
        oi_values_at_or_after_entry=int(oi_future.sum()),
        available_entry_oi_pairs=int(primary.interest is not None),
    )


def _toy_roll() -> Roll:
    scheduled = roll2.roll_schedule("ZN", date(2021, 11, 1), date(2021, 11, 30)).iloc[0]
    return Roll(
        root="ZN",
        fnd=scheduled["fnd"],
        sample="validation",
        start=roll2.add_business_days(scheduled["prev_fnd"], 1),
        end=roll2.add_business_days(scheduled["fnd"], 2),
        legs={
            leg: Contract(
                instrument_id=i,
                symbol=scheduled[f"{leg}_symbol"],
                tick_points=1 / 128 if leg == "spread" else 1 / 64,
                expiry_month=_month(scheduled["delivery"], 3 if leg == "next" else 0),
                instrument_class="S" if leg == "spread" else "F",
            )
            for i, leg in enumerate(LEGS, start=1)
        },
    )


def _synthetic_timing(roll: Roll) -> None:
    winter, summer = roll.day(-2), date(2021, 9, 1)
    assert winter == date(2021, 11, 26)
    assert _utc_at(winter).hour == 20
    assert _utc_at(summer).hour == 19
    spread = roll.legs["spread"]
    bars = pd.DataFrame(
        {
            "ts": [
                _utc_at(d, h, m)
                for d, h, m in [(winter, 14, 59), (winter, 15, 0), (summer, 14, 48)]
            ],
            "session_date": [winter, winter, summer],
            "instrument_id": [spread.instrument_id] * 3,
            "symbol": [spread.symbol] * 3,
            "close": [-0.125, 777.0, 0.25],
        }
    )
    marks = _c1_lookup(bars, roll)
    assert marks[("spread", winter)] == Mark(
        price_points=-0.125, level="c1_1459", bar_start_ny="14:59"
    )
    assert marks[("spread", summer)].level == "c1_earlier"
    assert _utc_at(winter, 14, 59) + ONE_MINUTE == _utc_at(winter)
    entry = roll.day(-10)
    fallback = roll.day(-3)
    market = Market(
        roll=roll,
        c1={
            ("spread", entry): Mark(price_points=-0.125, level="c1_1459"),
            ("front", entry): Mark(price_points=100.0, level="c1_1459"),
            ("spread", fallback): Mark(price_points=-0.1875, level="c1_earlier"),
        },
        daily={},
        hour_counts={},
        index_marks={},
    )
    hold, _ = _holding(market, 1, -10)
    assert hold is not None
    assert hold.exit == fallback
    assert math.isclose(_movement(roll, hold), -625 / 630)
    definition_book = {
        (leg.instrument_id, leg.symbol): [
            Definition(root=roll.root, contract=leg, first_day=roll.start, last_day=roll.end)
        ]
        for leg in roll.legs.values()
    }
    worked = _trade(roll, hold, -1.0, definition_book)
    assert worked.gross_ticks == 8
    assert worked.gross_bp is not None
    assert worked.cost_bp is not None
    assert math.isclose(worked.cost_bp, 128.125 / 630)
    assert worked.net_bp is not None
    assert math.isclose(worked.net_bp, worked.gross_bp - worked.cost_bp)
    end_settle = {
        (leg, winter): Daily(settle_points=px, settle_at=_utc_at(winter, 18))
        for leg, px in [("front", 99.75), ("next", 100.0)]
    }
    with_fallback, _ = _holding(replace(market, daily=end_settle), 1, -10)
    assert with_fallback is not None
    assert with_fallback.exit == winter
    assert with_fallback.exit_mark.level == "settlement"


def _synthetic_publications(roll: Roll) -> None:
    # Also exercise a print timestamped exactly at entry. S2 requires strictly earlier OI.
    base = roll.day(-35)
    days = [roll2.add_business_days(base, i) for i in range(30)]
    dates = pd.DatetimeIndex([_utc_at(d) for d in days])
    x = np.arange(len(days), dtype=float)
    frame = pd.DataFrame({"settle": 100 + x / 16, "oi": 50 + x}, index=dates)

    def features(data: pd.DataFrame) -> pd.DataFrame:
        daily = {
            (leg, ts.tz_convert(NY).date()): Daily(
                settle_points=settle if leg == "front" else 100.0,
                settle_at=ts,
                oi_contracts=oi if leg == "front" else 100.0,
                oi_at=ts,
            )
            for ts, settle, oi in data.itertuples(name=None)
            for leg in LEGS[:2]
        }
        market = Market(roll=roll, c1={}, daily=daily, hour_counts={}, index_marks={})
        stats = [
            (
                _signal(market, roll2.add_business_days(d, 10), d, -16),
                _entry_interest(market, d),
            )
            for d in pd.DatetimeIndex(data.index).tz_convert(NY).date
        ]
        return pd.DataFrame(
            [
                {
                    "signal_points": signal.change_points if signal else np.nan,
                    "oi_share": interest.share if interest else np.nan,
                    "dose": _oi_position(interest, [s[1] for s in stats[:i]]),
                    "size": _sized_position(signal, [s[0] for s in stats[max(0, i - 8) : i]]),
                }
                for i, (signal, interest) in enumerate(stats)
            ],
            index=data.index,
        )

    verified = features(frame)
    assert verified["signal_points"].iloc[-1] == 5 / 16
    assert math.isclose(verified["oi_share"].iloc[-1], 78 / 178)
    assert verified["dose"].iloc[-1] == -1
    assert verified["size"].iloc[-1] == -2
    assert_causal(features, frame)


@dataclass(frozen=True, slots=True, kw_only=True)
class RootRun:
    """A root's completed event records, price-convention evidence and causality counts."""

    markets: Sequence[Market]
    events: Sequence[Event]
    convention: Convention
    audit: Mapping[str, int]


def _run_root(
    root: str,
    schedule: Sequence[Roll],
    quality: pd.DataFrame,
    defs: Definitions,
    counts: Mapping[str, int],
    *,
    desk_round_trip_bp: float | None,
) -> RootRun:
    bars, daily = roll2.bars_1m(root), roll2.settlements(root)
    _check_scope(bars, "session_date", counts[f"bars_1m/{root}"])
    _check_scope(daily, "trade_date", counts[f"settlements/{root}"])
    assert str(bars["ts"].dt.tz) == "UTC"
    assert str(daily["settle_at"].dt.tz) == str(daily["open_interest_at"].dt.tz) == "UTC"
    assert bars["ts"].eq(bars["ts"].dt.floor("min")).all()
    assert np.isfinite(bars[PRICE_COLUMNS].to_numpy()).all()
    assert bool((bars.loc[bars["leg"].ne("spread"), "close"] > 0).all())
    by_bars = bars.groupby("fnd")
    by_daily = daily.groupby("fnd")
    required = {r.fnd for r in schedule}
    assert required == set(by_bars.groups) == set(by_daily.groups)
    excluded = _quality_exclusions(quality, root)
    markets, events = [], []
    history: list[Primary] = []
    audit: Counter[str] = Counter()
    for roll in schedule:
        if root == "TN" and roll.sample != "development":
            continue
        frame = by_bars.get_group(roll.fnd)
        settle = by_daily.get_group(roll.fnd)
        _check_pair_keys(frame, roll, "session_date", "ts")
        _check_pair_keys(settle, roll, "trade_date", "trade_date")
        for leg, info in roll.legs.items():
            assert _dated_tick(defs, roll, leg, roll.day(-10)) == info.tick_points
        markets.append(_prepare_market(roll, frame, settle, excluded))
    check = _price_convention(markets)
    for market in markets:
        event = _evaluate(market, check.orientation, defs, history, desk_round_trip_bp)
        events.append(event)
        history.append(event.primary)
        if root in ROOTS:
            fnd = market.roll.fnd
            audit.update(
                _audit_pair(
                    by_bars.get_group(fnd),
                    by_daily.get_group(fnd),
                    market,
                    check.orientation,
                    primary=event.primary,
                    excluded=excluded,
                )
            )
    assert {e.roll.fnd for e in events} == {m.roll.fnd for m in markets}
    return RootRun(markets=markets, events=events, convention=check, audit=audit)


class DateStats(TypedDict):
    """Inference on ordered roll dates, in bp unless dimensionless."""

    n_fnd: int
    mean_bp: float | None
    sd_bp: float | None
    nw_lag: int | None
    nw_se_bp: float | None
    nw_t: float | None
    annual_sharpe: float | None


class PnlStats(TypedDict):
    """Contract-roll means and dispersion at the registered spread-v1 cost."""

    in_scope: int
    n_scored: int
    n_traded: int
    n_listed: int
    listed_reasons: dict[str, int]
    mean_gross_bp: float | None
    mean_cost_bp: float | None
    mean_net_bp: float | None
    mean_gross_usd: float | None
    mean_cost_usd: float | None
    mean_net_usd: float | None
    mean_gross_spread_ticks: float | None
    median_net_bp: float | None
    sd_net_bp: float | None
    hit_rate: float | None
    per_trade_mean_gross_bp: float | None
    per_trade_mean_cost_bp: float | None
    per_trade_mean_net_bp: float | None
    per_trade_hit_rate: float | None


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _mean(values: Iterable[float | None]) -> float | None:
    usable = [x for x in values if x is not None]
    return float(np.mean(usable)) if usable else None


def _dollars(value: float | None) -> float | None:
    return USD_PER_BP * value if value is not None else None


def _values(rows: DateValues) -> F64:
    return np.asarray([v for _, v in rows], dtype=np.float64)


def _date_means(
    observations: Iterable[tuple[Roll, float | None]], required_roots: Sequence[str]
) -> tuple[DateValues, list[str]]:
    grouped: dict[date, dict[str, float | None]] = defaultdict(dict)
    for roll, value in observations:
        assert roll.root in required_roots
        assert roll.root not in grouped[roll.fnd]
        grouped[roll.fnd][roll.root] = value
    complete, incomplete = [], []
    for fnd, observed in sorted(grouped.items()):
        valid = [v for v in observed.values() if v is not None]
        if len(valid) == len(required_roots):
            complete.append((fnd, float(np.mean(valid))))
        else:
            incomplete.append(fnd.isoformat())
    return complete, incomplete


def _date_stats(dated: DateValues, qa: StatTools) -> DateStats:
    n = len(dated)
    values = _values(dated)
    sd = float(values.std(ddof=1)) if n > 1 else None
    lag = qa.nw_lags(n, horizon=3) if n >= 3 else None
    variance = qa.long_run_var(values, lag) if lag is not None else 0.0
    mean_bp = float(values.mean()) if n else None
    return {
        "n_fnd": n,
        "mean_bp": mean_bp,
        "sd_bp": sd,
        "nw_lag": lag,
        "nw_se_bp": math.sqrt(variance / n) if variance > 0 else None,
        "nw_t": _finite(qa.nw_t_mean(values, lag)) if lag is not None else None,
        "annual_sharpe": 2 * mean_bp / sd if sd and mean_bp is not None else None,
    }


def _pnl(rows: Sequence[Outcome]) -> PnlStats:
    traded = [r for r in rows if r.traded]
    listed = Counter(r.reason for r in rows if not r.traded)
    assert "" not in listed
    assert len(rows) == len(traded) + sum(listed.values())
    nets = [v for r in rows if (v := r.net_bp) is not None]
    active = [v for r in traded if (v := r.net_bp) is not None]
    gross, cost, net = _mean(r.gross_bp for r in rows), _mean(r.cost_bp for r in rows), _mean(nets)
    return {
        "in_scope": len(rows),
        "n_scored": len(nets),
        "n_traded": len(traded),
        "n_listed": sum(listed.values()),
        "listed_reasons": dict(listed),
        "mean_gross_bp": gross,
        "mean_cost_bp": cost,
        "mean_net_bp": net,
        "mean_gross_usd": _dollars(gross),
        "mean_cost_usd": _dollars(cost),
        "mean_net_usd": _dollars(net),
        "mean_gross_spread_ticks": _mean(r.gross_ticks for r in rows),
        "median_net_bp": float(np.median(nets)) if nets else None,
        "sd_net_bp": float(np.std(nets, ddof=1)) if len(nets) > 1 else None,
        "hit_rate": _mean(float(r > 0) for r in nets),
        "per_trade_mean_gross_bp": _mean(r.gross_bp for r in traded),
        "per_trade_mean_cost_bp": _mean(r.cost_bp for r in traded),
        "per_trade_mean_net_bp": _mean(active),
        "per_trade_hit_rate": _mean(float(r > 0) for r in active),
    }


def _concentration(dated: DateValues, qa: StatTools) -> dict[str, object]:
    if not dated:
        return {"best": None, "worst": None, "leave_one_year_out_nw_t_range": [None, None]}
    best = max(dated, key=lambda pair: pair[1])
    worst = min(dated, key=lambda pair: pair[1])
    years = sorted({day.year for day, _ in dated})
    loo = {
        str(year): _date_stats([(d, v) for d, v in dated if d.year != year], qa)["nw_t"]
        for year in years
    }
    ts = [v for v in loo.values() if v is not None]
    return {
        **{
            label: {
                "fnd": day.isoformat(),
                "net_bp": value,
                "mean_without_bp": _mean(v for d, v in dated if d != day),
            }
            for label, (day, value) in (("best", best), ("worst", worst))
        },
        "leave_one_year_out_nw_t": loo,
        "leave_one_year_out_nw_t_range": [min(ts), max(ts)] if ts else [None, None],
    }


def _series_records(dated: DateValues) -> list[dict[str, object]]:
    return [{"fnd": d.isoformat(), "value_bp": value} for d, value in dated]


def _estimator(rows: Sequence[Outcome], roots: Sequence[str], qa: StatTools) -> DateStats:
    dated, _ = _date_means(((r.roll, r.net_bp) for r in rows), roots)
    return _date_stats(dated, qa)


def _plain_view(rows: Sequence[Outcome], roots: Sequence[str], qa: StatTools) -> dict[str, object]:
    dates, missing = _date_means(((r.roll, r.net_bp) for r in rows), roots)
    return {
        "contract_rolls": _pnl(rows),
        "roll_dates": _date_stats(dates, qa),
        "incomplete_fnd": missing,
    }


def _cost_views(rows: Sequence[Outcome], qa: StatTools) -> dict[str, object]:
    stress, _ = _date_means(((r.roll, r.stress_net_bp) for r in rows), ROOTS)
    desk, _ = _date_means(((r.roll, r.desk_net_bp) for r in rows), ROOTS)
    stress_mean = _mean(r.stress_net_bp for r in rows)
    desk_mean = _mean(r.desk_net_bp for r in rows)
    return {
        "tick_v1_legs": {
            "mean_net_bp": stress_mean,
            "mean_net_usd": _dollars(stress_mean),
            "mean_cost_bp": _mean(
                r.gross_bp - r.stress_net_bp
                for r in rows
                if r.gross_bp is not None and r.stress_net_bp is not None
            ),
            "roll_dates": _date_stats(stress, qa),
            "by_root_mean_net_bp": {
                root: _mean(r.stress_net_bp for r in rows if r.roll.root == root) for root in ROOTS
            },
        },
        "desk_v1": {
            "order_dv01_usd": USD_PER_BP,
            "orders_per_trade": 4,
            "mean_net_bp": desk_mean,
            "mean_net_usd": _dollars(desk_mean),
            "roll_dates": _date_stats(desk, qa),
        },
    }


def _stratum(rows: Sequence[Outcome], qa: StatTools) -> dict[str, object]:
    return {
        "pooled": _plain_view(rows, ROOTS, qa),
        "by_root": {root: _pnl([r for r in rows if r.roll.root == root]) for root in ROOTS},
    }


def _primary_view(rows: Sequence[Outcome], qa: StatTools) -> dict[str, object]:
    dated, _ = _date_means(((r.roll, r.net_bp) for r in rows), ROOTS)
    stats = _date_stats(dated, qa)
    n = stats["n_fnd"]
    observed_sd = stats["sd_bp"]
    independent_se = observed_sd / math.sqrt(n) if observed_sd is not None and n else None
    periods = [("2010-2014", 2010, 2014), ("2015-2018", 2015, 2018)]
    by_year = {
        str(year): _stratum([r for r in rows if r.roll.fnd.year == year], qa)
        for year in sorted({r.roll.fnd.year for r in rows})
    }
    episodes = {date(2020, 2, 28), date(2020, 5, 29)}
    return {
        **_stratum(rows, qa),
        **_cost_views(rows, qa),
        "concentration": _concentration(dated, qa),
        "by_year": by_year,
        "development_halves": {
            label: _stratum([r for r in rows if a <= r.roll.fnd.year <= b], qa)
            for label, a, b in periods
            if any(a <= r.roll.fnd.year <= b for r in rows)
        },
        "february_may_2020": {
            fnd.isoformat(): _stratum([r for r in rows if r.roll.fnd == fnd], qa)
            for fnd in sorted(episodes.intersection(r.roll.fnd for r in rows))
        },
        "net_roll_date_series_bp": _series_records(dated),
        "power": {
            "prior_sd_bp": 0.29,
            "realized_sd_bp": observed_sd,
            "iid_se_bp_at_realized_sd": independent_se,
            "iid_net_bp_at_t_1p5": 1.5 * independent_se if independent_se is not None else None,
            "iid_net_bp_at_80pct_power": (
                (1.5 + 0.8416212336) * independent_se if independent_se is not None else None
            ),
        },
    }


def _rule_outcome(event: Event, hypothesis: str) -> Outcome:
    if hypothesis == "H1":
        return event.h1
    assert hypothesis == "H2"
    assert event.h2 is not None
    return event.h2


def _listed_pair(event: Event) -> bool:
    hold = event.primary.holding
    return (
        hold is not None
        and hold.entry_mark.level in C1_LEVELS
        and hold.exit_mark.level in C1_LEVELS
    )


def _hypothesis_settle(event: Event, hypothesis: str) -> float | None:
    move = event.settle_move_bp
    if move is None:
        return None
    if hypothesis == "H1":
        return -move
    signal = event.primary.signal
    return signal.position * move if signal is not None else None


@dataclass(frozen=True, slots=True, kw_only=True)
class Paired:
    """Gross bp for a registered settlement-marked benchmark contrast."""

    roll: Roll
    roll_gross_bp: float | None
    first_bp: float | None
    second_bp: float | None
    reason: str

    @property
    def delta_bp(self) -> float | None:
        """Difference of roll-window gross bp and the mean of both non-roll controls."""
        if self.roll_gross_bp is None or self.first_bp is None or self.second_bp is None:
            return None
        return self.roll_gross_bp - (self.first_bp + self.second_bp) / 2


def _pair_contrast(event: Event, hypothesis: str) -> Paired:
    first, second = event.non_roll
    a, b = (first.h1_bp, second.h1_bp) if hypothesis == "H1" else (first.h2_bp, second.h2_bp)
    base = _hypothesis_settle(event, hypothesis)
    reason = ""
    if base is None:
        reason = "missing_roll_settlement_return"
    elif a is None or b is None:
        reason = "+".join(k for k, v in (("first_month", a), ("second_month", b)) if v is None)
    return Paired(roll=event.roll, roll_gross_bp=base, first_bp=a, second_bp=b, reason=reason)


def _gross_view(observed: Sequence[tuple[Roll, float | None]], qa: StatTools) -> dict[str, object]:
    dates, missing = _date_means(observed, ROOTS)
    n_pairs = sum(v is not None for _, v in observed)
    return {
        "in_scope": len(observed),
        "n_scored_contract_rolls": n_pairs,
        "mean_contract_roll_bp": _mean(v for _, v in observed),
        "by_root_mean_bp": {
            root: _mean(v for r, v in observed if r.root == root) for root in ROOTS
        },
        "roll_dates": _date_stats(dates, qa),
        "roll_date_series_bp": _series_records(dates),
        "incomplete_fnd": missing,
    }


def _non_roll_view(pairs: Sequence[Paired], qa: StatTools) -> dict[str, object]:
    valid = [p for p in pairs if p.delta_bp is not None]
    first, second = _mean(p.first_bp for p in valid), _mean(p.second_bp for p in valid)
    return {
        "gate_contrast": _gross_view([(p.roll, p.delta_bp) for p in pairs], qa),
        "paired_roll_settle_mean_gross_bp": _mean(p.roll_gross_bp for p in valid),
        "paired_first_control_mean_gross_bp": first,
        "paired_second_control_mean_gross_bp": second,
        "paired_control_mean_gross_bp": (first + second) / 2
        if first is not None and second is not None
        else None,
        "missing_pairs": [
            {"fnd": p.roll.fnd.isoformat(), "root": p.roll.root, "reason": p.reason}
            for p in pairs
            if p.reason
        ],
    }


def _benchmark_clean(events: Sequence[Event], hypothesis: str, qa: StatTools) -> dict[str, object]:
    listed = [e for e in events if _listed_pair(e)]
    overlap = [e for e in listed if _hypothesis_settle(e, hypothesis) is not None]
    return {
        "both_marks_listed": _plain_view([_rule_outcome(e, hypothesis) for e in listed], ROOTS, qa),
        "all_settlement_marks_gross": _gross_view(
            [(e.roll, _hypothesis_settle(e, hypothesis)) for e in events], qa
        ),
        "matched_listed_gross": _gross_view(
            [(e.roll, _rule_outcome(e, hypothesis).gross_bp) for e in overlap], qa
        ),
        "matched_settlement_gross": _gross_view(
            [(e.roll, _hypothesis_settle(e, hypothesis)) for e in overlap], qa
        ),
    }


def _mark_coverage(events: Sequence[Event]) -> dict[str, object]:
    result: dict[str, object] = {}
    for root in (*ROOTS, "pooled"):
        holdings = [e.primary.holding for e in events if root in ("pooled", e.roll.root)]
        groups = {
            "entry": [h.entry_mark.level if h else "missing" for h in holdings],
            "exit": [h.exit_mark.level if h else "missing" for h in holdings],
            "front_entry_reference": [h.front_entry.level if h else "missing" for h in holdings],
        }
        tallies: dict[str, object] = {}
        for group, levels in (
            *groups.items(),
            ("entry_and_exit", groups["entry"] + groups["exit"]),
        ):
            counts = Counter(levels)
            tallies[group] = {
                level: {
                    "n": counts[level],
                    "share": counts[level] / len(levels) if levels else None,
                }
                for level in ("c1_1459", "c1_earlier", "settlement", "missing")
            }
        result[root] = tallies
    return result


def _bar_coverage(markets: Sequence[Market]) -> dict[str, object]:
    out: dict[str, object] = {}
    for leg in LEGS:
        keys = [(m, m.roll.day(i)) for m in markets for i in range(-10, -1)]
        hours = [m.hour_counts.get((leg, day), 0) for m, day in keys]
        exact = [
            mark.level == "c1_1459" if (mark := m.c1.get((leg, d))) else False for m, d in keys
        ]
        out[leg] = {
            "scheduled_sessions": len(keys),
            "scheduled_entries_with_hour_mark": sum(
                (leg, m.roll.day(-10)) in m.c1 for m in markets
            ),
            "scheduled_exits_with_hour_mark": sum((leg, m.roll.day(-2)) in m.c1 for m in markets),
            "share_with_1459_bar": _mean(float(v) for v in exact),
            "share_with_hour_bar": _mean(float(v > 0) for v in hours),
            "median_bars_in_hour": float(np.median(hours)) if hours else None,
        }
    return out


def _mark_moves(events: Sequence[Event]) -> list[dict[str, str]]:
    moved = []
    for e in events:
        h = e.primary.holding
        if h and (h.entry != e.roll.day(-10) or h.exit != e.roll.day(-2)):
            moved.append(
                {
                    "root": e.roll.root,
                    "fnd": e.roll.fnd.isoformat(),
                    "entry_offset_session": e.roll.day(-10).isoformat(),
                    "entry_session": h.entry.isoformat(),
                    "exit_offset_session": e.roll.day(-2).isoformat(),
                    "exit_session": h.exit.isoformat(),
                }
            )
    return moved


def _publication_diagnostics(events: Sequence[Event]) -> dict[str, object]:
    real = [e for e in events if e.primary.holding is not None]
    signals = [(e, e.primary.signal) for e in real if e.primary.signal is not None]
    oi = [(e, e.primary.interest) for e in real if e.primary.interest is not None]
    signal_minutes, oi_minutes = [], []
    for event, signal in signals:
        assert event.primary.holding is not None
        assert signal is not None
        signal_minutes.append((_utc_at(event.primary.holding.entry) - signal.known_at) / ONE_MINUTE)
    for event, obs in oi:
        assert event.primary.holding is not None
        assert obs is not None
        oi_minutes.append(
            (_utc_at(event.primary.holding.entry) - max(obs.front_at, obs.next_at)) / ONE_MINUTE
        )
    return {
        "h2_signals_observed": len(signals),
        "h2_start_fallbacks": sum(s is not None and s.start != e.roll.day(-16) for e, s in signals),
        "h2_end_fallbacks": sum(s is not None and s.end != e.roll.day(-11) for e, s in signals),
        "h2_minimum_publication_lead_minutes": min(signal_minutes, default=None),
        "entry_oi_shares_observed": len(oi),
        "entry_oi_shares_with_different_leg_dates": sum(
            obs is not None and obs.front_date != obs.next_date for _, obs in oi
        ),
        "entry_oi_minimum_publication_lead_minutes": min(oi_minutes, default=None),
    }


def _oi_path(markets: Sequence[Market]) -> list[dict[str, object]]:
    path: list[dict[str, object]] = []
    for offset in range(-15, 2):
        shares = []
        for market in markets:
            session = market.roll.day(offset)
            front, nxt = (market.daily.get((leg, session), Daily()) for leg in LEGS[:2])
            if pair := _interest_share((session, front), (session, nxt)):
                shares.append((market.roll.root, pair.share))
        path.append(
            {
                "offset": offset,
                "pooled": {"n": len(shares), "mean_front_share": _mean(v for _, v in shares)},
                "by_root": {
                    root: {
                        "n": sum(r == root for r, _ in shares),
                        "mean_front_share": _mean(v for r, v in shares if r == root),
                    }
                    for root in ROOTS
                },
            }
        )
    return path


def _level_regression(events: Sequence[Event], qa: StatTools) -> dict[str, object]:
    y, _ = _date_means(((e.roll, e.h1.gross_bp) for e in events), ROOTS)
    zn = {e.roll.fnd: e.zn_yield_bp for e in events if e.roll.root == "ZN"}
    pairs = [(value, x) for fnd, value in y if (x := zn[fnd]) is not None]
    if len(pairs) < 5:
        return {"n_fnd": len(pairs), "slope_bp_per_bp": None, "slope_nw_t": None}
    returns, yields = np.asarray(pairs, dtype=float).T
    lag = qa.nw_lags(len(pairs), horizon=3)
    slope, t_stat = qa.nw_slope(returns, yields, lag)
    return {
        "n_fnd": len(pairs),
        "slope_bp_per_bp": _finite(slope),
        "slope_nw_t": _finite(t_stat),
        "intercept_bp": _finite(float(returns.mean() - slope * yields.mean())),
        "r_squared": _finite(float(np.corrcoef(returns, yields)[0, 1] ** 2)),
        "nw_lag": lag,
    }


def _diagnostics(
    events: Sequence[Event], markets: Sequence[Market], qa: StatTools
) -> dict[str, object]:
    return {
        "mark_levels": _mark_coverage(events),
        "spread_bar_coverage": {
            r: _bar_coverage([m for m in markets if m.roll.root == r]) for r in ROOTS
        },
        "moved_marks": _mark_moves(events),
        "settlement_endpoint_coverage": _publication_diagnostics(events),
        "listed_vs_settlement": {h: _benchmark_clean(events, h, qa) for h in ("H1", "H2")},
        "long_spread_per_step": [
            {
                "from_fnd_offset": i - 10,
                "to_fnd_offset": i - 9,
                "pooled_n": sum(e.step_bp[i] is not None for e in events),
                "pooled_mean_bp": _mean(e.step_bp[i] for e in events),
                "by_root": {
                    r: {
                        "n": sum(e.step_bp[i] is not None for e in events if e.roll.root == r),
                        "mean_bp": _mean(e.step_bp[i] for e in events if e.roll.root == r),
                    }
                    for r in ROOTS
                },
            }
            for i in range(8)
        ],
        "published_trade_date_open_interest_migration": _oi_path(markets),
        "h1_gross_on_zn_outright_yield_change": _level_regression(events, qa),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class SampleEvidence:
    """Observed events and paired gate inputs for one FND-assigned window."""

    name: str
    primary: Sequence[Event]
    markets: Sequence[Market]
    controls: Sequence[Event]
    h1_pairs: Sequence[Paired]
    h2_pairs: Sequence[Paired]

    def rows(self, hypothesis: str) -> list[Outcome]:
        """Return per-contract-roll outcomes in bp for H1 or H2."""
        return [_rule_outcome(e, hypothesis) for e in self.primary]

    def drift_values(self) -> list[tuple[Roll, float | None]]:
        """Return gross drift-neutral H2 in bp, with warmup rolls marked missing."""
        return [(e.roll, e.drift_neutral_bp) for e in self.primary]


def _sample_evidence(
    sample: str, events: Sequence[Event], markets: Sequence[Market]
) -> SampleEvidence:
    primary = [e for e in events if e.roll.sample == sample and e.roll.root in ROOTS]
    assert len(primary) == (102 if sample == "development" else 48)
    assert {root: sum(e.roll.root == root for e in primary) for root in ROOTS} == dict.fromkeys(
        ROOTS, len(primary) // len(ROOTS)
    )
    return SampleEvidence(
        name=sample,
        primary=primary,
        markets=[m for m in markets if m.roll.sample == sample and m.roll.root in ROOTS],
        controls=[e for e in events if e.roll.sample == sample and e.roll.root in ("ZT", "ZF")],
        h1_pairs=[_pair_contrast(e, "H1") for e in primary],
        h2_pairs=[_pair_contrast(e, "H2") for e in primary],
    )


def _roll_counts(evidence: SampleEvidence, hypotheses: Sequence[str]) -> dict[str, object]:
    return {
        h: {
            root: {
                "in_scope": len(rows),
                "traded": (pnl := _pnl(rows))["n_traded"],
                "listed": pnl["n_listed"],
                "listed_reasons": pnl["listed_reasons"],
            }
            for root in ROOTS
            if (rows := [r for r in evidence.rows(h) if r.roll.root == root])
        }
        for h in hypotheses
    }


def _benchmark_views(evidence: SampleEvidence, qa: StatTools) -> dict[str, object]:
    return {
        "a_zero": {"gross_and_net_bp": 0.0},
        "b_h1_non_roll": _non_roll_view(evidence.h1_pairs, qa),
        "c_control_roots": {
            h: {
                root: _plain_view(
                    [_rule_outcome(e, h) for e in evidence.controls if e.roll.root == root],
                    (root,),
                    qa,
                )
                for root in ("ZT", "ZF")
            }
            for h in ("H1", "H2")
        },
        "d_h2_non_roll": {
            **_non_roll_view(evidence.h2_pairs, qa),
            "signal_fallbacks": [
                {
                    "root": event.roll.root,
                    "fnd": event.roll.fnd.isoformat(),
                    "control_month_end": control.month_end.isoformat(),
                    "scheduled_signal_date": target.isoformat(),
                    "used_signal_date": used.isoformat(),
                }
                for event in evidence.primary
                for control in event.non_roll
                for target, used in control.h2_signal_fallbacks
            ],
        },
        "e_h2_drift_neutral": _gross_view(evidence.drift_values(), qa),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class SecondaryTest:
    """One registered secondary rule, its contract-roll outcomes and FND-date inference."""

    name: str
    outcomes: Sequence[Outcome]
    dates: DateValues
    incomplete_fnd: Sequence[str]
    date_stats: DateStats
    p_one_sided: float | None


def _secondary_tests(events: Sequence[Event], qa: StatTools) -> dict[str, SecondaryTest]:
    tests = {}
    for name in SECONDARIES:
        outcomes = [e.secondary[name] for e in events if name in e.secondary]
        assert len(outcomes) == (12 if name == "S3" else 102)
        roots = ("TN",) if name == "S3" else ROOTS
        dated, missing = _date_means(((r.roll, r.net_bp) for r in outcomes), roots)
        tested = _date_stats(dated, qa)
        t_stat = tested["nw_t"]
        p = float(student_t.sf(t_stat, len(dated) - 1)) if t_stat is not None else None
        tests[name] = SecondaryTest(
            name=name,
            outcomes=outcomes,
            dates=dated,
            incomplete_fnd=missing,
            date_stats=tested,
            p_one_sided=p,
        )
    return tests


def _secondary_results(
    tests: Mapping[str, SecondaryTest], develop: SampleEvidence, qa: StatTools
) -> tuple[dict[str, object], dict[str, object]]:
    results: dict[str, object] = {}
    dsr: dict[str, object] = {}
    for hypothesis, names in (("H1", SECONDARIES[:4]), ("H2", SECONDARIES[4:])):
        family = [tests[name] for name in names]
        ps = qa.adjust_pvalues(
            [test.p_one_sided if test.p_one_sided is not None else 1.0 for test in family]
        )
        results[hypothesis] = {
            test.name: {
                "candidate_id": SECONDARY_IDS[test.name],
                "contract_rolls": _pnl(test.outcomes),
                "roll_dates": test.date_stats,
                "incomplete_or_warmup_fnd": list(test.incomplete_fnd),
                "one_sided_p": test.p_one_sided,
                "holm_p": p_adj if test.p_one_sided is not None else None,
            }
            for test, p_adj in zip(family, ps, strict=True)
        }
        base, _ = _date_means(((r.roll, r.net_bp) for r in develop.rows(hypothesis)), ROOTS)
        stats = [_date_stats(base, qa), *(test.date_stats for test in family)]
        sharpes = [s["annual_sharpe"] / 2 for s in stats if s["annual_sharpe"] is not None]
        trial_std = float(np.std(sharpes, ddof=1)) if len(sharpes) == len(stats) else None
        dsr[hypothesis] = qa.dsr(_values(base), 1 + len(family), trial_std)
    return results, dsr


class Gate(TypedDict):
    """A preregistered kill criterion with its threshold, observed values and disposition."""

    item: int
    criterion: str
    status: str
    evidence: dict[str, float | None]


def _gate(
    item: int, criterion: str, triggered: bool | None, evidence: dict[str, float | None]
) -> Gate:
    status = "insufficient_evidence" if triggered is None else "triggered" if triggered else "pass"
    return {"item": item, "criterion": criterion, "status": status, "evidence": evidence}


def _dev_gate(rows: Sequence[Outcome], qa: StatTools) -> Gate:
    net, t_stat = _pnl(rows)["mean_net_bp"], _estimator(rows, ROOTS, qa)["nw_t"]
    kill = net <= 0 or t_stat < 1.5 if net is not None and t_stat is not None else None
    return _gate(
        1,
        "Development mean net <= 0 bp or roll-date NW t < 1.5",
        kill,
        {"net_bp": net, "nw_t": t_stat},
    )


def _nonpositive_gate(item: int, criterion: str, value: float | None, metric: str) -> Gate:
    return _gate(item, criterion, None if value is None else value <= 0, {metric: value})


def _sign_gate(rows: Sequence[Outcome]) -> Gate:
    zn = _mean(r.gross_bp for r in rows if r.roll.root == "ZN")
    bonds = _mean(r.gross_bp for r in rows if r.roll.root in ("ZB", "UB"))
    trigger = None if zn is None or bonds is None else zn * bonds < 0
    return _gate(
        4,
        "Opposite development gross signs for ZN and pooled ZB/UB",
        trigger,
        {"zn_gross_bp": zn, "zb_ub_gross_bp": bonds},
    )


def _gross_date_stats(
    observations: Iterable[tuple[Roll, float | None]], qa: StatTools
) -> DateStats:
    dated, _ = _date_means(observations, ROOTS)
    return _date_stats(dated, qa)


def _kill_criteria(
    develop: SampleEvidence, validation: SampleEvidence, qa: StatTools
) -> dict[str, object]:
    result: dict[str, object] = {}
    b = _gross_date_stats(((p.roll, p.delta_bp) for p in develop.h1_pairs), qa)
    d = _gross_date_stats(((p.roll, p.delta_bp) for p in develop.h2_pairs), qa)
    e = _gross_date_stats(develop.drift_values(), qa)
    for hypothesis in ("H1", "H2"):
        dev, val = develop.rows(hypothesis), validation.rows(hypothesis)
        later_net = _mean(r.net_bp for r in dev if 2015 <= r.roll.fnd.year <= 2018)
        gates = [
            _dev_gate(dev, qa),
            _nonpositive_gate(2, "2015-2018 mean net <= 0 bp", later_net, "net_bp"),
        ]
        if hypothesis == "H1":
            gates += [
                _nonpositive_gate(
                    3,
                    "H1-settle minus two matched controls <= 0 bp",
                    b["mean_bp"],
                    "gross_delta_bp",
                ),
                _sign_gate(dev),
            ]
        else:
            gates += [
                _nonpositive_gate(
                    3, "Causal drift-neutral gross <= 0 bp", e["mean_bp"], "gross_bp"
                ),
                _nonpositive_gate(
                    4,
                    "H2-settle minus two matched controls <= 0 bp",
                    d["mean_bp"],
                    "gross_delta_bp",
                ),
            ]
        gates.append(
            _nonpositive_gate(5, "Validation mean net <= 0 bp", _pnl(val)["mean_net_bp"], "net_bp")
        )
        stress = _mean(r.stress_net_bp for r in dev)
        stress_gate = _nonpositive_gate(
            6, "If 1-5 pass, legged stress mean net <= 0 bp", stress, "stress_net_bp"
        )
        rejected = any(g["status"] != "pass" for g in gates)
        if rejected:
            stress_gate["status"] = "not_applicable"
        first = next((g["item"] for g in gates if g["status"] != "pass"), None)
        gates.append(stress_gate)
        verdict = (
            "rejected"
            if rejected
            else "watch"
            if stress_gate["status"] != "pass"
            else "research-pass"
        )
        result[hypothesis] = {"verdict": verdict, "first_rejection_gate": first, "criteria": gates}
    return result


class Trial(TypedDict):
    """One registered candidate and sample record in the intake schema."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: Literal["ok", "failed"]
    note: str


def _trial(
    candidate: str,
    sample: str,
    metric: str,
    stats: DateStats,
    value: float | None,
    *,
    code: str,
    note: str,
) -> Trial:
    t_stat = stats["nw_t"]
    summary = f"NW t={t_stat:.9g}" if t_stat is not None else "NW t unavailable"
    return {
        "candidate_id": candidate,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": value,
        "unit": "bp",
        "n_obs": stats["n_fnd"],
        "cost_id": COST_ID,
        "code": code,
        "status": "ok" if value is not None and t_stat is not None else "failed",
        "note": f"{note} n_obs counts FNDs. {summary}.",
    }


def _sample_trials(e: SampleEvidence, qa: StatTools, code: str) -> list[Trial]:
    out = []
    for hypothesis, prefix in (("H1", "ROLL-2"), ("H2", "RREV-1")):
        rules = {
            f"{prefix}/{hypothesis}/base": (e.rows(hypothesis), ROOTS),
            **{
                f"{prefix}/B/{root.lower()}": (
                    [_rule_outcome(v, hypothesis) for v in e.controls if v.roll.root == root],
                    (root,),
                )
                for root in ("ZT", "ZF")
            },
        }
        for candidate, (rows, roots) in rules.items():
            stats = _estimator(rows, roots, qa)
            pnl = _pnl(rows)
            out.append(
                _trial(
                    candidate,
                    e.name,
                    "net_bp_per_roll",
                    stats,
                    pnl["mean_net_bp"],
                    code=code,
                    note=f"{pnl['n_scored']} scored contract-rolls at the decision cost.",
                )
            )
    control_rules = {
        "ROLL-2/B/non-roll": [(p.roll, p.delta_bp) for p in e.h1_pairs],
        "RREV-1/B/non-roll": [(p.roll, p.delta_bp) for p in e.h2_pairs],
        "RREV-1/B/drift-neutral": e.drift_values(),
    }
    for candidate, data in control_rules.items():
        stats = _gross_date_stats(data, qa)
        label = (
            "Gross paired settlement contrast."
            if candidate.endswith("non-roll")
            else "Gross drift-neutral return."
        )
        out.append(
            _trial(
                candidate,
                e.name,
                "gross_bp_per_roll",
                stats,
                stats["mean_bp"],
                code=code,
                note=label,
            )
        )
    return out


def _secondary_trials(tests: Mapping[str, SecondaryTest], code: str) -> list[Trial]:
    return [
        _trial(
            SECONDARY_IDS[name],
            "development",
            "net_bp_per_roll",
            test.date_stats,
            (pnl := _pnl(test.outcomes))["mean_net_bp"],
            code=code,
            note=(
                f"{pnl['n_scored']} scored contract-rolls. "
                f"{pnl['n_traded']} trades. Registered secondary."
            ),
        )
        for name, test in tests.items()
    ]


def _csv_row(event: Event) -> dict[str, JsonScalar]:
    roll, hold, signal = event.roll, event.primary.holding, event.primary.signal
    row: dict[str, JsonScalar] = {
        "fnd": roll.fnd.isoformat(),
        "window": roll.sample,
        "root": roll.root,
        **{f"{k}_symbol": roll.legs[k].symbol for k in LEGS},
        "scheduled_entry": roll.day(-10).isoformat(),
        "scheduled_exit": roll.day(-2).isoformat(),
        "entry_session": hold.entry.isoformat() if hold else None,
        "exit_session": hold.exit.isoformat() if hold else None,
        "entry_mark_level": hold.entry_mark.level if hold else "missing",
        "exit_mark_level": hold.exit_mark.level if hold else "missing",
        "front_entry_mark_level": hold.front_entry.level if hold else "missing",
        "h2_signal_start": signal.start.isoformat() if signal else None,
        "h2_signal_end": signal.end.isoformat() if signal else None,
        "h2_signal_sign": int(-signal.position) if signal else None,
    }
    for h in ("H1", "H2"):
        p, prefix = _rule_outcome(event, h), h.lower()
        row |= {
            f"{prefix}_status": "traded" if p.traded else "listed",
            f"{prefix}_reason": p.reason,
            f"{prefix}_position": p.position,
            f"{prefix}_gross_bp": p.gross_bp,
            f"{prefix}_cost_bp": p.cost_bp,
            f"{prefix}_net_bp": p.net_bp,
        }
    return row


def _json_ready(value: object) -> JsonValue:
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    if isinstance(value, float):
        return _finite(value)
    if isinstance(value, Mapping):
        return {str(k): _json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(v) for v in value]
    msg = f"Unexpected study output type {type(value).__name__}"
    raise TypeError(msg)


def _write_outputs(
    results: Mapping[str, object], primary: Sequence[Event], trials: Sequence[Trial]
) -> None:
    rows = [
        _csv_row(e) for e in sorted(primary, key=lambda e: (e.roll.fnd, ROOTS.index(e.roll.root)))
    ]
    assert len(rows) == len({(r["root"], r["fnd"]) for r in rows}) == 150
    assert len(trials) == len({(x["candidate_id"], x["sample"]) for x in trials}) == 24
    payload = json.dumps(_json_ready(results), indent=2, allow_nan=False) + "\n"
    trial_lines = "".join(json.dumps(t, allow_nan=False) + "\n" for t in trials)
    with (OUT / "rolls.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "results.json").write_text(payload, encoding="utf-8")
    (OUT / "trials.jsonl").write_text(trial_lines, encoding="utf-8")


def main() -> None:
    """Verify inputs and replay development and validation, writing derived artifacts only."""
    qa = _stats_tools()
    toy = _toy_roll()
    _synthetic_timing(toy)
    _synthetic_publications(toy)
    manifest = roll2.manifest()
    windows = tomllib.loads((REPO / "configs/holdouts.toml").read_text(encoding="utf-8"))["roll2"]
    assert manifest["study"] == "ROLL-2"
    assert manifest["windows"] == windows
    raw_rolls, defs = roll2.rolls(), roll2.instruments()
    counts = manifest["counts"]
    _check_scope(raw_rolls, "fnd", counts["rolls"])
    assert len(defs) == counts["instruments"]
    schedule = _read_schedule(windows, raw_rolls)
    quality = pd.read_csv(roll2.study_dir() / "quality.csv")
    for column in ("date_from", "date_to"):
        quality[column] = pd.to_datetime(quality[column]).dt.date
    _check_scope(quality, "date_from", counts["quality"])
    desk = desk_cost.load(roll2.study_dir() / "desk_cost.toml")
    definitions = _instrument_definitions(defs)
    runs = {
        root: _run_root(
            root,
            [r for r in schedule if r.root == root],
            quality,
            definitions,
            counts,
            desk_round_trip_bp=4 * desk[root].order_cost_bp(3.0) if root in ROOTS else None,
        )
        for root in roll2.ROOTS
    }
    events = [event for result in runs.values() for event in result.events]
    markets = [m for result in runs.values() for m in result.markets]
    development, validation = (_sample_evidence(s, events, markets) for s in SAMPLES)
    samples = (development, validation)
    primary = [e for sample in samples for e in sample.primary]
    tests = _secondary_tests(events, qa)
    secondary, dsr = _secondary_results(tests, development, qa)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    trials = [t for s in samples for t in _sample_trials(s, qa, code)] + _secondary_trials(
        tests, code
    )
    hypotheses = ("H1", "H2")
    results = {
        "study": "ROLL-2 / RREV-1",
        "run_id": RUN_ID,
        "study_sha256": code,
        "cost_id": COST_ID,
        "dv01_usd_per_front_leg_unit": USD_PER_BP,
        "windows_by_fnd": {sample: windows[sample] for sample in SAMPLES},
        "holdout_status": "sealed",
        "extract_table_counts": counts,
        **{h: {s.name: _primary_view(s.rows(h), qa) for s in samples} for h in hypotheses},
        "benchmarks": {s.name: _benchmark_views(s, qa) for s in samples},
        "diagnostics": {
            "price_convention_development": {
                root: asdict(r.convention) for root, r in runs.items()
            },
            **{s.name: _diagnostics(s.primary, s.markets, qa) for s in samples},
        },
        "causality": {
            "synthetic_clock_unit_and_assert_causal": "pass",
            "all_pair_perturbations": "pass",
            "by_root": {root: dict(runs[root].audit) for root in ROOTS},
        },
        "secondary_tests_development_only": secondary,
        "secondary_pvalue_reference": "one-sided Student t (FNDs - 1 df), within-hypothesis Holm",
        "deflated_sharpe_development": dsr,
        "kill_criteria": _kill_criteria(development, validation, qa),
        "n_variants_evaluated": len(tests),
        "n_preregistered_rules_evaluated_including_primaries": len(tests) + 2,
        "n_trial_candidates_including_benchmarks": len({t["candidate_id"] for t in trials}),
        "n_trial_records": len(trials),
        "roll_table_counts": {
            "rows": len(primary),
            **{s.name: _roll_counts(s, hypotheses) for s in samples},
        },
    }
    _write_outputs(results, primary, trials)


if __name__ == "__main__":
    main()
