"""Reproduce PFD-1 round 1 on the development and validation extract."""

import csv
import hashlib
import importlib.util
import json
import math
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar
from scipy.stats import norm

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import pfd1

type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]
type Contract = tuple[int, str]
type MarkKey = tuple[date, Contract]
type Record = dict[str, object]

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
FIRST_MEETING = date(2010, 6, 23)
CUT = date(2023, 1, 1)
LIFTOFF = date(2015, 12, 16)
HOLD = 20
BURN_IN = 8
ROLLING_MEETINGS = 16
DV01_USD = 3000
FEE_USD = 2.50
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}
USD_PER_POINT = {"ZT": 2000, "ZF": 1000, "ZN": 1000, "ZB": 1000}
SAMPLES = ("development", "validation")
RUN_ID = "codex-r1-20261205"
PRICE_COLS = ("open", "high", "low", "close")
CLOSE = PRICE_COLS.index("close")
TARGET_CHANGES = frozenset(
    map(
        date.fromisoformat,
        (
            "2015-12-16",
            "2016-12-14",
            "2017-03-15",
            "2017-06-14",
            "2017-12-13",
            "2018-03-21",
            "2018-06-13",
            "2018-09-26",
            "2018-12-19",
            "2019-07-31",
            "2019-09-18",
            "2019-10-30",
            "2022-03-16",
            "2022-05-04",
            "2022-06-15",
            "2022-07-27",
            "2022-09-21",
            "2022-11-02",
            "2022-12-14",
        ),
    )
)
REASONS = ("burn_in", "after_extract", "no_zt_or_zn_mark")
SECONDARIES = (
    "S1/hawkish",
    "S2/target-change",
    "S3/long-hold",
    "S4/zf",
    "S5/zt",
    "S6/statement-window",
)


class Statistics(Protocol):
    """Statistical routines from the repository's tested quant-alpha research toolkit."""

    def long_run_var(self, x: Floats, lags: int) -> float:
        """Return the Bartlett-kernel variance."""

    def nw_slope(self, y: Floats, x: Floats, lags: int) -> tuple[float, float]:
        """Return the OLS slope and its Newey-West t statistic."""

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Return adjusted p-values in the original order."""

    def dsr(self, r: Floats, n_trials: int, sr_trials_std: float) -> dict[str, object]:
        """Return the trial-deflated Sharpe probability."""


def _statistics() -> Statistics:
    path = HERE.parents[3] / ".claude/skills/quant-alpha-research/scripts/qar.py"
    spec = importlib.util.spec_from_file_location("pfd1_quant_alpha_statistics", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # The toolkit has no scored data or CLI side effects on import. Its dataclasses need the module.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast("Statistics", module)


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive bounds classified by statement date, or entry date for the placebo."""

    name: str
    start: date
    end: date

    def contains(self, day: date) -> bool:
        """Check inclusive sample bounds."""
        return self.start <= day <= self.end


@dataclass(frozen=True, slots=True, kw_only=True)
class Statement:
    """One extract calendar row, with the published New York statement clock."""

    day: date
    at: time
    scheduled: bool
    sep: bool
    press: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Meeting:
    """Indices in the ZN C1 grid, with x allowed to exceed the end of the extract."""

    statement: Statement
    window: str
    t: int
    cap: int | None

    @property
    def a(self) -> int:
        """Return the last marked ZN session before the statement."""
        return self.t - 1

    @property
    def e(self) -> int:
        """Return the marked entry session, one session after T*."""
        return self.t + 1

    @property
    def x(self) -> int:
        """Return the twentieth marked session after entry."""
        return self.e + HOLD


@dataclass(frozen=True, slots=True, kw_only=True)
class Roles:
    """Dated outright contracts from the extract roll table."""

    front: Contract | None
    second: Contract | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Market prices in points, addressed by the corresponding UTC bar-start row."""

    starts_ns: Ints
    prices: Floats

    def perturb_after(self, clock: pd.Timestamp) -> tuple[Floats, int]:
        """Corrupt every OHLC value with bar close strictly after the UTC clock."""
        first_future_bar = int(np.searchsorted(self.starts_ns, clock.value, side="left"))
        prices = self.prices.copy()
        future = prices[first_future_bar:]
        future *= 1.37
        future += 29.0
        return prices, int(future.size)


@dataclass(frozen=True, slots=True, kw_only=True)
class IntradayRows:
    """Sorted same-date, same-contract bar starts in New York minutes and their tape rows."""

    minutes: Ints
    rows: Ints

    def before(self, minute: int) -> int | None:
        """Find the last bar starting strictly before the requested clock."""
        i = int(np.searchsorted(self.minutes, minute, side="left")) - 1
        return int(self.rows[i]) if i >= 0 else None


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """C1 front marks and same-contract daily links, compiled using timing and roles only."""

    root: str
    days: tuple[date, ...]
    contracts: tuple[Contract, ...]
    mark_rows: Ints
    prior_rows: Ints
    rolls: Ints
    fallback_marks: tuple[MarkKey, ...]
    roll_fallbacks: tuple[Record, ...]
    missing_front: tuple[date, ...]
    intraday: dict[MarkKey, IntradayRows]
    latency_rows: dict[MarkKey, int]

    def day(self, index: int) -> date | None:
        """Return a marked session, or None beyond extract coverage."""
        return self.days[index] if 0 <= index < len(self.days) else None

    def asof(self, day: date) -> int:
        """Find the last C1 session on or before the supplied date, or -1."""
        return bisect_right(self.days, day) - 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One root's C1 paths in yield bp. Cached price state supports future-price replays."""

    grid: Grid
    prices: Floats
    daily_bp: Floats
    cumulative_bp: Floats
    missing_prefix: Ints
    roll_prefix: Ints

    def move(self, start: date, stop: date) -> float | None:
        """Sum single-contract C1 changes dated in (start, stop]."""
        first, last = self.grid.asof(start), self.grid.asof(stop)
        if first < 0 or last < first or self.missing_prefix[last] != self.missing_prefix[first]:
            return None
        return float(self.cumulative_bp[last] - self.cumulative_bp[first])

    def close(self, row: int) -> float:
        """Read a single bar close in price points."""
        return float(self.prices[row, CLOSE])


@dataclass(frozen=True, slots=True, kw_only=True)
class SizedMove:
    """Signal and scale in yield bp, with the indices of the past scale inputs."""

    signal_bp: float | None
    scale_bp: float | None
    weight: float | None
    history: tuple[int, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DatedTerms:
    """One outright definition observed over an inclusive interval."""

    first: date
    last: date
    expiry: date
    tick_points: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One eligible meeting or placebo anchor, including flats, in yield bp per DV01 unit."""

    day: date
    entry: date
    exit: date
    w: float
    yield_change_bp: float
    roll_count: int
    gross_bp: float
    cost_bp: float
    stress_cost_bp: float

    @property
    def net_bp(self) -> float:
        """Return desk net P&L in yield bp per unit."""
        return self.gross_bp - self.cost_bp

    @property
    def stress_net_bp(self) -> float:
        """Return tick-stress net P&L in yield bp per unit."""
        return self.gross_bp - self.stress_cost_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Assessment:
    """The primary decision, assigned either a trade/flat or its first exclusion."""

    meeting: Meeting
    size: SizedMove
    trade: Trade | None
    reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Costs:
    """Restricted decision-size desk function inputs and outright dated tick references."""

    desk: Mapping[str, desk_cost.DeskCost]
    terms: Mapping[Contract, tuple[DatedTerms, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Validated extract inputs to the registered research, with prices held in memory."""

    windows: tuple[Window, ...]
    statements: tuple[Statement, ...]
    blackout: tuple[date, ...]
    meetings: tuple[Meeting, ...]
    regular_days: tuple[date, ...]
    tapes: dict[str, Tape]
    markets: dict[str, Market]
    rolls: dict[str, dict[date, Roles]]
    quality_days: dict[str, frozenset[date]]
    costs: Costs


def _calendar() -> tuple[tuple[Statement, ...], tuple[date, ...]]:
    events = pfd1.fomc_events().sort_values("date")
    assert not events["date"].duplicated().any()
    assert events["scheduled"].isin(("0", "1")).all()
    statements = tuple(
        Statement(
            day=date.fromisoformat(day),
            at=time.fromisoformat(clock),
            scheduled=scheduled == "1",
            sep=sep == "1",
            press=pd.notna(press) and bool(press),
        )
        for day, clock, scheduled, sep, press in events[
            ["date", "statement_et", "scheduled", "sep", "press_conference_et"]
        ].itertuples(index=False, name=None)
    )
    dated = pfd1.fomc_dates()
    calendar_dates = tuple(map(date.fromisoformat, dated["date"]))
    assert all(day < CUT for day in calendar_dates)
    assert all(event.day < CUT for event in statements)
    blackout = {event.day for event in statements}
    blackout.update(map(date.fromisoformat, dated.loc[dated["kind"].eq("statement"), "date"]))
    return statements, tuple(sorted(blackout))


def _windows() -> tuple[Window, ...]:
    manifest = pfd1.manifest()
    assert manifest["study"] == "PFD-1"
    assert date.fromisoformat(manifest["span"][1]) == CUT
    windows = tuple(
        Window(name=name, start=date.fromisoformat(start), end=date.fromisoformat(end))
        for name, (start, end) in ((name, manifest["windows"][name]) for name in SAMPLES)
    )
    assert all(window.start < window.end < CUT for window in windows)
    return windows


def _schedule(
    statements: Sequence[Statement], windows: Sequence[Window], days: tuple[date, ...]
) -> tuple[Meeting, ...]:
    scoped = [event for event in statements if event.scheduled and event.day >= FIRST_MEETING]
    clock = [bisect_left(days, event.day) for event in scoped]
    return tuple(
        Meeting(
            statement=event,
            window=next(window.name for window in windows if window.contains(event.day)),
            t=clock[i],
            cap=clock[i + 1] - 2 if i + 1 < len(clock) else None,
        )
        for i, event in enumerate(scoped)
    )


def _roles(rows: pd.DataFrame) -> dict[str, dict[date, Roles]]:
    assert not rows.duplicated(["root", "session_date"]).any()
    assert rows["session_date"].lt(pd.Timestamp(CUT)).all()
    cols = ("session_date", "front_id", "front_symbol", "second_id", "second_symbol")
    return {
        str(root): {
            pd.Timestamp(day).date(): Roles(
                front=(int(fid), str(front)) if pd.notna(fid) else None,
                second=(int(sid), str(second)) if pd.notna(sid) else None,
            )
            for day, fid, front, sid, second in group[list(cols)].itertuples(index=False, name=None)
        }
        for root, group in rows.groupby("root", sort=False)
    }


def _quality_days(roots: Iterable[str], start: date) -> dict[str, frozenset[date]]:
    table = pd.read_csv(pfd1.study_dir() / "quality.csv", dtype=str)
    exclude = table["action"].eq("exclude") & table["schema"].isin(("*", "ohlcv-1m"))
    intervals = [
        (
            root,
            max(start, date.fromisoformat(first)),
            min(CUT - timedelta(days=1), date.fromisoformat(last)),
        )
        for root, first, last in table.loc[exclude, ["root", "date_from", "date_to"]].itertuples(
            index=False, name=None
        )
    ]
    # Preserve explicit exclusions when the extract builder already removed their roll rows.
    return {
        root: frozenset(
            first + timedelta(days=i)
            for source, first, last in intervals
            if source in ("*", root)
            for i in range((last - first).days + 1)
        )
        for root in roots
    }


def _regular_sessions() -> tuple[date, ...]:
    sessions = pfd1.sessions()
    last = sessions["last_bar_ny"].dt
    dates = sessions["session_date"]
    assert not dates.duplicated().any()
    assert dates.lt(CUT).all()
    regular = sessions["n_bars"].gt(300) & last.hour.ge(13) & last.date.eq(dates)
    return tuple(sorted(sessions.loc[regular, "session_date"]))


def _fomc_window(day: date, regular: tuple[date, ...]) -> tuple[date, date] | None:
    i = bisect_left(regular, day)
    if 2 <= i < len(regular) - 1 and regular[i] == day:
        return regular[i - 2], regular[i + 1]
    return None


def _select_bars(
    bars: pd.DataFrame, extra_dates: frozenset[date], exclude: frozenset[date]
) -> tuple[Tape, pd.DataFrame]:
    ts = pd.DatetimeIndex(bars["ts"])
    assert str(ts.tz) == "UTC"
    assert ts.is_monotonic_increasing
    assert (ts.as_unit("ns").asi8 % 60_000_000_000 == 0).all()
    assert bars.index.equals(pd.RangeIndex(len(bars)))
    assert bars["session_date"].lt(CUT).all()
    local = ts.tz_convert(NY)
    minutes = local.hour * 60 + local.minute
    required = (minutes >= 840) & (minutes < 900)
    extra = bars["session_date"].isin(extra_dates).to_numpy(dtype=bool) & (minutes < 900)
    allowed = ~bars["session_date"].isin(exclude).to_numpy(dtype=bool)
    chosen = bars.loc[
        (required | extra) & allowed, ["session_date", "instrument_id", "symbol", "is_front"]
    ]
    indices = chosen.index.to_numpy(dtype=np.int64)
    same_day = local[indices].date == chosen["session_date"].to_numpy()
    chosen = chosen.assign(minute=minutes[indices]).loc[same_day]
    assert not chosen.duplicated(["session_date", "instrument_id", "symbol", "minute"]).any()
    prices = bars[list(PRICE_COLS)].to_numpy(dtype=np.float64, copy=True)
    closes = prices[chosen.index.to_numpy(dtype=np.int64), CLOSE]
    assert np.all(np.isfinite(closes) & (closes > 0))
    return Tape(starts_ns=ts.as_unit("ns").asi8, prices=prices), chosen


def _key(day: object, ident: object, symbol: object) -> MarkKey:
    assert isinstance(day, date)
    assert isinstance(ident, (int, np.integer))
    assert isinstance(symbol, str)
    return (day, (int(ident), symbol))


def _grid(
    root: str, chosen: pd.DataFrame, roles: Mapping[date, Roles], extra_dates: frozenset[date]
) -> Grid:
    keys = ["session_date", "instrument_id", "symbol"]
    marks = chosen.loc[chosen["minute"].ge(840)].groupby(keys, sort=False).tail(1)
    front: dict[date, Contract] = {}
    c1: dict[Contract, dict[date, int]] = defaultdict(dict)
    fallbacks: list[MarkKey] = []
    for row, day, ident, symbol, is_front, minute in marks.itertuples(name=None):
        contract = (int(ident), symbol)
        assert contract in (roles[day].front, roles[day].second)
        assert bool(is_front) == (contract == roles[day].front)
        c1[contract][day] = int(row)
        if is_front:
            assert day not in front
            front[day] = contract
        if minute != 899:
            fallbacks.append((day, contract))

    days = tuple(sorted(front))
    contracts = tuple(front[day] for day in days)
    assert days
    mark_rows = np.array([c1[front[day]][day] for day in days], dtype=np.int64)
    prior_rows = np.full(len(days), -1, dtype=np.int64)
    rolls = np.zeros(len(days), dtype=np.int64)
    mark_days = {contract: sorted(rows) for contract, rows in c1.items()}
    roll_fallbacks: list[Record] = []
    for j, (previous, day) in enumerate(pairwise(days), start=1):
        contract = front[day]
        rolls[j] = int(contract != front[previous])
        if previous in c1[contract]:
            prior_rows[j] = c1[contract][previous]
            continue
        assert rolls[j]
        k = bisect_left(mark_days[contract], previous) - 1
        fallback_day = mark_days[contract][k] if k >= 0 else None
        if fallback_day is not None:
            prior_rows[j] = c1[contract][fallback_day]
        roll_fallbacks.append(
            {
                "switch_session": day.isoformat(),
                "expected_prior_session": previous.isoformat(),
                "prior_mark_session": fallback_day.isoformat() if fallback_day else None,
                "symbol": contract[1],
                "instrument_id": contract[0],
            }
        )
    # A holiday may move the recorded switch to the next C1 session but must not hide two switches.
    for previous, day in pairwise(days):
        intervening = {
            roles[previous + timedelta(days=i)].front
            for i in range((day - previous).days + 1)
            if previous + timedelta(days=i) in roles
        }
        assert intervening - {None} <= {front[previous], front[day]}

    intraday = {
        _key(day, ident, symbol): IntradayRows(
            minutes=group["minute"].to_numpy(dtype=np.int64),
            rows=group.index.to_numpy(dtype=np.int64),
        )
        for (day, ident, symbol), group in chosen.loc[
            chosen["session_date"].isin(extra_dates)
        ].groupby(keys, sort=False)
    }
    latency_rows = {
        _key(day, ident, symbol): int(row)
        for row, day, ident, symbol in chosen.loc[chosen["minute"].eq(869), keys].itertuples(
            name=None
        )
    }
    return Grid(
        root=root,
        days=days,
        contracts=contracts,
        mark_rows=mark_rows,
        prior_rows=prior_rows,
        rolls=rolls,
        fallback_marks=tuple(sorted(fallbacks)),
        roll_fallbacks=tuple(roll_fallbacks),
        missing_front=tuple(sorted(set(roles) - set(days))),
        intraday=intraday,
        latency_rows=latency_rows,
    )


def _yield_bp(before: Floats | float, after: Floats | float, root: str) -> Floats | float:
    return -10_000.0 * (after - before) / before / DURATION[root]


def _market(grid: Grid, prices: Floats) -> Market:
    valid = grid.prior_rows >= 0
    daily = np.full(len(grid.days), np.nan, dtype=np.float64)
    daily[valid] = _yield_bp(
        prices[grid.prior_rows[valid], CLOSE], prices[grid.mark_rows[valid], CLOSE], grid.root
    )
    return Market(
        grid=grid,
        prices=prices,
        daily_bp=daily,
        cumulative_bp=np.nancumsum(daily),
        missing_prefix=np.cumsum(~valid, dtype=np.int64),
        roll_prefix=np.cumsum(grid.rolls),
    )


def _load_market(
    root: str, roles: Mapping[date, Roles], extra: frozenset[date], exclude: frozenset[date]
) -> tuple[Tape, Market]:
    tape, chosen = _select_bars(pfd1.bars_1m(root), extra, exclude)
    return tape, _market(_grid(root, chosen, roles, extra), tape.prices)


def _parse_terms(contracts: set[Contract]) -> dict[Contract, tuple[DatedTerms, ...]]:
    instruments = pfd1.instruments()
    ids = {contract[0] for contract in contracts}
    dates = instruments["first_seen"].lt(pd.Timestamp(CUT))
    candidates = instruments["instrument_id"].isin(ids) & dates & instruments["expiration"].notna()
    cols = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "expiration",
        "min_price_increment",
    ]
    by_contract: dict[Contract, list[DatedTerms]] = defaultdict(list)
    for ident, symbol, first, last, expiry, tick in instruments.loc[candidates, cols].itertuples(
        index=False, name=None
    ):
        contract = (int(ident), symbol)
        if contract in contracts:
            by_contract[contract].append(
                DatedTerms(
                    first=first.date(),
                    last=last.date(),
                    expiry=expiry.date(),
                    tick_points=float(tick),
                )
            )
    return {contract: tuple(terms) for contract, terms in by_contract.items()}


def _dated_terms(costs: Costs, contract: Contract, day: date) -> tuple[float, date]:
    active = {
        (terms.tick_points, terms.expiry)
        for terms in costs.terms.get(contract, ())
        if terms.first <= day <= terms.last
    }
    if len(active) != 1:
        msg = f"Missing or conflicting dated instrument terms for {contract} on {day}"
        raise ValueError(msg)
    tick, expiry = next(iter(active))
    assert math.isfinite(tick)
    assert tick > 0
    return tick, expiry


def _inputs() -> Inputs:
    windows = _windows()
    statements, blackout = _calendar()
    roles = _roles(pfd1.rolls())
    quality = _quality_days(pfd1.ROOTS, windows[0].start)
    regular = _regular_sessions()
    scheduled = [e for e in statements if e.scheduled and e.day >= FIRST_MEETING]
    fomc_mark_days = frozenset(
        mark_day
        for event in scheduled
        if (window := _fomc_window(event.day, regular)) is not None
        for mark_day in window
    )
    zn_tape, zn = _load_market("ZN", roles["ZN"], fomc_mark_days, quality["ZN"])
    meetings = _schedule(statements, windows, zn.grid.days)
    zt_clocks = frozenset(d for m in meetings if (d := zn.grid.day(m.t)) is not None)
    zt_tape, zt = _load_market("ZT", roles["ZT"], zt_clocks, quality["ZT"])
    zf_tape, zf = _load_market("ZF", roles["ZF"], frozenset(), quality["ZF"])
    zb_tape, zb = _load_market("ZB", roles["ZB"], frozenset(), quality["ZB"])
    markets = {"ZN": zn, "ZT": zt, "ZF": zf, "ZB": zb}
    contracts = {
        contract
        for root in markets
        for r in roles[root].values()
        for contract in (r.front, r.second)
        if contract is not None
    }
    costs = Costs(
        desk=desk_cost.load(pfd1.study_dir() / "desk_cost.toml"),
        terms=_parse_terms(contracts),
    )
    return Inputs(
        windows=windows,
        statements=statements,
        blackout=blackout,
        meetings=meetings,
        regular_days=regular,
        tapes={"ZN": zn_tape, "ZT": zt_tape, "ZF": zf_tape, "ZB": zb_tape},
        markets=markets,
        rolls=roles,
        quality_days=quality,
        costs=costs,
    )


def _size(signals: Sequence[float | None]) -> tuple[SizedMove, ...]:
    observed: deque[int] = deque(maxlen=ROLLING_MEETINGS)
    out: list[SizedMove] = []
    for i, signal_bp in enumerate(signals):
        scale_bp = (
            float(np.median([abs(cast("float", signals[j])) for j in observed]))
            if len(observed) >= BURN_IN
            else None
        )
        weight = _weight(signal_bp, scale_bp)
        out.append(
            SizedMove(
                signal_bp=signal_bp,
                scale_bp=scale_bp,
                weight=weight,
                history=tuple(observed),
            )
        )
        if signal_bp is not None:
            observed.append(i)
    return tuple(out)


def _weight(signal_bp: float | None, scale_bp: float | None) -> float | None:
    if signal_bp is None or scale_bp is None:
        return None
    if signal_bp == 0:
        return 0.0
    if scale_bp <= 0:
        msg = "Registered sizing is undefined for a nonzero signal and a zero prior median"
        raise ValueError(msg)
    return float(np.clip(signal_bp / scale_bp, -1.0, 1.0))


def _dates(grid: Grid, meeting: Meeting) -> tuple[date, date] | None:
    a, e = grid.day(meeting.a), grid.day(meeting.e)
    return (a, e) if a is not None and e is not None else None


def _meeting_move(signal: Market, clock: Grid, meeting: Meeting) -> float | None:
    bounds = _dates(clock, meeting)
    return signal.move(*bounds) if bounds else None


def _trend(signal: Market, clock: Grid, meeting: Meeting) -> float | None:
    e = clock.day(meeting.e)
    if e is None:
        return None
    last = signal.grid.asof(e)
    if last < 21:
        return None
    return signal.move(signal.grid.days[last - 21], signal.grid.days[last])


def _latency(signal: Market, clock: Grid, meeting: Meeting) -> float | None:
    bounds = _dates(clock, meeting)
    if bounds is None:
        return None
    a, e = bounds
    grid = signal.grid
    j = grid.asof(e)
    if j < 1 or grid.days[j] != e or grid.prior_rows[j] < 0:
        return None
    bar_row = grid.latency_rows.get((e, grid.contracts[j]))
    before = signal.move(a, grid.days[j - 1])
    if bar_row is None or before is None:
        return None
    partial = _yield_bp(signal.close(int(grid.prior_rows[j])), signal.close(bar_row), grid.root)
    return before + float(partial)


def _statement_window(
    signal: Market, clock: Grid, meeting: Meeting, roles: Mapping[date, Roles]
) -> float | None:
    day = clock.day(meeting.t)
    if day is None or day not in roles:
        return None
    contract = roles[day].front
    rows = signal.grid.intraday.get((day, contract)) if contract else None
    if rows is None:
        return None
    at = meeting.statement.at.hour * 60 + meeting.statement.at.minute
    start, stop = rows.before(at - 5), rows.before(at + 30)
    if start is None or stop is None:
        return None
    return float(_yield_bp(signal.close(start), signal.close(stop), "ZT"))


def _trade(day: date, e: date, x: date, w: float, market: Market, *, costs: Costs) -> Trade | None:
    change_bp = market.move(e, x)
    if change_bp is None:
        return None
    j, k = market.grid.asof(e), market.grid.asof(x)
    roll_count = int(market.roll_prefix[k] - market.roll_prefix[j]) if w != 0 else 0
    gross_bp = w * change_bp if w else 0.0
    cost_bp = stress_cost_bp = 0.0
    if w != 0:
        root = market.grid.root
        rounds = 1 + roll_count
        cost_bp = abs(w) * costs.desk[root].order_cost_bp(DV01_USD / 1000) * (2 * rounds)
        tick, _ = _dated_terms(costs, market.grid.contracts[j], e)
        point_cost = tick + FEE_USD / USD_PER_POINT[root]
        entry_point = market.close(int(market.grid.mark_rows[j]))
        stress_cost_bp = abs(w) * rounds * 10_000.0 * point_cost / entry_point / DURATION[root]
    return Trade(
        day=day,
        entry=e,
        exit=x,
        w=w,
        yield_change_bp=change_bp,
        roll_count=roll_count,
        gross_bp=gross_bp,
        cost_bp=cost_bp,
        stress_cost_bp=stress_cost_bp,
    )


def _primary(
    meetings: Sequence[Meeting], zt: Market, zn: Market, costs: Costs
) -> tuple[Assessment, ...]:
    sizes = _size([_meeting_move(zt, zn.grid, meeting) for meeting in meetings])
    out: list[Assessment] = []
    for meeting, size in zip(meetings, sizes, strict=True):
        trade = None
        reason: str | None
        if len(size.history) < BURN_IN:
            reason = "burn_in"
        elif meeting.x >= len(zn.grid.days):
            reason = "after_extract"
        elif (bounds := _dates(zn.grid, meeting)) is None or size.weight is None:
            reason = "no_zt_or_zn_mark"
        else:
            trade = _trade(
                meeting.statement.day,
                bounds[1],
                zn.grid.days[meeting.x],
                size.weight,
                zn,
                costs=costs,
            )
            reason = "no_zt_or_zn_mark" if trade is None else None
        out.append(Assessment(meeting=meeting, size=size, trade=trade, reason=reason))
    return tuple(out)


def _trades(rows: Iterable[Assessment]) -> list[Trade]:
    return [row.trade for row in rows if row.trade is not None]


def _alternative(
    rows: Sequence[Assessment],
    market: Market,
    clock: Grid,
    weights: Mapping[date, float],
    costs: Costs,
    *,
    long: bool = False,
) -> list[Trade]:
    out: list[Trade] = []
    for row in rows:
        if row.trade is None or row.trade.day not in weights:
            continue
        base, meeting = row.trade, row.meeting
        stop = base.exit
        if long:
            assert meeting.cap is not None
            stop = clock.days[min(meeting.e + 40, meeting.cap)]
        trade = _trade(base.day, base.entry, stop, weights[base.day], market, costs=costs)
        if trade is None:
            msg = f"Alternative {market.grid.root} has no priceable path for {base.day}"
            raise ValueError(msg)
        out.append(trade)
    return out


def _weights(rows: Sequence[Assessment], sizes: Sequence[SizedMove]) -> dict[date, float]:
    return {
        row.meeting.statement.day: size.weight
        for row, size in zip(rows, sizes, strict=True)
        if size.weight is not None
    }


def _placebo(inputs: Inputs) -> tuple[list[Trade], Record]:
    zn, zt = inputs.markets["ZN"], inputs.markets["ZT"]
    days = zn.grid.days
    prior: deque[tuple[int, float]] = deque()
    out: list[Trade] = []
    counts: Counter[str] = Counter()
    for i in range(2, len(days)):
        a, e = days[i - 2], days[i]
        if bisect_right(inputs.blackout, e) != bisect_right(inputs.blackout, a):
            counts["statement_in_signal"] += 1
            continue
        # A prior anchor can contribute to the scale as soon as its signal is known.
        while prior and prior[0][0] < i - 252:
            prior.popleft()
        signal = zt.move(a, e)
        if signal is None:
            counts["undefined_signal"] += 1
            continue
        if len(prior) < 100:
            counts["scale_burn_in"] += 1
        elif i + HOLD >= len(days):
            counts["exit_after_extract"] += 1
        else:
            scale_bp = float(np.median([move_bp for _, move_bp in prior]))
            w = _weight(signal, scale_bp)
            assert w is not None
            trade = _trade(e, e, days[i + HOLD], w, zn, costs=inputs.costs)
            assert trade is not None
            out.append(trade)
        prior.append((i, abs(signal)))
    assert len(out) + sum(counts.values()) == len(days) - 2
    return out, dict(sorted(counts.items()))


def _candidate_sets(
    inputs: Inputs, rows: Sequence[Assessment], placebo: Sequence[Trade]
) -> dict[str, list[Trade]]:
    zn, zt, zf = (inputs.markets[root] for root in ("ZN", "ZT", "ZF"))
    costs, clock = inputs.costs, zn.grid
    base = _trades(rows)
    development = [r for r in rows if r.meeting.window == "development"]
    dev = _trades(development)
    dev_w = {trade.day: trade.w for trade in dev}
    b_zn = _size([_meeting_move(zn, clock, r.meeting) for r in rows])
    b_zt = _size([_trend(zt, clock, r.meeting) for r in rows])
    d_latency = _size([_latency(zt, clock, r.meeting) for r in rows])
    s_statement = _size(
        [_statement_window(zt, clock, r.meeting, inputs.rolls["ZT"]) for r in development]
    )
    return {
        "H1/base": base,
        "S1/hawkish": _alternative(
            development, zn, clock, {t.day: max(0.0, t.w) for t in dev}, costs
        ),
        "S2/target-change": [t for t in dev if t.day in TARGET_CHANGES],
        "S3/long-hold": _alternative(development, zn, clock, dev_w, costs, long=True),
        "S4/zf": _alternative(development, zf, clock, dev_w, costs),
        "S5/zt": _alternative(development, zt, clock, dev_w, costs),
        "S6/statement-window": _alternative(
            development, zn, clock, _weights(development, s_statement), costs
        ),
        "B/long-zn": _alternative(rows, zn, clock, {t.day: -1.0 for t in base}, costs),
        "B/zn-own-move": _alternative(rows, zn, clock, _weights(rows, b_zn), costs),
        "B/zt-trend21": _alternative(rows, zn, clock, _weights(rows, b_zt), costs),
        "B/placebo": list(placebo),
        "D/sign-only": _alternative(
            rows, zn, clock, {t.day: float(np.sign(t.w)) for t in base}, costs
        ),
        "D/latency30": _alternative(rows, zn, clock, _weights(rows, d_latency), costs),
    }


def _known_answers() -> None:
    # The skipped Monday has a second-contract mark. The Tuesday roll must use Friday's mark.
    thursday, friday, monday, tuesday, wednesday = map(
        date.fromisoformat,
        (
            "2021-03-11",
            "2021-03-12",
            "2021-03-15",
            "2021-03-16",
            "2021-03-17",
        ),
    )
    old, new = (1, "ZNH1"), (2, "ZNM1")
    quotes = [
        (thursday, "19:59", old, True, 100.5),
        (thursday, "19:59", new, False, 98.0),
        (friday, "19:58", old, True, 100.0),
        (friday, "19:59", new, False, 99.0),
        (friday, "20:00", old, True, 900.0),
        (monday, "17:59", old, True, 110.0),
        (monday, "18:59", new, False, 100.0),
        (tuesday, "18:58", new, True, 101.0),
        (wednesday, "18:59", new, True, 102.0),
    ]
    bars = pd.DataFrame(
        [
            (
                pd.Timestamp(f"{day} {utc}", tz="UTC"),
                day,
                contract[0],
                contract[1],
                front,
                price,
                price,
                price,
                price,
            )
            for day, utc, contract, front, price in quotes
        ],
        columns=["ts", "session_date", "instrument_id", "symbol", "is_front", *PRICE_COLS],
    )
    roles = {
        thursday: Roles(front=old, second=new),
        friday: Roles(front=old, second=new),
        monday: Roles(front=old, second=new),
        tuesday: Roles(front=new, second=None),
        wednesday: Roles(front=new, second=None),
    }
    tape, chosen = _select_bars(bars, frozenset({friday}), frozenset())
    grid = _grid("ZN", chosen, roles, frozenset({friday}))
    market = _market(grid, tape.prices)
    assert grid.days == (thursday, friday, tuesday, wednesday)
    assert grid.intraday[friday, old].before(900) == grid.mark_rows[1] == 2
    assert (friday, old) in grid.fallback_marks
    assert market.close(int(grid.mark_rows[1])) == 100.0
    move = market.move(friday, tuesday)
    assert move is not None
    assert math.isclose(move, -10_000 * (101 - 99) / 99 / 6.3)
    assert market.roll_prefix.tolist() == [0, 0, 1, 1]
    exit_clock = pd.Timestamp("2021-03-16 19:00", tz="UTC")
    corrupted, count = tape.perturb_after(exit_clock)
    replay = _market(grid, corrupted)
    assert count == 4
    assert replay.move(friday, tuesday) == market.move(friday, tuesday)
    assert replay.move(friday, wednesday) != market.move(friday, wednesday)
    # A second missing mark at the prior grid date triggers the earlier same-contract fallback.
    fallback = _grid("ZN", chosen.drop(index=3), roles, frozenset())
    assert fallback.roll_fallbacks[0]["prior_mark_session"] == thursday.isoformat()
    fallback_move = _market(fallback, tape.prices).move(friday, tuesday)
    assert fallback_move is not None
    assert math.isclose(fallback_move, -10_000 * (101 - 98) / 98 / 6.3)
    no_prior = _grid("ZN", chosen.drop(index=[1, 3]), roles, frozenset())
    assert no_prior.roll_fallbacks[0]["prior_mark_session"] is None
    assert _market(no_prior, tape.prices).move(friday, tuesday) is None
    # Verify sign, roll orders, and dollars with a fictitious desk cost.
    fake_costs = Costs(
        desk={
            "ZN": desk_cost.DeskCost(
                name="synthetic", c1_bp=0.125, c2_bp_per_k=0.0, dv01_min_k=3.0, dv01_max_k=3.0
            )
        },
        terms={
            old: (DatedTerms(first=friday, last=wednesday, expiry=wednesday, tick_points=0.015625),)
        },
    )
    trade = _trade(tuesday, friday, tuesday, 0.5, market, costs=fake_costs)
    assert trade is not None
    assert trade.roll_count == 1
    assert trade.gross_bp < 0
    assert trade.cost_bp == 0.25
    assert math.isclose(trade.stress_cost_bp, 10_000 * (0.015625 + 2.5 / 1000) / 100 / 6.3)
    assert math.isclose(trade.net_bp * DV01_USD, (trade.gross_bp - 0.25) * 3000)


def _session_clock(day: date) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, time(15), NY)).tz_convert("UTC")


def _weights_frame(frame: pd.DataFrame) -> pd.DataFrame:
    sizes = _size([float(value) if pd.notna(value) else None for value in frame["signal_bp"]])
    return pd.DataFrame(
        {"scale_bp": [size.scale_bp for size in sizes], "w": [size.weight for size in sizes]},
        index=frame.index,
        dtype=float,
    )


def _check_scale(rows: Sequence[Assessment], clock: Grid) -> None:
    entries = [clock.day(row.meeting.e) for row in rows]
    for i, row in enumerate(rows):
        expected = tuple(j for j in range(i) if rows[j].size.signal_bp is not None)[-16:]
        assert row.size.history == expected
        assert all(rows[j].meeting.statement.day < row.meeting.statement.day for j in expected)
        entry = entries[i]
        if entry is not None:
            assert all((past := entries[j]) is not None and past < entry for j in expected)
        known = [abs(cast("float", rows[j].size.signal_bp)) for j in expected]
        assert row.size.scale_bp == (float(np.median(known)) if len(known) >= 8 else None)
    series = pd.Series(
        {
            _session_clock(entry): row.size.signal_bp
            for entry, row in zip(entries, rows, strict=True)
            if entry is not None
        },
        name="signal_bp",
        dtype=float,
    )
    assert_causal(_weights_frame, series.to_frame(), cut_points=10, atol=1e-12)


def _reprice_primary(inputs: Inputs, day: date) -> tuple[tuple[Assessment, ...], int]:
    clock = _session_clock(day)
    zt_px, zt_n = inputs.tapes["ZT"].perturb_after(clock)
    zn_px, zn_n = inputs.tapes["ZN"].perturb_after(clock)
    zt = _market(inputs.markets["ZT"].grid, zt_px)
    zn = _market(inputs.markets["ZN"].grid, zn_px)
    return _primary(inputs.meetings, zt, zn, inputs.costs), zt_n + zn_n


def _causality(inputs: Inputs, rows: tuple[Assessment, ...]) -> Record:
    checks: Counter[str] = Counter()
    g = inputs.markets["ZN"].grid
    _check_scale(rows, g)
    keys = [(r.meeting, r.reason) for r in rows]
    entry_days = [e for r in rows if (e := g.day(r.meeting.e)) is not None]
    exit_days = [r.trade.exit for r in rows if r.trade is not None]
    for kind, dates in (("entry", entry_days), ("exit", exit_days)):
        for day in dates:
            replay, count = _reprice_primary(inputs, day)
            assert [(r.meeting, r.reason) for r in replay] == keys
            checks[f"{kind}_cutoffs"] += 1
            checks[f"{kind}_future_ohlc_values_perturbed"] += count
            for original, changed in zip(rows, replay, strict=True):
                entry = g.day(original.meeting.e)
                if entry is not None and entry <= day:
                    assert changed.size == original.size
                if kind == "exit" and original.trade is not None and original.trade.exit <= day:
                    assert changed.trade == original.trade
    return {
        **checks,
        "matched_meeting_set_at_every_cut": True,
        "scale_rows_independently_reconciled": len(rows),
        "known_answers_passed": True,
    }


class MeanResult(TypedDict):
    """Per-observation HAC summary of a yield-bp P&L series."""

    n_obs: int
    mean_bp: float | None
    mean_usd: float | None
    median_bp: float | None
    sd_bp: float | None
    hit_rate: float | None
    nw_lag: int
    nw_t: float | None
    nw_se_bp: float | None
    nw_ci95_bp: list[float] | None
    annualized_sharpe: float | None


def _lag(n: int) -> int:
    return max(math.floor(4 * math.pow(n / 100, 2 / 9)), 2)


def _mean(values: Floats, stats: Statistics, lag: int | None = None) -> MeanResult:
    n = len(values)
    lags = _lag(n) if lag is None else lag
    assert np.isfinite(values).all()
    mean = float(values.mean()) if n else None
    sd = float(values.std(ddof=1)) if n > 1 else None
    lr_var = stats.long_run_var(values, lags) if n >= 3 else 0.0
    se = math.sqrt(lr_var / n) if lr_var > 0 else None
    radius = 1.959963984540054 * se if se is not None else None
    return {
        "n_obs": n,
        "mean_bp": mean,
        "mean_usd": mean * DV01_USD if mean is not None else None,
        "median_bp": float(np.median(values)) if n else None,
        "sd_bp": sd,
        "hit_rate": float(np.mean(values > 0)) if n else None,
        "nw_lag": lags,
        "nw_t": mean / se if mean is not None and se else None,
        "nw_se_bp": se,
        "nw_ci95_bp": [mean - radius, mean + radius]
        if mean is not None and radius is not None
        else None,
        "annualized_sharpe": mean / sd * math.sqrt(8)
        if lag is None and mean is not None and sd
        else None,
    }


def _net(series: Sequence[Trade]) -> Floats:
    assert all(a.day < b.day for a, b in pairwise(series))
    return np.array([trade.net_bp for trade in series], dtype=np.float64)


def _years(days: Sequence[date]) -> Ints:
    return np.array([day.year for day in days], dtype=np.int64)


def _concentration(
    days: Sequence[date], values: Floats, stats: Statistics, lag: int | None = None
) -> Record:
    if len(days) == 0:
        return {}
    years = _years(days)
    calendar_years = sorted(set(years))
    best = int(np.argmax(values))
    worst = int(np.argmin(values))
    by_year = {str(year): _mean(values[years == year], stats, lag) for year in calendar_years}
    leave_year = {
        str(year): _mean(values[years != year], stats, lag)["nw_t"] for year in calendar_years
    }
    finite = [t for t in leave_year.values() if t is not None]

    def omit(i: int) -> Record:
        return {
            "date": days[i].isoformat(),
            "net_bp": float(values[i]),
            "mean_without_bp": float(np.delete(values, i).mean()) if len(values) > 1 else None,
        }

    return {
        "best": omit(best),
        "worst": omit(worst),
        "leave_one_year_out_nw_t": leave_year,
        "leave_one_year_out_nw_t_range": [min(finite), max(finite)] if finite else None,
        "by_year": by_year,
    }


def _pnl_summary(series: Sequence[Trade], stats: Statistics, lag: int | None = None) -> Record:
    executed = [trade for trade in series if trade.w != 0]
    n = len(series)
    net = _net(series)
    gross = np.array([trade.gross_bp for trade in series], dtype=np.float64)
    size = np.array([trade.w for trade in series], dtype=np.float64)
    cost = float(np.mean([trade.cost_bp for trade in series])) if n else None
    return {
        "n_eligible": n,
        "n_traded": len(executed),
        "n_flat": n - len(executed),
        "share_positive_weight": float(np.mean(size > 0)) if n else None,
        "share_negative_weight": float(np.mean(size < 0)) if n else None,
        "mean_abs_w": float(np.mean(np.abs(size))) if n else None,
        "n_rolls": sum(trade.roll_count for trade in series),
        "net": _mean(net, stats, lag),
        "gross": _mean(gross, stats, lag),
        "mean_cost_bp": cost,
        "mean_cost_usd": cost * DV01_USD if cost is not None else None,
        "per_trade_net_bp": float(np.mean([t.net_bp for t in executed])) if executed else None,
        "per_trade_gross_bp": float(np.mean([t.gross_bp for t in executed])) if executed else None,
        "concentration": _concentration([trade.day for trade in series], net, stats, lag),
    }


def _is_zlb(day: date) -> bool:
    return day < LIFTOFF or date(2020, 3, 15) <= day < date(2022, 3, 16)


def _primary_summary(series: Sequence[Trade], stats: Statistics) -> Record:
    result = _pnl_summary(series, stats)
    stress = np.array([trade.stress_net_bp for trade in series], dtype=np.float64)
    stress_cost = float(np.mean([trade.stress_cost_bp for trade in series]))
    result.update(
        {
            "hawkish": _pnl_summary([t for t in series if t.w > 0], stats),
            "dovish": _pnl_summary([t for t in series if t.w < 0], stats),
            "zero_lower_bound": _pnl_summary([t for t in series if _is_zlb(t.day)], stats),
            "post_liftoff": _pnl_summary([t for t in series if not _is_zlb(t.day)], stats),
            "tick-v1": {
                "net": _mean(stress, stats),
                "mean_cost_bp": stress_cost,
                "mean_cost_usd": DV01_USD * stress_cost,
                "concentration": _concentration([t.day for t in series], stress, stats),
            },
        }
    )
    return result


def _paired(h1: Sequence[Trade], other: Sequence[Trade], stats: Statistics) -> Record:
    matched = {trade.day: trade.net_bp for trade in other}
    days = [trade.day for trade in h1 if trade.day in matched]
    delta = np.array([trade.net_bp - matched[trade.day] for trade in h1 if trade.day in matched])
    return {
        "difference": _mean(delta, stats),
        "concentration": _concentration(days, delta, stats),
        "unmatched_h1_dates": [trade.day.isoformat() for trade in h1 if trade.day not in matched],
    }


def _placebo_difference(
    h1: Sequence[Trade], placebo: Sequence[Trade], grid: Grid, window: Window, stats: Statistics
) -> Record:
    # Two sample means with shared ZN paths. Align centered influence scores by entry date.
    start = min(window.start, h1[0].entry)
    end = max(window.end, h1[-1].entry)
    days = grid.days[bisect_left(grid.days, start) : bisect_right(grid.days, end)]
    indices = {day: i for i, day in enumerate(days)}
    h1_net, placebo_net = _net(h1), _net(placebo)
    h1_mean, p_mean = float(h1_net.mean()), float(placebo_net.mean())
    n_days = len(days)
    influence = np.zeros(n_days, dtype=np.float64)
    influence[[indices[trade.entry] for trade in h1]] += (h1_net - h1_mean) * n_days / len(h1)
    influence[[indices[trade.entry] for trade in placebo]] -= (
        (placebo_net - p_mean) * n_days / len(placebo)
    )
    variance = stats.long_run_var(influence, HOLD) / n_days
    se = math.sqrt(variance) if variance > 0 else None
    delta = h1_mean - p_mean
    return {
        "mean_bp": delta,
        "mean_usd": delta * DV01_USD,
        "nw_t": delta / se if se else None,
        "nw_se_bp": se,
        "nw_lag_on_zn_grid": HOLD,
        "n_zn_grid_sessions": n_days,
        "n_meetings": len(h1),
        "n_placebo_anchors": len(placebo),
        "nw_ci95_bp": [delta - 1.95996398454 * se, delta + 1.95996398454 * se] if se else None,
    }


def _slope(pairs: Sequence[tuple[float, float]], stats: Statistics) -> Record:
    n = len(pairs)
    if n < 2:
        return {"n_obs": n, "slope_bp_per_bp": None, "nw_t": None, "nw_lag": 2}
    x, y = np.array(pairs, dtype=np.float64).T
    if n < 5:
        # The toolkit suppresses HAC inference for tiny cells. Retain a descriptive slope.
        centered = x - x.mean()
        xx = float(centered @ centered)
        beta = float(centered @ (y - y.mean())) / xx if xx else math.nan
        t = math.nan
    else:
        beta, t = stats.nw_slope(y, x, lags=2)
    return {
        "n_obs": n,
        "slope_bp_per_bp": beta if math.isfinite(beta) else None,
        "nw_t": t if math.isfinite(t) else None,
        "nw_lag": 2,
    }


def _bkl(rows: Sequence[Assessment], zn: Market, stats: Statistics) -> Record:
    eligible = [row for row in rows if row.trade is not None]
    groups = {
        "all": eligible,
        "target_change": [r for r in eligible if r.meeting.statement.day in TARGET_CHANGES],
        "no_target_change": [r for r in eligible if r.meeting.statement.day not in TARGET_CHANGES],
        "hawkish": [r for r in eligible if cast("Trade", r.trade).w > 0],
        "dovish": [r for r in eligible if cast("Trade", r.trade).w < 0],
        "hawkish_target_change": [
            r
            for r in eligible
            if r.meeting.statement.day in TARGET_CHANGES and cast("Trade", r.trade).w > 0
        ],
        "dovish_target_change": [
            r
            for r in eligible
            if r.meeting.statement.day in TARGET_CHANGES and cast("Trade", r.trade).w < 0
        ],
    }
    return {name: _bkl_group(group, zn, stats) for name, group in groups.items()}


def _bkl_group(rows: Sequence[Assessment], zn: Market, stats: Statistics) -> Record:
    grid = zn.grid
    impact: list[tuple[float, float]] = []
    moves: dict[int, list[tuple[float, float]]] = {h: [] for h in (5, 10, 20, 40)}
    horizons: dict[int, list[int]] = {h: [] for h in moves}
    for row in rows:
        meeting, trade, s = row.meeting, row.trade, row.size.signal_bp
        assert trade is not None
        assert s is not None
        assert meeting.cap is not None
        immediate = zn.move(grid.days[meeting.a], trade.entry)
        assert immediate is not None
        impact.append((s, immediate))
        for k, pairs in moves.items():
            x = min(meeting.e + k, meeting.cap)
            future = zn.move(trade.entry, grid.days[x])
            assert future is not None
            assert x > meeting.e
            pairs.append((s, future))
            horizons[k].append(x - meeting.e)
    return {
        "impact": _slope(impact, stats),
        **{
            str(k): {
                **_slope(pairs, stats),
                "n_capped": sum(h < k for h in horizons[k]),
                "actual_session_range": [min(horizons[k]), max(horizons[k])] if pairs else None,
            }
            for k, pairs in moves.items()
        },
    }


def _hold_weeks(series: Sequence[Trade], zn: Market, stats: Statistics) -> Record:
    matrix = np.empty((len(series), 4), dtype=np.float64)
    for i, t in enumerate(series):
        start = zn.grid.asof(t.entry)
        daily = zn.daily_bp[start + 1 : start + HOLD + 1]
        matrix[i] = t.w * daily.reshape(4, 5).sum(axis=1)
        assert math.isclose(float(matrix[i].sum()), t.gross_bp, abs_tol=1e-11)
    return {f"sessions_{1 + 5 * i}_{5 + 5 * i}": _mean(matrix[:, i], stats) for i in range(4)}


def _month_end_mask(zn: Grid, regular: tuple[date, ...]) -> set[date]:
    month_ends = {(d.year, d.month): i for i, d in enumerate(regular)}
    intervals = [(regular[i - 3], regular[i]) for i in month_ends.values() if i >= 3]
    return {day for day in zn.days if any(start < day <= stop for start, stop in intervals)}


def _month_end_removal(
    series: Sequence[Trade], zn: Market, month_end_dates: set[date], stats: Statistics
) -> Record:
    adjusted: list[Trade] = []
    n_overlaps = 0
    for trade in series:
        start, stop = zn.grid.asof(trade.entry), zn.grid.asof(trade.exit)
        covered = [i for i in range(start + 1, stop + 1) if zn.grid.days[i] in month_end_dates]
        n_overlaps += bool(covered)
        removed_bp = float(zn.daily_bp[covered].sum())
        adjusted.append(replace(trade, gross_bp=trade.gross_bp - trade.w * removed_bp))
    return {"n_holds_with_removed_returns": n_overlaps, **_pnl_summary(adjusted, stats)}


def _notice(expiry: date, holidays: set[date]) -> date:
    day = expiry.replace(day=1) - timedelta(days=1)
    while day.weekday() >= 5 or day in holidays:
        day -= timedelta(days=1)
    return day


def _fomc1_pnl(inputs: Inputs, trade: Trade, holidays: set[date]) -> tuple[float, float] | None:
    bounds = _fomc_window(trade.day, inputs.regular_days)
    if bounds is None:
        return None
    start, stop = bounds
    roles = inputs.rolls["ZN"].get(start)
    if roles is None or roles.front is None:
        return None
    contract = roles.front
    tick, expiry = _dated_terms(inputs.costs, contract, start)
    if _notice(expiry, holidays) <= stop:
        if roles.second is None:
            return None
        contract = roles.second
        tick, expiry = _dated_terms(inputs.costs, contract, start)
        if _notice(expiry, holidays) <= stop:
            return None
    zn = inputs.markets["ZN"]
    a, b = (zn.grid.intraday.get((day, contract)) for day in bounds)
    px_a, px_b = (marks.before(900) if marks is not None else None for marks in (a, b))
    if px_a is None or px_b is None:
        return None
    start_points = zn.close(px_a)
    gross_bp = -float(_yield_bp(start_points, zn.close(px_b), "ZN"))
    cost_bp = 10_000 * (tick + FEE_USD / USD_PER_POINT["ZN"]) / start_points / DURATION["ZN"]
    return gross_bp, gross_bp - cost_bp


def _correlation(pairs: Sequence[tuple[float, float]]) -> Record:
    result: float | None = None
    if len(pairs) >= 3:
        x, y = np.array(pairs, dtype=np.float64).T
        if x.std() > 0 and y.std() > 0:
            result = float(np.corrcoef(x, y)[0, 1])
    return {"n_obs": len(pairs), "pearson_r": result}


def _correlations(inputs: Inputs, rows: Sequence[Assessment]) -> Record:
    start = pd.Timestamp("2010-01-01")
    end = pd.Timestamp("2022-12-31")
    holidays = {day.date() for day in USFederalHolidayCalendar().holidays(start, end)}
    holidays.update(day.date() for day in GoodFriday.dates(start, end))
    zn, zt = inputs.markets["ZN"], inputs.markets["ZT"]
    fomc_gross: list[tuple[float, float]] = []
    fomc_net: list[tuple[float, float]] = []
    trend: list[tuple[float, float]] = []
    unmatched: list[str] = []
    for row in rows:
        trade = row.trade
        if trade is None:
            continue
        other = _fomc1_pnl(inputs, trade, holidays)
        if other is None:
            unmatched.append(trade.day.isoformat())
        else:
            fomc_gross.append((trade.gross_bp, other[0]))
            fomc_net.append((trade.net_bp, other[1]))
        trend_bp = _trend(zt, zn.grid, row.meeting)
        if trend_bp is not None:
            trend.append((trade.net_bp, -float(np.sign(trend_bp))))
    return {
        "fomc1_gross_vs_gross": _correlation(fomc_gross),
        "fomc1_net_vs_net": _correlation(fomc_net),
        "fomc1_unmatched_dates": unmatched,
        "tsm1_long_sign_vs_h1_net": _correlation(trend),
    }


def _diagnostics(
    inputs: Inputs,
    rows: Sequence[Assessment],
    sign: Sequence[Trade],
    latency: Sequence[Trade],
    stats: Statistics,
) -> Record:
    series = _trades(rows)
    zn = inputs.markets["ZN"]
    unscheduled = [event.day for event in inputs.statements if not event.scheduled]
    overlaps = {
        t.day.isoformat(): [day.isoformat() for day in unscheduled if t.entry < day <= t.exit]
        for t in series
        if any(t.entry < d <= t.exit for d in unscheduled)
    }
    eligible = [r for r in rows if r.trade is not None]
    subsets = {
        "sep": [r for r in eligible if r.meeting.statement.sep],
        "non_sep": [r for r in eligible if not r.meeting.statement.sep],
        "press_conference": [r for r in eligible if r.meeting.statement.press],
        "no_press_conference": [r for r in eligible if not r.meeting.statement.press],
        "target_change": [r for r in eligible if r.meeting.statement.day in TARGET_CHANGES],
        "no_target_change": [r for r in eligible if r.meeting.statement.day not in TARGET_CHANGES],
    }
    latency_days = {t.day for t in latency}
    return {
        "bkl_style_slopes": _bkl(rows, zn, stats),
        "gross_hold_weeks": _hold_weeks(series, zn, stats),
        "sign_only": _pnl_summary(sign, stats),
        "latency_30_minutes": _pnl_summary(latency, stats),
        "latency_unmatched_h1_dates": [
            t.day.isoformat() for t in series if t.day not in latency_days
        ],
        "month_end_returns_removed": _month_end_removal(
            series,
            zn,
            _month_end_mask(zn.grid, inputs.regular_days),
            stats,
        ),
        "unscheduled_statements_inside_holds": overlaps,
        "correlations": _correlations(inputs, rows),
        "subsets": {name: _pnl_summary(_trades(group), stats) for name, group in subsets.items()},
    }


def _split_trials(
    variants: Mapping[str, list[Trade]],
    windows: Sequence[Window],
) -> dict[str, dict[str, list[Trade]]]:
    return {
        window.name: {
            key: [trade for trade in series if window.contains(trade.day)]
            for key, series in variants.items()
            if window.name == "development" or key not in SECONDARIES
        }
        for window in windows
    }


def _secondary_tests(dev: Mapping[str, list[Trade]], stats: Statistics) -> dict[str, Record]:
    report: dict[str, Record] = {}
    raw_p: list[float] = []
    for name in SECONDARIES:
        series = dev[name]
        t = _mean(_net(series), stats)["nw_t"]
        p = float(norm.sf(t)) if t is not None else 1.0
        raw_p.append(p)
        report[name] = {
            **_pnl_summary(series, stats),
            "p_one_sided": p,
            "inference_available": t is not None,
        }
    holm = stats.adjust_pvalues(raw_p, "holm")
    for result, p in zip(report.values(), holm, strict=True):
        result["p_holm_one_sided"] = p
    return report


def _deflated_sharpe(dev: Mapping[str, list[Trade]], stats: Statistics) -> Record:
    arrays = {name: _net(series) for name, series in dev.items()}
    sharpes = {
        name: float(values.mean() / values.std(ddof=1))
        for name, values in arrays.items()
        if len(values) > 1 and values.std(ddof=1) > 0
    }
    spread = float(np.std(list(sharpes.values()), ddof=1))
    best = max(sharpes.items(), key=lambda pair: pair[1])[0]
    return {
        "n_distinct_trials": len(dev),
        "best_in_development": best,
        "per_observation_sharpe_sd": spread,
        "trial_results": {k: stats.dsr(arrays[k], len(dev), spread) for k in sharpes},
    }


def _gate(number: int, condition: str, passed: bool, evidence: Record) -> Record:
    return {
        "number": number,
        "condition_for_pass": condition,
        "status": "pass" if passed else "fail",
        **evidence,
    }


def _kill_criteria(
    trials: Mapping[str, Mapping[str, list[Trade]]], stats: Statistics
) -> tuple[list[Record], str]:
    dev = trials["development"]["H1/base"]
    val = trials["validation"]["H1/base"]
    dev_result = _mean(_net(dev), stats)
    dev_bp, dev_t = dev_result["mean_bp"], dev_result["nw_t"]
    assert dev_bp is not None
    post = [t for t in dev if LIFTOFF <= t.day <= date(2018, 12, 19)]
    post_bp = float(_net(post).mean())
    placebo_bp = float(_net(trials["development"]["B/placebo"]).mean())
    val_bp = float(_net(val).mean())
    stress_bp = float(np.mean([t.stress_net_bp for t in dev]))
    gates = [
        _gate(
            1,
            "Development desk mean > 0 and NW t >= 1.5",
            dev_bp > 0 and dev_t is not None and dev_t >= 1.5,
            {"n_obs": len(dev), "mean_net_bp": dev_bp, "nw_t": dev_t},
        ),
        _gate(
            2,
            "Post-liftoff development desk mean > 0",
            post_bp > 0,
            {"n_obs": len(post), "mean_net_bp": post_bp},
        ),
        _gate(
            3,
            "Development H1 desk mean minus placebo mean > 0",
            dev_bp - placebo_bp > 0,
            {
                "h1_mean_net_bp": dev_bp,
                "placebo_mean_net_bp": placebo_bp,
                "difference_bp": dev_bp - placebo_bp,
            },
        ),
        _gate(
            4, "Validation desk mean > 0", val_bp > 0, {"n_obs": len(val), "mean_net_bp": val_bp}
        ),
    ]
    passed = all(gate["status"] == "pass" for gate in gates)
    stress_gate = _gate(
        5, "Development tick-v1 mean > 0 if 1-4 pass", stress_bp > 0, {"mean_net_bp": stress_bp}
    )
    if not passed:
        stress_gate["status"] = "not_applicable"
    gates.append(stress_gate)
    verdict = "watch" if passed else "rejected"
    return gates, verdict


def _counts(rows: Sequence[Assessment]) -> dict[str, dict[str, int]]:
    by_window: dict[str, dict[str, int]] = {}
    for name in SAMPLES:
        group = [r for r in rows if r.meeting.window == name]
        outcomes: Counter[str] = Counter()
        for row in group:
            if row.trade is None:
                assert row.reason in REASONS
                outcomes[row.reason] += 1
            else:
                assert row.reason is None
                outcomes["traded" if row.trade.w else "flat"] += 1
        assert len(group) == sum(outcomes.values())
        by_window[name] = {
            "in_scope": len(group),
            **{key: outcomes[key] for key in ("traded", "flat", *REASONS)},
        }
    assert sum(outcome["in_scope"] for outcome in by_window.values()) == len(rows)
    assert len({r.meeting.statement.day for r in rows}) == len(rows)
    return by_window


def _data_notes(inputs: Inputs, rows: Sequence[Assessment], placebo_audit: Record) -> Record:
    distances = [m.cap - m.x for r in rows if r.trade and (m := r.meeting).cap is not None]
    assert min(distances) >= 0
    return {
        "grids": {
            root: {
                "row_count": len(inputs.tapes[root].starts_ns),
                "c1_sessions": len(m.grid.days),
                "first_c1_session": m.grid.days[0].isoformat(),
                "last_c1_session": m.grid.days[-1].isoformat(),
                "n_front_switches": int(m.roll_prefix[-1]),
                "c1_fallback_count_all_contracts": len(m.grid.fallback_marks),
                "front_fallback_dates": [
                    day.isoformat()
                    for day, contract in m.grid.fallback_marks
                    if inputs.rolls[root][day].front == contract
                ],
                "roll_prior_fallbacks": m.grid.roll_fallbacks,
                "roll_sessions_without_front_c1": [d.isoformat() for d in m.grid.missing_front],
                "quality_excluded_dates": [
                    d.isoformat() for d in sorted(inputs.quality_days[root])
                ],
            }
            for root, m in inputs.markets.items()
        },
        "exclusions": [
            {
                "date": r.meeting.statement.day.isoformat(),
                "window": r.meeting.window,
                "reason": r.reason,
            }
            for r in rows
            if r.reason is not None
        ],
        "placebo_funnel_across_extract": placebo_audit,
        "statement_dates_supplemented_for_placebo": [
            d.isoformat() for d in sorted(set(inputs.blackout) - {e.day for e in inputs.statements})
        ],
        "minimum_grid_sessions_from_h1_exit_to_next_t_minus_2": min(distances),
        "alternate_root_boundaries_using_prior_c1": [
            {
                "root": root,
                "date": r.trade.day.isoformat(),
                "entry_uses_prior_c1": r.trade.entry not in marked,
                "exit_uses_prior_c1": r.trade.exit not in marked,
            }
            for root in ("ZT", "ZF")
            if (marked := set(inputs.markets[root].grid.days))
            for r in rows
            if r.trade is not None
            and r.meeting.window == "development"
            and (r.trade.entry not in marked or r.trade.exit not in marked)
        ],
        "meetings_with_t_star_shift": [
            r.meeting.statement.day.isoformat()
            for r in rows
            if r.meeting.statement.day != inputs.markets["ZN"].grid.day(r.meeting.t)
        ],
    }


def _benchmarks(
    inputs: Inputs, window: Window, series: Mapping[str, list[Trade]], stats: Statistics
) -> Record:
    h1 = series["H1/base"]
    placebo = series["B/placebo"]
    own, trend = series["B/zn-own-move"], series["B/zt-trend21"]
    return {
        "a_zero": _mean(np.zeros(len(h1), dtype=np.float64), stats),
        "b_long_zn": _pnl_summary(series["B/long-zn"], stats),
        "c_zn_own_move": _pnl_summary(own, stats),
        "d_zt_trend21": _pnl_summary(trend, stats),
        "e_non_fomc_placebo": _pnl_summary(placebo, stats, lag=HOLD),
        "h1_minus_c": _paired(h1, own, stats),
        "h1_minus_d": _paired(h1, trend, stats),
        "h1_minus_e": _placebo_difference(h1, placebo, inputs.markets["ZN"].grid, window, stats),
    }


def _event_row(row: Assessment, zn: Grid, zt: Grid) -> Record:
    meeting, trade, size = row.meeting, row.trade, row.size
    a, t, e, x = (zn.day(i) for i in (meeting.a, meeting.t, meeting.e, meeting.x))

    def contract_at(grid: Grid, day: date | None) -> Contract | None:
        i = grid.asof(day) if day else -1
        return grid.contracts[i] if i >= 0 else None

    def contract_fields(label: str, contract: Contract | None) -> Record:
        return {
            f"{label}_instrument_id": contract[0] if contract is not None else None,
            f"{label}_contract": contract[1] if contract is not None else None,
        }

    return {
        "date": meeting.statement.day.isoformat(),
        "window": meeting.window,
        "outcome": "excluded" if trade is None else "traded" if trade.w else "flat",
        "exclusion_reason": row.reason,
        "a": a,
        "t_star": t,
        "e": e,
        "x": x,
        **contract_fields("zt_a", contract_at(zt, a)),
        **contract_fields("zt_e", contract_at(zt, e)),
        **contract_fields("zn_e", contract_at(zn, e)),
        **contract_fields("zn_x", contract_at(zn, x)),
        "s_bp": size.signal_bp,
        "scale_bp": size.scale_bp,
        "scale_n": len(size.history),
        "w": size.weight,
        "roll_count": trade.roll_count if trade else None,
        "zn_yield_change_bp": trade.yield_change_bp if trade else None,
        "gross_bp": trade.gross_bp if trade else None,
        "desk_cost_bp": trade.cost_bp if trade else None,
        "net_bp": trade.net_bp if trade else None,
    }


def _trial_rows(trials: Mapping[str, Mapping[str, list[Trade]]], code: str) -> list[Record]:
    return [
        {
            "candidate_id": f"PFD-1/{name}",
            "run_id": RUN_ID,
            "sample": sample,
            "metric": "net_bp_per_meeting",
            "value": float(_net(series).mean()) if series else None,
            "unit": "bp",
            "n_obs": len(series),
            "cost_id": "desk-v1",
            "code": code,
            "status": "ok" if series else "failed",
            "note": "Per non-FOMC anchor"
            if name == "B/placebo"
            else "Per eligible meeting; flats score zero"
            if series
            else "No eligible observations",
        }
        for sample, variants in trials.items()
        for name, series in variants.items()
    ]


def _write(
    results: Record, rows: Sequence[Assessment], inputs: Inputs, trials: Sequence[Record]
) -> None:
    (HERE / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    events = [_event_row(r, inputs.markets["ZN"].grid, inputs.markets["ZT"].grid) for r in rows]
    with (HERE / "events.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(events[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    )


def _study(inputs: Inputs, rows: tuple[Assessment, ...], causal: Record, stats: Statistics) -> None:
    placebo, placebo_audit = _placebo(inputs)
    variants = _candidate_sets(inputs, rows, placebo)
    trials = _split_trials(variants, inputs.windows)
    gates, verdict = _kill_criteria(trials, stats)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    counts = _counts(rows)
    for name, outcomes in counts.items():
        print(name, json.dumps(outcomes))
    results: Record = {
        "study": "PFD-1",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": "desk-v1",
        "decision_size_dv01_usd": DV01_USD,
        "stress_id": "tick-v1",
        "verdict": verdict,
        "windows": {w.name: [w.start.isoformat(), w.end.isoformat()] for w in inputs.windows},
        "h1": {name: _primary_summary(trials[name]["H1/base"], stats) for name in SAMPLES},
        "benchmarks": {
            w.name: _benchmarks(inputs, w, trials[w.name], stats) for w in inputs.windows
        },
        "diagnostics": {
            name: _diagnostics(
                inputs,
                [r for r in rows if r.meeting.window == name],
                trials[name]["D/sign-only"],
                trials[name]["D/latency30"],
                stats,
            )
            for name in SAMPLES
        },
        "secondary_family": {
            "sample": "development",
            "n_tests": len(SECONDARIES),
            "tests": _secondary_tests(trials["development"], stats),
        },
        "n_variants_evaluated": len(variants),
        "n_variants_by_window": {name: len(series) for name, series in trials.items()},
        "deflated_sharpe": _deflated_sharpe(trials["development"], stats),
        "kill_criteria": gates,
        "exclusion_table": counts,
        "causality": causal,
        "data_audit": _data_notes(inputs, rows, placebo_audit),
    }
    _write(results, rows, inputs, _trial_rows(trials, code))


def main() -> None:
    """Replay the registered study, check causality and write three derived-data artifacts."""
    _known_answers()
    stats = _statistics()
    inputs = _inputs()
    rows = _primary(inputs.meetings, inputs.markets["ZT"], inputs.markets["ZN"], inputs.costs)
    causal = _causality(inputs, rows)
    _study(inputs, rows, causal, stats)


if __name__ == "__main__":
    main()
