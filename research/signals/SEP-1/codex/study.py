"""SEP-1 and DOT-1 independent L1 replication on the frozen, pre-2023 extract.

Run from the repository root with `uv run --locked python research/signals/SEP-1/codex/study.py`.
All positions are USD 3k DV01 units, positive for short futures. Only derived quantities are
exported. The bar and settlement tapes stay in memory, including during the causality replay.
"""

import csv
import hashlib
import importlib.util
import json
import math
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time
from functools import cache, partial
from itertools import pairwise
from pathlib import Path
from types import ModuleType
from typing import Any, Literal
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import statsmodels.api as sm
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import eqs1, sep1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RUN_ID = "codex-r1-20261206"
NY = ZoneInfo("America/New_York")
CUT = date(2023, 1, 1)
SAMPLES = ("development", "validation")
MONTH_CODES = "FGHJKMNQUVXZ"
PRICE_COLUMNS = ["open", "high", "low", "close"]
DV01_USD = 3_000.0
FEE_USD = 2.50
ZT_DURATION = 1.9
ZT_USD_PER_POINT = 2_000.0
STIR_USD_PER_BP = {"GE": 25.0, "SR3": 25.0, "ZQ": 41.67}
REGIME_CUT = date(2015, 9, 1)
LONG_HOLD = date(2019, 12, 11)
H1 = "H1/base"
H2 = "H2/dot1"
SECONDARIES = (
    "S1/current-year-zq",
    "S2/hold20",
    "S3/surprise",
    "S4/zt",
    "S5/dot1-t20",
    "S6/dot1-threshold15",
)
BENCHMARKS = ("B/reaction", "B/trend6w", "B/stale-dots", "B/standing-short")
DIAGNOSTICS = (
    "D/cycle-book",
    "D/no-basis",
    "D/basis-only",
    "D/effr-only",
    "D/settlement-marks",
    "D/hold40",
    "D/dot1-t40",
)

type Month = tuple[int, int]
type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Source = Literal["14:59", "earlier_bar", "settlement"]
type Json = bool | str | int | float | list[Json] | dict[str, Json] | None
type JsonObject = dict[str, Json]


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """The month in the symbol and the historical expiry month, both (year, month)."""

    root: str
    named: Month
    expiry: Month


@dataclass(frozen=True, slots=True, kw_only=True)
class Identity:
    """A vendor key that must also match a session within its dated definition."""

    root: str
    iid: int
    symbol: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Definition:
    """Definition of a dated symbol, with minimum price increment in price points."""

    key: Identity
    start: date
    end: date
    tick_px: float
    contract: Contract | None

    def covers(self, day: date) -> bool:
        """Check whether the session lies in this symbol's lifetime."""
        return self.start <= day <= self.end


@dataclass(frozen=True, slots=True, kw_only=True)
class Listed:
    """Definition fields used to reconstruct the named month before a conversion."""

    key: Identity
    activation: date
    first: date
    last: date
    expiry: date
    tick_px: float


def _symbols(contract: Contract) -> tuple[str, str]:
    year, month = contract.named
    prefix = f"{contract.root}{MONTH_CODES[month - 1]}"
    return f"{prefix}{year % 10}", f"{prefix}{year % 100:02d}"


def _date_month(day: date) -> Month:
    return day.year, day.month


def _listed_contract(row: Listed) -> Contract | None:
    root = row.key.root
    if root == "ZT":
        return None
    month_number = row.expiry.year * 12 + row.expiry.month - 1 - (3 if root == "SR3" else 0)
    year, month0 = divmod(month_number, 12)
    named = year, month0 + 1
    contract = Contract(root=root, named=named, expiry=eqs1.expiry_month(root, named))
    return contract if row.key.symbol in _symbols(contract) else None


def _definitions(
    raw: pd.DataFrame,
) -> tuple[dict[Identity, Definition], dict[Contract, list[Definition]], set[Identity]]:
    columns = [
        "root",
        "instrument_id",
        "raw_symbol",
        "activation",
        "first_seen",
        "last_seen",
        "expiration",
        "min_price_increment",
    ]
    listings = [
        Listed(
            key=Identity(root=str(root), iid=int(iid), symbol=str(symbol)),
            activation=pd.Timestamp(activation).date(),
            first=pd.Timestamp(first).date(),
            last=pd.Timestamp(last).date(),
            expiry=pd.Timestamp(expiry).date(),
            tick_px=float(tick),
        )
        for root, iid, symbol, activation, first, last, expiry, tick in raw[columns].itertuples(
            index=False, name=None
        )
        if pd.notna(activation)
        and pd.notna(expiry)
        and pd.notna(first)
        and pd.notna(last)
        and pd.Timestamp(first).date() < CUT
    ]
    groups: defaultdict[tuple[str, int, date], list[Listed]] = defaultdict(list)
    for row in listings:
        groups[row.key.root, row.key.iid, row.activation].append(row)
    by_key: dict[Identity, Definition] = {}
    by_contract: defaultdict[Contract, list[Definition]] = defaultdict(list)
    reconstructed: set[Identity] = set()
    for row in listings:
        contract = _listed_contract(row)
        expiry = row.expiry
        if row.key.root != "ZT" and contract is None:
            # Use an earlier listing alias for the same series if the retained definition's
            # expiry was overwritten. The observed symbol must encode the alias's named month.
            aliases = {
                (earlier, alias.expiry)
                for alias in groups[row.key.root, row.key.iid, row.activation]
                if alias.first < row.first
                and (earlier := _listed_contract(alias)) is not None
                and row.key.symbol in _symbols(earlier)
            }
            if len(aliases) == 1:
                contract, expiry = aliases.pop()
                reconstructed.add(row.key)
        definition = Definition(
            key=row.key,
            start=max(row.activation, row.first),
            end=min(row.last, expiry),
            tick_px=row.tick_px,
            contract=contract,
        )
        assert row.key not in by_key
        by_key[row.key] = definition
        if contract is not None:
            by_contract[contract].append(definition)
    return by_key, dict(by_contract), reconstructed


def _ns(stamp: datetime) -> int:
    return int(pd.Timestamp(stamp).as_unit("ns").value)


def _local_stamp(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=NY).astimezone(UTC)


@dataclass(frozen=True, slots=True, kw_only=True)
class Quote:
    """A mark pointer and its UTC availability time. The tape owns the price."""

    definition: Definition
    day: date
    available_ns: int
    source: Source
    row: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """OHLC or settlement prices, in points, ordered by UTC availability."""

    times_ns: IntArray
    prices_px: FloatArray

    def corrupt_after(self, cut_ns: int) -> tuple[Tape, int]:
        """Corrupt all price fields after the cutoff, with no change to earlier rows."""
        split = int(np.searchsorted(self.times_ns, cut_ns, side="right"))
        if split == len(self.times_ns):
            return self, 0
        corrupted = self.prices_px.copy()
        corrupted[split:] *= 2.7
        corrupted[split:] += 321.0
        return replace(self, prices_px=corrupted), (len(self.times_ns) - split) * corrupted.shape[1]


type QuoteMap = dict[tuple[Identity, date], Quote]
type TapeMap = dict[tuple[str, bool], Tape]


@dataclass(frozen=True, slots=True, kw_only=True)
class Quality:
    """Trade-date coverage flags from the extract."""

    blocked: set[tuple[str, date]]
    mdp2_start: date
    mdp2_end: date


def _quality(sessions: Sequence[date], raw: pd.DataFrame) -> Quality:
    blocked = {
        (root, day)
        for lo, hi, root, schema, action in raw[
            ["date_from", "date_to", "root", "schema", "action"]
        ].itertuples(index=False, name=None)
        if action == "exclude" and schema in {"*", "ohlcv-1m"}
        for day in sessions
        if date.fromisoformat(lo) <= day <= date.fromisoformat(hi)
    }
    mdp2 = raw.loc[raw["reason"].str.startswith("MDP 2 era")]
    return Quality(
        blocked=blocked,
        mdp2_start=date.fromisoformat(mdp2["date_from"].item()),
        mdp2_end=date.fromisoformat(mdp2["date_to"].item()),
    )


def _tape(frame: pd.DataFrame, prices: list[str], availability: pd.Series) -> Tape:
    stamps = pd.DatetimeIndex(availability, tz="UTC").as_unit("ns")
    values = frame[prices].to_numpy(dtype=np.float64, copy=True)
    assert stamps.is_monotonic_increasing
    assert not stamps.hasnans
    assert np.isfinite(values).all()
    return Tape(times_ns=stamps.asi8, prices_px=values)


def _bar_index(
    raw: pd.DataFrame, root: str, definitions: Mapping[Identity, Definition], quality: Quality
) -> tuple[Tape, QuoteMap]:
    frame = raw.sort_values("ts", kind="stable", ignore_index=True)
    local = frame["ts"].dt.tz_convert(NY)
    assert local.dt.hour.eq(14).all()
    assert local.dt.date.eq(frame["session_date"]).all()
    assert local.dt.second.eq(0).all()
    assert (local.dt.date < CUT).all()
    assert not frame.duplicated(["ts", "instrument_id", "symbol"]).any()
    tape = _tape(frame, PRICE_COLUMNS, frame["ts"] + pd.Timedelta(minutes=1))
    assert (tape.prices_px > 0).all()
    selected = frame[["session_date", "instrument_id", "symbol"]].assign(minute=local.dt.minute)
    selected = selected.drop_duplicates(["session_date", "instrument_id", "symbol"], keep="last")
    quotes: QuoteMap = {}
    for row, day, iid, symbol, minute in selected.itertuples(name=None):
        if ("*", day) in quality.blocked or (root, day) in quality.blocked:
            continue
        key = Identity(root=root, iid=int(iid), symbol=str(symbol))
        definition = definitions.get(key)
        if definition is not None and definition.covers(day):
            quotes[key, day] = Quote(
                definition=definition,
                day=day,
                available_ns=int(tape.times_ns[row]),
                source="14:59" if minute == 59 else "earlier_bar",
                row=int(row),
            )
    return tape, quotes


def _settlement_index(
    raw: pd.DataFrame, root: str, definitions: Mapping[Identity, Definition]
) -> tuple[Tape, QuoteMap]:
    assert raw["trade_date"].lt(CUT).all()
    assert not raw.duplicated(["trade_date", "instrument_id", "symbol"]).any()
    frame = raw.sort_values("settle_at", kind="stable", ignore_index=True)
    tape = _tape(frame, ["settle_px"], frame["settle_at"])
    quotes: QuoteMap = {}
    for row, day, iid, symbol in frame[["trade_date", "instrument_id", "symbol"]].itertuples(
        name=None
    ):
        if tape.prices_px[row, 0] <= 0:
            continue
        key = Identity(root=root, iid=int(iid), symbol=str(symbol))
        definition = definitions.get(key)
        if definition is not None and definition.covers(day):
            quotes[key, day] = Quote(
                definition=definition,
                day=day,
                available_ns=int(tape.times_ns[row]),
                source="settlement",
                row=int(row),
            )
    return tape, quotes


@dataclass(frozen=True, slots=True, kw_only=True)
class BasisDay:
    """Three settlement pointers for one complete basis date."""

    quotes: tuple[Quote, Quote, Quote]
    available_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Point-in-time quote lookup on the frozen ZT sessions and dated contract definitions."""

    sessions: tuple[date, ...]
    positions: dict[date, int]
    front: tuple[Identity, ...]
    switches: tuple[int, ...]
    preferred: dict[Contract, list[Definition]]
    bars: QuoteMap
    settlements: QuoteMap
    tapes: TapeMap
    basis: dict[tuple[str, date], BasisDay]
    effr: dict[date, tuple[float, int]]
    quality: Quality
    reconstructed: set[Identity]

    def mark(
        self,
        contract: Contract,
        day: date,
        *,
        settlements_only: bool = False,
        iid: int | None = None,
    ) -> Quote | None:
        """Find that series' C1 mark or its flagged settlement by id, symbol and session."""
        keys = [
            d.key
            for d in self.preferred.get(contract, ())
            if d.covers(day) and (iid is None or d.key.iid == iid)
        ]
        sources = (self.settlements,) if settlements_only else (self.bars, self.settlements)
        for index in sources:
            matches = [index[key, day] for key in keys if (key, day) in index]
            if matches:
                assert len(matches) == 1, f"ambiguous dated mark for {contract} on {day}"
                return matches[0]
        return None

    def price(self, quote: Quote) -> float:
        """Read a matched mark in contract points."""
        tape = self.tapes[quote.definition.key.root, quote.source == "settlement"]
        return float(tape.prices_px[quote.row, -1])

    def change_bp(self, start: Quote, end: Quote) -> float:
        """Read the STIR rate change, bp, using endpoints of one named contract."""
        assert start.definition.contract == end.definition.contract
        assert start.definition.key.iid == end.definition.key.iid
        return 100 * (self.price(start) - self.price(end))

    def corrupt_after(self, cut_ns: int) -> tuple[Market, int]:
        """Replay on tapes with every post-cutoff OHLC or settlement price changed."""
        pairs = {key: tape.corrupt_after(cut_ns) for key, tape in self.tapes.items()}
        return (
            replace(self, tapes={key: tape for key, (tape, _) in pairs.items()}),
            sum(n for _, n in pairs.values()),
        )


def _basis_index(market: Market) -> dict[tuple[str, date], BasisDay]:
    result = {}
    for day in market.sessions:
        named = sep1.basis_named_month(day)
        zq1, zq2 = (
            market.mark(Contract(root="ZQ", named=month, expiry=month), day, settlements_only=True)
            for month in sep1.basis_zq_months(named)
        )
        if zq1 is None or zq2 is None:
            continue
        for root in ("GE", "SR3"):
            contract = Contract(root=root, named=named, expiry=eqs1.expiry_month(root, named))
            if mark := market.mark(contract, day, settlements_only=True):
                quotes = mark, zq1, zq2
                result[root, day] = BasisDay(
                    quotes=quotes, available_ns=max(quote.available_ns for quote in quotes)
                )
    return result


def _effr_index(raw: pd.DataFrame, target: pd.DataFrame) -> dict[date, tuple[float, int]]:
    days: list[date] = raw["date"].dt.date.to_list()
    values: list[float] = raw["effr"].to_list()
    assert all(a < b < CUT for a, b in pairwise(days))
    active_midpoint = {
        day: sep1.target_midpoint_pct(target, day) for day in days if day >= date(2010, 1, 1)
    }
    # EFFR for an observation business day is released at 09:00 NY on the next one.
    return {
        day: (100 * (value - active_midpoint[day]), _ns(_local_stamp(next_day, 9)))
        for (day, next_day), value in zip(pairwise(days), values[:-1], strict=True)
        if day in active_midpoint
    }


def load_market() -> Market:
    """Load only the frozen extract, indexing raw values by date and UTC availability."""
    assert sep1.manifest()["study"] == "SEP-1"
    assert date.fromisoformat(sep1.manifest()["span"][1]) == CUT
    rolls = sep1.rolls().sort_values("session_date")
    assert rolls["root"].eq("ZT").all()
    sessions: tuple[date, ...] = tuple(rolls["session_date"].dt.date)
    assert all(a < b < CUT for a, b in pairwise(sessions))
    front = tuple(
        Identity(root="ZT", iid=int(iid), symbol=str(symbol))
        for iid, symbol in rolls[["front_id", "front_symbol"]].itertuples(index=False, name=None)
    )
    switches = tuple(i for i, (a, b) in enumerate(pairwise(front), 1) if a != b)
    quality = _quality(sessions, pd.read_csv(sep1.study_dir() / "quality.csv", dtype=str))
    definitions, preferred, reconstructed = _definitions(sep1.instruments())
    bars: QuoteMap = {}
    settlements: QuoteMap = {}
    tapes: TapeMap = {}
    for root in sep1.ROOTS:
        tapes[root, False], marks = _bar_index(sep1.bars_1m(root), root, definitions, quality)
        bars.update(marks)
    for root in sep1.STIR_ROOTS:
        tapes[root, True], marks = _settlement_index(sep1.settlements(root), root, definitions)
        settlements.update(marks)
    market = Market(
        sessions=sessions,
        positions={day: i for i, day in enumerate(sessions)},
        front=front,
        switches=switches,
        preferred=preferred,
        bars=bars,
        settlements=settlements,
        tapes=tapes,
        basis={},
        effr=_effr_index(sep1.effr(), sep1.target_range()),
        quality=quality,
        reconstructed=reconstructed,
    )
    return replace(market, basis=_basis_index(market))


@dataclass(frozen=True, slots=True, kw_only=True)
class Adjustments:
    """Rolling basis and EFFR-midpoint means in bp, with the dates used by each mean."""

    basis_bp: float | None
    effr_bp: float | None
    basis_dates: tuple[date, ...]
    effr_dates: tuple[date, ...]


def _mean(x: Sequence[float]) -> float | None:
    return math.fsum(x) / len(x) if len(x) else None


def _adjustments(market: Market, root: str, day: date, cutoff_ns: int) -> Adjustments:
    position = market.positions[day]
    dates = market.sessions[max(position - sep1.BASIS_DAYS, 0) : position]
    complete = {
        d: values
        for d in dates
        if (values := market.basis.get((root, d))) is not None and values.available_ns <= cutoff_ns
    }
    offsets = {
        d: row[0]
        for d in complete
        if (row := market.effr.get(d)) is not None and row[1] <= cutoff_ns
    }
    values_bp = [
        100 * ((market.price(zq1) + market.price(zq2)) / 2 - market.price(quarter))
        for quarter, zq1, zq2 in (value.quotes for value in complete.values())
    ]
    assert all(d < day for d in complete)
    assert all(d < day for d in offsets)
    return Adjustments(
        basis_bp=_mean(values_bp),
        effr_bp=_mean(list(offsets.values())),
        basis_dates=tuple(complete),
        effr_dates=tuple(offsets),
    )


def _gap_bp(
    dot_pct: float, price_px: float, basis_bp: float, effr_bp: float, direction: int = 1
) -> float:
    # Suppress floating point noise below a trillionth of a bp around a literal zero.
    return round(direction * (100 * (dot_pct - (100 - price_px)) + basis_bp + effr_bp), 12)


@dataclass(frozen=True, slots=True, kw_only=True)
class Setup:
    """Calendar and published dots for one named contract and release."""

    event: sep1.SepEvent
    window: str
    contract: Contract
    dot_pct: float | None
    stale_pct: float | None
    stale_release: date | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """A C1 mark, its strictly trailing adjustments, and its signed dot gap in bp."""

    quote: Quote | None
    adjustments: Adjustments | None
    gap_bp: float | None
    reason: str | None

    @property
    def weight(self) -> float | None:
        """Signed short exposure in units of USD 3k DV01."""
        return sep1.gap_weight(self.gap_bp) if self.gap_bp is not None else None


@dataclass(frozen=True, slots=True, kw_only=True)
class Features:
    """Signals for the pre, entry and DOT-1 marks plus release diagnostics, in bp."""

    pre: Signal
    entry: Signal
    decision: Signal
    decision_day: date | None
    reaction_bp: float | None
    revision_bp: float | None
    trend_bp: float | None


def _signal(
    market: Market,
    setup: Setup,
    day: date | None,
    *,
    direction: int = 1,
    settlements_only: bool = False,
    use_basis: bool = True,
    use_effr: bool = True,
    basis_root: str | None = None,
) -> Signal:
    if day is None:
        return Signal(quote=None, adjustments=None, gap_bp=None, reason="fewer_than_10_sessions")
    mark = market.mark(setup.contract, day, settlements_only=settlements_only)
    if use_basis or use_effr:
        cut = mark.available_ns if mark is not None else _ns(_local_stamp(day, 15))
        adjust = _adjustments(market, basis_root or setup.contract.root, day, cut)
    else:
        adjust = None
    gap, reason = None, None
    if setup.dot_pct is None:
        reason = "missing_dot"
    elif mark is None:
        reason = "missing_signal_mark"
    elif use_basis and (adjust is None or len(adjust.basis_dates) < sep1.BASIS_MIN_DAYS):
        reason = "fewer_than_40_basis_dates"
    elif use_effr and (adjust is None or adjust.effr_bp is None):
        reason = "missing_effr_dates"
    else:
        b = adjust.basis_bp if use_basis and adjust is not None else 0.0
        e = adjust.effr_bp if use_effr and adjust is not None else 0.0
        assert b is not None
        assert e is not None
        gap = _gap_bp(setup.dot_pct, market.price(mark), b, e, direction)
    return Signal(quote=mark, adjustments=adjust, gap_bp=gap, reason=reason)


def _decision_day(market: Market, event: sep1.SepEvent, lag: int) -> date | None:
    if lag == sep1.DOT_LAG_SESSIONS:
        return event.dot_decision
    idx = market.positions[event.statement] + lag
    if event.exit is not None and market.positions[event.exit] - idx >= sep1.DOT_MIN_REMAINING:
        return market.sessions[idx]
    return None


def _features(
    market: Market,
    setup: Setup,
    *,
    lag: int = sep1.DOT_LAG_SESSIONS,
    settlements_only: bool = False,
    use_basis: bool = True,
    use_effr: bool = True,
) -> Features:
    event = setup.event
    signal = partial(
        _signal,
        market,
        setup,
        settlements_only=settlements_only,
        use_basis=use_basis,
        use_effr=use_effr,
    )
    pre = signal(event.pre)
    entry = signal(event.entry)
    decision_day = _decision_day(market, event, lag)
    decision = signal(decision_day, direction=-1)
    reaction = (
        market.change_bp(pre.quote, entry.quote)
        if pre.quote is not None and entry.quote is not None
        else None
    )
    trend = (
        market.change_bp(entry.quote, decision.quote)
        if entry.quote is not None and decision.quote is not None
        else None
    )
    revision = (
        100 * (setup.dot_pct - setup.stale_pct)
        if setup.dot_pct is not None and setup.stale_pct is not None
        else None
    )
    return Features(
        pre=pre,
        entry=entry,
        decision=decision,
        decision_day=decision_day,
        reaction_bp=reaction,
        revision_bp=revision,
        trend_bp=trend,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Payoff:
    """Rate or yield bp of P&L, signed/absolute exposure, and exposure in unit-sessions."""

    w: float
    abs_units: float
    unit_sessions: float
    move_bp: float | None
    gross_bp: float
    cost_bp: float
    stress_cost_bp: float

    @property
    def net_bp(self) -> float:
        """Decision-cost net in bp per event."""
        return self.gross_bp - self.cost_bp

    @property
    def stress_net_bp(self) -> float:
        """Stress-cost net in bp per event."""
        return self.gross_bp - self.stress_cost_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One event's accounting, including explicit coverage failures."""

    release: date
    root: str
    entry: Quote | None
    exit: Quote | None
    planned_exit: date | None
    payoff: Payoff | None
    reason: str | None

    @property
    def outcome(self) -> str:
        """Partition every release into traded, zero or excluded."""
        if self.payoff is None:
            assert self.reason is not None
            return "excluded"
        return "traded" if self.payoff.abs_units > 0 else "zero"


def _tick_bp(mark: Quote, multiple: float = 1.0) -> float:
    tick = mark.definition.tick_px
    assert math.isfinite(tick)
    assert tick > 0
    return 100 * tick * multiple + FEE_USD / STIR_USD_PER_BP[mark.definition.key.root]


def _trade(
    market: Market,
    setup: Setup,
    signal: Signal,
    planned_exit: date | None,
    *,
    settlements_only: bool = False,
) -> Trade:
    start, w = signal.quote, signal.weight
    contract = setup.contract
    exit_quote = None
    if start is not None and planned_exit is not None:
        for day in market.sessions[market.positions[planned_exit] :]:
            if _date_month(day) > contract.expiry:
                break
            exit_quote = market.mark(
                contract, day, settlements_only=settlements_only, iid=start.definition.key.iid
            )
            if exit_quote is not None:
                break
    payoff = None
    reason = signal.reason
    if reason is None and exit_quote is None:
        reason = "missing_exit_mark"
    if reason is None:
        assert start is not None
        assert exit_quote is not None
        assert w is not None
        assert start.available_ns < exit_quote.available_ns
        held = market.positions[exit_quote.day] - market.positions[start.day]
        assert held > 0
        move = market.change_bp(start, exit_quote)
        payoff = Payoff(
            w=w,
            abs_units=abs(w),
            unit_sessions=abs(w) * held,
            move_bp=move,
            gross_bp=w * move,
            cost_bp=abs(w) * _tick_bp(start),
            stress_cost_bp=abs(w) * _tick_bp(start, 1.5),
        )
    return Trade(
        release=setup.event.release,
        root=contract.root,
        entry=start,
        exit=exit_quote,
        planned_exit=planned_exit,
        payoff=payoff,
        reason=reason,
    )


def _reweight(
    market: Market, trade: Trade, w: float | None, why: str = "missing_benchmark_signal"
) -> Trade:
    p = trade.payoff
    if p is None:
        return trade
    if w is None:
        return replace(trade, payoff=None, reason=why)
    assert trade.entry is not None
    assert trade.exit is not None
    assert p.move_bp is not None
    held = market.positions[trade.exit.day] - market.positions[trade.entry.day]
    return replace(
        trade,
        payoff=Payoff(
            w=w,
            abs_units=abs(w),
            unit_sessions=held * abs(w),
            move_bp=p.move_bp,
            gross_bp=w * p.move_bp,
            cost_bp=abs(w) * _tick_bp(trade.entry),
            stress_cost_bp=abs(w) * _tick_bp(trade.entry, 1.5),
        ),
    )


def _cycle_book(market: Market, h1: Trade, h2: Trade) -> Trade:
    if h1.payoff is None:
        return h2
    if h2.payoff is None:
        return h1
    assert h1.entry is not None
    assert h2.entry is not None
    assert h1.exit == h2.exit
    assert h1.exit is not None
    a, b, x = h1.entry, h2.entry, h1.exit
    w, w2 = h1.payoff.w, h2.payoff.w
    legs = (a, abs(w)), (b, abs(w2)), (x, abs(w + w2))
    q1 = market.positions[b.day] - market.positions[a.day]
    q2 = market.positions[x.day] - market.positions[b.day]
    p = Payoff(
        w=w,
        abs_units=max(abs(w), abs(w + w2)),
        unit_sessions=abs(w) * q1 + abs(w + w2) * q2,
        move_bp=None,
        gross_bp=h1.payoff.gross_bp + h2.payoff.gross_bp,
        cost_bp=0.5 * sum(size * _tick_bp(mark) for mark, size in legs),
        stress_cost_bp=0.5 * sum(size * _tick_bp(mark, 1.5) for mark, size in legs),
    )
    return replace(h1, payoff=p)


def _front_mark(market: Market, index: int) -> Quote | None:
    return market.bars.get((market.front[index], market.sessions[index]))


def _zt_move_bp(market: Market, a: Quote, b: Quote) -> float:
    assert a.definition.key == b.definition.key
    return (market.price(a) - market.price(b)) / market.price(a) * 10_000 / ZT_DURATION


def _zt_tick_bp(market: Market, opened: Quote) -> float:
    contract_dv01 = market.price(opened) * ZT_USD_PER_POINT * ZT_DURATION / 10_000
    return (ZT_USD_PER_POINT * opened.definition.tick_px + FEE_USD) / contract_dv01


def _zt_roll(
    market: Market, index: int, first: int, new_key: Identity
) -> tuple[Quote, Quote] | None:
    old_key = market.front[index - 1]
    for j in range(index - 1, first - 1, -1):
        day = market.sessions[j]
        old = market.bars.get((old_key, day))
        new = market.bars.get((new_key, day))
        if old is not None and new is not None:
            return old, new
    return None


def _zt_path(
    market: Market, start: Quote, end: Quote
) -> tuple[list[tuple[Quote, Quote]], list[tuple[date, date]]] | None:
    first, last = market.positions[start.day], market.positions[end.day]
    opened = start
    segments: list[tuple[Quote, Quote]] = []
    moved_rolls: list[tuple[date, date]] = []
    for i in market.switches:
        if not first < i <= last:
            continue
        roll = _zt_roll(market, i, market.positions[opened.day], market.front[i])
        if roll is None:
            return None
        closed, reopened = roll
        assert opened.definition.key == closed.definition.key
        if closed.day != market.sessions[i - 1]:
            moved_rolls.append((market.sessions[i - 1], closed.day))
        segments.append((opened, closed))
        opened = reopened
    segments.append((opened, end))
    return segments, moved_rolls


def _s4(market: Market, h1: Trade, order_cost_bp: float) -> tuple[Trade, list[tuple[date, date]]]:
    a = _front_mark(market, market.positions[h1.entry.day]) if h1.entry is not None else None
    x = None
    if h1.planned_exit is not None:
        x = next(
            (
                mark
                for i in range(market.positions[h1.planned_exit], len(market.sessions))
                if (mark := _front_mark(market, i)) is not None
            ),
            None,
        )
    blank = replace(h1, root="ZT", entry=a, exit=x, payoff=None)
    if h1.payoff is None:
        return blank, []
    if a is None or x is None:
        return replace(blank, reason="missing_ZT_endpoint"), []
    path = _zt_path(market, a, x)
    if path is None:
        return replace(blank, reason="no_common_ZT_roll_mark"), []
    legs, moved_rolls = path
    w = h1.payoff.w
    move = sum(_zt_move_bp(market, start, end) for start, end in legs)
    held = market.positions[x.day] - market.positions[a.day]
    payoff = Payoff(
        w=w,
        abs_units=abs(w),
        unit_sessions=abs(w) * held,
        move_bp=move,
        gross_bp=w * move,
        cost_bp=abs(w) * 2 * len(legs) * order_cost_bp,
        stress_cost_bp=abs(w) * sum(_zt_tick_bp(market, start) for start, _ in legs),
    )
    return replace(blank, payoff=payoff), moved_rolls


@dataclass(frozen=True, slots=True, kw_only=True)
class EventRun:
    """One registered release and all the scenario ledgers scored on it."""

    setup: Setup
    signals: Features
    h1: Trade
    h2: Trade
    other: dict[str, tuple[Trade, ...]]
    zt_roll_shifts: list[tuple[date, date]]


def _load_setups(market: Market, medians: pd.DataFrame) -> tuple[list[Setup], list[date]]:
    releases: list[date] = medians["release_date"].to_list()
    assert all(a < b < CUT for a, b in pairwise(releases))
    statements = set(pd.to_datetime(sep1.fomc_events()["date"]).dt.date)
    calendar_days = set(pd.to_datetime(sep1.fomc_dates()["date"]).dt.date)
    assert set(releases) <= statements & calendar_days
    windows = sep1.manifest()["windows"]
    bounds = {
        name: (date.fromisoformat(windows[name][0]), date.fromisoformat(windows[name][1]))
        for name in SAMPLES
    }
    events = sep1.sep_events(market.sessions, releases)
    setups: list[Setup] = []
    buffers: list[date] = []
    for i, event in enumerate(events):
        release = event.release
        sample = next((k for k, (a, b) in bounds.items() if a <= release <= b), None)
        if sample is None:
            buffers.append(release)
            continue
        assert release <= event.statement < event.entry < CUT
        year = release.year + 1
        root, named, expiry = sep1.target_contract(event.entry, year)
        stale_release = releases[i - 1] if i else None
        assert stale_release is None or stale_release < release
        setups.append(
            Setup(
                event=event,
                window=sample,
                contract=Contract(root=root, named=named, expiry=expiry),
                dot_pct=sep1.dot_pct(medians, release, year),
                stale_pct=sep1.stale_dot_pct(medians, release, year),
                stale_release=stale_release,
            )
        )
    assert Counter(s.window for s in setups) == {"development": 29, "validation": 14}
    assert buffers == [date(2022, 12, 14)]
    assert len(setups) + len(buffers) == len(releases)
    return setups, buffers


def _base_trades(
    market: Market, setup: Setup, f: Features, *, settlements_only: bool = False
) -> tuple[Trade, Trade]:
    return (
        _trade(market, setup, f.entry, setup.event.exit, settlements_only=settlements_only),
        _trade(market, setup, f.decision, setup.event.exit, settlements_only=settlements_only),
    )


def _s1(market: Market, setup: Setup, medians: pd.DataFrame) -> Trade:
    event = setup.event
    month = event.release.year + 1, 1
    zq = replace(
        setup,
        contract=Contract(root="ZQ", named=month, expiry=month),
        dot_pct=sep1.dot_pct(medians, event.release, event.release.year),
    )
    signal = (
        Signal(quote=None, adjustments=None, gap_bp=None, reason="december_release_not_in_S1")
        if event.release.month == 12
        else _signal(market, zq, event.entry, use_basis=False, basis_root=setup.contract.root)
    )
    return _trade(market, zq, signal, event.exit)


def _short_hold(market: Market, setup: Setup, f: Features, days: int) -> Trade:
    actual = market.sessions[market.positions[setup.event.entry] + days]
    return _trade(market, setup, f.entry, actual)


def _other_dot_lag(market: Market, setup: Setup, lag: int) -> Trade:
    day = _decision_day(market, setup.event, lag)
    signal = _signal(market, setup, day, direction=-1)
    return _trade(market, setup, signal, setup.event.exit)


def _secondary_trades(
    market: Market,
    setup: Setup,
    f: Features,
    h1: Trade,
    h2: Trade,
    *,
    medians: pd.DataFrame,
    zt_order_cost_bp: float,
) -> tuple[dict[str, tuple[Trade, ...]], list[tuple[date, date]]]:
    zt, shifted = _s4(market, h1, zt_order_cost_bp)
    s3 = _reweight(market, h1, f.pre.weight, "missing_pre_surprise")
    threshold = f.decision.weight
    if f.decision.gap_bp is not None and abs(f.decision.gap_bp) <= 15:
        threshold = 0.0
    s6 = _reweight(market, h2, threshold)
    trades = (
        _s1(market, setup, medians),
        _short_hold(market, setup, f, 20),
        s3,
        zt,
        _other_dot_lag(market, setup, 20),
        s6,
    )
    return {name: (trade,) for name, trade in zip(SECONDARIES, trades, strict=True)}, shifted


def _diagnostic_trades(
    market: Market, setup: Setup, f: Features, h1: Trade, h2: Trade
) -> dict[str, tuple[Trade, ...]]:
    # Each basis and mark diagnostic evaluates both hypotheses on that same data variant.
    modes = {
        "D/no-basis": (False, False, False),
        "D/basis-only": (True, False, False),
        "D/effr-only": (False, True, False),
        "D/settlement-marks": (True, True, True),
    }
    result = {}
    for name, (use_basis, use_effr, settle) in modes.items():
        altered = _features(
            market, setup, use_basis=use_basis, use_effr=use_effr, settlements_only=settle
        )
        result[name] = _base_trades(market, setup, altered, settlements_only=settle)
    return result | {
        "D/cycle-book": (_cycle_book(market, h1, h2),),
        "D/hold40": (_short_hold(market, setup, f, 40),),
        "D/dot1-t40": (_other_dot_lag(market, setup, 40),),
    }


def _event_run(
    market: Market, setup: Setup, medians: pd.DataFrame, zt_order_cost_bp: float
) -> EventRun:
    f = _features(market, setup)
    h1, h2 = _base_trades(market, setup, f)
    other = _diagnostic_trades(market, setup, f, h1, h2)
    moved: list[tuple[date, date]] = []
    if setup.window == "development":
        secondaries, moved = _secondary_trades(
            market, setup, f, h1, h2, medians=medians, zt_order_cost_bp=zt_order_cost_bp
        )
        other.update(secondaries)
    return EventRun(setup=setup, signals=f, h1=h1, h2=h2, other=other, zt_roll_shifts=moved)


def _signed_size(value: float | None, size: float) -> float | None:
    return size * float(np.sign(value)) if value is not None else None


def _stale_weight(row: EventRun) -> float | None:
    gap, revision = row.signals.entry.gap_bp, row.signals.revision_bp
    if gap is None or revision is None:
        return None
    return sep1.gap_weight(round(gap - revision, 12))


type Ledger = list[Trade]
type Variants = dict[str, tuple[Ledger, ...]]


def _mean_abs_w(trades: Sequence[Trade]) -> float:
    return _mean([p.abs_units for t in trades if (p := t.payoff) is not None]) or 0.0


def _variants(market: Market, rows: Sequence[EventRun]) -> Variants:
    base, dot1 = [row.h1 for row in rows], [row.h2 for row in rows]
    scale1, scale2 = _mean_abs_w(base), _mean_abs_w(dot1)
    return {
        H1: (base,),
        H2: (dot1,),
        "B/reaction": (
            [_reweight(market, r.h1, _signed_size(r.signals.reaction_bp, scale1)) for r in rows],
        ),
        "B/trend6w": (
            [_reweight(market, r.h2, _signed_size(r.signals.trend_bp, scale2)) for r in rows],
        ),
        "B/stale-dots": (
            [_reweight(market, r.h1, _stale_weight(r), "missing_stale_dot") for r in rows],
        ),
        "B/standing-short": (
            [_reweight(market, row.h1, 1.0) for row in rows],
            [_reweight(market, row.h2, 1.0) for row in rows],
        ),
    } | {
        variant: tuple(map(list, zip(*(r.other[variant] for r in rows), strict=True)))
        for variant in rows[0].other
    }


def _clock_audit(market: Market, rows: Sequence[EventRun]) -> JsonObject:
    entries = decisions = exits = fields = 0
    for row in rows:
        setup, f = row.setup, row.signals
        assert setup.event.pre < setup.event.release <= setup.event.statement
        for part in (f.pre, f.entry, f.decision):
            if part.quote is not None and part.adjustments is not None:
                adj = part.adjustments
                assert all(day < part.quote.day for day in adj.basis_dates)
                assert all(day < part.quote.day for day in adj.effr_dates)
                assert set(adj.effr_dates) <= set(adj.basis_dates)
                assert all(
                    market.basis[setup.contract.root, day].available_ns <= part.quote.available_ns
                    for day in adj.basis_dates
                )
                assert all(market.effr[day][1] <= part.quote.available_ns for day in adj.effr_dates)
        if f.entry.quote is not None:
            disturbed, n = market.corrupt_after(f.entry.quote.available_ns)
            replay = _features(disturbed, setup)
            assert (replay.pre, replay.entry, replay.reaction_bp) == (f.pre, f.entry, f.reaction_bp)
            assert replay.entry.weight == f.entry.weight
            entries += 1
            fields += n
        if f.decision.quote is not None:
            disturbed, n = market.corrupt_after(f.decision.quote.available_ns)
            replay = _features(disturbed, setup)
            assert replay == f
            assert replay.decision.weight == f.decision.weight
            decisions += 1
            fields += n
        by_exit = {
            trade.exit.available_ns
            for trade in (row.h1, row.h2)
            if trade.payoff is not None and trade.exit is not None
        }
        for cutoff_ns in sorted(by_exit):
            disturbed, n = market.corrupt_after(cutoff_ns)
            h1, h2 = _base_trades(disturbed, setup, _features(disturbed, setup))
            for original, replay_trade in ((row.h1, h1), (row.h2, h2)):
                if original.exit is not None and original.exit.available_ns == cutoff_ns:
                    assert original == replay_trade
            exits += 1
            fields += n
    return {
        "H1_entry_replays": entries,
        "H2_decision_replays": decisions,
        "exit_replays": exits,
        "price_fields_corrupted_across_replays": fields,
        "latest_input_checks": "passed for both adjustment dates and UTC publication times",
        "dot_date_checks": "passed for fresh and stale dot vintages",
    }


def _pointwise_weights(panel: pd.DataFrame) -> pd.Series:
    return pd.Series(
        [
            sep1.gap_weight(_gap_bp(dot, price, basis, effr, int(direction)))
            for dot, price, basis, effr, direction in panel.itertuples(index=False, name=None)
        ],
        index=panel.index,
        dtype=float,
    )


def _check_pointwise(market: Market, rows: Sequence[EventRun]) -> None:
    for direction in (1, -1):
        data = [
            (
                mark.available_ns,
                r.setup.dot_pct,
                market.price(mark),
                adjust.basis_bp,
                adjust.effr_bp,
                direction,
            )
            for r in rows
            if (s := r.signals.entry if direction == 1 else r.signals.decision).gap_bp is not None
            and (mark := s.quote) is not None
            and (adjust := s.adjustments) is not None
        ]
        frame = pd.DataFrame(data, columns=["timestamp", "dot", "price", "basis", "effr", "sign"])
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], unit="ns", utc=True)
        assert_causal(_pointwise_weights, frame.set_index("timestamp").sort_index())


def _assert_nonoverlap(ledger: Sequence[Trade]) -> None:
    positions = [(t.entry, t.exit) for t in ledger if t.outcome == "traded"]
    for (_, before), (after, _) in pairwise(positions):
        assert before is not None
        assert after is not None
        assert before.available_ns <= after.available_ns


@cache
def _qar() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "sep1_qar", REPO / ".claude/skills/quant-alpha-research/scripts/qar.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _lags(n: int) -> int:
    rate = math.pow(n / 100, 2 / 9)
    return max(2, math.floor(4 * rate))


def _net(ledger: Sequence[Trade]) -> FloatArray:
    return np.asarray([p.net_bp for t in ledger if (p := t.payoff) is not None], dtype=np.float64)


def _inference(values: FloatArray) -> dict[str, Any]:
    n = len(values)
    lag = _lags(n)
    mean = float(values.mean()) if n else None
    sd = float(values.std(ddof=1)) if n > 1 else None
    nw_t = float(_qar().nw_t_mean(values, lags=lag)) if n >= 3 else None
    plain_t = mean * math.sqrt(n) / sd if mean is not None and sd else None
    se = math.sqrt(_qar().long_run_var(values, lag) / n) if n >= 3 else None
    critical = float(sps.t.ppf(0.975, n - 1)) if n >= 3 else None
    return {
        "n_obs": n,
        "mean_bp": mean,
        "sd_bp": sd,
        "nw_lag": lag,
        "nw_se_bp": se,
        "nw_t": nw_t,
        "plain_t": plain_t,
        "nw_95_ci_bp": (
            [mean - critical * se, mean + critical * se]
            if mean is not None and critical is not None and se is not None
            else None
        ),
        "one_sided_nw_p": float(sps.t.sf(nw_t, n - 1)) if nw_t is not None else None,
        "observed_plain_mde_at_t_1_5_bp": 1.5 * sd / math.sqrt(n) if sd is not None else None,
        "observed_nw_mde_at_t_1_5_bp": 1.5 * se if se is not None else None,
    }


def _describe(ledger: Sequence[Trade]) -> dict[str, Any]:
    pnl = [p for t in ledger if (p := t.payoff) is not None]
    returns = _net(ledger)
    stats = _inference(returns)
    counts = {k: sum(t.outcome == k for t in ledger) for k in ("traded", "zero", "excluded")}
    assert sum(counts.values()) == len(ledger)
    assert counts["traded"] + counts["zero"] == len(returns)
    net_sum = math.fsum(p.net_bp for p in pnl)
    units = math.fsum(p.abs_units for p in pnl)
    unit_sessions = math.fsum(p.unit_sessions for p in pnl)
    gross = _mean([p.gross_bp for p in pnl])
    cost = _mean([p.cost_bp for p in pnl])
    net = stats["mean_bp"]
    if net is not None and gross is not None and cost is not None:
        assert math.isclose(net, gross - cost, abs_tol=1e-10)
    return stats | {
        "n_releases": len(ledger),
        "outcomes": counts,
        "net_bp_per_event": net,
        "net_usd_per_event": net * DV01_USD if net is not None else None,
        "gross_bp_per_event": gross,
        "cost_bp_per_event": cost,
        "stress_net_bp_per_event": _mean([p.stress_net_bp for p in pnl]),
        "net_bp_per_trade": _mean([p.net_bp for p in pnl if p.abs_units > 0]),
        "net_bp_per_unit": net_sum / units if units else None,
        "net_bp_per_unit_session": net_sum / unit_sessions if unit_sessions else None,
        "hit_rate_per_event": float((returns > 0).mean()) if len(returns) else None,
        "hit_rate_per_trade": _mean([float(p.net_bp > 0) for p in pnl if p.abs_units > 0]),
        "mean_abs_w": units / len(pnl) if pnl else None,
        "annualized_sharpe": 2 * net / stats["sd_bp"]
        if net is not None and stats["sd_bp"]
        else None,
    }


def _concentration(ledger: Sequence[Trade]) -> dict[str, Any]:
    ranked = sorted(
        (p.net_bp, t.release.isoformat()) for t in ledger if (p := t.payoff) is not None
    )
    if not ranked:
        return {}
    worst, best = ranked[0], ranked[-1]
    without_year = {
        str(year): _inference(_net([t for t in ledger if t.release.year != year]))
        for year in sorted({t.release.year for t in ledger if t.payoff is not None})
    }
    year_t = [
        d["nw_t"]
        for d in without_year.values()
        if d["nw_t"] is not None and math.isfinite(d["nw_t"])
    ]
    return {
        "best_event": {"release": best[1], "net_bp": best[0]},
        "worst_event": {"release": worst[1], "net_bp": worst[0]},
        "mean_without_best_bp": _mean([p for p, _ in ranked[:-1]]),
        "mean_without_worst_bp": _mean([p for p, _ in ranked[1:]]),
        "leave_one_year_out_nw_t_range": [min(year_t), max(year_t)] if year_t else None,
        "leave_one_year_out": without_year,
    }


def _regime(day: date, sample: str) -> str:
    if sample == "development":
        return "2012-01_to_2015-06" if day < REGIME_CUT else "2015-09_to_2018-12"
    return "2020-2021" if day.year in (2020, 2021) else str(day.year)


def _headline(ledger: Ledger, sample: str) -> dict[str, Any]:
    years: defaultdict[str, Ledger] = defaultdict(list)
    regimes: defaultdict[str, Ledger] = defaultdict(list)
    roots: defaultdict[str, Ledger] = defaultdict(list)
    for trade in ledger:
        years[str(trade.release.year)].append(trade)
        regimes[_regime(trade.release, sample)].append(trade)
        roots[trade.root].append(trade)
    return _describe(ledger) | {
        "concentration": _concentration(ledger),
        "by_year": {k: _describe(v) for k, v in years.items()},
        "by_regime": {k: _describe(v) for k, v in regimes.items()},
        "by_root": {k: _describe(v) for k, v in roots.items()},
        "long_2019_12_hold": _describe([t for t in ledger if t.release == LONG_HOLD])
        if sample == "validation"
        else None,
        "without_2019_12_hold": _describe([t for t in ledger if t.release != LONG_HOLD])
        if sample == "validation"
        else None,
        "half_bp_tick_check": _inference(
            np.asarray(
                [p.gross_bp - 0.60 * p.abs_units for t in ledger if (p := t.payoff) is not None],
                dtype=np.float64,
            )
        ),
        "half_bp_tick_stress_net_bp_per_event": _mean(
            [p.gross_bp - 0.85 * p.abs_units for t in ledger if (p := t.payoff) is not None]
        ),
    }


def _common(a: Sequence[Trade], b: Sequence[Trade]) -> list[tuple[Payoff, Payoff]]:
    assert [t.release for t in a] == [t.release for t in b]
    return [
        (left.payoff, right.payoff)
        for left, right in zip(a, b, strict=True)
        if left.payoff is not None and right.payoff is not None
    ]


def _compare(a: Ledger, b: Ledger) -> dict[str, Any]:
    common = _common(a, b)
    return {
        "benchmark": _describe(b),
        "rule_common_mean_net_bp": _mean([p.net_bp for p, _ in common]),
        "benchmark_common_mean_net_bp": _mean([p.net_bp for _, p in common]),
        "rule_minus_benchmark": _inference(
            np.asarray([left.net_bp - right.net_bp for left, right in common], dtype=np.float64)
        ),
    }


def _benchmarks(market: Market, series: Variants) -> dict[str, Any]:
    h1, h2 = series[H1][0], series[H2][0]
    return {
        "H1": {
            "zero": _compare(h1, [_reweight(market, t, 0.0) for t in h1]),
            "reaction": _compare(h1, series["B/reaction"][0]),
            "stale_dots": _compare(h1, series["B/stale-dots"][0]),
            "standing_short": _compare(h1, series["B/standing-short"][0]),
        },
        "H2": {
            "zero": _compare(h2, [_reweight(market, t, 0.0) for t in h2]),
            "trend6w": _compare(h2, series["B/trend6w"][0]),
            "standing_short": _compare(h2, series["B/standing-short"][1]),
        },
    }


def _ols(rows: Sequence[EventRun], *, hold: bool, revision: bool) -> dict[str, Any]:
    values = []
    names = ["intercept", "G_bp" if hold else "S_bp"]
    if revision:
        names += ["R_bp"]
    for row in rows:
        f = row.signals
        y = row.h1.payoff.move_bp if hold and row.h1.payoff is not None else f.reaction_bp
        x = f.entry.gap_bp if hold else f.pre.gap_bp
        if hold and row.h1.payoff is None:
            continue
        if x is None or y is None or (revision and f.revision_bp is None):
            continue
        values.append([y, 1.0, x, f.revision_bp] if revision else [y, 1.0, x])
    data = np.asarray(values, dtype=np.float64)
    result = sm.OLS(data[:, 0], data[:, 1:]).fit(
        cov_type="HAC", cov_kwds={"maxlags": _lags(len(data))}, use_t=True
    )
    return {
        "n_obs": len(data),
        "nw_lag": _lags(len(data)),
        "r_squared": float(result.rsquared),
        "adjusted_r_squared": float(result.rsquared_adj),
        "coefficients": {
            name: {
                "estimate": float(b),
                "nw_se": float(se),
                "nw_t": float(t),
                "nw_95_ci": [float(ci[0]), float(ci[1])],
            }
            for name, b, se, t, ci in zip(
                names, result.params, result.bse, result.tvalues, result.conf_int(), strict=True
            )
        },
    }


def _correlation(pairs: Sequence[tuple[float, float]]) -> float | None:
    if len(pairs) < 3:
        return None
    matrix = np.asarray(pairs, dtype=np.float64)
    if not matrix.std(axis=0).all():
        return None
    correlation: FloatArray = np.asarray(np.corrcoef(matrix.T), dtype=np.float64)
    return float(correlation[0, 1])


def _hold_split(market: Market, rows: Sequence[EventRun]) -> dict[str, Any]:
    early, late = [], []
    gross_pairs, net_pairs = [], []
    for row in rows:
        a = row.h1.entry
        b = row.signals.decision.quote
        x = row.h1.exit
        p, q = row.h1.payoff, row.h2.payoff
        if a is None or b is None or x is None or p is None:
            continue
        g1 = p.w * market.change_bp(a, b)
        g2 = p.w * market.change_bp(b, x)
        assert math.isclose(g1 + g2, p.gross_bp, abs_tol=1e-10)
        early.append(g1)
        late.append(g2)
        if q is not None:
            gross_pairs.append((g2, q.gross_bp))
            net_pairs.append((g2, q.net_bp))
    return {
        "n_split": len(late),
        "early_gross_bp_per_event": _mean(early),
        "late_gross_bp_per_event": _mean(late),
        "n_common_with_H2": len(gross_pairs),
        "corr_late_H1_gross_with_H2_gross": _correlation(gross_pairs),
        "corr_late_H1_gross_with_H2_net": _correlation(net_pairs),
    }


def _variant_evidence(series: Variants) -> dict[str, Any]:
    reports = {}
    for name in DIAGNOSTICS:
        ledgers = series[name]
        if len(ledgers) == 1:
            reports[name] = _describe(ledgers[0])
            continue
        reports[name] = {
            h: _describe(altered)
            | {
                "paired_vs_base": _compare(altered, series[base][0])["rule_minus_benchmark"],
                "n_sign_changes": sum(np.sign(a.w) != np.sign(b.w) for a, b in common),
                "share_sign_changes": _mean(
                    [float(np.sign(a.w) != np.sign(b.w)) for a, b in common]
                ),
                "n_common_with_base": len(common),
            }
            for h, base, altered in zip(("H1", "H2"), (H1, H2), ledgers, strict=True)
            if (common := _common(series[base][0], altered))
        }
    return reports


def _marks(market: Market, rows: Sequence[EventRun]) -> dict[str, Any]:
    role_marks = {
        "pre": [row.signals.pre.quote for row in rows],
        "entry": [row.h1.entry for row in rows],
        "H2_decision": [row.h2.entry for row in rows],
        "H1_exit": [row.h1.exit for row in rows],
        "H2_exit": [row.h2.exit for row in rows],
    }
    by_role = {
        role: dict(Counter(q.source if q is not None else "none" for q in quotes))
        for role, quotes in role_marks.items()
    }
    unique = {q for quotes in role_marks.values() for q in quotes if q is not None}
    mdp2 = {
        q
        for q in unique
        if market.quality.mdp2_start <= q.day <= market.quality.mdp2_end
        and q.source != "settlement"
    }
    pairs = [(q, s) for q in mdp2 if (s := market.settlements.get((q.definition.key, q.day)))]
    discrepant = [
        (q, 100 * (market.price(q) - market.price(s)))
        for q, s in pairs
        if abs(market.price(q) - market.price(s)) > q.definition.tick_px + 1e-10
    ]
    return {
        "by_role": by_role,
        "mdp2_unique_bar_marks": len(mdp2),
        "mdp2_comparable": len(pairs),
        "mdp2_over_one_definition_tick": len(discrepant),
        "mdp2_largest_abs_bar_settlement_difference_bp": (
            max(abs(bp) for _, bp in discrepant) if discrepant else None
        ),
        "non_1459_or_missing": [
            {
                "release": row.setup.event.release,
                "role": role,
                "day": quote.day if quote else None,
                "source": quote.source if quote else "none",
            }
            for role, quotes in role_marks.items()
            for row, quote in zip(rows, quotes, strict=True)
            if quote is None or quote.source != "14:59"
        ],
        "entry_definition_tick_bp_counts": {
            role: dict(Counter(f"{100 * q.definition.tick_px:.6g}" for q in role_marks[role] if q))
            for role in ("entry", "H2_decision")
        },
        "alias_recovered_marks": [
            {"day": q.day, "contract": q.definition.key.symbol}
            for q in sorted(unique, key=lambda q: (q.day, q.definition.key.symbol))
            if q.definition.key in market.reconstructed
        ],
    }


def _adjustment_evidence(rows: Sequence[EventRun]) -> dict[str, Any]:
    parts = {
        "pre": [r.signals.pre.adjustments for r in rows],
        "entry": [r.signals.entry.adjustments for r in rows],
        "H2_decision": [r.signals.decision.adjustments for r in rows],
    }
    return {
        name: {
            "basis_date_count": dict(Counter(str(len(a.basis_dates)) for a in values if a)),
            "effr_date_count": dict(Counter(str(len(a.effr_dates)) for a in values if a)),
            "basis_mean_bp": _mean([a.basis_bp for a in values if a and a.basis_bp is not None]),
            "effr_mean_bp": _mean([a.effr_bp for a in values if a and a.effr_bp is not None]),
        }
        for name, values in parts.items()
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class PeerHold:
    """A neighboring study's dated hold and already published net in bp."""

    start: date
    stop: date
    net_bp: float
    sample: str


def _fomc_peer(market: Market) -> list[PeerHold]:
    path = REPO / "research/signals/FOMC-1/claude/events_h1.csv"
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return [
            PeerHold(
                start=market.sessions[t - 2],
                stop=market.sessions[t + 1],
                net_bp=float(row["net_bp"]),
                sample=row["window"],
            )
            for row in csv.DictReader(fh)
            if row["window"] in SAMPLES
            and row["net_bp"]
            and 2
            <= (t := bisect_left(market.sessions, date.fromisoformat(row["date"])))
            < len(market.sessions) - 1
        ]


def _other_peer(relative: str, entry_column: str, exit_column: str) -> list[PeerHold]:
    path = REPO / relative
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return [
            PeerHold(
                start=date.fromisoformat(row[entry_column]),
                stop=date.fromisoformat(row[exit_column]),
                net_bp=float(row["net_bp"]),
                sample=row["window"],
            )
            for row in csv.DictReader(fh)
            if row["window"] == "development"
            and row["outcome"] in {"traded", "tranche"}
            and row[entry_column]
            and row[exit_column]
            and row["net_bp"]
        ]


def _peer_correlation(ledger: Ledger, peers: Sequence[PeerHold], sample: str) -> dict[str, Any]:
    pairs = []
    overlap_count = 0
    for trade in ledger:
        a, b, p = trade.entry, trade.exit, trade.payoff
        if a is None or b is None or p is None:
            continue
        contributions = [
            peer.net_bp * overlap / (peer.stop - peer.start).days
            for peer in peers
            if peer.sample == sample
            and (overlap := (min(b.day, peer.stop) - max(a.day, peer.start)).days) > 0
        ]
        if contributions:
            pairs.append((p.net_bp, math.fsum(contributions)))
            overlap_count += len(contributions)
    return {
        "peer_holds_in_sample": sum(peer.sample == sample for peer in peers),
        "n_matched_SEP_holds": len(pairs),
        "n_calendar_overlaps": overlap_count,
        "correlation": _correlation(pairs),
    }


def _portfolio(market: Market, series: Variants, sample: str) -> dict[str, Any]:
    peers = {
        "FOMC-1": _fomc_peer(market),
        "PFD-1": _other_peer("research/signals/PFD-1/codex/events.csv", "e", "x"),
        "EQS-1": _other_peer(
            "research/signals/EQS-1/codex/events.csv", "entry_session", "exit_session"
        ),
    }
    return {
        name: {
            "H1": _peer_correlation(series[H1][0], records, sample),
            "H2": _peer_correlation(series[H2][0], records, sample),
        }
        for name, records in peers.items()
    }


def _secondaries(series: Variants) -> dict[str, Any]:
    info = {
        var: _describe(ledger)
        | {
            "cost_id": "desk-v1" if var == "S4/zt" else "tick-v1",
            "stress_cost_id": "tick-v1" if var == "S4/zt" else "tick-1.5",
        }
        for var in SECONDARIES
        if (ledger := series[var][0])
    }
    assert tuple(info) == SECONDARIES
    pvals = [
        p if (p := info[var]["one_sided_nw_p"]) is not None and math.isfinite(p) else 1.0
        for var in SECONDARIES
    ]
    for var, p in zip(SECONDARIES, _qar().adjust_pvalues(pvals, method="holm"), strict=True):
        info[var]["holm_one_sided_p"] = p
    # The public result includes S4's aggregated returns at the registered decision size.
    info["S4/zt"].pop("cost_bp_per_event")
    return info


def _per_event_sharpe(ledger: Ledger) -> float | None:
    values = _net(ledger)
    sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return float(values.mean()) / sd if sd else None


def _deflated_sharpe(all_series: Mapping[str, Variants]) -> dict[str, Any]:
    dev = all_series["development"]
    sharpes = [
        sharpe
        for ledgers in dev.values()
        for ledger in ledgers
        if (sharpe := _per_event_sharpe(ledger)) is not None
    ]
    dispersion = float(np.std(sharpes, ddof=1))
    n_rules = len(sharpes)
    dsr = _qar().dsr
    return {
        "distinct_candidate_ids": len(dev),
        "development_return_series": n_rules,
        "cross_series_per_event_sharpe_sd": dispersion,
        **{
            name: {
                sample: dsr(_net(series[rule][0]), len(dev), sr_trials_std=dispersion)
                for sample, series in all_series.items()
            }
            for name, rule in (("H1", H1), ("H2", H2))
        },
        "sensitivity_counting_both_legs_of_shared_candidates": {
            name: {
                sample: dsr(_net(series[rule][0]), n_rules, sr_trials_std=dispersion)
                for sample, series in all_series.items()
            }
            for name, rule in (("H1", H1), ("H2", H2))
        },
    }


def _gate_table(
    hypothesis: str, dev: dict[str, Any], val: dict[str, Any], bench: dict[str, Any]
) -> dict[str, Any]:
    first_positive = dev["net_bp_per_event"] > 0
    t = dev["nw_t"]
    g1 = first_positive and t is not None and math.isfinite(t) and t >= 1.5
    name = "reaction" if hypothesis == "H1" else "trend6w"
    delta = bench[name]["rule_minus_benchmark"]["mean_bp"]
    val_positive = val["net_bp_per_event"] > 0
    passes = g1 and delta is not None and delta > 0 and val_positive
    caps = {
        "without_best_event": dev["concentration"]["mean_without_best_bp"],
        "stress_net": dev["stress_net_bp_per_event"],
    }
    if hypothesis == "H1":
        caps |= {
            "versus_stale_common": bench["stale_dots"]["rule_minus_benchmark"]["mean_bp"],
            **{k: v["net_bp_per_event"] for k, v in dev["by_regime"].items()},
        }
    hit_cap = any(value is None or value <= 0 for value in caps.values())
    return {
        "1_development": {
            "status": "passed" if g1 else "triggered",
            "net_bp_per_event": dev["net_bp_per_event"],
            "nw_t": t,
        },
        "2_benchmark": {
            "status": "passed" if delta is not None and delta > 0 else "triggered",
            "benchmark": name,
            "paired_net_difference_bp": delta,
        },
        "3_validation": {
            "status": "passed" if val_positive else "triggered",
            "net_bp_per_event": val["net_bp_per_event"],
        },
        "4_caps": {
            "status": "not_reached" if not passes else "capped" if hit_cap else "passed",
            "checks": {
                key: {
                    "value_bp": val_bp,
                    "status": (
                        "not_applicable"
                        if not first_positive and key in {"without_best_event", "stress_net"}
                        else "nonpositive"
                        if val_bp is None or val_bp <= 0
                        else "positive"
                    ),
                }
                for key, val_bp in caps.items()
            },
        },
        "5_L2": {"status": "eligible_for_review" if passes else "not_reached"},
        "verdict": ("watch" if hit_cap else "eligible_for_L2") if passes else "rejected",
    }


def _exclusions(series: Variants) -> dict[str, Any]:
    return {
        name: [
            {
                "releases": len(ledger),
                "traded": sum(t.outcome == "traded" for t in ledger),
                "zero": sum(t.outcome == "zero" for t in ledger),
                "excluded": sum(t.outcome == "excluded" for t in ledger),
                "exclusions_by_reason": dict(Counter(t.reason for t in ledger if t.reason)),
                "listed_exclusions": [
                    {"release": t.release, "reason": t.reason} for t in ledger if t.reason
                ],
                "moved_exits": [
                    {
                        "release": t.release,
                        "planned_exit": t.planned_exit,
                        "actual_exit": t.exit.day,
                    }
                    for t in ledger
                    if t.exit and t.planned_exit and t.exit.day != t.planned_exit
                ],
            }
            for ledger in ledgers
        ]
        for name, ledgers in series.items()
    }


def _window_report(market: Market, rows: Sequence[EventRun], series: Variants) -> dict[str, Any]:
    sample = rows[0].setup.window
    for candidates in series.values():
        for ledger in candidates:
            _assert_nonoverlap(ledger)
    marks = _marks(market, rows)
    h1 = _headline(series[H1][0], sample)
    h2 = _headline(series[H2][0], sample)
    h1["marks_by_source"] = {k: marks["by_role"][k] for k in ("pre", "entry", "H1_exit")}
    h2["marks_by_source"] = {k: marks["by_role"][k] for k in ("entry", "H2_decision", "H2_exit")}
    return {
        "H1": h1,
        "H2": h2,
        "benchmarks": _benchmarks(market, series),
        "data_coverage": marks,
        "adjustments": _adjustment_evidence(rows),
        "diagnostics": {
            "day_0_pass_through": {
                "on_S": _ols(rows, hold=False, revision=False),
                "on_S_and_R": _ols(rows, hold=False, revision=True),
            },
            "error_correction": {
                "on_G": _ols(rows, hold=True, revision=False),
                "on_G_and_R": _ols(rows, hold=True, revision=True),
            },
            "hold_split": _hold_split(market, rows),
            "variants": _variant_evidence(series),
            "portfolio_overlap": _portfolio(market, series, sample),
        },
        "S4_ZT_rolls_moved_to_last_joint_session": [
            {"release": r.setup.event.release, "planned_roll": a, "actual_roll": b}
            for r in rows
            for a, b in r.zt_roll_shifts
        ],
    }


def _signal_fields(signal: Signal, suffix: str) -> dict[str, Any]:
    mark, adj = signal.quote, signal.adjustments
    return {
        f"mark_{suffix}": mark.source if mark is not None else None,
        f"mark_available_utc_{suffix}": pd.Timestamp(mark.available_ns, tz="UTC").isoformat()
        if mark is not None
        else None,
        f"b_{suffix}_bp": adj.basis_bp if adj is not None else None,
        f"e_{suffix}_bp": adj.effr_bp if adj is not None else None,
        f"basis_{suffix}_n": len(adj.basis_dates) if adj is not None else None,
        f"effr_{suffix}_n": len(adj.effr_dates) if adj is not None else None,
        f"basis_{suffix}_first": adj.basis_dates[0]
        if adj is not None and adj.basis_dates
        else None,
        f"basis_{suffix}_last": adj.basis_dates[-1]
        if adj is not None and adj.basis_dates
        else None,
        f"effr_{suffix}_last": adj.effr_dates[-1] if adj is not None and adj.effr_dates else None,
    }


def _trade_fields(trade: Trade, prefix: str) -> dict[str, Any]:
    p, x = trade.payoff, trade.exit
    return {
        f"{prefix}_outcome": trade.outcome,
        f"{prefix}_exclusion": trade.reason,
        f"{prefix}_exit_session": x.day if x is not None else None,
        f"{prefix}_exit_mark_source": x.source if x is not None else None,
        f"{prefix}_rate_change_bp": p.move_bp if p is not None else None,
        f"{prefix}_gross_bp": p.gross_bp if p is not None else None,
        f"{prefix}_cost_bp": p.cost_bp if p is not None else None,
        f"{prefix}_net_bp": p.net_bp if p is not None else None,
        f"{prefix}_stress_net_bp": p.stress_net_bp if p is not None else None,
    }


def _event_public_row(row: EventRun) -> dict[str, Any]:
    s, f = row.setup, row.signals
    event = s.event
    a = row.h1.entry or row.h2.entry
    return (
        {
            "release": event.release,
            "window": s.window,
            "statement_session": event.statement,
            "pre_session": event.pre,
            "entry_session": event.entry,
            "decision_session": f.decision_day,
            "planned_exit_session": event.exit,
            "root": s.contract.root,
            "contract": a.definition.key.symbol if a is not None else _symbols(s.contract)[0],
            "named_month": f"{s.contract.named[0]}-{s.contract.named[1]:02d}",
            "expiry_month": f"{s.contract.expiry[0]}-{s.contract.expiry[1]:02d}",
            "dot_next_year_pct": s.dot_pct,
            "stale_dot_next_year_pct": s.stale_pct,
            "stale_dot_release": s.stale_release,
            "G_bp": f.entry.gap_bp,
            "S_bp": f.pre.gap_bp,
            "R_bp": f.revision_bp,
            "reaction_bp": f.reaction_bp,
            "g2_bp": f.decision.gap_bp,
            "six_week_trend_bp": f.trend_bp,
            "w": f.entry.weight,
            "w2": f.decision.weight,
        }
        | _signal_fields(f.pre, "pre")
        | _signal_fields(f.entry, "entry")
        | _signal_fields(f.decision, "D")
        | _trade_fields(row.h1, "H1")
        | _trade_fields(row.h2, "H2")
    )


def _records(all_series: Mapping[str, Variants], code_hash: str) -> list[dict[str, Any]]:
    records = []
    for sample, series in all_series.items():
        for var in (H1, H2, *SECONDARIES, *BENCHMARKS, *DIAGNOSTICS):
            if var not in series:
                continue
            main, *parallel = series[var]
            values = _net(main)
            net = float(values.mean()) if len(values) else None
            note = f"{sum(t.payoff is None for t in main)} listed exclusions"
            if parallel:
                h2_values = _net(parallel[0])
                h2_net = float(h2_values.mean()) if len(h2_values) else None
                note += f". H1 in value field. H2 mean net {h2_net!s} bp, n={len(h2_values)}"
            records.append(
                {
                    "candidate_id": f"SEP-1/{var}",
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": "net_bp_per_event",
                    "value": net,
                    "unit": "bp",
                    "n_obs": len(values),
                    "cost_id": "desk-v1" if var == "S4/zt" else "tick-v1",
                    "code": code_hash,
                    "status": "ok" if net is not None else "failed",
                    "note": note,
                }
            )
    return records


def _json(value: Any) -> Json:
    if isinstance(value, Mapping):
        return {str(k): _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, np.generic):
        return _json(value.item())
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is None or isinstance(value, (bool, int, str)):
        return value
    raise TypeError(f"Unsupported output value type {type(value)}")


def _known_answers() -> None:
    assert _gap_bp(1.0, 99.25, 5.0, -1.0) == 29.0
    assert _gap_bp(1.0, 99.25, 5.0, -1.0, -1) == -29.0
    assert sep1.gap_weight(29.0) == 1
    assert sep1.gap_weight(-29.0) == -1
    assert sep1.gap_weight(_gap_bp(1.0, 99.0, 0.0, 0.0)) == 0
    key = Identity(root="GE", iid=1, symbol="GEZ2")
    contract = Contract(root="GE", named=(2012, 12), expiry=(2012, 12))
    a, b = date(2012, 3, 9), date(2012, 3, 12)  # DST switch between adjacent marks.
    definition = Definition(key=key, start=a, end=b, tick_px=0.005, contract=contract)
    close_times = [_ns(_local_stamp(day, 15)) for day in (a, b)]
    mark = Quote(definition=definition, day=a, available_ns=close_times[0], source="14:59", row=0)
    assert (close_times[1] - close_times[0]) / (3600 * 10**9) == 71
    assert math.isclose(_tick_bp(mark), 0.60)
    assert math.isclose(_tick_bp(mark, 1.5), 0.85)
    tape = Tape(times_ns=np.asarray(close_times), prices_px=np.asarray([[99.0], [98.75]]))
    replay, changed = tape.corrupt_after(close_times[0])
    assert changed == 1
    assert replay.prices_px[0, 0] == 99.0
    assert replay.prices_px[1, 0] != 98.75
    assert math.isclose((tape.prices_px[0, 0] - tape.prices_px[1, 0]) * 100 - _tick_bp(mark), 24.4)


def _known_mark_hierarchy() -> None:
    a, b, c, d = (date(2012, 3, k) for k in (9, 12, 13, 14))
    contract = Contract(root="GE", named=(2012, 12), expiry=(2012, 12))
    key = Identity(root="GE", iid=1, symbol="GEZ2")
    definition = Definition(key=key, start=a, end=d, tick_px=0.005, contract=contract)
    wrong = Identity(root="GE", iid=2, symbol="GEZ2")
    expired = replace(definition, key=wrong, start=date(2002, 3, 1), end=date(2002, 12, 1))
    quality = Quality(blocked={("*", c)}, mdp2_start=a, mdp2_end=d)
    bars = pd.DataFrame(
        [
            {
                "ts": datetime.combine(day, time(14, minute), NY).astimezone(UTC),
                "session_date": day,
                "instrument_id": iid,
                "symbol": key.symbol,
                **dict.fromkeys(PRICE_COLUMNS, px),
            }
            for day, minute, iid, px in (
                (a, 58, 1, 98.9),
                (a, 59, 1, 99.0),
                (b, 58, 1, 98.9),
                (b, 59, 2, 98.0),
                (c, 59, 1, 98.5),
                (d, 59, 1, 98.75),
            )
        ]
    )
    definitions = {key: definition, wrong: expired}
    tape, marks = _bar_index(bars, "GE", definitions, quality)
    settlement, quotes = _settlement_index(
        pd.DataFrame(
            {
                "trade_date": [a, c],
                "instrument_id": [1, 1],
                "symbol": [key.symbol, key.symbol],
                "settle_at": [_local_stamp(day, 19) for day in (a, c)],
                "settle_px": [99.1, 98.8],
            }
        ),
        "GE",
        definitions,
    )
    market = Market(
        sessions=(a, b, c, d),
        positions={day: i for i, day in enumerate((a, b, c, d))},
        front=(),
        switches=(),
        preferred={contract: [definition, expired]},
        bars=marks,
        settlements=quotes,
        tapes={("GE", False): tape, ("GE", True): settlement},
        basis={},
        effr={},
        quality=quality,
        reconstructed=set(),
    )
    assert marks[key, a].available_ns == _ns(_local_stamp(a, 15))
    assert market.mark(contract, a) == marks[key, a]
    assert market.mark(contract, b) == marks[key, b]
    assert marks[key, b].source == "earlier_bar"
    assert market.mark(contract, c) == quotes[key, c]
    assert market.mark(contract, a, settlements_only=True) == quotes[key, a]
    missing = replace(market, settlements={})
    assert missing.mark(contract, c) is None
    event = sep1.SepEvent(release=a, statement=a, pre=a, entry=a, exit=c, dot_decision=None)
    setup = Setup(
        event=event,
        window="synthetic",
        contract=contract,
        dot_pct=1,
        stale_pct=None,
        stale_release=None,
    )
    signal = Signal(quote=marks[key, a], adjustments=None, gap_bp=25.0, reason=None)
    moved = _trade(missing, setup, signal, c)
    assert moved.exit == marks[key, d]
    assert moved.payoff is not None
    assert math.isclose(moved.payoff.net_bp, 24.4)


def main() -> None:
    """Run both windows and write the public ledgers, statistics and trial records."""
    _known_answers()
    _known_mark_hierarchy()
    market = load_market()
    medians = sep1.sep_medians()
    setups, buffers = _load_setups(market, medians)
    zt = desk_cost.load(sep1.study_dir() / "desk_cost.toml")["ZT"]
    rows = [_event_run(market, s, medians, zt.order_cost_bp(3.0)) for s in setups]
    _check_pointwise(market, rows)
    audit = _clock_audit(market, rows)
    windows = {sample: [r for r in rows if r.setup.window == sample] for sample in SAMPLES}
    ledgers = {sample: _variants(market, members) for sample, members in windows.items()}
    reports = {
        sample: _window_report(market, windows[sample], ledgers[sample]) for sample in SAMPLES
    }
    dev, val = (reports[sample] for sample in SAMPLES)
    src_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    records = _records(ledgers, src_hash)
    n_variants = len({r["candidate_id"] for r in records})
    assert n_variants == 19
    assert len(records) == 32
    results = {
        "run_id": RUN_ID,
        "code_sha256": src_hash,
        "dv01_usd_per_unit": DV01_USD,
        "position_sign": "positive is short futures",
        "decision_cost_id": "tick-v1",
        "stress_cost_id": "tick-1.5",
        "windows": sep1.manifest()["windows"],
        "buffer_releases": buffers,
        "n_variants_evaluated": n_variants,
        "n_variant_windows": len(records),
        "samples": reports,
        "causality": audit,
        "six_development_secondaries": _secondaries(ledgers["development"]),
        "deflated_sharpe": _deflated_sharpe(ledgers),
        "excluded_sessions_from_quality_file": sorted(market.quality.blocked),
        "nonpositive_settlements_not_used": {
            r: int((market.tapes[r, True].prices_px <= 0).sum()) for r in sep1.STIR_ROOTS
        },
        "exclusion_table": {sample: _exclusions(series) for sample, series in ledgers.items()},
        "kill_criteria": {
            h: _gate_table(h, dev[h], val[h], dev["benchmarks"][h]) for h in ("H1", "H2")
        },
    }
    output = [_event_public_row(r) for r in rows]
    with (HERE / "events.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    (HERE / "results.json").write_text(
        json.dumps(_json(results), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(_json(row), allow_nan=False) + "\n" for row in records), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
