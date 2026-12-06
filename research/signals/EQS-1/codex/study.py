"""Reproduce the registered EQS-1 development and validation studies from the frozen extract."""

import csv
import hashlib
import json
import runpy
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time
from fractions import Fraction
from functools import cache
from itertools import pairwise
from math import floor, fsum, isfinite, prod, sqrt
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import eqs1

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
NY = ZoneInfo("America/New_York")
CUT = date(2023, 1, 1)
SAMPLES = ("development", "validation")
RUN_ID = "codex-r1-20261205"
UNIT_USD = 3_000
POINT_NANO = 10**9
HOUR_END = 15 * 60
HOUR_START = 14 * 60
EARLY_END = 14 * 60 + 30
STIR_USD_PER_BP = {"GE": Fraction(25), "SR3": Fraction(25), "ZQ": Fraction("41.67")}
ZT_DURATION = Fraction("1.9")
SHADOW_START = date(2018, 6, 1)
MDP2_START, MDP2_END = date(2010, 6, 7), date(2015, 11, 19)
BOOT_DRAWS = 10_000

type Month = int
type Identity = tuple[int, str]
type MarkKey = tuple[date, Identity]
type IntArray = npt.NDArray[np.int64]
type FloatArray = npt.NDArray[np.float64]
type Json = dict[str, Any]


def month_of(day: date) -> Month:
    """Return a consecutive integer calendar month."""
    return day.year * 12 + day.month - 1


def month_label(month: Month) -> str:
    """Format a calendar month."""
    y, m0 = divmod(month, 12)
    return f"{y:04d}-{m0 + 1:02d}"


def day_of(value: object) -> date:
    """Read a source's session, observation or reference date."""
    return date.fromisoformat(str(value)[:10])


def clock(day: date, hour: int = 15, minute: int = 0) -> pd.Timestamp:
    """Return the UTC instant for a New York wall-clock time."""
    return pd.Timestamp(datetime.combine(day, time(hour, minute), NY).astimezone(UTC))


def utc_instant(value: Any) -> pd.Timestamp:
    """Interpret source definition timestamps as UTC."""
    return pd.Timestamp(value, tz="UTC")


def require_pre_cut(days: Iterable[date]) -> None:
    """Check that the extract has no outcome or calendar row from the holdout."""
    if any(day >= CUT for day in days):
        raise ValueError("EQS-1 received a session or observation in the holdout")


@dataclass(frozen=True, slots=True, kw_only=True)
class Row:
    """A source row selected by dated identity and recorded time."""

    index: int
    at: pd.Timestamp
    source: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """The prices and availability times consumed by the mark selectors."""

    quotes: IntArray
    published_ns: IntArray
    by_session_ns: IntArray
    main: Mapping[MarkKey, Row]
    early: Mapping[MarkKey, Row]
    discarded_invalid: int = 0

    def corrupt(self, after: pd.Timestamp, *, publication: bool) -> tuple[Tape, int]:
        """Change every input close after the cutoff under the selected clock."""
        timestamps = self.published_ns if publication else self.by_session_ns
        mask = timestamps > after.value
        changed = self.quotes.copy()
        changed[mask] = 3 * changed[mask] + 17 * POINT_NANO
        return replace(self, quotes=changed), int(mask.sum())


def integer_quotes(series: pd.Series[float]) -> IntArray:
    """Convert native quote points to exact nanopoints for accounting."""
    quotes = series.to_numpy(dtype=np.float64)
    if not np.all(np.isfinite(quotes) & (quotes > 0)):
        raise ValueError("Invalid futures quote in the frozen extract")
    scaled = np.rint(quotes * POINT_NANO).astype(np.int64)
    if not np.allclose(scaled / POINT_NANO, quotes, atol=1e-12, rtol=0):
        raise ValueError("A futures quote exceeds the extract's nanopoint precision")
    return scaled


def selected_bar_rows(frame: pd.DataFrame, end: int) -> dict[MarkKey, Row]:
    """Keep the last completed same-contract bar by the New York cutoff."""
    selected = frame[frame["minute"] < end].drop_duplicates(
        ["session_date", "instrument_id", "symbol"], keep="last"
    )
    preferred, fallback = (
        ("bar_1459", "bar_1400_1458") if end == HOUR_END else ("bar_1429", "bar_1400_1428")
    )
    columns = ["session_date", "instrument_id", "symbol", "minute", "close_at"]
    rows = cast(
        Iterable[tuple[int, date, int, str, int, pd.Timestamp]],
        selected[columns].itertuples(name=None),
    )
    return {
        (day_of(day), (int(key), symbol)): Row(
            index=idx, at=at, source=preferred if minute == end - 1 else fallback
        )
        for idx, day, key, symbol, minute, at in rows
    }


def load_bars(root: str, excluded: set[date]) -> Tape:
    """Load the causal 15:00 mark inputs, plus the 14:30 ES inputs."""
    frame = eqs1.bars_1m(root)
    require_pre_cut(set(frame["session_date"]))
    frame = frame.loc[~frame["session_date"].isin(excluded)].sort_values(
        "ts", kind="stable", ignore_index=True
    )
    local = frame["ts"].dt.tz_convert(NY)
    minute = local.dt.hour * 60 + local.dt.minute
    if frame.empty or not minute.between(HOUR_START, HOUR_END - 1).all():
        raise ValueError(f"{root}: unexpected ES/STIR mark-hour coverage")
    if frame.duplicated(["ts", "instrument_id", "symbol"]).any():
        raise ValueError(f"{root}: duplicated minute and dated instrument")
    frame = frame.assign(minute=minute, close_at=frame["ts"] + pd.Timedelta(minutes=1))
    published_ns = pd.DatetimeIndex(frame["close_at"]).as_unit("ns").asi8
    return Tape(
        quotes=integer_quotes(frame["close"]),
        published_ns=published_ns,
        by_session_ns=published_ns,
        main=selected_bar_rows(frame, HOUR_END),
        early=selected_bar_rows(frame, EARLY_END) if root == "ES" else {},
    )


def load_settlements(root: str, excluded: set[date]) -> Tape:
    """Keep exchange settlements and their separate vendor publication times."""
    frame = eqs1.settlements(root)
    require_pre_cut(set(frame["trade_date"]))
    frame = frame.loc[~frame["trade_date"].isin(excluded)]
    if frame.duplicated(["trade_date", "instrument_id", "symbol"]).any():
        raise ValueError(f"{root}: duplicate settlement for a dated instrument")
    valid = np.isfinite(frame["settle_px"]) & (frame["settle_px"] > 0) & frame["settle_at"].notna()
    discarded = int((~valid).sum())
    frame = frame.loc[valid].reset_index(drop=True)
    columns = ["trade_date", "instrument_id", "symbol", "settle_at"]
    rows = cast(
        Iterable[tuple[int, date, int, str, pd.Timestamp]], frame[columns].itertuples(name=None)
    )
    dates = {day: clock(day).value for day in set(frame["trade_date"])}
    return Tape(
        quotes=integer_quotes(frame["settle_px"]),
        published_ns=pd.DatetimeIndex(frame["settle_at"]).as_unit("ns").asi8,
        by_session_ns=frame["trade_date"].map(dates).to_numpy(dtype=np.int64),
        main={
            (day_of(day), (int(key), symbol)): Row(index=idx, at=at, source="settlement")
            for idx, day, key, symbol, at in rows
        },
        early={},
        discarded_invalid=discarded,
    )


def exclusions(quality: pd.DataFrame, root: str) -> set[date]:
    """Expand the applicable frozen quality exclusions."""
    relevant = quality.loc[
        quality["root"].isin(("*", root))
        & quality["schema"].isin(("*", "ohlcv-1m"))
        & (quality["action"] == "exclude")
    ]
    return {
        day_of(day)
        for start, end in relevant[["date_from", "date_to"]].itertuples(index=False, name=None)
        for day in pd.date_range(start, end)
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Link:
    """One daily return with both marks of the same contract."""

    session: date
    preceding_grid_session: date
    earlier_mark_session: date
    key: Identity
    current_index: int
    prior_index: int
    rolls: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """Marked front sessions and daily same-contract links."""

    sessions: tuple[date, ...]
    fronts: Mapping[date, Identity]
    links: tuple[Link, ...]
    missing: tuple[date, ...]


def front_grid(tape: Tape, rolls: pd.DataFrame, root: str) -> Grid:
    """Align the C1 grid to the front and the predecessor mark to the incoming contract."""
    rows = rolls.loc[rolls["root"] == root].sort_values("session_date")
    require_pre_cut(rows["session_date"].dt.date)
    if rows["session_date"].duplicated().any():
        raise ValueError(f"{root}: duplicated front roll session")
    selected = rows.loc[:, ["session_date", "front_id", "front_symbol"]].dropna()
    identities = cast(
        Iterable[tuple[pd.Timestamp, float, str]], selected.itertuples(index=False, name=None)
    )
    fronts = {day_of(day): (int(key), symbol) for day, key, symbol in identities}
    earlier: dict[Identity, list[date]] = defaultdict(list)
    for day, key in sorted(tape.main):
        earlier[key].append(day)
    sessions = tuple(day for day, key in fronts.items() if (day, key) in tape.main)
    links = []
    for p, s in pairwise(sessions):
        key = fronts[s]
        k = bisect_right(earlier[key], p) - 1
        if k < 0:
            raise ValueError(f"{root}: no earlier same-contract mark for {s}")
        previous = earlier[key][k]
        links.append(
            Link(
                session=s,
                preceding_grid_session=p,
                earlier_mark_session=previous,
                key=key,
                current_index=tape.main[(s, key)].index,
                prior_index=tape.main[(previous, key)].index,
                rolls=fronts[p] != key,
            )
        )
    return Grid(
        sessions=sessions,
        fronts={s: fronts[s] for s in sessions},
        links=tuple(links),
        missing=tuple(day for day, key in fronts.items() if (day, key) not in tape.main),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Statement:
    """A scheduled or unscheduled statement from the extract."""

    day: date
    time_et: str
    scheduled: bool

    def instant(self) -> pd.Timestamp:
        """Return the timestamp of the statement, in UTC."""
        local = datetime.combine(self.day, time.fromisoformat(self.time_et), NY)
        return pd.Timestamp(local.astimezone(UTC))


def statements(frame: pd.DataFrame) -> tuple[Statement, ...]:
    """Load the event list in statement-date order."""
    out = tuple(
        Statement(
            day=day_of(r.date), time_et=str(r.statement_et), scheduled=str(r.scheduled) == "1"
        )
        for r in frame.sort_values("date").itertuples()
    )
    require_pre_cut(s.day for s in out)
    return out


def statement_mask(
    sessions: Sequence[date], events: Sequence[Statement]
) -> dict[date, tuple[Statement, ...]]:
    """Map each statement and its preceding grid session to excluded return endpoints."""
    mask: dict[date, list[Statement]] = defaultdict(list)
    for event in events:
        i = bisect_left(sessions, event.day)
        if 0 < i < len(sessions):
            mask[sessions[i - 1]].append(event)
        if i < len(sessions):
            mask[sessions[i]].append(event)
    return {day: tuple(hits) for day, hits in mask.items()}


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """ES returns, all in decimal units."""

    adjusted: float
    full: float
    early: float | None
    daily_count: int
    removed_count: int


def equity_signal(
    quotes: IntArray,
    links: Sequence[Link],
    omit: Mapping[date, tuple[Statement, ...]],
    early: Row | None,
) -> Signal:
    """Compound a calendar month from same-contract marks and audit the 14:30 endpoint."""
    factors = [int(quotes[link.current_index]) / int(quotes[link.prior_index]) for link in links]
    included = [
        factor for link, factor in zip(links, factors, strict=True) if link.session not in omit
    ]
    adjusted = prod(included) - 1.0
    earlier: float | None = adjusted
    if links[-1].session not in omit:
        earlier = (
            None
            if early is None
            else prod(included[:-1]) * int(quotes[early.index]) / int(quotes[links[-1].prior_index])
            - 1.0
        )
    return Signal(
        adjusted=adjusted,
        full=prod(factors) - 1.0,
        early=earlier,
        daily_count=len(links),
        removed_count=len(links) - len(included),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyChange:
    """Effective date and target range, in percent."""

    day: date
    direction: str
    lower_pct: float
    upper_pct: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Macro:
    """Macro source observations, keyed by their reference dates."""

    effr_dates: tuple[date, ...]
    effr_pct: tuple[float, ...]
    cpi: Mapping[Month, float]
    changes: tuple[PolicyChange, ...]


def load_macro() -> Macro:
    """Read the three frozen macro tables."""
    effr = eqs1.effr().dropna(subset=["effr"]).sort_values("date")
    cpi = eqs1.core_cpi().dropna(subset=["core_cpi"]).sort_values("date")
    target = eqs1.target_range().sort_values("effective_date")
    require_pre_cut(effr["date"].dt.date)
    require_pre_cut(cpi["date"].dt.date)
    require_pre_cut(target["effective_date"].dt.date)
    if effr["date"].duplicated().any() or cpi["date"].duplicated().any():
        raise ValueError("Duplicate macro observations in the EQS-1 extract")
    indexes = cast(
        Iterable[tuple[pd.Timestamp, float]],
        cpi[["date", "core_cpi"]].itertuples(index=False, name=None),
    )
    ranges = cast(
        Iterable[tuple[pd.Timestamp, str, float, float]],
        target[["effective_date", "direction", "lower_pct", "upper_pct"]].itertuples(
            index=False, name=None
        ),
    )
    return Macro(
        effr_dates=tuple(effr["date"].dt.date),
        effr_pct=tuple(effr["effr"]),
        cpi={month_of(day_of(day)): value for day, value in indexes},
        changes=tuple(
            PolicyChange(
                day=day_of(day),
                direction=direction,
                lower_pct=lower,
                upper_pct=upper,
            )
            for day, direction, lower, upper in ranges
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Gate:
    """Point-in-time gate inputs and lag evidence."""

    effr_pct: float
    effr_date: date
    cpi_pct: float
    cpi_month: Month
    cpi_six_months_prior_pct: float
    hiking: bool
    rising: bool
    last_hike: date | None
    last_target_change: date | None

    def on(self, mode: str) -> bool:
        """Evaluate the specified G2 inflation regime."""
        clauses = {
            "base": self.rising or self.hiking,
            "none": False,
            "rising": self.rising,
            "hiking": self.hiking,
        }
        return not (self.cpi_pct > eqs1.CORE_CPI_LIMIT_PCT and clauses[mode])


def gate_inputs(session: date, macro: Macro) -> Gate:
    """Use EFFR strictly before the decision and CPI through its two-month lag."""
    i = bisect_left(macro.effr_dates, session) - 1
    k = max(month for month in macro.cpi if month <= month_of(session) - 2)
    if i < 0:
        raise ValueError(f"{session}: no published EFFR")
    cpi = 100 * (macro.cpi[k] / macro.cpi[k - 12] - 1)
    six_prior = 100 * (macro.cpi[k - 6] / macro.cpi[k - 18] - 1)
    effective = [change for change in macro.changes if change.day <= session]
    last_hike = max(
        (change.day for change in effective if change.direction == "increase"), default=None
    )
    return Gate(
        effr_date=macro.effr_dates[i],
        effr_pct=macro.effr_pct[i],
        cpi_month=k,
        cpi_pct=cpi,
        cpi_six_months_prior_pct=six_prior,
        hiking=last_hike is not None and (session - last_hike).days <= 183,
        rising=cpi > six_prior,
        last_hike=last_hike,
        last_target_change=effective[-1].day if effective else None,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """One dated outright definition, including its native tick size."""

    root: str
    key: Identity
    active: pd.Timestamp
    expires: pd.Timestamp
    first: date
    last: date
    tick: Fraction

    def covers(self, day: date) -> bool:
        """Check the listed life and the date range of this exact symbol/id pair."""
        return self.first <= day <= self.last and self.active <= clock(day) < self.expires


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """A contract valuation in nanopoints, with its actual source timestamp."""

    day: date
    key: Identity
    quote: int
    row: Row


def read_mark(tape: Tape, day: date, key: Identity) -> Mark | None:
    """Read a selected dated mark from the current tape."""
    row = tape.main.get((day, key))
    return (
        None if row is None else Mark(day=day, key=key, quote=int(tape.quotes[row.index]), row=row)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """All prices and metadata used by the study, with one tape per source and root."""

    bars: Mapping[str, Tape]
    settles: Mapping[str, Tape]
    definitions: Mapping[tuple[str, tuple[int, int]], tuple[Contract, ...]]
    es_grid: Grid
    zt_grid: Grid
    ends: Mapping[Month, date]

    def resolve(self, root: str, named: tuple[int, int], day: date) -> Contract | None:
        """Resolve the unique definition for this named month and session."""
        expiry = eqs1.expiry_month(root, named)
        hits = [c for c in self.definitions.get((root, expiry), ()) if c.covers(day)]
        if len(hits) > 1:
            raise ValueError(f"Ambiguous {root} {named} definition on {day}")
        return hits[0] if hits else None

    def stir_mark(self, contract: Contract, day: date, *, settlement_only: bool) -> Mark | None:
        """Apply the registered C1, last-bar, settlement hierarchy within the contract life."""
        if not contract.covers(day):
            return None
        root, key = contract.root, contract.key
        if not settlement_only and (mark := read_mark(self.bars[root], day, key)):
            return mark
        return read_mark(self.settles[root], day, key)


def load_market() -> Market:
    """Read allowed futures inputs and build the scheduled session grids."""
    quality = pd.read_csv(eqs1.study_dir() / "quality.csv")
    omit = {root: exclusions(quality, root) for root in eqs1.ROOTS}
    bars = {root: load_bars(root, omit[root]) for root in eqs1.ROOTS}
    settles = {root: load_settlements(root, omit[root]) for root in eqs1.STIR_ROOTS}
    rolls = eqs1.rolls()
    es_grid = front_grid(bars["ES"], rolls, "ES")
    zt_grid = front_grid(bars["ZT"], rolls, "ZT")
    definitions: dict[tuple[str, tuple[int, int]], list[Contract]] = defaultdict(list)
    fields = [
        "root",
        "instrument_id",
        "raw_symbol",
        "activation",
        "expiration",
        "first_seen",
        "last_seen",
        "min_price_increment",
    ]
    rows = cast(
        Iterable[
            tuple[str, int, str, pd.Timestamp, pd.Timestamp, pd.Timestamp, pd.Timestamp, float]
        ],
        eqs1.instruments()[fields].itertuples(index=False, name=None),
    )
    for root, key, symbol, activation, expiration, first, last, tick in rows:
        active, expiry = utc_instant(activation), utc_instant(expiration)
        contract = Contract(
            root=root,
            key=(int(key), symbol),
            active=active,
            expires=expiry,
            first=day_of(first),
            last=day_of(last),
            tick=Fraction(str(tick)),
        )
        definitions[(contract.root, (expiry.year, expiry.month))].append(contract)
    return Market(
        bars=bars,
        settles=settles,
        definitions={k: tuple(v) for k, v in definitions.items()},
        es_grid=es_grid,
        zt_grid=zt_grid,
        ends={month_of(s): s for s in es_grid.sessions},
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """One ES month-end signal and its observable gate inputs."""

    session: date
    month: Month
    signal: Signal
    gate: Gate
    quintile: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Equity:
    """Source rows used by the signals, along with their exclusion calendar."""

    links: Mapping[Month, tuple[Link, ...]]
    omit: Mapping[date, tuple[Statement, ...]]

    def signal(self, tape: Tape, month: Month) -> Signal:
        """Evaluate the monthly signal from the current prices."""
        links = self.links[month]
        last = links[-1]
        return equity_signal(
            tape.quotes, links, self.omit, tape.early.get((last.session, last.key))
        )


def build_decisions(
    market: Market, macro: Macro, events: Sequence[Statement], manifest: Json
) -> tuple[Equity, dict[str, tuple[Decision, ...]]]:
    """Build decisions by manifest window and an expanding, lagged quintile."""
    groups: dict[Month, list[Link]] = defaultdict(list)
    for link in market.es_grid.links:
        groups[month_of(link.session)].append(link)
    equity = Equity(
        links={month: tuple(links) for month, links in groups.items()},
        omit=statement_mask(market.es_grid.sessions, events),
    )
    windows: dict[str, tuple[Decision, ...]] = {}
    history: list[float] = []
    for sample in SAMPLES:
        a, b = (day_of(text) for text in manifest["windows"][sample])
        require_pre_cut((a, b))
        window = []
        for month, session in market.ends.items():
            if not a <= session <= b:
                continue
            assert month - 1 in market.ends
            assert groups[month][0].preceding_grid_session == market.ends[month - 1]
            signal = equity.signal(market.bars["ES"], month)
            cutoff = float(np.quantile(history, 0.20)) if len(history) >= 24 else None
            window.append(
                Decision(
                    session=session,
                    month=month,
                    signal=signal,
                    gate=gate_inputs(session, macro),
                    quintile=cutoff,
                )
            )
            history.append(signal.adjusted)
        assert window
        assert len(window) == window[-1].month - window[0].month + 1
        windows[sample] = tuple(window)
    return equity, windows


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """A frozen trade rule; the default is H1."""

    candidate: str
    sizing: str = "fall"
    instrument: str = "stir"
    hold: int = 3
    divisor: int = 3
    floor: float = eqs1.EFFR_FLOOR_PCT
    quarters_high: int = 4
    gate: str = "base"
    signal: str = "adjusted"
    settlement_only: bool = False

    @property
    def cost_id(self) -> str:
        """Return the registered decision cost for the instrument."""
        return "desk-v1" if self.instrument == "zt" else "tick-v1"


BASE = Rule(candidate="H1/base")
SECONDARIES = (
    replace(BASE, candidate="S1/zq5", instrument="zq"),
    replace(BASE, candidate="S2/strict-floor", sizing="strict"),
    replace(BASE, candidate="S3/hold1", hold=1, divisor=1),
    replace(BASE, candidate="S4/quintile", sizing="quintile"),
    replace(BASE, candidate="S5/zt", instrument="zt"),
    replace(BASE, candidate="S6/full-month", signal="full"),
)
BENCHMARKS = (
    replace(BASE, candidate="B/unconditional", sizing="all"),
    replace(BASE, candidate="B/rally", sizing="rally"),
    replace(BASE, candidate="B/symmetric", sizing="symmetric"),
)
DIAGNOSTICS = (
    replace(BASE, candidate="D/settlement-marks", settlement_only=True),
    replace(BASE, candidate="D/sr3-shadow", instrument="shadow", settlement_only=True),
    replace(BASE, candidate="D/no-g2", gate="none"),
    replace(BASE, candidate="D/g2-rising", gate="rising"),
    replace(BASE, candidate="D/g2-hiking", gate="hiking"),
    replace(BASE, candidate="D/floor025", floor=0.25),
    replace(BASE, candidate="D/floor200", floor=2.0),
    replace(BASE, candidate="D/latency30", signal="early"),
    replace(BASE, candidate="D/quarters2", quarters_high=2),
    replace(BASE, candidate="D/quarters6", quarters_high=6),
    replace(BASE, candidate="D/hold6", hold=6),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Target:
    """The routed root and named reference month."""

    root: str
    named: tuple[int, int] | None
    quarters: int | None


def target_for(d: Decision, rule: Rule) -> Target:
    """Map the observable decision to its economic contract."""
    if rule.instrument == "zq":
        y, m0 = divmod(d.month + 5, 12)
        return Target(root="ZQ", named=(y, m0 + 1), quarters=None)
    if rule.instrument == "zt":
        return Target(root="ZT", named=None, quarters=None)
    quarters = rule.quarters_high if d.gate.effr_pct >= rule.floor else 8
    start = 3 * quarters - 3
    named = eqs1.named_month(d.session.year, d.session.month, range(start, start + 3))
    root = "SR3" if rule.instrument == "shadow" else eqs1.stir_root(d.session)
    return Target(root=root, named=named, quarters=quarters)


def signal_for(d: Decision, rule: Rule) -> float | None:
    """Select the registered equity input for this variant."""
    return {
        "adjusted": d.signal.adjusted,
        "full": d.signal.full,
        "early": d.signal.early,
    }[rule.signal]


def size(d: Decision, rule: Rule) -> tuple[Fraction, int, str]:
    """Return the absolute weight, side and pre-fill gate/trigger reason."""
    if not d.gate.on(rule.gate):
        return Fraction(0), 1, "g2_off"
    r = signal_for(d, rule)
    if r is None:
        return Fraction(0), 1, "no_early_es_mark"
    return triggered_size(d, rule, r)


def triggered_size(d: Decision, rule: Rule, r: float) -> tuple[Fraction, int, str]:
    """Apply the registered rule's sizing once the gate permits a trade."""
    match rule.sizing:
        case "all":
            return Fraction(1, rule.divisor), 1, ""
        case "quintile":
            if d.quintile is None:
                return Fraction(0), 1, "quintile_warmup"
            return (
                (Fraction(1, rule.divisor), 1, "")
                if r <= d.quintile
                else (Fraction(0), 1, "above_quintile")
            )
        case "strict" if d.gate.effr_pct < rule.floor:
            return Fraction(0), 1, "below_effr_floor"
        case "rally":
            side, strength = 1, r
        case "symmetric":
            side, strength = (1 if r < 0 else -1), abs(r)
        case _:
            side, strength = 1, -r
    if strength <= 0:
        return Fraction(0), side, "es_nonpositive" if rule.sizing == "rally" else "es_nonnegative"
    return Fraction(min(strength / 0.10, 1.0)) / rule.divisor, side, ""


@dataclass(frozen=True, slots=True, kw_only=True)
class PathValue:
    """A unit position's rate change, valued across month-ends."""

    entry: Mark
    exit: Mark
    changes_bp: tuple[Fraction, ...]
    total_bp: Fraction
    rolls: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """Valuation result or the first exclusion encountered."""

    reason: str = ""
    contract: Contract | None = None
    entry: Mark | None = None
    exit: Mark | None = None
    path: PathValue | None = None
    month_marks: tuple[Mark, ...] = ()


def stir_exit(
    market: Market, contract: Contract, planned: date | None, rule: Rule
) -> tuple[Mark | None, str]:
    """Resolve the scheduled exit or the next valid same-contract C1 session."""
    if planned is None:
        return None, "outside_extract"
    if clock(planned) >= contract.expires:
        return None, "exit_past_expiry"
    grid = market.es_grid.sessions
    mark = next(
        (
            m
            for day in grid[bisect_left(grid, planned) :]
            if clock(day) < contract.expires
            if (m := market.stir_mark(contract, day, settlement_only=rule.settlement_only))
        ),
        None,
    )
    return mark, "" if mark is not None else "no_exit_mark"


def stir_path(market: Market, d: Decision, rule: Rule, target: Target) -> Fill:
    """Value the single dated outright through its registered monthly book."""
    assert target.named is not None
    c = market.resolve(target.root, target.named, d.session)
    if c is None:
        return Fill(reason="no_entry_definition")
    entry = market.stir_mark(c, d.session, settlement_only=rule.settlement_only)
    if entry is None:
        return Fill(reason="no_entry_mark", contract=c)
    exit_mark, why = stir_exit(market, c, market.ends.get(d.month + rule.hold), rule)
    if exit_mark is None:
        return Fill(reason=why, contract=c, entry=entry)
    intermediate = [
        market.stir_mark(c, market.ends[m], settlement_only=rule.settlement_only)
        for m in range(d.month + 1, d.month + rule.hold)
    ]
    if any(mark is None for mark in intermediate):
        return Fill(reason="no_intermediate_mark", contract=c, entry=entry, exit=exit_mark)
    marks = (entry, *(mark for mark in intermediate if mark is not None), exit_mark)
    changes = tuple(
        Fraction(100 * (new.quote - old.quote), POINT_NANO) for old, new in pairwise(marks)
    )
    total = Fraction(100 * (exit_mark.quote - entry.quote), POINT_NANO)
    assert sum(changes) == total
    return Fill(
        contract=c,
        entry=entry,
        exit=exit_mark,
        month_marks=marks,
        path=PathValue(entry=entry, exit=exit_mark, changes_bp=changes, total_bp=total),
    )


def zt_path(market: Market, d: Decision, hold: int) -> Fill:
    """Value ZT at 3k DV01 per unit, resetting the fixed-duration sizing at each roll.

    The USD 2,000 per point cancels between P&L and contract DV01.
    """
    grid, tape = market.zt_grid, market.bars["ZT"]
    entry_key = grid.fronts.get(d.session)
    if entry_key is None or (entry := read_mark(tape, d.session, entry_key)) is None:
        return Fill(reason="no_entry_mark")
    planned = market.ends.get(d.month + hold)
    if planned is None:
        return Fill(reason="outside_extract", entry=entry)
    exit_day = next(
        (day for day in market.es_grid.sessions if day >= planned and day in grid.fronts), None
    )
    if exit_day is None:
        return Fill(reason="no_exit_mark", entry=entry)
    exit_mark = read_mark(tape, exit_day, grid.fronts[exit_day])
    assert exit_mark is not None
    links = [link for link in grid.links if d.session < link.session <= exit_day]
    if links and links[0].rolls and links[0].preceding_grid_session == d.session:
        incoming = read_mark(tape, d.session, links[0].key)
        if incoming is None:
            return Fill(reason="missing_zt_incoming_entry_mark")
        entry = incoming
    anchor = entry.quote
    leg_end = anchor
    boundaries = [market.ends[m] for m in range(d.month + 1, d.month + hold)] + [exit_day]
    months = [Fraction(0) for _ in boundaries]
    total, rolls = Fraction(0), 0
    for link in links:
        before = int(tape.quotes[link.prior_index])
        if link.rolls:
            total += 10_000 * Fraction(leg_end - anchor, anchor) / ZT_DURATION
            anchor = before
            rolls += int(link.preceding_grid_session > d.session)
        else:
            assert before == leg_end
        leg_end = int(tape.quotes[link.current_index])
        months[bisect_left(boundaries, link.session)] += (
            10_000 * Fraction(leg_end - before, anchor) / ZT_DURATION
        )
    total += 10_000 * Fraction(leg_end - anchor, anchor) / ZT_DURATION
    assert leg_end == exit_mark.quote
    assert sum(months) == total
    return Fill(
        entry=entry,
        exit=exit_mark,
        path=PathValue(
            entry=entry, exit=exit_mark, changes_bp=tuple(months), total_bp=total, rolls=rolls
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Tranche:
    """A sized trade and exact rate-bp-times-units P&L."""

    decision: Decision
    target: Target
    q: Fraction
    side: int
    fill: Fill
    path: PathValue
    cost: Fraction
    stress_cost: Fraction

    @property
    def gross(self) -> Fraction:
        """Return signed gross bp times units."""
        return self.side * self.q * self.path.total_bp

    @property
    def net(self) -> Fraction:
        """Return net bp times units."""
        return self.gross - self.cost


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """The first applicable decision result and its audit evidence."""

    decision: Decision
    target: Target
    kind: str
    reason: str
    fill: Fill | None = None
    tranche: Tranche | None = None


def evaluate(
    d: Decision, market: Market, rule: Rule, zt_cost: Fraction | None, eligible: set[Month] | None
) -> Outcome:
    """Take the first gate, trigger or mark exclusion in the registered order."""
    target = target_for(d, rule)
    if eligible is not None and d.month not in eligible:
        return Outcome(decision=d, target=target, kind="zero", reason="outside_shadow_cohort")
    q, side, why = size(d, rule)
    if not q:
        kind = "excluded" if why == "no_early_es_mark" else "zero"
        return Outcome(decision=d, target=target, kind=kind, reason=why)
    fill = (
        zt_path(market, d, rule.hold) if target.root == "ZT" else stir_path(market, d, rule, target)
    )
    if fill.path is None:
        return Outcome(decision=d, target=target, kind="excluded", reason=fill.reason, fill=fill)
    if target.root == "ZT":
        assert zt_cost is not None
        cost = stress = q * (2 + 2 * fill.path.rolls) * zt_cost
    else:
        assert fill.contract is not None
        assert fill.contract.key == fill.path.entry.key
        tick_bp = 100 * fill.contract.tick
        fee_bp = Fraction("2.50") / STIR_USD_PER_BP[target.root]
        cost = q * (tick_bp + fee_bp)
        stress = q * (Fraction(3, 2) * tick_bp + fee_bp)
    tranche = Tranche(
        decision=d,
        target=target,
        q=q,
        side=side,
        fill=fill,
        path=fill.path,
        cost=cost,
        stress_cost=stress,
    )
    return Outcome(
        decision=d, target=target, kind="tranche", reason="traded", fill=fill, tranche=tranche
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class BookMonth:
    """Non-overlapping calendar-month valuation for one decision cohort."""

    month: Month
    n_open: int
    exposure: Fraction
    gross: Fraction
    cost: Fraction
    stress_cost: Fraction

    @property
    def net(self) -> Fraction:
        """Return net bp times units."""
        return self.gross - self.cost

    @property
    def stress_net(self) -> Fraction:
        """Return stressed net bp times units."""
        return self.gross - self.stress_cost


def make_book(tranches: Sequence[Tranche], months: Sequence[Month]) -> tuple[BookMonth, ...]:
    """Book first-month costs and assert exact gross, net and stressed telescoping."""
    flows: dict[Month, list[tuple[Tranche, int]]] = defaultdict(list)
    for trade in tranches:
        for j in range(len(trade.path.changes_bp)):
            flows[trade.decision.month + j + 1].append((trade, j))
    assert set(flows) <= set(months)
    book = tuple(
        BookMonth(
            month=m,
            n_open=len(items),
            exposure=sum((t.q for t, _ in items), Fraction(0)),
            gross=sum((t.q * t.side * t.path.changes_bp[j] for t, j in items), Fraction(0)),
            cost=sum((t.cost for t, j in items if j == 0), Fraction(0)),
            stress_cost=sum((t.stress_cost for t, j in items if j == 0), Fraction(0)),
        )
        for m in months
        for items in (flows[m],)
    )
    assert sum(b.exposure for b in book) == sum(t.q * len(t.path.changes_bp) for t in tranches)
    assert sum(b.gross for b in book) == sum(t.gross for t in tranches)
    assert sum(b.net for b in book) == sum(t.net for t in tranches)
    assert sum(b.stress_net for b in book) == sum(t.gross - t.stress_cost for t in tranches)
    return book


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """Rule performance for one isolated decision window."""

    outcomes: tuple[Outcome, ...]
    tranches: tuple[Tranche, ...]
    book: tuple[BookMonth, ...]


def run_rule(
    rule: Rule,
    decisions: Sequence[Decision],
    market: Market,
    *,
    zt_cost: Fraction | None = None,
    eligible: set[Month] | None = None,
) -> Evaluation:
    """Score decisions, including flat and excluded outcomes, and build their own book."""
    results = tuple(evaluate(d, market, rule, zt_cost, eligible) for d in decisions)
    trades = tuple(r.tranche for r in results if r.tranche is not None)
    counts = Counter(r.kind for r in results)
    assert len(decisions) == len(trades) + counts["zero"] + counts["excluded"]
    assert counts["tranche"] == len(trades)
    end = min(decisions[-1].month + rule.hold, max(market.ends))
    book = make_book(trades, range(decisions[0].month + 1, end + 1))
    if rule == BASE:
        assert len(book) == len(decisions) + rule.hold - 1
        assert all(row.exposure <= 1 for row in book)
    return Evaluation(outcomes=results, tranches=trades, book=book)


@cache
def toolkit() -> Json:
    """Load the repository's tested Sharpe, Holm and mean-HAC functions."""
    return runpy.run_path(str(ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))


def finite(value: float) -> float | None:
    """Return a valid JSON number or a missing result."""
    return float(value) if isfinite(value) else None


def mean_stats(values: FloatArray, months: Sequence[Month]) -> Json:
    """Summarize monthly net bp with plain and Bartlett-kernel mean tests."""
    n = len(values)
    lag = max(floor(4 * (n / 100) ** (2 / 9)), 2)
    mean = float(values.mean()) if n else None
    sd = float(values.std(ddof=1)) if n > 1 else None
    plain = nw = sharpe = None
    if mean is not None and sd and n > 2:
        plain = mean * sqrt(n) / sd
        sharpe = mean * sqrt(12) / sd
        if months[-1] - months[0] + 1 == n:
            nw = finite(toolkit()["nw_t_mean"](values, lag))
        else:
            # Leave-one-year-out preserves the distance across the removed calendar year.
            periods = np.asarray(months) - months[0]
            centered = np.zeros(months[-1] - months[0] + 1)
            centered[periods] = values - mean
            adjustment = len(centered) / n
            lrv = float(toolkit()["long_run_var"](centered, lag)) * adjustment
            nw = mean * sqrt(n / lrv) if lrv > 0 else None
    return {
        "n_obs": n,
        "mean_bp": mean,
        "sd_bp": sd,
        "nw_lag": lag,
        "nw_t": nw,
        "plain_t": plain,
        "annualized_sharpe": sharpe,
    }


def book_values(book: Sequence[BookMonth]) -> FloatArray:
    """Return net bp-times-units for the requested calendar months."""
    return np.asarray([float(row.net) for row in book], dtype=np.float64)


def rate_per_unit(total: Fraction, exposure: Fraction) -> float | None:
    """Return bp per unit of the specified exposure denominator."""
    return float(total / exposure) if exposure else None


def summarize_book(book: Sequence[BookMonth]) -> Json:
    """Summarize every month, including idle months, in rate bp and dollars."""
    months = [row.month for row in book]
    net = book_values(book)
    obs = len(book)
    exposure = sum((row.exposure for row in book), Fraction(0))
    stress = np.asarray([float(row.stress_net) for row in book], dtype=np.float64)
    cumulative = np.r_[0.0, net.cumsum()]
    active_net = net[net != 0]
    gross = sum((row.gross for row in book), Fraction(0))
    cost = sum((row.cost for row in book), Fraction(0))
    total = gross - cost
    summary = mean_stats(net, months)
    worst = int(net.argmin())
    return {
        **summary,
        "first_book_month": month_label(months[0]),
        "last_book_month": month_label(months[-1]),
        "n_active": sum(row.n_open > 0 for row in book),
        "n_nonzero_net": len(active_net),
        "gross_bp_per_book_month": float(gross / obs),
        "cost_bp_per_book_month": float(cost / obs),
        "net_bp_per_book_month": float(total / obs),
        "gross_usd_per_book_month": float(gross / obs * UNIT_USD),
        "cost_usd_per_book_month": float(cost / obs * UNIT_USD),
        "net_usd_per_book_month": float(total / obs * UNIT_USD),
        "total_gross_bp": float(gross),
        "total_cost_bp": float(cost),
        "total_net_bp": float(total),
        "exposure_unit_months": float(exposure),
        "net_bp_per_unit_month": rate_per_unit(total, exposure),
        "hit_nonzero_months": float((active_net > 0).mean()) if len(active_net) else None,
        "worst_month": month_label(months[worst]),
        "worst_month_net_bp": float(net[worst]),
        "max_drawdown_bp": float((np.maximum.accumulate(cumulative) - cumulative).max()),
        "stress": {
            **mean_stats(stress, months),
            "net_bp_per_book_month": fsum(stress) / obs,
            "net_usd_per_book_month": fsum(stress) / obs * UNIT_USD,
            "total_cost_bp": float(sum(row.stress_cost for row in book)),
            "cost_id": "tick-1.5",
        },
    }


def trade_record(trade: Tranche) -> Json:
    """Return a price-free tranche record."""
    return {
        "decision": trade.decision.session.isoformat(),
        "root": trade.target.root,
        "contract": trade.path.entry.key[1],
        "quarters": trade.target.quarters,
        "entry": trade.path.entry.day.isoformat(),
        "exit": trade.path.exit.day.isoformat(),
        "entry_source": trade.path.entry.row.source,
        "exit_source": trade.path.exit.row.source,
        "r_m": trade.decision.signal.adjusted,
        "q": float(trade.q),
        "side": trade.side,
        "delta_R_bp": float(trade.path.total_bp),
        "gross_bp": float(trade.gross),
        "cost_bp": float(trade.cost),
        "net_bp": float(trade.net),
    }


def tranche_summary(trades: Sequence[Tranche]) -> Json:
    """Summarize tranche economics without making overlapping-return inferences."""
    n = len(trades)
    gross = sum((t.gross for t in trades), Fraction(0))
    net = sum((t.net for t in trades), Fraction(0))
    exp = sum((t.q for t in trades), Fraction(0))
    unit_months = sum((t.q * len(t.path.changes_bp) for t in trades), Fraction(0))
    return {
        "n_tranches": n,
        "mean_q": float(exp / n) if n else None,
        "mean_gross_bp_per_tranche": float(gross / n) if n else None,
        "mean_net_bp_per_tranche": float(net / n) if n else None,
        "total_net_bp": float(net),
        "net_bp_per_unit": rate_per_unit(net, exp),
        "net_bp_per_unit_month": rate_per_unit(net, unit_months),
        "counts_by_root": dict(Counter(t.target.root for t in trades)),
        "counts_by_quarters": dict(Counter(str(t.target.quarters) for t in trades)),
    }


def counts_by_source(trades: Sequence[Tranche]) -> Json:
    """Count entry, interior and exit marks, with root and deduplicated coverage."""
    stats_by_root = {}
    for root in sorted({t.target.root for t in trades}):
        tranches = [t for t in trades if t.target.root == root]
        marked = [mark for t in tranches for mark in t.fill.month_marks]
        unique = {(m.day, m.key): m.row.source for m in marked}
        stats_by_root[root] = {
            "entry": dict(Counter(t.path.entry.row.source for t in tranches)),
            "exit": dict(Counter(t.path.exit.row.source for t in tranches)),
            "interior": dict(
                Counter(m.row.source for t in tranches for m in t.fill.month_marks[1:-1])
            ),
            "all_uses": dict(Counter(m.row.source for m in marked)),
            "unique_contract_sessions": dict(Counter(unique.values())),
        }
    return stats_by_root


def outcome_counts(evaluation: Evaluation) -> Json:
    """Reconcile the outcome table, including separate reasons for every flat."""
    groups: dict[str, dict[str, int]] = {}
    for kind in ("tranche", "zero", "excluded"):
        groups[kind] = dict(Counter(r.reason for r in evaluation.outcomes if r.kind == kind))
    assert len(evaluation.outcomes) == sum(sum(group.values()) for group in groups.values())
    return {"decisions": len(evaluation.outcomes), **groups}


def leave_year_t(evaluation: Evaluation) -> Json:
    """Compute both book-year and decision-cohort leave-one-year-out ranges."""
    book, trades = evaluation.book, evaluation.tranches
    all_months = [m.month for m in book]
    book_years, decision_years = {}, {}
    for year in sorted({m // 12 for m in all_months}):
        filtered = [m for m in book if m.month // 12 != year]
        book_years[str(year)] = mean_stats(book_values(filtered), [m.month for m in filtered])[
            "nw_t"
        ]
    for year in sorted({r.decision.session.year for r in evaluation.outcomes}):
        kept = [t for t in trades if t.decision.session.year != year]
        decision_years[str(year)] = mean_stats(
            book_values(make_book(kept, all_months)), all_months
        )["nw_t"]
    result = {}
    for label, series in (
        ("book_calendar_year", book_years),
        ("decision_cohort_year", decision_years),
    ):
        ts = [t for t in series.values() if t is not None]
        result[label] = {"by_year": series, "range": [min(ts), max(ts)] if ts else None}
    return result


def concentration(evaluation: Evaluation) -> Json:
    """Measure episode concentration in the original calendar denominator."""
    trades, book = evaluation.tranches, evaluation.book
    ranked = sorted(trades, key=lambda trade: trade.net, reverse=True)
    if not ranked:
        return {}
    total = sum((t.net for t in trades), Fraction(0))
    best, worst = ranked[0], ranked[-1]
    top_three = sum((t.net for t in ranked[:3]), Fraction(0))
    result = {
        "best_tranche": trade_record(best),
        "worst_tranche": trade_record(worst),
        "top_three_net_bp": float(top_three),
        "top_three_share_of_total_net": rate_per_unit(top_three, total),
        "leave_one_year_out": leave_year_t(evaluation),
    }
    for label, tranche in (("best", best), ("worst", worst)):
        result[f"mean_net_bp_per_book_month_without_{label}"] = float(
            (total - tranche.net) / len(book)
        )
        result[f"mean_net_bp_per_tranche_without_{label}"] = (
            float((total - tranche.net) / (len(trades) - 1)) if len(trades) > 1 else None
        )
    return result


def full_primary(evaluation: Evaluation) -> Json:
    """Produce the H1 headline and attribution tables for a single decision window."""
    trades, book = evaluation.tranches, evaluation.book
    months = [m.month for m in book]
    return {
        "book": summarize_book(book),
        "tranches": tranche_summary(trades),
        "concentration": concentration(evaluation),
        "marks_by_source": counts_by_source(trades),
        "tick_bp_counts": dict(
            Counter(
                str(float(100 * t.fill.contract.tick))
                for t in trades
                if t.fill.contract is not None
            )
        ),
        "decisions": outcome_counts(evaluation),
        "by_decision_year": {
            str(y): tranche_summary([t for t in trades if t.decision.session.year == y])
            for y in sorted({o.decision.session.year for o in evaluation.outcomes})
        },
        "by_book_year": {
            str(y): summarize_book([m for m in book if m.month // 12 == y])
            for y in sorted({m.month // 12 for m in book})
        },
        "routes": {
            label: {
                **tranche_summary(route),
                "book": summarize_book(make_book(route, months)),
                "concentration": concentration(
                    replace(evaluation, tranches=tuple(route), book=make_book(route, months))
                ),
            }
            for label, condition in (("four_quarters", True), ("routed_eight_quarters", False))
            for route in ([t for t in trades if (t.target.quarters == 4) == condition],)
        },
        "exact_book_reconciliation": True,
    }


def compact_rule(evaluation: Evaluation, rule: Rule) -> Json:
    """Report comparison statistics and keep the fixed-size ZT aggregates private."""
    if rule.cost_id == "desk-v1":
        amounts = sum((m.net for m in evaluation.book), Fraction(0))
        exposure = sum((m.exposure for m in evaluation.book), Fraction(0))
        return {
            "book": {
                **mean_stats(book_values(evaluation.book), [m.month for m in evaluation.book]),
                "net_bp_per_book_month": float(amounts / len(evaluation.book)),
                "net_bp_per_unit_month": rate_per_unit(amounts, exposure),
                "net_usd_per_book_month": float(amounts / len(evaluation.book) * UNIT_USD),
            },
            "tranches": {"n_tranches": len(evaluation.tranches)},
            "order_size_dv01_usd": UNIT_USD,
            "cost_id": rule.cost_id,
            "decisions": outcome_counts(evaluation),
        }
    return {
        "book": summarize_book(evaluation.book),
        "tranches": tranche_summary(evaluation.tranches),
        "marks_by_source": counts_by_source(evaluation.tranches),
        "decisions": outcome_counts(evaluation),
        "cost_id": rule.cost_id,
        "exclusions": [
            {
                "date": o.decision.session.isoformat(),
                "reason": o.reason,
                "root": o.target.root,
                "named_month": o.target.named,
            }
            for o in evaluation.outcomes
            if o.kind == "excluded"
        ],
    }


def benchmark_difference(a: Evaluation, b: Evaluation) -> Json:
    """Measure a paired difference on exactly the same book calendar."""
    months = [row.month for row in a.book]
    assert months == [row.month for row in b.book]
    return mean_stats(book_values(a.book) - book_values(b.book), months)


def regression(y: FloatArray, r_pct: FloatArray, lag: int | None) -> Json:
    """Fit SSS's separate slopes and intercepts with OLS or calendar HAC errors."""
    keep = np.isfinite(y)
    n = int(keep.sum())
    x = np.asarray(r_pct[keep], dtype=np.float64)
    falls = np.asarray(x <= 0, dtype=np.float64)
    design = np.column_stack([falls, x * falls, 1 - falls, x * (1 - falls)])
    beta, _, rank, _ = np.linalg.lstsq(design, y[keep], rcond=None)
    info: Json = {
        "n_obs": n,
        "n_falls_or_flat": int(falls.sum()),
        "n_rallies": n - int(falls.sum()),
    }
    if rank < 4 or n <= 4:
        return {**info, "fall": None, "rally": None, "status": "insufficient_design_rank_or_df"}
    residuals = y[keep] - design @ beta
    bread = np.linalg.inv(design.T @ design)
    dof = n - 4
    if lag is None:
        covariance = bread * float(residuals @ residuals) / dof
    else:
        score = np.zeros((len(y), 4))
        score[keep] = design * residuals[:, np.newaxis]
        meat = score.T @ score
        for j in range(1, lag + 1):
            xcov = score[j:].T @ score[:-j]
            meat += (1 - j / (lag + 1)) * (xcov + xcov.T)
        covariance = bread @ meat @ bread
    critical = float(stats.t.ppf(0.975, dof))
    for label, j in (("fall", 1), ("rally", 3)):
        slope, se = float(beta[j]), sqrt(max(float(covariance[j, j]), 0))
        info[label] = {
            "slope_bp_per_1pct_es": slope,
            "intercept_bp": float(beta[j - 1]),
            "se": se,
            "t": slope / se if se else None,
            "ci95": [slope - critical * se, slope + critical * se],
            "two_sided_p": float(2 * stats.t.sf(abs(slope / se), dof)) if se else None,
        }
    return {**info, "df": dof, "lag": lag, "status": "ok"}


def slopes_on_draw(r: FloatArray, y: FloatArray) -> tuple[float, float] | None:
    """Compute the two slopes on a bootstrap draw when both are identified."""
    valid = np.isfinite(y)
    xneg, xpos = r[valid & (r <= 0)], r[valid & (r > 0)]
    if len(np.unique(xneg)) < 2 or len(np.unique(xpos)) < 2:
        return None
    neg, pos = xneg - xneg.mean(), xpos - xpos.mean()
    return (
        float((neg @ y[valid & (r <= 0)]) / (neg @ neg)),
        float((pos @ y[valid & (r > 0)]) / (pos @ pos)),
    )


def blocking_slopes(r: FloatArray, y: FloatArray, nw: Json) -> Json:
    """Resample circular blocks of three decision months, keeping ineligible months in the grid."""
    rng = np.random.default_rng(996)
    t = len(y)
    starts = rng.integers(0, t, size=(BOOT_DRAWS, (t + 2) // 3))
    rows = ((starts[:, :, np.newaxis] + np.arange(3)) % t).reshape((BOOT_DRAWS, -1))[:, :t]
    draws = np.asarray([fit for idx in rows if (fit := slopes_on_draw(r[idx], y[idx])) is not None])
    out: Json = {
        "block_months": 3,
        "seed": 996,
        "draws": BOOT_DRAWS,
        "identified_draws": len(draws),
    }
    if not len(draws) or nw["status"] != "ok":
        return out | {"fall": None, "rally": None}
    for i, label in enumerate(("fall", "rally")):
        estimate = float(nw[label]["slope_bp_per_1pct_es"])
        values = draws[:, i]
        sd = float(values.std(ddof=1))
        out[label] = {
            "slope_bp_per_1pct_es": estimate,
            "se": sd,
            "t": estimate / sd if sd else None,
            "ci95_percentile": np.quantile(values, [0.025, 0.975]).tolist(),
            "two_sided_centered_p": float(
                (1 + (np.abs(values - estimate) >= abs(estimate)).sum()) / (len(values) + 1)
            ),
        }
    return out


def sss_slopes(decisions: Sequence[Decision], market: Market) -> Json:
    """Regress the full-unit H1 change on down and up ES months, including rallies."""
    response = np.full(len(decisions), np.nan, dtype=np.float64)
    missing: dict[str, str] = {}
    for i, d in enumerate(decisions):
        if d.gate.on("base"):
            result = stir_path(market, d, BASE, target_for(d, BASE))
            if result.path is None:
                missing[d.session.isoformat()] = result.reason
            else:
                response[i] = float(result.path.total_bp)
    r = np.asarray([d.signal.adjusted * 100 for d in decisions])
    mods = np.asarray([d.session.month % 3 for d in decisions])
    nw = regression(response, r, lag=2)
    return {
        "nw_lag2": nw,
        "non_overlapping_ols": {
            str(i): regression(response[mods == i], r[mods == i], lag=None) for i in range(3)
        },
        "circular_block_bootstrap": blocking_slopes(r, response, nw),
        "eligible_unmarked": missing,
        "decision_slots": len(decisions),
    }


def mdp2_mark_audit(primary: Evaluation, market: Market) -> Json:
    """Compare distinct used MDP 2 era C1 marks with their same-contract settlements."""
    used = {
        (t.target.root, m.day, m.key): (t.fill.contract, m)
        for t in primary.tranches
        for m in t.fill.month_marks
        if MDP2_START <= m.day <= MDP2_END
    }
    counts: Counter[str] = Counter(compared=0, already_settlement=0, no_matching_settlement=0)
    beyond: list[Json] = []
    for (root, day, key), (contract, mark) in sorted(used.items()):
        assert contract is not None
        if mark.row.source == "settlement":
            counts["already_settlement"] += 1
        elif (settlement := read_mark(market.settles[root], day, key)) is None:
            counts["no_matching_settlement"] += 1
        else:
            counts["compared"] += 1
            if abs(Fraction(mark.quote - settlement.quote, POINT_NANO)) > contract.tick:
                beyond.append(
                    {"date": day.isoformat(), "contract": key[1], "source": mark.row.source}
                )
    return {"unique_mdp2_marks": len(used), **counts, "over_one_tick": len(beyond), "dates": beyond}


def shadow_audit(ge: Evaluation, sr3: Evaluation, market: Market) -> Json:
    """Pair GE and SR3 by reference quarter, including a settlement-vs-settlement comparison."""
    cohort = {
        t.decision.month: t
        for t in ge.tranches
        if t.target.root == "GE" and t.decision.session >= SHADOW_START
    }
    pairs: list[Json] = []
    for shadow in sr3.tranches:
        base = cohort[shadow.decision.month]
        assert base.target.named == shadow.target.named
        assert base.q == shadow.q
        assert base.path.entry.day == shadow.path.entry.day
        assert base.path.exit.day == shadow.path.exit.day
        ge_settle = stir_path(
            market, base.decision, replace(BASE, settlement_only=True), base.target
        )
        ge_settle_bp = None
        if ge_settle.path and ge_settle.exit and ge_settle.exit.day == shadow.path.exit.day:
            ge_settle_bp = float(ge_settle.path.total_bp)
        ge_c1_bp = float(base.path.total_bp)
        sr3_bp = float(shadow.path.total_bp)
        pairs.append(
            {
                "date": base.decision.session.isoformat(),
                "exit": base.path.exit.day.isoformat(),
                "named_month": base.target.named,
                "ge_contract": base.path.entry.key[1],
                "sr3_contract": shadow.path.entry.key[1],
                "q": float(base.q),
                "ge_c1_delta_bp": ge_c1_bp,
                "ge_settlement_delta_bp": ge_settle_bp,
                "sr3_settlement_delta_bp": sr3_bp,
                "ge_c1_minus_sr3_delta_bp": ge_c1_bp - sr3_bp,
                "ge_settlement_minus_sr3_delta_bp": None
                if ge_settle_bp is None
                else ge_settle_bp - sr3_bp,
                "ge_c1_minus_sr3_net_bp": float(base.net - shadow.net),
            }
        )
    differences = [p["ge_c1_minus_sr3_delta_bp"] for p in pairs]
    matched = [
        p["ge_settlement_minus_sr3_delta_bp"]
        for p in pairs
        if p["ge_settlement_minus_sr3_delta_bp"] is not None
    ]
    return {
        "eligible_ge": len(cohort),
        "matched": len(pairs),
        "settlement_pairs": len(matched),
        "mean_ge_c1_minus_sr3_delta_bp": fsum(differences) / len(differences)
        if differences
        else None,
        "mean_ge_settlement_minus_sr3_delta_bp": fsum(matched) / len(matched) if matched else None,
        "pairs": pairs,
    }


def event_audit(
    primary: Evaluation, events: Sequence[Statement], changes: Sequence[PolicyChange]
) -> Json:
    """Attach policy statements and target-range actions to the five largest episodes."""
    rankings = {
        "by_net": sorted(primary.tranches, key=lambda t: t.net, reverse=True)[:5],
        "by_weight": sorted(primary.tranches, key=lambda t: t.q, reverse=True)[:5],
    }
    return {
        name: [
            {
                **trade_record(t),
                "statements": [
                    {
                        "date": event.day.isoformat(),
                        "time_et": event.time_et,
                        "scheduled": event.scheduled,
                    }
                    for event in events
                    if clock(t.path.entry.day) < event.instant() <= clock(t.path.exit.day)
                ],
                "effective_target_changes": [
                    {**asdict(change), "day": change.day.isoformat()}
                    for change in changes
                    if t.path.entry.day < change.day <= t.path.exit.day
                ],
            }
            for t in trades
        ]
        for name, trades in rankings.items()
    }


def correlation(xs: Sequence[float], ys: Sequence[float]) -> Json:
    """Compute a descriptive Pearson correlation over matched calendar months."""
    n = len(xs)
    assert n == len(ys)
    rho = (
        finite(float(np.corrcoef(xs, ys)[0, 1])) if n >= 3 and min(np.std(xs), np.std(ys)) else None
    )
    return {"months": n, "pearson_r": rho}


def portfolio_fit(primary: Mapping[str, Evaluation], equity: Equity, tape: Tape) -> Json:
    """Compare with the published development and validation books of the peer studies."""
    paths = {
        "FOMC-1 H1": ("FOMC-1/claude/events_h1.csv", "date"),
        "EOM-1 ZN": ("EOM-1/claude/events_zn.csv", "month_end"),
    }
    result: dict[str, Json] = {sample: {} for sample in SAMPLES}
    for peer, (relative, date_col) in paths.items():
        p = ROOT / "research/signals" / relative
        with p.open(newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["window"] in SAMPLES]
        for sample in SAMPLES:
            logged = [r for r in rows if r["window"] == sample and day_of(r[date_col]) < CUT]
            net_by_month: dict[Month, float] = defaultdict(float)
            for row in logged:
                m = month_of(day_of(row[date_col]))
                value = row["net_bp"]
                if value and isfinite(float(value)):
                    net_by_month[m] += float(value)
            first = min(month_of(day_of(r[date_col])) for r in logged)
            last = max(month_of(day_of(r[date_col])) for r in logged)
            if peer == "FOMC-1 H1":
                last = month_of(date(2018 if sample == "development" else 2022, 12, 1))
            matches = [
                (row, net_by_month[row.month])
                for row in primary[sample].book
                if first <= row.month <= last
            ]
            describe = {}
            for label, signal_filter in (
                ("all", None),
                ("es_full_down", "full"),
                ("es_adjusted_down", "adjusted"),
            ):
                paired = [
                    (float(row.net), other)
                    for row, other in matches
                    if signal_filter is None
                    or getattr(equity.signal(tape, row.month), signal_filter) < 0
                ]
                describe[label] = correlation([x for x, _ in paired], [y for _, y in paired])
            result[sample][peer] = {
                "first_overlap": month_label(matches[0][0].month),
                "last_overlap": month_label(matches[-1][0].month),
                **describe,
            }
    return result


def audit_decisions(
    decisions: Sequence[Decision], equity: Equity, market: Market, macro: Macro
) -> Json:
    """Corrupt every future ES close and independently truncate each macro input."""
    tested = 0
    scheduled = set()
    tape = market.bars["ES"]
    for d in decisions:
        when = clock(d.session)
        changed, n = tape.corrupt(when, publication=True)
        tested += n
        i = bisect_left(macro.effr_dates, d.session)
        prefix = Macro(
            effr_dates=macro.effr_dates[:i],
            effr_pct=macro.effr_pct[:i],
            cpi={m: v for m, v in macro.cpi.items() if m <= d.month - 2},
            changes=tuple(change for change in macro.changes if change.day <= d.session),
        )
        updated = replace(
            d, signal=equity.signal(changed, d.month), gate=gate_inputs(d.session, prefix)
        )
        assert updated.signal == d.signal
        assert updated.gate == d.gate
        assert d.gate.effr_date < d.session
        assert d.gate.cpi_month <= d.month - 2
        if d.gate.last_target_change:
            assert d.gate.last_target_change <= d.session
        assert target_for(updated, BASE) == target_for(d, BASE)
        assert size(updated, BASE) == size(d, BASE)
        for link in equity.links[d.month]:
            for event in equity.omit.get(link.session, ()):
                if event.instant() > when:
                    assert event.scheduled, f"Unscheduled future statement affects {d.session}"
                    scheduled.add((link.session.isoformat(), event.day.isoformat()))
    return {
        "decisions_checked": len(decisions),
        "future_es_closes_corrupted": tested,
        "gates_checked_through_allowed_dates": len(decisions),
        "scheduled_statement_after_decision_excludes_preceding_session": sorted(scheduled),
        "unscheduled_future_exclusions": 0,
    }


def corrupt_stir(market: Market, cutoff: pd.Timestamp, *, publication: bool) -> tuple[Market, int]:
    """Change all STIR input prices strictly after the chosen exit cutoff."""
    altered_bars = {
        root: market.bars[root].corrupt(cutoff, publication=publication) for root in eqs1.STIR_ROOTS
    }
    altered_settles = {
        root: tape.corrupt(cutoff, publication=publication) for root, tape in market.settles.items()
    }
    count = sum(n for _, n in altered_bars.values()) + sum(n for _, n in altered_settles.values())
    return (
        replace(
            market,
            bars={**market.bars, **{root: tape for root, (tape, _) in altered_bars.items()}},
            settles={root: tape for root, (tape, _) in altered_settles.items()},
        ),
        count,
    )


def audit_exits(trades: Sequence[Tranche], market: Market) -> Json:
    """Reprice each trade after corrupting future quotes by session and publication clock."""
    future = 0
    published_future = 0
    strict_exceptions = []
    late_marks = []
    for trade in trades:
        cutoff = clock(trade.path.exit.day)
        economic, n = corrupt_stir(market, cutoff, publication=False)
        future += n
        basis = evaluate(trade.decision, economic, BASE, None, None).tranche
        assert basis is not None
        assert basis.net == trade.net
        assert basis.path.changes_bp == trade.path.changes_bp
        del economic
        reported, n = corrupt_stir(market, cutoff, publication=True)
        published_future += n
        strict = evaluate(trade.decision, reported, BASE, None, None).tranche
        assert strict is not None
        for i, mark in enumerate(trade.fill.month_marks):
            if mark.row.source == "settlement" and mark.row.at > clock(mark.day):
                late_marks.append(
                    {
                        "decision": trade.decision.session.isoformat(),
                        "session": mark.day.isoformat(),
                        "contract": mark.key[1],
                        "vendor_recorded_at_utc": mark.row.at.isoformat(),
                        "role": "entry"
                        if i == 0
                        else "exit"
                        if i == len(trade.fill.month_marks) - 1
                        else "interior",
                    }
                )
        if strict.net != trade.net or strict.path.changes_bp != trade.path.changes_bp:
            assert any(
                m.row.source == "settlement" and m.row.at > cutoff for m in trade.fill.month_marks
            )
            strict_exceptions.append(trade.decision.session.isoformat())
    return {
        "tranches_checked": len(trades),
        "future_stir_prices_corrupted_by_session": future,
        "future_stir_prices_corrupted_by_vendor_clock": published_future,
        "strict_exit_clock_exceptions": strict_exceptions,
        "late_published_book_marks": late_marks,
    }


def grid_audit(grid: Grid) -> Json:
    """Expose skipped sessions and any incoming predecessor older than the prior C1 mark."""
    return {
        "grid_sessions": len(grid.sessions),
        "front_sessions_without_c1": [s.isoformat() for s in grid.missing],
        "roll_links": sum(link.rolls for link in grid.links),
        "earlier_same_contract_fallbacks": [
            {
                "return_session": link.session.isoformat(),
                "prior_c1": link.preceding_grid_session.isoformat(),
                "used_mark": link.earlier_mark_session.isoformat(),
                "contract": link.key[1],
            }
            for link in grid.links
            if link.preceding_grid_session != link.earlier_mark_session
        ],
    }


def self_test() -> None:
    """Check bar boundaries, roll identity, causality and regression on known answers."""
    assert clock(date(2019, 3, 8)).hour == 20
    assert clock(date(2019, 3, 11)).hour == 19
    day = date(2019, 3, 11)
    minutes = pd.DataFrame(
        {
            "session_date": [day] * 4,
            "instrument_id": [1, 1, 1, 2],
            "symbol": ["A", "A", "A", "B"],
            "minute": [898, 899, 900, 898],
            "close_at": [clock(day, 14, 59), clock(day), clock(day, 15, 1), clock(day, 14, 59)],
        }
    )
    marks = selected_bar_rows(minutes, HOUR_END)
    assert marks[(day, (1, "A"))].index == 1
    assert marks[(day, (2, "B"))].source == "bar_1400_1458"
    days = pd.bdate_range("2019-03-01", periods=16, tz="UTC")
    toy = pd.DataFrame({"value": np.arange(100, 116, dtype=float)}, index=days)
    assert_causal(lambda x: x["value"].div(x["value"].shift(1)) - 1, toy)
    toy_prices = np.asarray([100, 210, 220, 230], dtype=np.int64)
    links = [
        Link(
            session=date(2019, 3, j),
            preceding_grid_session=date(2019, 3, j - 1),
            earlier_mark_session=date(2019, 3, j - 1),
            key=(2, "incoming"),
            current_index=curr,
            prior_index=prior,
            rolls=j == 2,
        )
        for j, prior, curr in [(2, 1, 2), (3, 2, 3)]
    ]
    signal = equity_signal(toy_prices, links, {date(2019, 3, 2): ()}, None)
    np.testing.assert_allclose([signal.adjusted, signal.full], [230 / 220 - 1, 230 / 210 - 1])
    r = np.array([-6, -4, -2, -1, 1, 2, 3, 4], dtype=float)
    y = np.where(r < 0, 1 - 2 * r, -1 + 3 * r)
    fit = regression(y, r, None)
    np.testing.assert_allclose(
        [fit["fall"]["slope_bp_per_1pct_es"], fit["rally"]["slope_bp_per_1pct_es"]], [-2, 3]
    )


type RunKey = tuple[str, str]


def all_rules(
    windows: Mapping[str, tuple[Decision, ...]], market: Market
) -> tuple[dict[str, Evaluation], dict[RunKey, tuple[Rule, Evaluation]]]:
    """Evaluate every registered variant in its declared sample."""
    primary = {sample: run_rule(BASE, ds, market) for sample, ds in windows.items()}
    runs = {(sample, BASE.candidate): (BASE, value) for sample, value in primary.items()}
    zt_cost = Fraction(
        str(desk_cost.load(eqs1.study_dir() / "desk_cost.toml")["ZT"].order_cost_bp(3.0))
    )
    for sample, ds in windows.items():
        shadow_cohort = {
            t.decision.month
            for t in primary[sample].tranches
            if t.target.root == "GE" and t.decision.session >= SHADOW_START
        }
        rules = (*BENCHMARKS, *DIAGNOSTICS, *(SECONDARIES if sample == "development" else ()))
        for rule in rules:
            if rule.candidate == "D/no-g2" and sample == "development":
                continue
            eligible = shadow_cohort if rule.instrument == "shadow" else None
            ev = run_rule(rule, ds, market, zt_cost=zt_cost, eligible=eligible)
            runs[(sample, rule.candidate)] = rule, ev
    return primary, runs


def deflated_sharpe(runs: Mapping[RunKey, tuple[Rule, Evaluation]]) -> Json:
    """Apply the distinct-candidate Sharpe penalty to each H1 monthly book."""
    n_candidates = len({candidate for _, candidate in runs})
    kit = toolkit()
    out = {}
    for sample in SAMPLES:
        values = [
            kit["sharpe"](book_values(ev.book), 1.0)["sr"]
            for (name, _), (_, ev) in runs.items()
            if name == sample
        ]
        observed = [val for val in values if isfinite(val)]
        across = float(np.std(observed, ddof=1)) if len(observed) > 1 else None
        primary = runs[(sample, BASE.candidate)][1]
        out[sample] = {
            **kit["dsr"](book_values(primary.book), n_candidates, across),
            "registered_candidates_in_window": len(values),
            "finite_sharpes_in_window": len(observed),
        }
    return out


def secondaries(runs: Mapping[RunKey, tuple[Rule, Evaluation]]) -> Json:
    """Use one-sided HAC normal p-values and Holm correction for the six tests."""
    summaries = {
        rule.candidate: compact_rule(runs[("development", rule.candidate)][1], rule)
        for rule in SECONDARIES
    }
    ts = [summary["book"]["nw_t"] for summary in summaries.values()]
    ps = [float(stats.norm.sf(t)) if t is not None else 1.0 for t in ts]
    holm = toolkit()["adjust_pvalues"](ps, method="holm")
    return {
        candidate: {**summary, "one_sided_p": p, "holm_one_sided_p": h}
        for (candidate, summary), p, h in zip(summaries.items(), ps, holm, strict=True)
    }


def kills(primary: Mapping[str, Json], comparator: Json) -> Json:
    """Apply the registration's three rejecting tests and three conditional use caps."""
    dev, val = (primary[sample] for sample in SAMPLES)
    d, v = dev["book"], val["book"]
    benchmark = comparator["net_bp_per_unit_month"]
    first = d["net_bp_per_book_month"] > 0 and d["nw_t"] is not None and d["nw_t"] >= 1.5
    second = benchmark is not None and d["net_bp_per_unit_month"] > benchmark
    third = v["net_bp_per_book_month"] > 0
    pass_first_three = first and second and third
    d_cap = dev["routes"]["four_quarters"]["mean_net_bp_per_tranche"]
    v_cap = val["routes"]["four_quarters"]["mean_net_bp_per_tranche"]
    with_no_best = dev["concentration"]["mean_net_bp_per_book_month_without_best"]
    stress = d["stress"]["net_bp_per_book_month"]
    caps = [all(x is not None and x > 0 for x in (d_cap, v_cap)), with_no_best > 0, stress > 0]
    status = "rejected" if not pass_first_three else "l1_pass" if all(caps) else "watch_cap"
    return {
        "verdict": status,
        "1_development": {
            "verdict": "pass" if first else "reject",
            "mean_net_bp": d["net_bp_per_book_month"],
            "nw_t": d["nw_t"],
        },
        "2_unconditional": {
            "verdict": "pass" if second else "reject",
            "h1_net_bp_per_unit_month": d["net_bp_per_unit_month"],
            "benchmark_net_bp_per_unit_month": benchmark,
        },
        "3_validation": {
            "verdict": "pass" if third else "reject",
            "mean_net_bp": v["net_bp_per_book_month"],
        },
        "4_use_regime": {
            "verdict": cap_verdict(pass_first_three, caps[0]),
            "development_mean_net_bp_per_tranche": d_cap,
            "validation_mean_net_bp_per_tranche": v_cap,
        },
        "5_concentration": {
            "verdict": cap_verdict(pass_first_three, caps[1]),
            "development_mean_bp_without_best": with_no_best,
        },
        "6_tick_stress": {
            "verdict": cap_verdict(pass_first_three, caps[2]),
            "development_stress_bp_per_book_month": stress,
        },
        "7_l1_to_l2": {
            "verdict": "eligible_for_blind_l2_review" if pass_first_three else "reject_at_l1",
            "holdout": "unrun",
            "forward": "unrun",
        },
    }


def cap_verdict(applicable: bool, clear: bool) -> str:
    """Return a conditional cap verdict."""
    return ("pass" if clear else "watch_cap") if applicable else "not_applicable"


def calendar_summary(events: Sequence[Statement]) -> Json:
    """Cross-check calendar scope while taking exclusions only from the frozen event list."""
    other = eqs1.fomc_dates()
    require_pre_cut(day_of(x) for x in other["date"])
    statement_days = {s.day.isoformat() for s in events}
    other_days = set(other.loc[other["kind"] != "minutes", "date"])
    return {
        "scheduled_events": sum(e.scheduled for e in events),
        "unscheduled_events": sum(not e.scheduled for e in events),
        "event_only_statement_dates": sorted(statement_days - other_days),
        "dates_table_only_statement_dates": sorted(other_days - statement_days),
    }


def build_results(
    windows: Mapping[str, tuple[Decision, ...]],
    equity: Equity,
    market: Market,
    macro: Macro,
    events: Sequence[Statement],
    *,
    primary: Mapping[str, Evaluation],
    runs: Mapping[RunKey, tuple[Rule, Evaluation]],
) -> Json:
    """Calculate the registered tests and assemble a price-free results document."""
    h1 = {sample: full_primary(ev) for sample, ev in primary.items()}
    benchmarks: dict[str, Json] = {}
    details: dict[str, Json] = {}
    for sample, ev in primary.items():
        peers = {rule.candidate: runs[(sample, rule.candidate)][1] for rule in BENCHMARKS}
        benchmarks[sample] = {
            "a_zero_bp_per_book_month": 0,
            **{rule.candidate: compact_rule(peers[rule.candidate], rule) for rule in BENCHMARKS},
            "h1_minus_rally": benchmark_difference(ev, peers["B/rally"]),
            "h1_minus_symmetric": benchmark_difference(ev, peers["B/symmetric"]),
        }
        diag = {
            item.candidate: compact_rule(runs[(sample, item.candidate)][1], item)
            for item in DIAGNOSTICS
            if (sample, item.candidate) in runs
        }
        details[sample] = {
            "variants": diag,
            "sss_slopes": sss_slopes(windows[sample], market),
            "mdp2": mdp2_mark_audit(ev, market),
            "sr3_shadow_pairs": shadow_audit(ev, runs[(sample, "D/sr3-shadow")][1], market),
            "events": event_audit(ev, events, macro.changes),
        }
    decisions = tuple(d for window in windows.values() for d in window)
    return {
        "study": eqs1.NAME.upper(),
        "run_id": RUN_ID,
        "cost_id": "tick-v1",
        "unit_dv01_usd": UNIT_USD,
        "h1": h1,
        "benchmarks": benchmarks,
        "secondaries": secondaries(runs),
        "diagnostics": details,
        "deflated_sharpe": deflated_sharpe(runs),
        "portfolio_fit": portfolio_fit(primary, equity, market.bars["ES"]),
        "kill_criteria": kills(h1, benchmarks["development"]["B/unconditional"]["book"]),
        "n_variants_evaluated": len({candidate for _, candidate in runs}),
        "n_variant_window_evaluations": len(runs),
        "exclusion_table": {sample: outcome_counts(ev) for sample, ev in primary.items()},
        "calendar": calendar_summary(events),
        "grid_coverage": {"ES": grid_audit(market.es_grid), "ZT": grid_audit(market.zt_grid)},
        "invalid_settlement_rows_by_root": {
            root: tape.discarded_invalid for root, tape in market.settles.items()
        },
        "causality": {
            "decisions": audit_decisions(decisions, equity, market, macro),
            "exits": audit_exits(tuple(t for ev in primary.values() for t in ev.tranches), market),
        },
    }


def event_row(outcome: Outcome, sample: str, market: Market) -> Json:
    """Flatten a single primary decision, without source prices."""
    d, gate, t = outcome.decision, outcome.decision.gate, outcome.tranche
    fill, target = outcome.fill, outcome.target
    entry = fill.entry if fill else None
    exit_mark = fill.exit if fill else None
    planned = market.ends.get(d.month + BASE.hold)
    named = None if target.named is None else f"{target.named[0]:04d}-{target.named[1]:02d}"
    c: Contract | None
    if fill and fill.contract:
        c = fill.contract
    else:
        c = None if target.named is None else market.resolve(target.root, target.named, d.session)
    return {
        "decision_date": d.session.isoformat(),
        "window": sample,
        "effr_pct": gate.effr_pct,
        "effr_observation_date": gate.effr_date.isoformat(),
        "core_cpi_yoy_pct": gate.cpi_pct,
        "cpi_reference_month": month_label(gate.cpi_month),
        "core_cpi_yoy_six_months_prior_pct": gate.cpi_six_months_prior_pct,
        "last_effective_hike": gate.last_hike,
        "last_effective_target_change": gate.last_target_change,
        "hiking": gate.hiking,
        "rising": gate.rising,
        "g2_on": gate.on("base"),
        "routed_eight_quarters": target.quarters == 8,
        "r_m": d.signal.adjusted,
        "es_full_month_return": d.signal.full,
        "es_return_sessions": d.signal.daily_count,
        "excluded_fomc_sessions": d.signal.removed_count,
        "outcome": outcome.kind,
        "reason": outcome.reason,
        "root": target.root,
        "named_month": named,
        "contract": c.key[1] if c else None,
        "entry_session": entry.day.isoformat() if entry else None,
        "planned_exit_session": planned,
        "exit_session": exit_mark.day.isoformat() if exit_mark else None,
        "entry_mark_source": entry.row.source if entry else None,
        "exit_mark_source": exit_mark.row.source if exit_mark else None,
        "q": float(t.q) if t else 0.0,
        "delta_R_bp": float(t.path.total_bp) if t else None,
        "gross_bp": float(t.gross) if t else 0.0,
        "cost_bp": float(t.cost) if t else 0.0,
        "net_bp": float(t.net) if t else 0.0,
    }


def book_row(row: BookMonth, sample: str, market: Market) -> Json:
    """Flatten one primary book month, at USD 3k DV01 per unit."""
    return {
        "window": sample,
        "book_month": month_label(row.month),
        "month_end_session": market.ends[row.month].isoformat(),
        "open_tranches": row.n_open,
        "exposure_units": float(row.exposure),
        "gross_bp": float(row.gross),
        "cost_bp": float(row.cost),
        "net_bp": float(row.net),
        "stress_net_bp": float(row.stress_net),
        "net_usd": float(row.net * UNIT_USD),
    }


def trial_rows(runs: Mapping[RunKey, tuple[Rule, Evaluation]]) -> Iterable[Json]:
    """Write one primary metric per registered candidate and window."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for (sample, candidate), (rule, ev) in runs.items():
        excluded = outcome_counts(ev)["excluded"]
        yield {
            "candidate_id": f"EQS-1/{candidate}",
            "run_id": RUN_ID,
            "sample": sample,
            "metric": "net_bp_per_book_month",
            "value": float(sum(row.net for row in ev.book) / len(ev.book)),
            "unit": "bp_of_rate_times_units_per_book_month",
            "n_obs": len(ev.book),
            "cost_id": rule.cost_id,
            "code": code,
            "status": "ok",
            "note": f"{len(ev.tranches)} tranches; mark exclusions {json.dumps(excluded)}",
        }


def write_csv(name: str, rows: Sequence[Json]) -> None:
    """Write a deterministic CSV within the deliverable directory."""
    with (HERE / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(
    results: Json,
    primary: Mapping[str, Evaluation],
    runs: Mapping[RunKey, tuple[Rule, Evaluation]],
    market: Market,
) -> None:
    """Write the four computed study artifacts."""
    (HERE / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    write_csv(
        "events.csv",
        [
            event_row(outcome, sample, market)
            for sample, ev in primary.items()
            for outcome in ev.outcomes
        ],
    )
    write_csv(
        "book.csv",
        [book_row(row, sample, market) for sample, ev in primary.items() for row in ev.book],
    )
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(trial, allow_nan=False) + "\n" for trial in trial_rows(runs))
    )


def main() -> None:
    """Run the known-answer checks and the development/validation replication."""
    self_test()
    manifest = eqs1.manifest()
    if manifest["study"] != "EQS-1" or day_of(manifest["span"][1]) > CUT:
        raise ValueError("The frozen EQS-1 extract is required")
    market, macro = load_market(), load_macro()
    events = statements(eqs1.fomc_events())
    equity, windows = build_decisions(market, macro, events, manifest)
    primary, runs = all_rules(windows, market)
    results = build_results(windows, equity, market, macro, events, primary=primary, runs=runs)
    write_outputs(results, primary, runs, market)
    print("EQS-1 primary decision counts by window and reason")
    print(json.dumps(results["exclusion_table"], indent=2))


if __name__ == "__main__":
    main()
