"""Replay the SPK-1 pre-registration on the sealed development and validation extract."""

import csv
import hashlib
import json
import math
import re
import tomllib
from bisect import bisect_left
from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import kurtosis, norm, skew
from statsmodels.stats.multitest import multipletests

from ustalpha.config import CONFIG_DIR
from ustalpha.eval.desk_cost import DECISION_K, DeskCost, load
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import spk1
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)
MARK_MINUTE = 15 * 60
FROZEN_FROM = date(2023, 1, 1)
RUN_ID = "codex-r1-20261205"
UNIT_DV01_USD = 1000.0 * DECISION_K
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}
BOARD_ROLES = frozenset({"Vice Chair", "Vice Chair for Supervision", "Governor"})
POLICY_TITLE = re.compile(
    r"outlook|monetary policy|econom|inflation|labor market|employment|interest rate|"
    r"balance sheet|normali[sz]ation|recovery",
    re.IGNORECASE,
)

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Contract = tuple[int, str]
type SessionContract = tuple[date, Contract]


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive speech dates for an authorized sample."""

    name: str
    start: date
    end: date

    def contains(self, day: date) -> bool:
        """Return whether a speech date belongs to this sample."""
        return self.start <= day <= self.end

    @property
    def years(self) -> float:
        """Inclusive length of the sample in Gregorian years."""
        return ((self.end - self.start).days + 1) / 365.2425


@dataclass(frozen=True, slots=True, kw_only=True)
class Item:
    """One text in the Board feed, with its UTC release clock when present."""

    id: int
    day: date
    clock: datetime | None
    source: str
    flag: str
    role: str
    kind: str
    title: str
    prerecorded: bool
    blackout: bool

    @property
    def start(self) -> datetime:
        """Return the UTC release clock of a timed item."""
        if self.clock is None:
            msg = f"item {self.id} has no release clock"
            raise ValueError(msg)
        return self.clock

    @property
    def chair(self) -> str:
        """Return the Chair in office on the event date."""
        if self.day <= date(2014, 1, 31):
            return "Bernanke"
        return "Yellen" if self.day <= date(2018, 2, 3) else "Powell"


@dataclass(frozen=True, slots=True, kw_only=True)
class Release:
    """One registered release or competitive auction close, timed in UTC."""

    clock: datetime
    label: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """CME sessions, day flags and pre-registered overlapping event clocks."""

    sessions: frozenset[date]
    blackout: frozenset[date]
    statements: frozenset[date]
    minutes: frozenset[date]
    releases: dict[date, tuple[Release, ...]]
    other_auctions: dict[date, tuple[Release, ...]]

    def signal_conflicts(self, item: Item) -> tuple[Release, ...]:
        """Return releases inside the closed [S-5, S+16] interval."""
        lower, upper = item.start - 5 * MINUTE, item.start + 16 * MINUTE
        return tuple(r for r in self.releases.get(item.day, ()) if lower <= r.clock <= upper)


@dataclass(frozen=True, slots=True, kw_only=True)
class Exclusion:
    """One item removed from a scored series, with a reason and optional detail."""

    item: Item
    reason: str
    detail: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Selection:
    """Partition of item IDs into candidates and calendar exclusions."""

    events: list[Item]
    exclusions: list[Exclusion]


def _et_clock(day: date, minute: int) -> datetime:
    return datetime.combine(day, time(*divmod(minute, 60)), tzinfo=NY).astimezone(UTC)


def _minute_et(clock: datetime) -> int:
    ny = clock.astimezone(NY)
    return ny.hour * 60 + ny.minute


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(line for line in stream if not line.startswith("#")))


def _fomc_days() -> tuple[frozenset[date], frozenset[date], frozenset[date]]:
    # Reproduce the speech builder's blackout dates for control days with no item flags.
    dates = _csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    scheduled = {
        row["date"]
        for row in _csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
        if row["scheduled"] == "1" and row["date"] < FROZEN_FROM.isoformat()
    }
    blackout: set[date] = set()
    statements: set[date] = set()
    minutes: set[date] = set()
    for row in dates:
        last = date.fromisoformat(row["date"])
        if last >= FROZEN_FROM:
            continue
        if row["kind"] == "minutes":
            minutes.add(last)
        if row["kind"] in {"statement", "unscheduled_statement"}:
            statements.add(last)
        if row["kind"] != "statement" or row["date"] not in scheduled:
            continue
        first = last - (DAY if "-" in row["meeting"].split("Meeting")[0] else timedelta())
        back = (
            ((first.weekday() - 5) % 7 or 7) + 7
            if first >= date(2017, 1, 31)
            else first.weekday() + 6
        )
        blackout.update(first + shift * DAY for shift in range(-back, (last - first).days + 2))
    return frozenset(blackout), frozenset(statements), frozenset(minutes)


def _minute_from_12h(value: str) -> int:
    parts = datetime.strptime(value.strip().replace(".", "").upper(), "%I:%M %p").time()
    return 60 * parts.hour + parts.minute


def _add_auctions(regular: dict[date, set[Release]], other: dict[date, set[Release]]) -> None:
    path = CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv"
    for row in _csv(path):
        if row["security_type"] not in {"Note", "Bond"}:
            continue
        day = date.fromisoformat(row["auction_date"])
        if day >= FROZEN_FROM:
            continue
        minute = _minute_from_12h(row["closing_time_comp"])
        dest = regular if minute == 13 * 60 else other
        dest[day].add(Release(clock=_et_clock(day, minute), label="treasury_auction"))


def _sorted_releases(rows: dict[date, set[Release]]) -> dict[date, tuple[Release, ...]]:
    return {day: tuple(sorted(rs, key=lambda r: (r.clock, r.label))) for day, rs in rows.items()}


def _load_calendar() -> Calendar:
    sessions = frozenset(pd.DatetimeIndex(spk1.sessions()["session_date"]).date)
    if not sessions or max(sessions) >= FROZEN_FROM:
        msg = "missing CME sessions or sessions past the frozen cutoff"
        raise ValueError(msg)
    blackout, statements, minutes = _fomc_days()
    releases: defaultdict[date, set[Release]] = defaultdict(set)
    for filename, minute, group in (
        ("us_bls_0830_2009_2026.csv", 8 * 60 + 30, "bls"),
        ("us_1000_rule_releases.csv", 10 * 60, "rule_release"),
    ):
        for row in _csv(CONFIG_DIR / "events" / filename):
            day = date.fromisoformat(row["date"])
            if day < FROZEN_FROM:
                assert row["time_et"] == f"{minute // 60:02}:{minute % 60:02}"
                releases[day].add(
                    Release(clock=_et_clock(day, minute), label=f"{group}/{row['event']}")
                )
    for day in minutes:
        releases[day].add(Release(clock=_et_clock(day, 14 * 60), label="fomc_minutes"))
    other: defaultdict[date, set[Release]] = defaultdict(set)
    _add_auctions(releases, other)
    return Calendar(
        sessions=sessions,
        blackout=blackout,
        statements=statements,
        minutes=minutes,
        releases=_sorted_releases(releases),
        other_auctions=_sorted_releases(other),
    )


def _load_items(frame: pd.DataFrame, calendar: Calendar) -> list[Item]:
    items: list[Item] = []
    for row in frame.itertuples(index=False):
        day = date.fromisoformat(str(row.date))
        clock = row.ts_utc.to_pydatetime() if isinstance(row.ts_utc, pd.Timestamp) else None
        assert day < FROZEN_FROM
        assert row.time_usable == (clock is not None)
        if clock is not None:
            local = clock.astimezone(NY)
            assert (local.date(), local.strftime("%H:%M")) == (day, row.time_et)
        assert row.in_blackout == (day in calendar.blackout)
        assert row.fomc_minutes_day == (day in calendar.minutes)
        assert row.fomc_statement_day == (day in calendar.statements)
        items.append(
            Item(
                id=len(items) + 1,
                day=day,
                clock=clock,
                source=str(row.time_source),
                flag=str(row.time_flag),
                role=str(row.role),
                kind=str(row.kind),
                title=str(row.title),
                prerecorded=bool(row.prerecorded),
                blackout=bool(row.in_blackout),
            )
        )
    return items


def _first_exclusion(item: Item, roles: frozenset[str], calendar: Calendar) -> Exclusion | None:
    tests = (
        (item.source != "pdf", "time_not_on_cover"),
        (item.role not in roles, "role_outside_universe"),
        (item.blackout, "fomc_blackout"),
        (item.prerecorded, "prerecorded"),
        (item.day not in calendar.sessions, "not_cme_session"),
        (item.clock is None, "time_unusable"),
        (item.clock is not None and not 480 <= _minute_et(item.clock) <= 885, "outside_clock"),
    )
    reason = next((reason for test, reason in tests if test), None)
    if reason is not None:
        return Exclusion(item=item, reason=reason)
    releases = calendar.signal_conflicts(item)
    if releases:
        return Exclusion(
            item=item,
            reason="release_in_signal_window",
            detail=", ".join(f"{_time_label(r.clock)} {r.label}" for r in releases),
        )
    return None


def _select(items: Sequence[Item], calendar: Calendar, *, other: bool = False) -> Selection:
    roles = BOARD_ROLES if other else frozenset({"Chair"})
    chair_clocks: defaultdict[date, list[datetime]] = defaultdict(list)
    if other:
        for item in items:
            if item.role == "Chair" and item.clock is not None:
                chair_clocks[item.day].append(item.clock)
    events: list[Item] = []
    excluded: list[Exclusion] = []
    earlier: dict[date, Item] = {}
    for item in sorted(items, key=lambda i: (i.day, i.clock or _et_clock(i.day, 0), i.id)):
        reason = _first_exclusion(item, roles, calendar)
        if reason is not None:
            excluded.append(reason)
            continue
        if any(abs(t - item.start) <= 120 * MINUTE for t in chair_clocks.get(item.day, [])):
            excluded.append(Exclusion(item=item, reason="within_120m_of_chair"))
            continue
        previous = earlier.get(item.day)
        if previous is not None and item.start - previous.start <= 120 * MINUTE:
            excluded.append(
                Exclusion(
                    item=item, reason="same_day_within_120m", detail=f"earlier item {previous.id}"
                )
            )
            continue
        earlier[item.day] = item
        events.append(item)
    _assert_partition(items, (i.id for i in events), excluded)
    return Selection(events=events, exclusions=excluded)


def _assert_partition(
    items: Sequence[Item], used: Iterable[int], excluded: Sequence[Exclusion]
) -> None:
    assert Counter(i.id for i in items) == Counter(used) + Counter(x.item.id for x in excluded)


def _time_label(clock: datetime) -> str:
    return clock.astimezone(NY).strftime("%H:%M")


def _clock_label(clock: datetime) -> str:
    return clock.astimezone(NY).isoformat(timespec="minutes")


def _minute_utc(clock: datetime) -> int:
    return int(clock.timestamp()) // 60


def _windows(manifest: dict[str, object]) -> tuple[Window, Window]:
    with (CONFIG_DIR / "holdouts.toml").open("rb") as stream:
        config = tomllib.load(stream)["spk1"]
    assert manifest["study"] == "SPK-1"
    assert manifest["windows"] == config
    assert manifest["span"] == [config["development"][0], FROZEN_FROM.isoformat()]
    assert config["validation"][1] < config["holdout"][0] == FROZEN_FROM.isoformat()
    dev_start, dev_end = map(date.fromisoformat, config["development"])
    val_start, val_end = map(date.fromisoformat, config["validation"])
    return (
        Window(name="development", start=dev_start, end=dev_end),
        Window(name="validation", start=val_start, end=val_end),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Price:
    """Internal close in contract points, available a minute after the UTC bar start."""

    session: date
    contract: Contract
    bar_minute: int
    close: float

    @property
    def available(self) -> datetime:
        """Return the UTC bar-end timestamp."""
        return datetime.fromtimestamp(60 * (self.bar_minute + 1), UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Index one session and dated contract into the market's close array."""

    starts: IntArray
    rows: IntArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Time-ordered UTC minute closes, with session and contract lookup tables."""

    root: str
    starts: IntArray
    closes: FloatArray
    front: dict[date, Contract]
    series: dict[SessionContract, Bars]
    mark_days: tuple[date, ...]
    ticks: dict[SessionContract, float]

    def at(
        self, day: date, contract: Contract, clock: datetime, max_minutes: int = 5
    ) -> Price | None:
        """Look strictly before clock, including bars exactly max_minutes old in this session."""
        bars = self.series.get((day, contract))
        if bars is None:
            return None
        now = _minute_utc(clock)
        idx = int(np.searchsorted(bars.starts, now, side="left")) - 1
        if idx < 0 or int(bars.starts[idx]) < now - max_minutes:
            return None
        return Price(
            session=day,
            contract=contract,
            bar_minute=int(bars.starts[idx]),
            close=float(self.closes[bars.rows[idx]]),
        )

    def previous_mark(self, day: date, contract: Contract) -> Price | None:
        """Get the last C1 mark before day, using the event's contract at a roll."""
        idx = bisect_left(self.mark_days, day)
        for prior in reversed(self.mark_days[:idx]):
            mark = self.at(prior, contract, _et_clock(prior, MARK_MINUTE), 60)
            if mark is not None:
                return mark
        return None

    def corrupt_after(self, cutoff: datetime) -> tuple[Market, int]:
        """Change every close available strictly after cutoff, preserving the clock and IDs."""
        first = int(np.searchsorted(self.starts, _minute_utc(cutoff), side="left"))
        corrupted = self.closes.copy()
        corrupted[first:] = 3.7 * corrupted[first:] + 17.0
        return replace(self, closes=corrupted), len(corrupted) - first


def _dated_ticks(
    root: str, series: Mapping[SessionContract, Bars], definitions: pd.DataFrame
) -> dict[SessionContract, float]:
    # Use the definition as dated by activation/expiration and observation span. Bare IDs and
    # symbols are reusable.  Prices and min_price_increment both use contract points here.
    instrument = definitions.loc[definitions["root"].eq(root)]
    candidates: defaultdict[Contract, list[tuple[date, date, float]]] = defaultdict(list)
    for row in instrument.itertuples(index=False):
        dates = [
            stamp.date()
            for stamp in (row.activation, row.expiration, row.first_seen, row.last_seen)
            if isinstance(stamp, pd.Timestamp)
        ]
        if len(dates) != 4:
            continue
        activation, expiration, first_seen, last_seen = dates
        candidates[int(str(row.instrument_id)), str(row.raw_symbol)].append(
            (
                max(activation, first_seen),
                min(expiration, last_seen),
                float(str(row.min_price_increment)),
            )
        )
    out: dict[SessionContract, float] = {}
    for day, contract in series:
        valid = {tick for first, last, tick in candidates[contract] if first <= day <= last}
        if len(valid) != 1 or not all(math.isfinite(t) and t > 0 for t in valid):
            msg = f"no unique positive dated tick for {root}, {contract}, {day}"
            raise ValueError(msg)
        out[day, contract] = valid.pop()
    return out


def _fronts(root: str, rolls: pd.DataFrame) -> dict[date, Contract]:
    rows = rolls.loc[rolls["root"].eq(root)].dropna(subset=["front_id", "front_symbol"])
    front: dict[date, Contract] = {}
    for row in rows.itertuples(index=False):
        assert isinstance(row.session_date, pd.Timestamp)
        day = row.session_date.date()
        assert day not in front
        front[day] = (int(float(str(row.front_id))), str(row.front_symbol))
    return front


def _index_market(root: str, frame: pd.DataFrame, front: dict[date, Contract]) -> Market:
    starts = pd.DatetimeIndex(frame["ts"])
    assert str(starts.tz) == "UTC"
    assert starts.is_monotonic_increasing
    assert len(starts) > 0
    assert starts[-1] < pd.Timestamp(FROZEN_FROM, tz=UTC)
    start_seconds = starts.as_unit("s").asi8
    assert (start_seconds % 60 == 0).all()
    start_minutes = start_seconds // 60
    closes = frame["close"].to_numpy(dtype=np.float64)
    assert np.isfinite(closes).all()
    assert (closes > 0).all()
    groups = frame.groupby(["session_date", "instrument_id", "symbol"], sort=False).indices
    series: dict[SessionContract, Bars] = {}
    for key, indices in groups.items():
        assert isinstance(key, tuple)
        session, iid, symbol = key
        assert isinstance(session, date)
        assert session < FROZEN_FROM
        rows = np.asarray(indices, dtype=np.int64)
        contract = (int(iid), str(symbol))
        in_front = frame["is_front"].iloc[rows].to_numpy(dtype=bool)
        assert np.all(in_front == (front.get(session) == contract))
        local_starts = start_minutes[rows]
        assert np.all(np.diff(local_starts) > 0)
        series[session, contract] = Bars(starts=local_starts, rows=rows)
    market = Market(
        root=root,
        starts=start_minutes,
        closes=closes,
        front=front,
        series=series,
        mark_days=(),
        ticks={},
    )
    days = tuple(
        day
        for day, contract in sorted(front.items())
        if market.at(day, contract, _et_clock(day, MARK_MINUTE), 60) is not None
    )
    return replace(market, mark_days=days)


def _load_markets(manifest: Mapping[str, object]) -> dict[str, Market]:
    rolls, definitions = spk1.rolls(), spk1.instruments()
    counts = manifest["counts"]
    assert isinstance(counts, dict)
    out: dict[str, Market] = {}
    for root in ("ZF", "ZN"):
        bars = spk1.bars_1m(root)
        assert len(bars) == counts[f"bars_1m/{root}"]
        market = _index_market(root, bars, _fronts(root, rolls))
        out[root] = replace(market, ticks=_dated_ticks(root, market.series, definitions))
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """Frozen variant. None for signal_minutes denotes prior-mark entry with long direction."""

    candidate: str
    root: str
    signal_minutes: int | None
    exit_minutes: int
    scaled: bool = False


H1 = Rule(candidate="SPK-1/H1/base", root="ZF", signal_minutes=15, exit_minutes=120)
H2 = Rule(candidate="SPK-1/H2/base", root="ZN", signal_minutes=None, exit_minutes=30)
SECONDARY = (
    replace(H1, candidate="SPK-1/S1/zn", root="ZN"),
    replace(H1, candidate="SPK-1/S2/policy-titles"),
    replace(H1, candidate="SPK-1/S3/testimony-210", exit_minutes=210),
    Rule(candidate="SPK-1/S4/board-members", root="ZN", signal_minutes=30, exit_minutes=90),
    replace(H1, candidate="SPK-1/S5/scaled", scaled=True),
    replace(H2, candidate="SPK-1/S6/pre-drift", exit_minutes=0),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """The as-of return in price bp and availability of its final input."""

    move_pbps: float
    last: Price


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One price-complete event, including zero-position signals, in yield bp per base unit."""

    item: Item
    entry_clock: datetime
    exit_clock: datetime
    entry: Price
    exit: Price
    position: float
    signal: Signal | None
    hold_bp: float
    gross_bp: float
    net_bp: float
    stress_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """The retained events and all exclusions from one variant and sample."""

    rule: Rule
    window: Window
    trades: list[Trade]
    exclusions: list[Exclusion]


def _price_move_pbps(entry: Price, exit_: Price) -> float:
    assert entry.contract == exit_.contract
    assert entry.bar_minute <= exit_.bar_minute
    return 1e4 * (exit_.close - entry.close) / entry.close


def _signal(market: Market, item: Item, minutes: int) -> Signal | None:
    contract = market.front.get(item.day)
    if contract is None:
        return None
    anchor = market.at(item.day, contract, item.start)
    last = market.at(item.day, contract, item.start + minutes * MINUTE)
    if anchor is None or last is None:
        return None
    return Signal(move_pbps=_price_move_pbps(anchor, last), last=last)


def _event_order(clock: datetime, start: datetime) -> bool:
    return start <= clock <= start + 30 * MINUTE


def _result(
    market: Market,
    item: Item,
    *,
    entry_clock: datetime,
    exit_clock: datetime,
    entry: Price,
    exit_: Price,
    signal: Signal | None,
    position: float,
    cost: DeskCost,
) -> Trade:
    assert entry.available <= entry_clock < exit_clock
    assert exit_.available <= exit_clock
    hold_bp = _price_move_pbps(entry, exit_) / DURATION[market.root]
    gross_bp = position * hold_bp
    event_entry = _event_order(entry_clock, item.start)
    # S6's specified P(S) exit is on the pre-release bar and gets the normal order cost.
    event_exit = exit_clock != item.start and _event_order(exit_clock, item.start)
    net_bp = gross_bp - abs(position) * (2 + 3 * (event_entry + event_exit)) * cost.order_cost_bp(
        DECISION_K
    )
    entry_tick = market.ticks[(entry.session, entry.contract)]
    exit_tick = market.ticks[(exit_.session, exit_.contract)]
    stress_points = (
        (0.5 + event_entry) * entry_tick
        + (0.5 + event_exit) * exit_tick
        + 2.50 / spec(market.root).point_usd
    )
    stress_bp = gross_bp - abs(position) * 1e4 * stress_points / entry.close / DURATION[market.root]
    return Trade(
        item=item,
        entry_clock=entry_clock,
        exit_clock=exit_clock,
        entry=entry,
        exit=exit_,
        position=position,
        signal=signal,
        hold_bp=hold_bp,
        gross_bp=gross_bp,
        net_bp=net_bp,
        stress_bp=stress_bp,
    )


def _trade(
    rule: Rule,
    market: Market,
    item: Item,
    cost: DeskCost,
    scale_pbps: float | None = None,
) -> Trade | Exclusion:
    contract = market.front.get(item.day)
    if contract is None:
        return Exclusion(item=item, reason="missing_front_contract")
    signal = None
    position = 1.0
    if rule.signal_minutes is None:
        entry = market.previous_mark(item.day, contract)
        if entry is None:
            return Exclusion(item=item, reason="missing_prior_same_contract_mark")
        entry_clock = _et_clock(entry.session, MARK_MINUTE)
    else:
        decision = item.start + rule.signal_minutes * MINUTE
        signal = _signal(market, item, rule.signal_minutes)
        if signal is None:
            return Exclusion(item=item, reason="missing_signal_price")
        assert signal.last.available <= decision
        entry_clock = decision + MINUTE
        entry = market.at(item.day, contract, entry_clock)
        if entry is None or entry.available < entry_clock:
            return Exclusion(item=item, reason="missing_latency_bar")
        if rule.scaled:
            assert scale_pbps is not None
            position = max(-2.0, min(2.0, signal.move_pbps / scale_pbps)) / 2.0
        else:
            position = float(np.sign(signal.move_pbps))
    exit_clock = item.start + rule.exit_minutes * MINUTE
    exit_ = market.at(item.day, contract, exit_clock)
    if exit_ is None:
        return Exclusion(item=item, reason="missing_exit_price")
    return _result(
        market,
        item,
        entry_clock=entry_clock,
        exit_clock=exit_clock,
        entry=entry,
        exit_=exit_,
        signal=signal,
        position=position,
        cost=cost,
    )


def _scales(items: Sequence[Item], market: Market) -> dict[int, float]:
    history: deque[float] = deque(maxlen=24)
    scales: dict[int, float] = {}
    assert all(a.start < b.start for a, b in pairwise(items))
    for item in items:
        if len(history) == history.maxlen:
            scales[item.id] = float(np.median(history))
        signal = _signal(market, item, 15)
        if signal is not None:
            history.append(abs(signal.move_pbps))
    return scales


def _evaluate(
    rule: Rule,
    window: Window,
    items: list[Item],
    selection: Selection,
    *,
    markets: Mapping[str, Market],
    costs: Mapping[str, DeskCost],
    scales: Mapping[int, float],
) -> Replay:
    trades: list[Trade] = []
    exclusions = selection.exclusions.copy()
    for item in selection.events:
        scale = scales.get(item.id)
        if rule.scaled and (scale is None or scale == 0):
            reason = "scaled_burn_in" if scale is None else "zero_trailing_scale"
            exclusions.append(Exclusion(item=item, reason=reason))
            continue
        outcome = _trade(rule, markets[rule.root], item, costs[rule.root], scale)
        if isinstance(outcome, Exclusion):
            exclusions.append(outcome)
        else:
            trades.append(outcome)
    _assert_partition(items, (trade.item.id for trade in trades), exclusions)
    return Replay(rule=rule, window=window, trades=trades, exclusions=exclusions)


def _secondary_selection(index: int, primary: Selection, other: Selection) -> Selection:
    if index == 4:
        return other
    if index == 2:
        keep = {i.id for i in primary.events if POLICY_TITLE.search(i.title)}
        reason = "non_policy_title"
    elif index == 3:
        keep = {
            i.id for i in primary.events if i.kind == "testimony" and _minute_et(i.start) <= 795
        }
        reason = "not_testimony_by_1315"
    else:
        return primary
    return Selection(
        events=[i for i in primary.events if i.id in keep],
        exclusions=[
            *primary.exclusions,
            *(Exclusion(item=i, reason=reason) for i in primary.events if i.id not in keep),
        ],
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Observation:
    """One chronological event value in yield bp, flagged for the trade denominator."""

    item: Item
    bp: float
    traded: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class MeanTest:
    """Bartlett Newey-West standard error in yield bp and null test of the event mean."""

    lag: int
    se_bp: float | None
    t: float | None


def _mean_bp(values: FloatArray) -> float | None:
    return float(values.mean()) if len(values) else None


def _hac(values_bp: FloatArray) -> MeanTest:
    n = len(values_bp)
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    if n < 3 or np.ptp(values_bp) == 0:
        return MeanTest(lag=lag, se_bp=None, t=None)
    residual = values_bp - values_bp.mean()
    long_run = float(residual @ residual) / n
    long_run += 2 * sum(
        (1 - k / (lag + 1)) * float(residual[k:] @ residual[:-k]) / n
        for k in range(1, min(lag, n - 1) + 1)
    )
    se = math.sqrt(long_run / n) if long_run > 0 else None
    return MeanTest(lag=lag, se_bp=se, t=float(values_bp.mean()) / se if se is not None else None)


def _obs(trades: Iterable[Trade], basis: str) -> list[Observation]:
    return [
        Observation(item=t.item, bp=float(getattr(t, f"{basis}_bp")), traded=t.position != 0)
        for t in trades
    ]


def _values(observations: Iterable[Observation]) -> FloatArray:
    return np.asarray([o.bp for o in observations], dtype=np.float64)


def _sharpe(values: FloatArray) -> float | None:
    if len(values) < 2 or np.ptp(values) == 0:
        return None
    return float(values.mean() / values.std(ddof=1))


def _stats(rows: Sequence[Observation], years: float) -> dict[str, object]:
    values = _values(rows)
    traded = _values(row for row in rows if row.traded)
    mean, sharpe, nw = _mean_bp(values), _sharpe(values), _hac(values)
    ci = None
    if mean is not None and nw.se_bp is not None:
        margin = 1.959963984540054 * nw.se_bp
        ci = [mean - margin, mean + margin]
    return {
        "n_events": len(values),
        "n_traded_events": len(traded),
        "mean_bp_per_event": mean,
        "mean_bp_per_trade": _mean_bp(traded),
        "mean_usd_per_event": mean * UNIT_DV01_USD if mean is not None else None,
        "mean_usd_per_trade": float(traded.mean()) * UNIT_DV01_USD if len(traded) else None,
        "sd_bp_per_event": float(values.std(ddof=1)) if len(values) >= 2 else None,
        "nw_lag": nw.lag,
        "nw_t": nw.t,
        "nw_se_bp": nw.se_bp,
        "nw_ci95_bp": ci,
        "one_sided_p": float(norm.sf(nw.t)) if nw.t is not None else None,
        "annualized_sharpe": sharpe * math.sqrt(len(rows) / years) if sharpe is not None else None,
        "hit_rate_per_event": float((values > 0).mean()) if len(values) else None,
        "hit_rate_per_trade": float((traded > 0).mean()) if len(traded) else None,
    }


def _item_data(item: Item) -> dict[str, object]:
    return {
        "item_id": item.id,
        "date": item.day.isoformat(),
        "time_et": _time_label(item.clock) if item.clock is not None else None,
        "role": item.role,
        "chair": item.chair,
        "kind": item.kind,
        "time_source": item.source,
    }


def _concentration(rows: Sequence[Observation]) -> dict[str, object]:
    if not rows:
        return {"best": None, "worst": None, "leave_one_year_out_nw_t_range": None}
    values = _values(rows)
    years = sorted({r.item.day.year for r in rows})
    without_year = {
        year: _hac(_values(r for r in rows if r.item.day.year != year)).t for year in years
    }
    defined = [v for v in without_year.values() if v is not None]
    extremes = {"best": int(values.argmax()), "worst": int(values.argmin())}
    return {
        **{
            name: {
                **_item_data(rows[i].item),
                "bp": rows[i].bp,
                "mean_without_bp": _mean_bp(np.delete(values, i)),
            }
            for name, i in extremes.items()
        },
        "leave_one_year_out_nw_t_range": [min(defined), max(defined)] if defined else None,
        "without_year_nw_t": without_year,
    }


def _years_in_group(window: Window, field: str, name: str) -> float:
    if field == "year":
        start, end = date(int(name), 1, 1), date(int(name), 12, 31)
    elif field == "chair":
        start, end = {
            "Bernanke": (date.min, date(2014, 1, 31)),
            "Yellen": (date(2014, 2, 1), date(2018, 2, 3)),
            "Powell": (date(2018, 2, 4), date.max),
        }[name]
    else:
        return window.years
    return ((min(window.end, end) - max(window.start, start)).days + 1) / 365.2425


def _performance(
    rows: Sequence[Observation],
    window: Window,
    *,
    breakdown: bool = False,
) -> dict[str, object]:
    result = {**_stats(rows, window.years), "concentration": _concentration(rows)}
    if breakdown:
        for field in ("year", "chair", "kind", "time_source"):
            groups: defaultdict[str, list[Observation]] = defaultdict(list)
            for row in rows:
                item = row.item
                label = (
                    str(item.day.year)
                    if field == "year"
                    else getattr(item, "source" if field == "time_source" else field)
                )
                groups[label].append(row)
            result[f"by_{field}"] = {
                name: _stats(group, _years_in_group(window, field, name))
                for name, group in sorted(groups.items())
            }
    return result


def _trade_data(trade: Trade) -> dict[str, object]:
    return {
        **_item_data(trade.item),
        "entry_et": _clock_label(trade.entry_clock),
        "exit_et": _clock_label(trade.exit_clock),
        "entry_bar_end_et": _clock_label(trade.entry.available),
        "exit_bar_end_et": _clock_label(trade.exit.available),
        "direction": "long" if trade.position > 0 else "short" if trade.position < 0 else "flat",
        "position": trade.position,
        "signal_pbps": trade.signal.move_pbps if trade.signal is not None else None,
        "hold_bp": trade.hold_bp,
        "gross_bp": trade.gross_bp,
        "net_bp": trade.net_bp,
        "stress_bp": trade.stress_bp,
    }


def _exclusion_data(row: Exclusion) -> dict[str, object]:
    return {**_item_data(row.item), "reason": row.reason, "detail": row.detail}


def _exclusion_table(rows: Sequence[Exclusion]) -> list[dict[str, object]]:
    return [
        {
            "item_id": row.item.id,
            "reason": row.reason,
            **({"detail": row.detail} if row.detail else {}),
        }
        for row in sorted(rows, key=lambda e: e.item.id)
    ]


def _replay_data(replay: Replay) -> dict[str, object]:
    trades, window = replay.trades, replay.window
    full = sum(trade.position != 0 for trade in trades)
    metrics = {
        basis: _performance(_obs(trades, basis), window, breakdown=True)
        for basis in ("gross", "net", "stress")
    }
    return {
        "candidate_id": replay.rule.candidate,
        "items": len(trades) + len(replay.exclusions),
        "events": len(trades),
        "trades": full,
        "flat_events": [
            {**_item_data(t.item), "reason": "flat_signal"} for t in trades if not t.position
        ],
        "exclusions_by_reason": dict(sorted(Counter(e.reason for e in replay.exclusions).items())),
        "event_table": [_trade_data(t) for t in trades],
        **metrics,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Matches:
    """Paired speech/control returns plus the disposition of each candidate control clock."""

    controls: list[Observation]
    differences: list[Observation]
    pairs: list[dict[str, object]]
    reasons: Counter[str]
    matched_dates: Counter[date]


def _control_reason(day: date, window: Window, calendar: Calendar, item_days: set[date]) -> str:
    for condition, reason in (
        (not window.contains(day), "outside_sample"),
        (day not in calendar.sessions, "not_cme_session"),
        (day in item_days, "board_item"),
        (day in calendar.blackout, "fomc_blackout"),
        (day in calendar.statements, "fomc_statement_day"),
        (day in calendar.minutes, "fomc_minutes_day"),
    ):
        if condition:
            return reason
    return ""


def _benchmark(
    replay: Replay,
    calendar: Calendar,
    item_days: set[date],
    market: Market,
    cost: DeskCost,
) -> Matches:
    out = Matches(controls=[], differences=[], pairs=[], reasons=Counter(), matched_dates=Counter())
    for speech in (t for t in replay.trades if t.position):
        options: list[dict[str, object]] = []
        controls: list[Trade] = []
        for offset in (-14, -7, 7, 14):
            day = speech.item.day + offset * DAY
            reason = _control_reason(day, replay.window, calendar, item_days)
            option: dict[str, object] = {"date": day.isoformat(), "offset_days": offset}
            if not reason:
                control = replace(
                    speech.item, day=day, clock=_et_clock(day, _minute_et(speech.item.start))
                )
                if calendar.signal_conflicts(control):
                    reason = "release_in_signal_window"
                else:
                    ret = _trade(replay.rule, market, control, cost)
                    if isinstance(ret, Trade):
                        controls.append(ret)
                        out.matched_dates[day] += 1
                        option.update(net_bp=ret.net_bp, position=ret.position)
                    else:
                        reason = ret.reason
            label = reason or "matched"
            option["status"] = label
            out.reasons[label] += 1
            options.append(option)
        assert len(options) == 4
        control_mean = float(np.mean([c.net_bp for c in controls])) if controls else None
        gap = speech.net_bp - control_mean if control_mean is not None else None
        if control_mean is not None and gap is not None:
            out.controls.append(Observation(item=speech.item, bp=control_mean, traded=True))
            out.differences.append(Observation(item=speech.item, bp=gap, traded=True))
        out.pairs.append(
            {
                **_item_data(speech.item),
                "speech_net_bp": speech.net_bp,
                "control_net_bp": control_mean,
                "difference_net_bp": gap,
                "controls": options,
            }
        )
    assert sum(out.reasons.values()) == 4 * len(out.pairs)
    return out


def _benchmark_data(matches: Matches, window: Window) -> dict[str, object]:
    return {
        "zero_bp": 0.0,
        "traded_speeches": len(matches.pairs),
        "matched_speeches": len(matches.controls),
        "unmatched_speeches": len(matches.pairs) - len(matches.controls),
        "control_disposition": dict(sorted(matches.reasons.items())),
        "distinct_control_dates": len(matches.matched_dates),
        "reused_control_dates": sum(n > 1 for n in matches.matched_dates.values()),
        "matched_days_net": _performance(matches.controls, window, breakdown=True),
        "speech_minus_matched_net": _performance(matches.differences, window, breakdown=True),
        "pairs": matches.pairs,
    }


def _impact(replay: Replay, markets: Mapping[str, Market]) -> dict[str, object]:
    table: dict[str, object] = {}
    for root, paper_mae, paper_sd in (("ZF", 3.34, None), ("ZN", 2.71, 3.8)):
        market = markets[root]
        values: list[float] = []
        misses: list[dict[str, object]] = []
        for trade in replay.trades:
            item = trade.item
            contract = market.front.get(item.day)
            start = item.start - 15 * MINUTE
            end = item.start + (195 if item.kind == "testimony" else 105) * MINUTE
            first = market.at(item.day, contract, start) if contract is not None else None
            last = market.at(item.day, contract, end) if contract is not None else None
            if first is None or last is None:
                misses.append({**_item_data(item), "reason": "missing_impact_endpoint"})
            else:
                values.append(-_price_move_pbps(first, last) / DURATION[root])
        table[root] = {
            "n_events": len(values),
            "missing": misses,
            "mean_yield_change_bp": _mean_bp(np.asarray(values, dtype=np.float64)),
            "sd_yield_change_bp": float(np.std(values, ddof=1)) if len(values) >= 2 else None,
            "mean_absolute_yield_change_bp": float(np.mean(np.abs(values))) if values else None,
            "paper_chair_mean_absolute_bp": paper_mae,
            "paper_chair_sd_bp": paper_sd,
        }
    return table


def _continuation_correlation(replay: Replay) -> dict[str, object]:
    x = np.array([t.signal.move_pbps for t in replay.trades if t.signal is not None])
    y = np.array([t.hold_bp for t in replay.trades if t.signal is not None])
    corr = float(np.corrcoef(x, y)[0, 1]) if len(x) >= 2 and np.ptp(x) and np.ptp(y) else None
    return {"n_events": len(x), "pearson_signal_vs_unsigned_hold": corr}


@dataclass(frozen=True, slots=True, kw_only=True)
class Listing:
    """Board calendar wall clock, category and title, without a publication timestamp."""

    minute: int
    kind: str
    title: str


def _board_calendar(frame: pd.DataFrame) -> dict[date, list[Listing]]:
    by_day: defaultdict[date, list[Listing]] = defaultdict(list)
    for row in frame.itertuples(index=False):
        day = date.fromisoformat(str(row.date))
        assert day < FROZEN_FROM
        by_day[day].append(
            Listing(
                minute=_minute_from_12h(str(row.time)), kind=str(row.type), title=str(row.title)
            )
        )
    return dict(by_day)


def _schedule(replay: Replay, listings: Mapping[date, list[Listing]]) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    date_matches = clock_matches = 0
    for trade in replay.trades:
        item = trade.item
        if item.day.year not in (2017, 2018):
            continue
        surname = re.compile(rf"\b{re.escape(item.chair)}\b", re.IGNORECASE)
        kind = "Testimony" if item.kind == "testimony" else "Speeches"
        candidates = [
            row.minute
            for row in listings.get(item.day, ())
            if row.kind == kind and surname.search(row.title)
        ]
        clock_match = _minute_et(item.start) in candidates
        date_matches += bool(candidates)
        clock_matches += clock_match
        rows.append(
            {
                **_item_data(item),
                "same_date": bool(candidates),
                "same_clock": clock_match,
                "listing_clocks_et": [f"{m // 60:02}:{m % 60:02}" for m in sorted(set(candidates))],
            }
        )
    return {
        "n_events_2017_2018": len(rows),
        "same_date": date_matches,
        "same_clock": clock_matches,
        "same_clock_share": clock_matches / len(rows) if rows else None,
        "events": rows,
    }


def _hold_releases(trade: Trade, calendar: Calendar) -> list[Release]:
    start = trade.item.start
    lo, hi = start - 5 * MINUTE, start + 16 * MINUTE
    day = trade.entry_clock.astimezone(NY).date()
    days = [day + offset * DAY for offset in range((trade.item.day - day).days + 1)]
    return sorted(
        (
            release
            for d in days
            for release in (*calendar.releases.get(d, ()), *calendar.other_auctions.get(d, ()))
            if trade.entry_clock <= release.clock < trade.exit_clock
            and not lo <= release.clock <= hi
        ),
        key=lambda r: (r.clock, r.label),
    )


def _holding_diagnostic(replay: Replay, calendar: Calendar) -> dict[str, object]:
    with_releases: list[Trade] = []
    without_releases: list[Trade] = []
    flags: list[dict[str, object]] = []
    for trade in replay.trades:
        releases = _hold_releases(trade, calendar)
        if releases:
            with_releases.append(trade)
            flags.append(
                {
                    **_item_data(trade.item),
                    "releases": [
                        {"clock_et": _clock_label(r.clock), "type": r.label} for r in releases
                    ],
                }
            )
        else:
            without_releases.append(trade)
    return {
        "with_release": _performance(_obs(with_releases, "net"), replay.window, breakdown=True),
        "without_release": _performance(
            _obs(without_releases, "net"), replay.window, breakdown=True
        ),
        "flagged_events": flags,
    }


def _overnight(replay: Replay, market: Market) -> dict[str, object]:
    overnight: list[Observation] = []
    morning: list[Observation] = []
    early_exits: list[Trade] = []
    omitted: list[dict[str, object]] = []
    for trade in replay.trades:
        item = trade.item
        split = _et_clock(item.day, 9 * 60)
        if trade.exit_clock < split:
            early_exits.append(trade)
            omitted.append({**_item_data(item), "reason": "exit_before_0900"})
            continue
        mid = market.at(item.day, trade.entry.contract, split, 1)
        if mid is None:
            omitted.append({**_item_data(item), "reason": "missing_0859_bar"})
            continue
        assert mid.bar_minute <= trade.exit.bar_minute
        first_bp = _price_move_pbps(trade.entry, mid) / DURATION[market.root]
        rest_bp = 1e4 * (trade.exit.close - mid.close) / trade.entry.close / DURATION[market.root]
        assert math.isclose(first_bp + rest_bp, trade.gross_bp, abs_tol=1e-12)
        overnight.append(Observation(item=item, bp=first_bp, traded=True))
        morning.append(Observation(item=item, bp=rest_bp, traded=True))
    return {
        "15_to_09_gross": _performance(overnight, replay.window, breakdown=True),
        "09_to_exit_gross": _performance(morning, replay.window, breakdown=True),
        "exit_before_0900_gross": _performance(
            _obs(early_exits, "gross"), replay.window, breakdown=True
        ),
        "omitted": omitted,
    }


def _roll_and_clocks(replay: Replay, market: Market) -> dict[str, object]:
    prior_entries = [trade for trade in replay.trades if trade.entry.session < trade.item.day]
    return {
        "entry_front_on_different_session": len(prior_entries),
        "priced_in_event_contract_when_previous_front_differs": sum(
            market.front[t.entry.session] != t.entry.contract for t in prior_entries
        ),
        "prior_marks_fallback_1400_1458": sum(
            t.entry.available < t.entry_clock for t in prior_entries
        ),
        "prior_mark_skipped_previous_cme_session_with_mark": sum(
            t.entry.session != market.mark_days[bisect_left(market.mark_days, t.item.day) - 1]
            for t in prior_entries
        ),
        "exit_using_earlier_close": sum(t.exit.available < t.exit_clock for t in replay.trades),
        "signal_using_earlier_close": sum(
            t.signal is not None
            and replay.rule.signal_minutes is not None
            and t.signal.last.available < t.item.start + replay.rule.signal_minutes * MINUTE
            for t in replay.trades
        ),
        "returns_crossing_contracts": sum(
            t.entry.contract != t.exit.contract for t in replay.trades
        ),
        "overlapping_holds": sum(b.entry_clock < a.exit_clock for a, b in pairwise(replay.trades)),
    }


def _data_coverage(
    frame: pd.DataFrame, listings: Mapping[date, list[Listing]]
) -> dict[str, object]:
    return {
        "items": len(frame),
        "cover_timed": int(frame["time_source"].eq("pdf").sum()),
        "feed_only": int(frame["time_source"].eq("feed").sum()),
        "cover_feed_disagreements": int(frame["time_flag"].eq("pdf_differs_from_feed").sum()),
        "prerecorded": int(frame["prerecorded"].sum()),
        "board_calendar_rows": sum(len(positions) for positions in listings.values()),
        "board_calendar_dates": [min(listings).isoformat(), max(listings).isoformat()],
        "calendar_discussions_or_panels": sum(
            re.search(r"\b(?:discussion|panel)\b", row.title, re.IGNORECASE) is not None
            for positions in listings.values()
            for row in positions
        ),
    }


def _p_value(rows: Sequence[Observation]) -> float | None:
    statistic = _hac(_values(rows)).t
    return float(norm.sf(statistic)) if statistic is not None else None


def _holm(rows: Sequence[list[Observation]]) -> list[float | None]:
    raw = [_p_value(group) for group in rows]
    adjusted = multipletests([p if p is not None else 1.0 for p in raw], method="holm")[1]
    return [
        float(p) if original is not None else None
        for p, original in zip(adjusted, raw, strict=True)
    ]


class DsrNull(TypedDict):
    """The selection hurdle in per-event Sharpe units, fitted on development trials."""

    development_trials: int
    finite_trial_sharpes: int
    cross_trial_event_sharpe_sd: float
    null_event_sharpe: float


def _dsr_null(replays: Sequence[Replay]) -> DsrNull:
    # Use development trial dispersion, including all eight hypotheses and excluding diagnostics.
    trial_sharpes = [_sharpe(_values(_obs(replay.trades, "net"))) for replay in replays]
    finite = [sr for sr in trial_sharpes if sr is not None]
    n = len(replays)
    assert len(finite) >= 2
    std = float(np.std(finite, ddof=1))
    euler = np.euler_gamma
    sr0 = std * (
        (1 - euler) * float(norm.ppf(1 - 1 / n)) + euler * float(norm.ppf(1 - 1 / (n * math.e)))
    )
    return {
        "development_trials": n,
        "finite_trial_sharpes": len(finite),
        "cross_trial_event_sharpe_sd": std,
        "null_event_sharpe": float(sr0),
    }


def _dsr(rows: Sequence[Observation], sr0: float) -> float | None:
    values = _values(rows)
    sr = _sharpe(values)
    if sr is None or len(values) < 4:
        return None
    variance = (
        1 - float(skew(values)) * sr + (float(kurtosis(values, fisher=False)) - 1) * sr**2 / 4
    )
    return (
        float(norm.cdf((sr - sr0) * math.sqrt((len(values) - 1) / variance)))
        if variance > 0
        else None
    )


def _gates(dev: Replay, val: Replay, benchmark: Matches, holm: float | None) -> dict[str, object]:
    net_dev, net_val = (_values(_obs(r.trades, "net")) for r in (dev, val))
    mean_dev, mean_val, t = _mean_bp(net_dev), _mean_bp(net_val), _hac(net_dev).t
    paired = _mean_bp(_values(benchmark.differences))
    leave_best = _mean_bp(np.delete(net_dev, int(net_dev.argmax()))) if len(net_dev) else None
    dev_pass = mean_dev is not None and mean_dev > 0 and t is not None and t >= 1.5
    val_pass = mean_val is not None and mean_val > 0
    base_pass = dev_pass and val_pass
    has_positive_dev = mean_dev is not None and mean_dev > 0
    return {
        "verdict": "watch" if base_pass else "rejected",
        "1_development": {
            "status": "pass" if dev_pass else "reject",
            "mean_net_bp": mean_dev,
            "nw_t": t,
            "holm_one_sided_p": holm,
            "holm_at_most_watch": holm is None or holm > 0.067,
        },
        "2_validation": {"status": "pass" if val_pass else "reject", "mean_net_bp": mean_val},
        "3_benchmark": {
            "status": ("pass" if paired is not None and paired > 0 else "at_most_watch")
            if base_pass
            else "not_applicable",
            "paired_mean_net_bp": paired,
        },
        "4_concentration": {
            "status": ("pass" if leave_best is not None and leave_best > 0 else "at_most_watch")
            if has_positive_dev
            else "not_applicable",
            "leave_best_out_mean_net_bp": leave_best,
        },
        "5_l1_to_l2": {
            "status": "replication_required" if base_pass else "not_eligible",
            "holdout_run": False,
        },
    }


def _shift_audit(
    items: Sequence[Item], window: Window, calendar: Calendar, *, other: bool
) -> dict[str, object]:
    original = _select(items, calendar, other=other)
    shifted: list[Item] = []
    for item in items:
        if item.clock is None:
            shifted.append(item)
        else:
            clock = item.clock + 60 * MINUTE
            day = clock.astimezone(NY).date()
            shifted.append(replace(item, day=day, clock=clock, blackout=day in calendar.blackout))
    after = _select(shifted, calendar, other=other)
    before_ids, after_ids = (
        {i.id for i in selection.events if window.contains(i.day)}
        for selection in (original, after)
    )
    dropped, added = before_ids - after_ids, after_ids - before_ids
    removed = [e for e in after.exclusions if e.item.id in dropped] + [
        Exclusion(item=i, reason="outside_study_window") for i in after.events if i.id in dropped
    ]
    included = [e for e in original.exclusions if e.item.id in added] + [
        Exclusion(item=i, reason="outside_study_window") for i in original.events if i.id in added
    ]
    allowed = {
        "outside_clock",
        "release_in_signal_window",
        "same_day_within_120m",
        "within_120m_of_chair",
        "not_cme_session",
        "fomc_blackout",
        "outside_study_window",
    }
    assert {e.item.id for e in removed} == dropped
    assert {e.item.id for e in included} == added
    assert all(e.reason in allowed for e in (*removed, *included))
    return {
        "items": len(items),
        "timed_items_shifted": sum(i.clock is not None for i in items),
        "before_events": len(before_ids),
        "after_events": len(after_ids),
        "added": [_exclusion_data(e) for e in included],
        "removed": [_exclusion_data(e) for e in removed],
        "unexpected_membership_changes": 0,
    }


def _replay_audit(
    replay: Replay,
    market: Market,
    cost: DeskCost,
    calendar_chairs: Sequence[Item],
) -> dict[str, int]:
    after_exit = after_signal = signal_events = 0
    for trade in replay.trades:
        altered, count = market.corrupt_after(trade.exit.available)
        after_exit += count
        scale = _scales(calendar_chairs, altered).get(trade.item.id) if replay.rule.scaled else None
        candidate = _trade(replay.rule, altered, trade.item, cost, scale)
        assert candidate == trade, f"future exit cutoff changed item {trade.item.id}"
    if replay.rule == H1:
        base_scales = _scales(calendar_chairs, market)
        for item in calendar_chairs:
            signal = _signal(market, item, 15)
            if signal is not None:
                altered, count = market.corrupt_after(signal.last.available)
                after_signal += count
                signal_events += 1
                assert _signal(altered, item, 15) == signal, f"future changed H1 signal {item.id}"
                assert _scales(calendar_chairs, altered).get(item.id) == base_scales.get(item.id)
    return {
        "after_exit_event_replays": len(replay.trades),
        "post_exit_closes_corrupted": after_exit,
        "h1_signal_replays": signal_events,
        "post_signal_closes_corrupted": after_signal,
    }


def _toy_market() -> tuple[Market, Item, Market]:
    # Synthetic roll plus a half session without a C1 mark. Dates straddle the DST change.
    prior, skipped, day = date(2016, 11, 4), date(2016, 11, 7), date(2016, 11, 8)
    old, new = (1, "old"), (2, "new")
    wall = [
        (prior, 898, old, 130.0),
        (prior, 898, new, 98.0),
        (skipped, 720, old, 131.0),
        (day, 535, new, 99.0),
        (day, 539, new, 100.0),
        (day, 540, new, 100.2),
        (day, 554, new, 101.0),
        (day, 555, new, 102.0),
        (day, 556, new, 105.0),
        (day, 569, new, 103.0),
        (day, 659, new, 104.0),
        (day, 660, new, 200.0),
    ]
    front = {prior: old, skipped: old, day: new}
    frame = pd.DataFrame(
        {
            "session_date": [d for d, _, _, _ in wall],
            "ts": pd.to_datetime([_et_clock(d, m) for d, m, _, _ in wall], utc=True),
            "instrument_id": [contract[0] for _, _, contract, _ in wall],
            "symbol": [contract[1] for _, _, contract, _ in wall],
            "close": [close for _, _, _, close in wall],
            "is_front": [contract == front[d] for d, _, contract, _ in wall],
        }
    )
    market = _index_market("ZF", frame, front)
    market = replace(market, ticks=dict.fromkeys(market.series, 1 / 128))
    item = Item(
        id=1,
        day=day,
        clock=_et_clock(day, 540),
        source="pdf",
        flag="agree",
        role="Chair",
        kind="speech",
        title="Monetary Policy",
        prerecorded=False,
        blackout=False,
    )
    return market, item, replace(market, root="ZN")


def _signal_fixture(frame: pd.DataFrame, item: Item) -> pd.Series:
    # Replay the actual price lookup at each decision clock against bar-end availability.
    clocks = pd.DatetimeIndex(frame.index)
    market = _index_market(
        "ZF",
        frame.assign(
            ts=clocks - MINUTE, session_date=item.day, instrument_id=1, symbol="toy", is_front=True
        ),
        {item.day: (1, "toy")},
    )
    signals = [
        _signal(market, replace(item, clock=clock.to_pydatetime() - 15 * MINUTE), 15)
        for clock in clocks
    ]
    return pd.Series(
        [signal.move_pbps if signal is not None else np.nan for signal in signals],
        index=clocks,
        name="signal_pbps",
    )


def _known_answers() -> None:
    market, item, zn = _toy_market()
    cost = DeskCost(
        name="synthetic fixture", c1_bp=0.1, c2_bp_per_k=0.0, dv01_min_k=1, dv01_max_k=4
    )
    trade = _trade(H1, market, item, cost)
    overnight = _trade(H2, zn, item, cost)
    prerelease = _trade(SECONDARY[5], zn, item, cost)
    assert isinstance(trade, Trade)
    assert isinstance(overnight, Trade)
    assert isinstance(prerelease, Trade)
    assert trade.signal is not None
    assert trade.signal.move_pbps == 100.0
    assert trade.position == 1
    assert trade.entry.close == 102
    assert trade.exit.close == 104
    assert overnight.entry.close == 98
    assert overnight.exit.close == 103
    assert overnight.entry.available == datetime(2016, 11, 4, 18, 59, tzinfo=UTC)
    assert math.isclose(trade.gross_bp, 1e4 * 2 / 102 / 4.1)
    assert math.isclose(trade.gross_bp - trade.net_bp, 0.5)
    assert math.isclose(overnight.gross_bp - overnight.net_bp, 0.5)
    assert math.isclose(prerelease.gross_bp - prerelease.net_bp, 0.2)
    assert math.isclose(trade.gross_bp - trade.stress_bp, (2 / 128 + 0.0025) * 1e4 / 102 / 4.1)
    contract = trade.entry.contract
    assert market.at(item.day, contract, _et_clock(item.day, 665)) is not None
    assert market.at(item.day, contract, _et_clock(item.day, 666)) is None
    stale_entry = _trade(H1, market, replace(item, clock=item.start + 2 * MINUTE), cost)
    assert isinstance(stale_entry, Exclusion)
    assert stale_entry.reason == "missing_latency_bar"
    assert _event_order(item.start + 30 * MINUTE, item.start)
    assert not _event_order(item.start + 31 * MINUTE, item.start)
    hac = _hac(np.arange(4, dtype=np.float64))
    assert hac.se_bp is not None
    assert math.isclose(hac.se_bp, math.sqrt(17 / 48))
    clock = pd.date_range(item.start, periods=65, freq="min")
    fixture = pd.DataFrame({"close": np.arange(100.0, 165.0)}, index=clock)
    assert_causal(lambda frame: _signal_fixture(frame, item), fixture, cut_points=8)


def _study_window(
    window: Window,
    items: list[Item],
    calendar: Calendar,
    markets: Mapping[str, Market],
    costs: Mapping[str, DeskCost],
) -> tuple[list[Replay], Selection]:
    selected = _select(items, calendar)
    other = _select(items, calendar, other=True) if window.name == "development" else selected
    scales = _scales(selected.events, markets["ZF"]) if window.name == "development" else {}
    replays = [
        _evaluate(rule, window, items, selected, markets=markets, costs=costs, scales=scales)
        for rule in (H1, H2)
    ]
    if window.name == "development":
        replays.extend(
            _evaluate(
                rule,
                window,
                items,
                _secondary_selection(i, selected, other),
                markets=markets,
                costs=costs,
                scales=scales,
            )
            for i, rule in enumerate(SECONDARY, start=1)
        )
    return replays, selected


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """Study outputs ready to serialize after all validation assertions pass."""

    results: dict[str, object]
    trials: list[dict[str, object]]


def _trial(
    candidate: str,
    window: Window,
    rows: Sequence[Observation],
    code: str,
    note: str,
) -> dict[str, object]:
    values = _values(rows)
    t = _hac(values).t
    return {
        "candidate_id": candidate,
        "run_id": RUN_ID,
        "sample": window.name,
        "metric": "net_bp_per_event",
        "value": _mean_bp(values),
        "unit": "bp",
        "n_obs": len(rows),
        "cost_id": "desk-v1",
        "code": code,
        "status": "ok" if t is not None else "failed",
        "note": f"NW t = {t:.9g}. {note}" if t is not None else f"NW t undefined. {note}",
    }


def _summarize_window(
    replays: list[Replay],
    matches: Sequence[Matches],
    sr0: float,
) -> tuple[list[dict[str, object]], list[float | None]]:
    observations = [_obs(replay.trades, "net") for replay in replays]
    primary = _holm(observations[:2])
    secondary = _holm(observations[2:]) if len(replays) > 2 else []
    result = [
        {
            **_replay_data(replay),
            "holm_one_sided_p": p,
            "deflated_sharpe": _dsr(rows, sr0),
        }
        for replay, p, rows in zip(replays, primary + secondary, observations, strict=True)
    ]
    for primary_result, match, replay in zip(result[:2], matches, replays[:2], strict=True):
        primary_result["benchmark_b"] = _benchmark_data(match, replay.window)
    return result, primary


def _run(code: str) -> Study:
    _known_answers()
    manifest = spk1.manifest()
    dev, val = _windows(manifest)
    calendar = _load_calendar()
    frame = spk1.speeches()
    calendar_frame = spk1.board_calendar()
    assert len(frame) == manifest["counts"]["speeches/fed_board"]
    assert len(calendar_frame) == manifest["counts"]["speeches/board_calendar"]
    items, listings = _load_items(frame, calendar), _board_calendar(calendar_frame)
    samples = [[item for item in items if window.contains(item.day)] for window in (dev, val)]
    before_window = [
        Exclusion(item=i, reason="outside_study_window") for i in items if i.day < dev.start
    ]
    _assert_partition(items, (i.id for s in samples for i in s), before_window)
    markets = _load_markets(manifest)
    costs = load(spk1.study_dir() / "desk_cost.toml")
    windows = (dev, val)
    evaluated = [
        _study_window(w, s, calendar, markets, costs) for w, s in zip(windows, samples, strict=True)
    ]
    null = _dsr_null(evaluated[0][0])
    sr0 = null["null_event_sharpe"]
    item_days = {i.day for i in items}
    matches = [
        [
            _benchmark(r, calendar, item_days, markets[r.rule.root], costs[r.rule.root])
            for r in replays[:2]
        ]
        for replays, _ in evaluated
    ]
    summaries = [
        _summarize_window(replays, b, sr0)
        for (replays, _), b in zip(evaluated, matches, strict=True)
    ]
    return _assemble(
        code,
        windows,
        evaluated,
        matches,
        summaries=summaries,
        calendar=calendar,
        listings=listings,
        markets=markets,
        costs=costs,
        null=null,
        items=items,
        before_window=before_window,
        coverage=_data_coverage(frame, listings),
    )


def _assemble(
    code: str,
    windows: tuple[Window, Window],
    evaluated: list[tuple[list[Replay], Selection]],
    matches: list[list[Matches]],
    *,
    summaries: list[tuple[list[dict[str, object]], list[float | None]]],
    calendar: Calendar,
    listings: Mapping[date, list[Listing]],
    markets: Mapping[str, Market],
    costs: Mapping[str, DeskCost],
    null: DsrNull,
    items: Sequence[Item],
    before_window: Sequence[Exclusion],
    coverage: dict[str, object],
) -> Study:
    dev_replays, val_replays = evaluated[0][0], evaluated[1][0]
    all_replays = dev_replays + val_replays
    assert len({r.rule.candidate for r in all_replays}) == 8
    return Study(
        results={
            "study": "SPK-1",
            "run_id": RUN_ID,
            "code_sha256": code,
            "decision_unit_dv01_usd": UNIT_DV01_USD,
            "decision_cost_id": "desk-v1",
            "stress_cost_id": "tick-v1",
            "holdout_run": False,
            "windows": {w.name: [w.start.isoformat(), w.end.isoformat()] for w in windows},
            "n_variants_evaluated": len(dev_replays),
            "n_rule_window_replays": len(all_replays),
            "dsr": null,
            "data_coverage": coverage,
            "item_index": [{**_item_data(i), "time_flag": i.flag} for i in items],
            **{
                key: {w.name: summary[0][i] for w, summary in zip(windows, summaries, strict=True)}
                for i, key in enumerate(("H1", "H2"))
            },
            "secondary_development": summaries[0][0][2:],
            "kill_criteria": {
                key: _gates(dev_replays[i], val_replays[i], matches[0][i], summaries[0][1][i])
                for i, key in enumerate(("H1", "H2"))
            },
            "diagnostics": {
                w.name: {
                    "i_impact": _impact(replays[0], markets),
                    "ii_continuation_correlation": _continuation_correlation(replays[0]),
                    "iii_calendar_availability": _schedule(replays[0], listings),
                    "iv_holding_releases": {
                        key: _holding_diagnostic(r, calendar)
                        for key, r in zip(("H1", "H2"), replays[:2], strict=True)
                    },
                    "v_overnight_split": _overnight(replays[1], markets["ZN"]),
                }
                for w, (replays, _) in zip(windows, evaluated, strict=True)
            },
            "exclusion_table": {
                "extract_rows_before_development": _exclusion_table(before_window),
                **{
                    w.name: {r.rule.candidate: _exclusion_table(r.exclusions) for r in replays}
                    for w, (replays, _) in zip(windows, evaluated, strict=True)
                },
            },
            "audit": _audit_data(windows, items, evaluated, calendar, markets=markets, costs=costs),
        },
        trials=[
            *[
                _trial(
                    r.rule.candidate,
                    r.window,
                    _obs(r.trades, "net"),
                    code,
                    "Frozen rule, per eligible event.",
                )
                for r in all_replays
            ],
            *[
                _trial(
                    f"SPK-1/B/matched-days-{key}",
                    window,
                    results.controls,
                    code,
                    "Equal-weight control mean per matched speech, benchmark only.",
                )
                for window, pair in zip(windows, matches, strict=True)
                for key, results in zip(("h1", "h2"), pair, strict=True)
            ],
        ],
    )


def _audit_data(
    windows: Sequence[Window],
    items: Sequence[Item],
    evaluated: Sequence[tuple[list[Replay], Selection]],
    calendar: Calendar,
    *,
    markets: Mapping[str, Market],
    costs: Mapping[str, DeskCost],
) -> dict[str, object]:
    return {
        "synthetic_known_answers_passed": True,
        "calendar_shift_plus_60m": {
            w.name: {
                "chair": _shift_audit(items, w, calendar, other=False),
                **(
                    {"other_board": _shift_audit(items, w, calendar, other=True)}
                    if w.name == "development"
                    else {}
                ),
            }
            for w in windows
        },
        "replays": {
            w.name: {
                r.rule.candidate: {
                    **_roll_and_clocks(r, markets[r.rule.root]),
                    **_replay_audit(r, markets[r.rule.root], costs[r.rule.root], selection.events),
                    "items_reconciled": len(r.trades) + len(r.exclusions),
                }
                for r in replays
            }
            for w, (replays, selection) in zip(windows, evaluated, strict=True)
        },
    }


def main() -> None:
    """Reproduce JSON results and the desk-v1 trial ledger using the authorized extract only."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    study = _run(code)
    (HERE / "results.json").write_text(json.dumps(study.results, indent=1, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(record, allow_nan=False) + "\n" for record in study.trials)
    )


if __name__ == "__main__":
    main()
