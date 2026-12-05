"""Reproduce the registered SEAS-3 L1 study on the frozen worker extract."""

import csv
import hashlib
import json
import math
import os
import runpy
import tomllib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay
from scipy.stats import norm

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import seas3
from ustalpha.units import spec

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[3]
NY = ZoneInfo("America/New_York")
BAR_LENGTH = pd.Timedelta(minutes=1)
EXTRACT_CUTOFF = date(2023, 1, 1)
DV01_USD = 3_000
FEE_USD = 2.50
COST_ID = "desk-v1"
RUN_ID = "codex-r1-20261205"
DURATION = {"ZN": 6.3, "ZF": 4.1, "ZB": 13.5}  # SEAS-3 pre-registration, 2026-12-05
SETTLEMENT_DAY = CustomBusinessDay(calendar=USFederalHolidayCalendar())
SPRING = (3, 4, 5)
AUTUMN = (9, 10, 11)
ACTIVE = (*SPRING, *AUTUMN)
OHLC = ["open", "high", "low", "close"]
CLOSE = OHLC.index("close")
SAMPLES = ("development", "validation")
type FloatArray = npt.NDArray[np.float64]
type DateSpan = tuple[date, date]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Calendar positions and exit offset from the last ZN grid session."""

    id: str
    name: str
    long_months: tuple[int, ...]
    short_months: tuple[int, ...] = ()
    root: str = "ZN"
    flat_days: int = 3

    def side(self, month: int) -> int:
        """Return signed units of USD 3k DV01 for the holding month."""
        return int(month in self.long_months) - int(month in self.short_months)

    @property
    def months_per_year(self) -> int:
        """Return the number of active months in a complete year."""
        return len(self.long_months) + len(self.short_months)


H1 = Variant(id="H1/base", name="H1", long_months=AUTUMN, short_months=SPRING)
SECONDARIES = (
    Variant(
        id="S1/shift-earlier",
        name="One month earlier",
        long_months=(8, 9, 10),
        short_months=(2, 3, 4),
    ),
    Variant(
        id="S2/month-end-in",
        name="Month-end included",
        long_months=AUTUMN,
        short_months=SPRING,
        flat_days=0,
    ),
    Variant(id="S3/zf", name="ZF", long_months=AUTUMN, short_months=SPRING, root="ZF"),
    Variant(id="S4/zb", name="ZB", long_months=AUTUMN, short_months=SPRING, root="ZB"),
    Variant(id="S5/autumn-only", name="Autumn only", long_months=AUTUMN),
)
BENCHMARKS = (
    Variant(id="B/always-long", name="(b) Always long in active months", long_months=ACTIVE),
    Variant(
        id="B/placebo-3m",
        name="(c) Three-month placebo",
        long_months=(12, 1, 2),
        short_months=(6, 7, 8),
    ),
    Variant(id="B/every-month-long", name="(d) Every month long", long_months=tuple(range(1, 13))),
)
SIGNALS = (H1, *SECONDARIES)
VARIANTS = (*SIGNALS, *BENCHMARKS)


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """Vendor ID and CME symbol, resolved against a dated definition at each endpoint."""

    instrument_id: int
    symbol: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    """Front and second contracts known at the opening of a CME session."""

    front: Contract
    second: Contract | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Instrument:
    """Validity dates, UTC expiration, and minimum tick in native price points."""

    first_seen: date
    last_seen: date
    expires_at: pd.Timestamp
    tick_points: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """Price-free C1 selection and the UTC instant its close becomes available."""

    row: int
    closes_at: pd.Timestamp
    is_front: bool
    exact: bool


type MarkIndex = dict[tuple[date, Contract], Mark]
type MonthGrid = dict[date, tuple[date, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Price-free C1 index and roll reference for one root."""

    root: str
    rolls: dict[date, Roll]
    instruments: dict[Contract, tuple[Instrument, ...]]
    marks: MarkIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class QualityExclusion:
    """Dated ohlcv-1m exclusion from the registered quality file."""

    start: date
    end: date
    root: str
    detail: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Scheduled:
    """A month's signed position and entry/exit grid sessions before mark lookup."""

    month: date
    sample: str
    side: int
    entry_session: date | None
    sessions_in_hold: tuple[date, ...]

    @property
    def exit_session(self) -> date | None:
        """Return the final held grid session, if one exists."""
        return self.sessions_in_hold[-1] if self.sessions_in_hold else None


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkedHold:
    """A scheduled hold linked to a single contract, or its first exclusion."""

    schedule: Scheduled
    contract: Contract | None
    entry: Mark | None
    exit: Mark | None
    reason: str | None
    detail: str = ""
    tick_points: float | None = None
    expires_at: pd.Timestamp | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Returns:
    """Gross and the two round-trip costs in yield bp per USD 3k DV01."""

    gross_bp: float
    cost_bp: float
    stress_cost_bp: float

    @property
    def net_bp(self) -> float:
        """Return desk-net yield bp."""
        return self.gross_bp - self.cost_bp

    @property
    def stress_net_bp(self) -> float:
        """Return yield bp net of the tick stress in place of desk cost."""
        return self.gross_bp - self.stress_cost_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """A scheduled hold and its result, including exclusions."""

    hold: LinkedHold
    returns: Returns | None


class AlphaStats(TypedDict):
    """Typed subset of the repository's tested quant research toolkit."""

    long_run_var: Callable[[FloatArray, int], float]
    nw_t_mean: Callable[[FloatArray, int], float]
    adjust_pvalues: Callable[[Sequence[float], str], list[float]]
    dsr: Callable[[FloatArray, int, float], dict[str, float]]


def _month(day: date) -> date:
    return day.replace(day=1)


def _month_label(day: date) -> str:
    return day.isoformat()[:7]


def _windows() -> dict[str, DateSpan]:
    if not os.environ.get("USTALPHA_DATA_DIR"):
        raise ValueError("Set USTALPHA_DATA_DIR to the frozen SEAS-3 worker extract")
    config = tomllib.loads((REPO / "configs/holdouts.toml").read_text())["seas3"]
    manifest = seas3.manifest()
    if manifest["study"] != "SEAS-3" or manifest["windows"] != config:
        raise ValueError("SEAS-3 extract does not match the registered window configuration")
    windows: dict[str, DateSpan] = {}
    for sample in SAMPLES:
        start, end = config[sample]
        windows[sample] = date.fromisoformat(start), date.fromisoformat(end)
    if windows["validation"][1] >= EXTRACT_CUTOFF:
        raise ValueError("SEAS-3 validation reaches beyond the worker extract cutoff")
    return windows


def _session_set(frame: pd.DataFrame) -> set[date]:
    days = pd.to_datetime(frame["session_date"]).dt.date
    if days.isna().any() or days.max() >= EXTRACT_CUTOFF:
        raise ValueError("Unexpected missing or post-cutoff session date in the SEAS-3 extract")
    return set(days)


def _read_rolls() -> dict[str, dict[date, Roll]]:
    raw = seas3.rolls()
    _session_set(raw)
    if raw.duplicated(["root", "session_date"]).any():
        raise ValueError("Duplicate root-session roll rows")
    out: dict[str, dict[date, Roll]] = {}
    columns = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    for root in DURATION:
        rows = cast(
            "Iterable[tuple[date, int, str, int | float | None, str | None]]",
            raw.loc[raw["root"].eq(root), columns].itertuples(index=False, name=None),
        )
        rolls = {}
        for day, front_id, front_symbol, second_id, second_symbol in rows:
            front = Contract(instrument_id=int(front_id), symbol=front_symbol)
            second = (
                Contract(instrument_id=int(second_id), symbol=second_symbol)
                if second_id is not None and pd.notna(second_id) and second_symbol is not None
                else None
            )
            rolls[pd.Timestamp(day).date()] = Roll(front=front, second=second)
        out[root] = rolls
    return out


def _read_instruments() -> dict[str, dict[Contract, tuple[Instrument, ...]]]:
    raw = seas3.instruments()
    cols = [
        "root", "instrument_id", "raw_symbol", "first_seen", "last_seen", "expiration",
        "min_price_increment",
    ]  # fmt: skip
    selected = raw.loc[raw["instrument_class"].eq("F") & raw["root"].isin(DURATION), cols]
    del raw
    by_root: dict[str, defaultdict[Contract, list[Instrument]]] = {
        root: defaultdict(list) for root in DURATION
    }
    definitions = cast(
        "Iterable[tuple[str, int, str, date, date, pd.Timestamp, float]]",
        selected.itertuples(index=False, name=None),
    )
    for root, iid, symbol, first, last, expiration, tick in definitions:
        first_seen = pd.to_datetime(first, utc=True).date()
        if first_seen >= EXTRACT_CUTOFF:
            continue
        contract = Contract(instrument_id=int(iid), symbol=symbol)
        by_root[root][contract].append(
            Instrument(
                first_seen=first_seen,
                last_seen=pd.to_datetime(last, utc=True).date(),
                expires_at=pd.to_datetime(expiration, utc=True),
                tick_points=float(tick),
            )
        )
    return {root: {c: tuple(ds) for c, ds in rows.items()} for root, rows in by_root.items()}


def _read_quality() -> tuple[QualityExclusion, ...]:
    with (REPO / "configs/data_quality.csv").open(newline="") as f:
        return tuple(
            QualityExclusion(
                start=date.fromisoformat(row["date_from"]),
                end=date.fromisoformat(row["date_to"]),
                root=row["root"],
                detail=row["reason"],
            )
            for row in csv.DictReader(f)
            if row["action"] == "exclude" and row["schema"] in ("*", "ohlcv-1m")
        )


def _c1_marks(headers: pd.DataFrame, timestamps: pd.Series[pd.Timestamp]) -> MarkIndex:
    local = timestamps.dt.tz_convert(NY)
    eligible = local.dt.hour.eq(14)
    candidates = headers.loc[eligible, ["session_date", "instrument_id", "symbol", "is_front"]]
    bar_starts = timestamps.loc[eligible]
    days = pd.to_datetime(candidates["session_date"]).dt.date
    if not days.eq(local.loc[eligible].dt.date).all() or not (
        bar_starts.dt.floor("min").eq(bar_starts).all()
    ):
        raise ValueError("C1 bar start is off the CME session date or minute grid")
    candidates = candidates.assign(
        session_date=days, bar_start=bar_starts, exact=local.loc[eligible].dt.minute.eq(59)
    )
    key = ["session_date", "instrument_id", "symbol"]
    if candidates.duplicated([*key, "bar_start"]).any():
        raise ValueError("Ambiguous duplicate timestamp for a C1 contract mark")
    final_bars = candidates.drop_duplicates(key, keep="last")  # input sorted on the UTC clock
    rows = cast(
        "Iterable[tuple[int, date, int, str, bool, pd.Timestamp, bool]]",
        final_bars.itertuples(name=None),
    )
    return {
        (day, Contract(instrument_id=iid, symbol=symbol)): Mark(
            row=row, closes_at=start + BAR_LENGTH, is_front=is_front, exact=exact
        )
        for row, day, iid, symbol, is_front, start, exact in rows
    }


def _load_bars(root: str) -> tuple[pd.DatetimeIndex, FloatArray, MarkIndex]:
    bars = seas3.bars_1m(root).reset_index(drop=True)
    timestamps = pd.to_datetime(bars["ts"], utc=True)
    if (
        timestamps.empty
        or timestamps.isna().any()
        or not timestamps.is_monotonic_increasing
        or timestamps.iloc[-1].date() >= EXTRACT_CUTOFF
        or bars["session_date"].isna().any()
        or pd.Timestamp(bars["session_date"].max()).date() >= EXTRACT_CUTOFF
    ):
        raise ValueError(f"Invalid one-minute clock for {root}")
    marks = _c1_marks(bars[["session_date", "instrument_id", "symbol", "is_front"]], timestamps)
    if not marks:
        raise ValueError(f"No C1 marks for {root}")
    prices = bars[OHLC].to_numpy(dtype=np.float64, copy=True)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError(f"Invalid OHLC prices for {root}")
    return pd.DatetimeIndex(timestamps), prices, marks


def _front_marks(market: Market) -> dict[date, Mark]:
    front = {}
    for (day, contract), mark in market.marks.items():
        roll = market.rolls[day]
        if mark.is_front != (contract == roll.front) or contract not in (roll.front, roll.second):
            raise ValueError(f"{market.root} C1 front/second disagreement on {day}")
        if mark.is_front:
            front[day] = mark
    return front


def _grid(front: dict[date, Mark]) -> MonthGrid:
    grouped: defaultdict[date, list[date]] = defaultdict(list)
    for day in sorted(front):
        grouped[_month(day)].append(day)
    return {month: tuple(days) for month, days in grouped.items()}


def _schedule(
    variant: Variant, grid: MonthGrid, windows: dict[str, DateSpan]
) -> tuple[Scheduled, ...]:
    out = []
    for sample, (start, end) in windows.items():
        months = (
            date(year, month, 1)
            for year in range(start.year, end.year + 1)
            for month in range(1, 13)
            if variant.side(month) != 0
        )
        for month in months:
            if not _month(start) <= month <= _month(end):
                continue
            prior_grid = grid.get(_month(month - timedelta(days=1)), ())
            current_grid = grid.get(month, ())
            out.append(
                Scheduled(
                    month=month,
                    sample=sample,
                    side=variant.side(month.month),
                    entry_session=prior_grid[-1] if prior_grid else None,
                    sessions_in_hold=current_grid[: len(current_grid) - variant.flat_days]
                    if len(current_grid) > variant.flat_days
                    else (),
                )
            )
    return tuple(out)


def _quality_reason(
    schedule: Scheduled, root: str, quality: tuple[QualityExclusion, ...]
) -> str | None:
    return next(
        (
            row.detail
            for row in quality
            if row.root in ("*", root)
            and any(row.start <= day <= row.end for day in schedule.sessions_in_hold)
        ),
        None,
    )


def _definition(market: Market, contract: Contract, day: date, mark: Mark) -> Instrument:
    valid = [
        row
        for row in market.instruments.get(contract, ())
        if row.first_seen <= day <= row.last_seen and mark.closes_at <= row.expires_at
    ]
    if len(valid) != 1 or not (math.isfinite(valid[0].tick_points) and valid[0].tick_points > 0):
        raise ValueError(f"Expected one valid instrument definition for {contract.symbol} on {day}")
    return valid[0]


def _link_hold(
    schedule: Scheduled, market: Market, quality: tuple[QualityExclusion, ...]
) -> LinkedHold:
    a, b = schedule.entry_session, schedule.exit_session
    roll = market.rolls.get(b) if b else None
    contract = roll.front if roll else None
    entry = market.marks.get((a, contract)) if a and contract else None
    exit_mark = market.marks.get((b, contract)) if b and contract else None
    detail = _quality_reason(schedule, market.root, quality)
    reason = next(
        (
            label
            for condition, label in (
                (detail is not None, "data_quality"),
                (a is None, "no_entry_grid"),
                (b is None, "no_exit_grid"),
                (roll is None, "no_exit_front"),
                (entry is None, "missing_entry_c1"),
                (exit_mark is None, "missing_exit_c1"),
            )
            if condition
        ),
        None,
    )
    tick_points = expires_at = None
    if reason is None:
        assert a is not None
        assert b is not None
        assert contract is not None
        assert entry is not None
        assert exit_mark is not None
        enter_definition = _definition(market, contract, a, entry)
        exit_definition = _definition(market, contract, b, exit_mark)
        if entry.closes_at >= exit_mark.closes_at or (
            enter_definition.expires_at != exit_definition.expires_at
        ):
            raise ValueError(f"Non-increasing clocks or mixed deliveries in {schedule.month}")
        tick_points = enter_definition.tick_points
        expires_at = enter_definition.expires_at
    return LinkedHold(
        schedule=schedule,
        contract=contract,
        entry=entry,
        exit=exit_mark,
        reason=reason,
        detail=detail or "",
        tick_points=tick_points,
        expires_at=expires_at,
    )


def _long_bp(entry_points: float, exit_points: float, duration: float) -> float:
    return 10_000 * (exit_points - entry_points) / entry_points / duration


def _price_hold(hold: LinkedHold, prices: FloatArray, root: str, cost_bp: float) -> Outcome:
    if hold.reason is not None:
        return Outcome(hold=hold, returns=None)
    assert hold.entry is not None
    assert hold.exit is not None
    assert hold.tick_points is not None
    entry_points = float(prices[hold.entry.row, CLOSE])
    exit_points = float(prices[hold.exit.row, CLOSE])
    duration = DURATION[root]
    return Outcome(
        hold=hold,
        returns=Returns(
            gross_bp=hold.schedule.side * _long_bp(entry_points, exit_points, duration),
            cost_bp=cost_bp,
            stress_cost_bp=10_000
            * (hold.tick_points + FEE_USD / spec(root).point_usd)
            / entry_points
            / duration,
        ),
    )


def _evaluate(
    variant: Variant,
    grid: MonthGrid,
    windows: dict[str, DateSpan],
    market: Market,
    *,
    prices: FloatArray,
    quality: tuple[QualityExclusion, ...],
    round_trip_bp: float,
) -> tuple[Outcome, ...]:
    return tuple(
        _price_hold(_link_hold(schedule, market, quality), prices, market.root, round_trip_bp)
        for schedule in _schedule(variant, grid, windows)
    )


def _audit_known_answers(stats: AlphaStats) -> None:
    timestamps = pd.Series(
        pd.to_datetime(
            [
                "2018-03-09 19:58Z", "2018-03-09 19:59Z", "2018-03-09 20:00Z",
                "2018-03-12 17:59Z", "2018-03-12 18:41Z", "2018-03-12 19:00Z",
            ],
            utc=True,
        )
    )  # fmt: skip
    a, b = date(2018, 3, 9), date(2018, 3, 12)
    c = Contract(instrument_id=1, symbol="ZNM8")
    other = Contract(instrument_id=2, symbol="ZNU8")
    headers = pd.DataFrame(
        {
            "session_date": [a] * 3 + [b] * 3,
            "instrument_id": [1] * 3 + [2, 1, 1],
            "symbol": [c.symbol] * 3 + [other.symbol, c.symbol, c.symbol],
            "is_front": [False] * 3 + [False, True, True],
        }
    )
    marks = _c1_marks(headers, timestamps)
    assert marks[a, c].row == 1
    assert marks[a, c].exact
    assert marks[a, c].closes_at == pd.Timestamp("2018-03-09 20:00Z")
    assert marks[b, c].row == 4
    assert not marks[b, c].exact
    assert marks[b, c].closes_at == pd.Timestamp("2018-03-12 18:42Z")
    assert (b, other) not in marks
    definition = Instrument(
        first_seen=a,
        last_seen=b,
        expires_at=pd.Timestamp("2018-06-21 17:01Z"),
        tick_points=0.015625,
    )
    market = Market(
        root="ZN",
        rolls={a: Roll(front=other, second=c), b: Roll(front=c, second=other)},
        instruments={c: (definition,)},
        marks=marks,
    )
    schedule = Scheduled(
        month=date(2018, 3, 1),
        sample="development",
        side=-1,
        entry_session=a,
        sessions_in_hold=(b,),
    )
    exclude_a = QualityExclusion(start=a, end=a, root="*", detail="excluded boundary")
    exclude_b = QualityExclusion(start=b, end=b, root="*", detail="included boundary")
    hold = _link_hold(schedule, market, (exclude_a,))
    assert hold.contract == c
    assert hold.reason is None
    prices = np.full((len(headers), len(OHLC)), 100.0)
    prices[4, CLOSE] = 99.0
    returns = _price_hold(hold, prices, "ZN", 0.2).returns
    assert returns is not None
    assert math.isclose(returns.gross_bp, 100 / 6.3)
    assert math.isclose(returns.net_bp, 100 / 6.3 - 0.2)
    assert math.isclose(returns.stress_net_bp, (100 - 1.8125) / 6.3)
    missing_entry = Market(
        root="ZN", rolls=market.rolls, instruments=market.instruments, marks={(b, c): marks[b, c]}
    )
    assert _link_hold(schedule, missing_entry, ()).reason == "missing_entry_c1"
    assert _link_hold(schedule, missing_entry, (exclude_b,)).reason == "data_quality"
    assert _first_notice_day(pd.Timestamp("2021-06-21 17:01Z")) == date(2021, 5, 28)
    assert math.isclose(stats["nw_t_mean"](np.arange(1.0, 6.0), 2), 3 / math.sqrt(44 / 75))
    assert np.allclose(stats["adjust_pvalues"]([0.01, 0.04, 0.03], "holm"), [0.03, 0.06, 0.06])


def _audit_positions(
    front: dict[date, Mark], grid: MonthGrid, windows: dict[str, DateSpan], prices: FloatArray
) -> None:
    # Map the known next holding month to each scheduled entry without looking at prices.
    entry_months = {
        front[s.entry_session].closes_at: s.month.month
        for s in _schedule(H1, grid, windows)
        if s.entry_session is not None
    }
    data = pd.DataFrame(
        {"close": [float(prices[mark.row, CLOSE]) for mark in front.values()]},
        index=pd.DatetimeIndex([mark.closes_at for mark in front.values()]),
    ).sort_index()

    def positions(frame: pd.DataFrame) -> pd.Series[int]:
        return pd.Series([H1.side(entry_months.get(t, 0)) for t in frame.index], index=frame.index)

    assert np.count_nonzero(positions(data).to_numpy()) == len(entry_months)
    assert_causal(positions, data, cut_points=24)


def _audit_future_prices(
    root_variants: tuple[Variant, ...],
    baseline: dict[str, tuple[Outcome, ...]],
    grid: MonthGrid,
    windows: dict[str, DateSpan],
    market: Market,
    *,
    timestamps: pd.DatetimeIndex,
    prices: FloatArray,
    quality: tuple[QualityExclusion, ...],
    cost_bp: float,
) -> dict[str, int]:
    cuts = sorted(
        {
            x.hold.exit.closes_at
            for original in baseline.values()
            for x in original
            if x.hold.exit is not None
        }
    )
    perturbed = prices.copy(order="K")
    scale = np.linspace(1.23, 1.79, len(prices))
    perturbed_price_cells = finished = prior_index = 0
    for cut in cuts:
        # An OHLC bar becomes observable one minute after its UTC start.
        index = int(timestamps.searchsorted(cut - BAR_LENGTH, side="right"))
        perturbed[prior_index:index] = prices[prior_index:index]
        np.multiply(prices[index:], scale[index:, None], out=perturbed[index:])
        prior_index = index
        perturbed_price_cells += (len(prices) - index) * len(OHLC)
        for variant in root_variants:
            replay = _evaluate(
                variant,
                grid,
                windows,
                market,
                prices=perturbed,
                quality=quality,
                round_trip_bp=cost_bp,
            )
            for before, after in zip(baseline[variant.id], replay, strict=True):
                assert before.hold == after.hold, (variant.id, cut, "hold or exclusion changed")
                if before.hold.exit is not None and before.hold.exit.closes_at <= cut:
                    assert before.returns == after.returns, (variant.id, cut, "past P&L changed")
                    finished += 1
    return {
        "distinct_exit_cutoffs": len(cuts),
        "ohlc_values_perturbed_across_cutoffs": perturbed_price_cells,
        "completed_hold_comparisons": finished,
    }


def _audit_h1_contracts(
    outcomes: tuple[Outcome, ...], rolls: dict[date, Roll]
) -> dict[str, object]:
    second_at_entry = []
    first_session_switches = []
    later_front_changes = []
    unexpected_contracts = []
    for outcome in outcomes:
        if outcome.returns is None:
            continue
        hold = outcome.hold
        schedule = hold.schedule
        a = schedule.entry_session
        assert a is not None
        assert hold.contract is not None
        assert hold.expires_at is not None
        entry_roll = rolls[a]
        label = _month_label(schedule.month)
        delivery_code = "M" if schedule.side < 0 else "Z"
        delivery_month = 6 if schedule.side < 0 else 12
        calendar_symbol = f"ZN{delivery_code}{schedule.month.year % 10}"
        expiration = hold.expires_at.tz_convert(NY).date()
        if (
            hold.contract.symbol != calendar_symbol
            or _month(expiration) != date(schedule.month.year, delivery_month, 1)
            or hold.contract not in (entry_roll.front, entry_roll.second)
        ):
            unexpected_contracts.append(label)
        if hold.contract == entry_roll.second:
            second_at_entry.append(label)
        dates = schedule.sessions_in_hold
        first_front = rolls[dates[0]].front
        if first_front != entry_roll.front:
            first_session_switches.append(label)
        if any(rolls[day].front != first_front for day in dates[1:]):
            later_front_changes.append(label)
    return {
        "front_switch_on_first_held_grid_session": first_session_switches,
        "front_switch_after_first_held_grid_session": later_front_changes,
        "exit_contract_is_second_on_entry": second_at_entry,
        "calendar_delivery_unmatched_at_entry": unexpected_contracts,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class EomPair:
    """One S2 month paired with H1 and the EOM-1-style return when available."""

    month: date
    sample: str
    side: int
    secondary_net_bp: float
    eom_long_bp: float | None
    eom_uses_second: bool
    h1_net_bp: float | None
    s2_contract_differs: bool


def _first_notice_day(expiration: pd.Timestamp) -> date:
    delivery_month = _month(expiration.tz_convert(NY).date())
    return (pd.Timestamp(delivery_month, tz="UTC") - SETTLEMENT_DAY).date()


def _eom_pairs(
    outcomes: tuple[Outcome, ...],
    h1_outcomes: tuple[Outcome, ...],
    grid: MonthGrid,
    market: Market,
    prices: FloatArray,
) -> tuple[EomPair, ...]:
    h1_by_month = {row.hold.schedule.month: row for row in h1_outcomes}
    pairs = []
    for row in outcomes:
        if row.returns is None:
            continue
        s = row.hold.schedule
        h1 = h1_by_month[s.month]
        days = grid[s.month]
        a, b = days[-4], days[-1]
        # EOM-1 amendment 2 uses the entry second if the entry front's notice is due by exit.
        roll = market.rolls[a]
        front_definition = _definition(market, roll.front, a, market.marks[a, roll.front])
        use_second = _first_notice_day(front_definition.expires_at) <= b
        c = roll.second if use_second else roll.front
        entry = market.marks.get((a, c)) if c is not None else None
        exit_mark = market.marks.get((b, c)) if c is not None else None
        if entry is not None and exit_mark is not None:
            assert c is not None
            assert (
                _definition(market, c, a, entry).expires_at
                == _definition(market, c, b, exit_mark).expires_at
            )
        eom_long_bp = (
            _long_bp(float(prices[entry.row, CLOSE]), float(prices[exit_mark.row, CLOSE]),
                     DURATION["ZN"])
            if entry is not None and exit_mark is not None
            else None
        )  # fmt: skip
        pairs.append(
            EomPair(
                month=s.month,
                sample=s.sample,
                side=s.side,
                secondary_net_bp=row.returns.net_bp,
                eom_long_bp=eom_long_bp,
                eom_uses_second=use_second,
                h1_net_bp=h1.returns.net_bp if h1.returns is not None else None,
                s2_contract_differs=row.hold.contract != h1.hold.contract,
            )
        )
    return tuple(pairs)


def _eom_correlation(pairs: tuple[EomPair, ...], sample: str) -> dict[str, object]:
    available = [p for p in pairs if p.sample == sample]
    matched = [(p.secondary_net_bp, p.eom_long_bp, p.side) for p in available
               if p.eom_long_bp is not None]  # fmt: skip
    eom_corr = seasonal_corr = None
    if len(matched) >= 2:
        secondary, eom, side = np.asarray(matched, dtype=np.float64).T
        if secondary.std() > 0 and eom.std() > 0:
            eom_corr = float(np.corrcoef(secondary, eom)[0, 1])
        if secondary.std() > 0 and (side * eom).std() > 0:
            seasonal_corr = float(np.corrcoef(secondary, side * eom)[0, 1])
    changes = [(p, p.secondary_net_bp - p.h1_net_bp) for p in available if p.h1_net_bp is not None]
    return {
        "n_pairs": len(matched),
        "pearson_with_eom1_signed_gross": eom_corr,
        "pearson_with_month_end_gross_signed_by_seas3": seasonal_corr,
        "eom_entry_second_months": [_month_label(p.month) for p in available if p.eom_uses_second],
        "missing_eom_same_contract_c1": [
            _month_label(p.month) for p in available if p.eom_long_bp is None
        ],
        "paired_change_from_h1": {
            "n_pairs": len(changes),
            "mean_net_bp": _mean([delta for _, delta in changes]),
            "different_contract_months": [
                _month_label(p.month) for p, _ in changes if p.s2_contract_differs
            ],
        },
    }


type MonthSeries = tuple[tuple[date, float], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Metrics:
    """Statistics of non-overlapping, dated active-month returns in yield bp."""

    n_obs: int
    mean_bp: float | None
    mean_usd: float | None
    median_bp: float | None
    sd_bp: float | None
    hit_rate: float | None
    nw_lag: int
    nw_t: float | None
    nw_p_one_sided: float | None
    nw_95_ci_bp: tuple[float, float] | None
    sharpe_per_active_month: float | None
    sharpe_annual: float | None


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _nw_lag(n: int) -> int:
    return max(int(4 * (n / 100) ** (2 / 9)), 2)


def _metrics(series: MonthSeries, months_per_year: int, stats: AlphaStats) -> Metrics:
    n = len(series)
    lag = _nw_lag(n)
    x = np.asarray([value for _, value in series], dtype=np.float64)
    mean = float(x.mean()) if n else None
    sd = float(x.std(ddof=1)) if n > 1 else None
    sharpe = mean / sd if mean is not None and sd is not None and sd > 0 else None
    nw_t = _finite(stats["nw_t_mean"](x, lag)) if n >= 3 else None
    ci = None
    if nw_t is not None and mean is not None:
        se = math.sqrt(stats["long_run_var"](x, lag) / n)
        half_width = float(norm.ppf(0.975)) * se
        ci = (mean - half_width, mean + half_width)
    return Metrics(
        n_obs=n,
        mean_bp=mean,
        mean_usd=mean * DV01_USD if mean is not None else None,
        median_bp=float(np.median(x)) if n else None,
        sd_bp=sd,
        hit_rate=float((x > 0).mean()) if n else None,
        nw_lag=lag,
        nw_t=nw_t,
        nw_p_one_sided=float(norm.sf(nw_t)) if nw_t is not None else None,
        nw_95_ci_bp=ci,
        sharpe_per_active_month=sharpe,
        sharpe_annual=sharpe * math.sqrt(months_per_year) if sharpe is not None else None,
    )


def _series_t(series: MonthSeries, stats: AlphaStats) -> float | None:
    return _finite(stats["nw_t_mean"](
        np.asarray([value for _, value in series], dtype=np.float64), _nw_lag(len(series))
    )) if len(series) >= 3 else None  # fmt: skip


def _mean(vals: Sequence[float]) -> float | None:
    return math.fsum(vals) / len(vals) if vals else None


def _extreme(series: MonthSeries, index: int) -> dict[str, object]:
    month, value = series[index]
    return {
        "month": _month_label(month),
        "net_bp": value,
        "mean_without_bp": _mean([v for i, (_, v) in enumerate(series) if i != index]),
    }


def _concentration(series: MonthSeries, stats: AlphaStats) -> dict[str, object]:
    annual: defaultdict[int, list[float]] = defaultdict(list)
    for day, value in series:
        annual[day.year].append(value)
    loyo = {
        year: _series_t(tuple((m, v) for m, v in series if m.year != year), stats)
        for year in annual
    }
    defined_ts = [t for t in loyo.values() if t is not None]
    best_two_years = sorted(annual, key=lambda y: math.fsum(annual[y]), reverse=True)[:2]
    worst_two_years = sorted(annual, key=lambda y: math.fsum(annual[y]))[:2]
    return {
        "best_month": _extreme(series, max(range(len(series)), key=lambda i: series[i][1]))
        if series else None,
        "worst_month": _extreme(series, min(range(len(series)), key=lambda i: series[i][1]))
        if series else None,
        "leave_one_year_out_nw_t": loyo,
        "leave_one_year_out_nw_t_range": [min(defined_ts), max(defined_ts)]
        if defined_ts else None,
        "without_two_best_years": _omit_years(series, best_two_years, stats),
        "without_two_worst_years": _omit_years(series, worst_two_years, stats),
    }  # fmt: skip


def _omit_years(series: MonthSeries, years: list[int], stats: AlphaStats) -> dict[str, object]:
    reduced = tuple((month, value) for month, value in series if month.year not in years)
    return {
        "omitted_years": years,
        "n_obs": len(reduced),
        "mean_net_bp": _mean([value for _, value in reduced]),
        "nw_t": _series_t(reduced, stats),
    }


def _annual_t(totals_bp: Sequence[float]) -> float | None:
    if len(totals_bp) < 2:
        return None
    x = np.asarray(totals_bp, dtype=np.float64)
    sd = float(x.std(ddof=1))
    return float(x.mean()) / sd * math.sqrt(len(x)) if sd > 0 else None


def _annual_contrast(net: MonthSeries, expected_months: int) -> dict[str, object]:
    by_year: defaultdict[int, list[float]] = defaultdict(list)
    for month, value in net:
        by_year[month.year].append(value)
    totals = {year: math.fsum(values) for year, values in by_year.items()}
    values = list(totals.values())
    full_years = [year for year, months in by_year.items() if len(months) == expected_months]
    full_totals = [totals[year] for year in full_years]
    omitted_t = {
        year: _annual_t([total for y, total in totals.items() if y != year]) for year in totals
    }
    return {
        "n_years": len(totals),
        "degrees_of_freedom": max(0, len(totals) - 1),
        "positive_years": sum(value > 0 for value in values),
        "mean_net_bp_per_year": _mean(values),
        "t_over_years": _annual_t(values),
        "leave_one_year_out_t": omitted_t,
        "by_year_net_bp": totals,
        "by_year_n_obs": {year: len(months) for year, months in by_year.items()},
        "complete_years_only": {
            "n_years": len(full_years),
            "years": full_years,
            "mean_net_bp_per_year": _mean(full_totals),
            "t_over_years": _annual_t(full_totals),
        },
    }


class StressStats(TypedDict):
    """Window-level tick-v1 statistics in yield bp and USD per active month."""

    n_obs: int
    mean_bp: float | None
    mean_usd: float | None
    nw_t: float | None


class SampleResults(TypedDict):
    """Decision and sensitivity statistics for one fixed rule and sample."""

    scheduled: int
    n_excluded: int
    gross: Metrics
    desk_round_trip_cost: dict[str, float | None]
    desk_net: Metrics
    tick_stress_cost: dict[str, float | None]
    tick_stress_net: StressStats
    concentration: dict[str, object]
    annual_contrast: dict[str, object]
    by_year: dict[int, dict[str, int | float]]
    legs: dict[str, dict[str, object]]
    month_of_year: dict[int, dict[str, int | float | None]]


def _mean_cost(costs_bp: list[float]) -> dict[str, float | None]:
    avg_bp = _mean(costs_bp)
    return {"mean_bp": avg_bp, "mean_usd": avg_bp * DV01_USD if avg_bp is not None else None}


def _sample_stats(
    outcomes: tuple[Outcome, ...], sample: str, variant: Variant, stats: AlphaStats
) -> SampleResults:
    scheduled = [row for row in outcomes if row.hold.schedule.sample == sample]
    assert len(scheduled) == len({row.hold.schedule.month for row in scheduled})
    assert all((x.returns is None) == (x.hold.reason is not None) for x in scheduled)
    kept = [(row.hold.schedule.month, row.returns) for row in scheduled if row.returns is not None]
    gross = tuple((m, p.gross_bp) for m, p in kept)
    net = tuple((m, p.net_bp) for m, p in kept)
    stress = tuple((m, p.stress_net_bp) for m, p in kept)
    annual = {
        year: {
            "n_obs": sum(m.year == year for m, _ in net),
            "gross_bp": math.fsum(p.gross_bp for m, p in kept if m.year == year),
            "net_bp": math.fsum(p.net_bp for m, p in kept if m.year == year),
            "spring_net_bp": math.fsum(p.net_bp for m, p in kept
                                      if m.year == year and m.month in SPRING),
            "autumn_net_bp": math.fsum(p.net_bp for m, p in kept
                                      if m.year == year and m.month in AUTUMN),
        }
        for year in sorted({m.year for m, _ in kept})
    }  # fmt: skip
    legs = {
        leg: {
            "scheduled": sum(row.hold.schedule.month.month in months for row in scheduled),
            "gross": _metrics(tuple((m, p) for m, p in gross if m.month in months), 3, stats),
            "desk_net": _metrics(tuple((m, p) for m, p in net if m.month in months), 3, stats),
        }
        for leg, months in (("autumn", AUTUMN), ("spring", SPRING))
    }  # fmt: skip
    by_month = {
        month: {
            "n_obs": sum(m.month == month for m, _ in kept),
            "mean_gross_bp": _mean([p.gross_bp for m, p in kept if m.month == month]),
            "mean_net_bp": _mean([p.net_bp for m, p in kept if m.month == month]),
            "sum_net_bp": math.fsum(p.net_bp for m, p in kept if m.month == month),
        }
        for month in sorted({m.month for m, _ in kept})
    }
    freq = variant.months_per_year
    average_stress_net = _mean([value for _, value in stress])
    return {
        "scheduled": len(scheduled),
        "n_excluded": len(scheduled) - len(kept),
        "gross": _metrics(gross, freq, stats),
        "desk_round_trip_cost": _mean_cost([p.cost_bp for _, p in kept]),
        "desk_net": _metrics(net, freq, stats),
        "tick_stress_cost": _mean_cost([p.stress_cost_bp for _, p in kept]),
        # An individual tick cost can be inverted to recover a raw entry price.
        "tick_stress_net": {
            "n_obs": len(stress),
            "mean_bp": average_stress_net,
            "mean_usd": average_stress_net * DV01_USD if average_stress_net is not None else None,
            "nw_t": _series_t(stress, stats),
        },
        "concentration": _concentration(net, stats),
        "annual_contrast": _annual_contrast(net, freq),
        "by_year": annual,
        "legs": legs,
        "month_of_year": by_month,
    }


def _deflated_sharpe(
    results: dict[str, dict[str, SampleResults]],
    outcomes: dict[str, tuple[Outcome, ...]],
    sample: str,
    stats: AlphaStats,
) -> dict[str, object]:
    pools: dict[str, object] = {}
    for label, pool in (("all_logged_rules", VARIANTS), ("registered_signal_rules", SIGNALS)):
        sharpes = [results[v.id][sample]["desk_net"].sharpe_per_active_month for v in pool]
        observed = [sr for sr in sharpes if sr is not None]
        sr_sd = float(np.std(observed, ddof=1)) if len(observed) > 1 else None
        values = {}
        for v in pool:
            x = np.asarray(
                [r.returns.net_bp for r in outcomes[v.id]
                 if r.hold.schedule.sample == sample and r.returns is not None],
                dtype=np.float64,
            )  # fmt: skip
            values[v.id] = (
                {k: _finite(float(value)) for k, value in stats["dsr"](x, len(pool), sr_sd).items()
                 if k in ("sr", "sr0", "psr0", "dsr")}
                if sr_sd is not None and len(x) >= 3 else None
            )  # fmt: skip
        pools[label] = {
            "n_trials": len(pool),
            "n_finite_trial_sharpes": len(observed),
            "cross_trial_sd_per_active_month": sr_sd,
            "by_rule": values,
        }
    return pools


def _kill_criteria(results: dict[str, dict[str, SampleResults]]) -> dict[str, object]:
    h1 = results[H1.id]
    dev = h1["development"]["desk_net"]
    val = h1["validation"]["desk_net"]
    stress = h1["development"]["tick_stress_net"]["mean_bp"]
    placebo = results["B/placebo-3m"]["development"]["desk_net"].mean_bp
    dev_pass = (
        dev.mean_bp is not None and dev.mean_bp > 0 and dev.nw_t is not None and dev.nw_t >= 1.5
    )
    val_pass = val.mean_bp is not None and val.mean_bp > 0
    assert stress is not None
    assert placebo is not None
    assert dev.mean_bp is not None
    applicable = dev_pass and val_pass
    stress_watch = applicable and stress <= 0
    placebo_watch = applicable and placebo >= dev.mean_bp
    verdict = "reject"
    if applicable:
        verdict = "watch" if stress_watch or placebo_watch else "pass_l1_gates"
    return {
        "overall_l1_verdict": verdict,
        "1_development": {
            "criterion": "desk-net mean > 0 and NW t >= 1.5",
            "mean_net_bp": dev.mean_bp, "nw_t": dev.nw_t,
            "verdict": "pass" if dev_pass else "reject",
        },
        "2_validation": {
            "criterion": "desk-net mean > 0",
            "mean_net_bp": val.mean_bp,
            "verdict": "pass" if val_pass else "reject",
        },
        "3_tick_stress": {
            "criterion": "if 1-2 pass, watch if development tick-stress net <= 0",
            "mean_net_bp": stress,
            "verdict": ("watch" if stress_watch else "pass") if applicable else "not_applicable",
        },
        "4_placebo": {
            "criterion": "if 1-2 pass, watch if development placebo net >= H1 net",
            "placebo_mean_net_bp": placebo, "h1_mean_net_bp": dev.mean_bp,
            "verdict": ("watch" if placebo_watch else "pass") if applicable else "not_applicable",
        },
    }  # fmt: skip


def _exclusions(outcomes: dict[str, tuple[Outcome, ...]]) -> list[dict[str, object]]:
    table = []
    for variant in VARIANTS:
        for sample in SAMPLES:
            rows = [x for x in outcomes[variant.id] if x.hold.schedule.sample == sample]
            counts = Counter(x.hold.reason or "kept" for x in rows)
            kept = sum(x.returns is not None for x in rows)
            assert len(rows) == kept + sum(n for reason, n in counts.items() if reason != "kept")
            for reason, count in sorted(counts.items()):
                table.append(
                    {
                        "candidate_id": f"SEAS-3/{variant.id}",
                        "sample": sample,
                        "reason": reason,
                        "count": count,
                        "months": [
                            _month_label(x.hold.schedule.month)
                            for x in rows
                            if x.hold.reason == reason
                        ],
                    }
                )
    return table


def _write_holds(outcomes: tuple[Outcome, ...]) -> None:
    columns = [
        "month", "window", "leg", "status", "reason", "detail", "contract", "delivery_expiry",
        "entry_session", "exit_session", "entry_c1_available_at_utc", "exit_c1_available_at_utc",
        "n_held_grid_sessions", "position_dv01_usd", "gross_bp", "cost_bp", "net_bp",
    ]  # fmt: skip
    with (OUT / "holds.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for outcome in outcomes:
            h, pnl = outcome.hold, outcome.returns
            s = h.schedule
            writer.writerow(
                [
                    _month_label(s.month),
                    s.sample,
                    "autumn" if s.side > 0 else "spring",
                    "kept" if pnl is not None else "excluded",
                    h.reason,
                    h.detail,
                    h.contract.symbol if h.contract else None,
                    h.expires_at.date() if h.expires_at is not None else None,
                    s.entry_session,
                    s.exit_session,
                    h.entry.closes_at.isoformat() if h.entry else None,
                    h.exit.closes_at.isoformat() if h.exit else None,
                    len(s.sessions_in_hold),
                    s.side * DV01_USD,
                    pnl.gross_bp if pnl else None,
                    pnl.cost_bp if pnl else None,
                    pnl.net_bp if pnl else None,
                ]
            )


def _write_trials(results: dict[str, dict[str, SampleResults]]) -> None:
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with (OUT / "trials.jsonl").open("w") as f:
        for variant in VARIANTS:
            for sample in SAMPLES:
                result = results[variant.id][sample]
                net = result["desk_net"]
                row = {
                    "candidate_id": f"SEAS-3/{variant.id}",
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": "net_bp_per_active_month",
                    "value": net.mean_bp,
                    "unit": "yield_bp",
                    "n_obs": net.n_obs,
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok" if net.mean_bp is not None else "failed",
                    "note": (
                        f"{variant.name}; scheduled={result['scheduled']}; "
                        f"excluded={result['n_excluded']}; NW lag={net.nw_lag}"
                    ),
                }
                f.write(json.dumps(row, allow_nan=False) + "\n")


def _serializable(value: object) -> object:
    if isinstance(value, Metrics):
        return asdict(value)
    raise TypeError(f"Unexpected results type: {type(value).__name__}")


def _publish(
    windows: dict[str, DateSpan],
    outcomes: dict[str, tuple[Outcome, ...]],
    pairs: tuple[EomPair, ...],
    audit: dict[str, object],
    stats: AlphaStats,
) -> None:
    results = {
        v.id: {s: _sample_stats(outcomes[v.id], s, v, stats) for s in SAMPLES} for v in VARIANTS
    }
    assert [results[H1.id][s]["scheduled"] for s in SAMPLES] == [51, 24]
    secondaries: dict[str, dict[str, object]] = {v.id: {} for v in SECONDARIES}
    for sample in SAMPLES:
        raw_p = [results[v.id][sample]["desk_net"].nw_p_one_sided for v in SECONDARIES]
        adj_p = stats["adjust_pvalues"]([p if p is not None else 1.0 for p in raw_p], "holm")
        for v, p, holm in zip(SECONDARIES, raw_p, adj_p, strict=True):
            secondaries[v.id][sample] = {
                **results[v.id][sample],
                "p_one_sided_positive_net": p,
                "holm_p_one_sided": holm if p is not None else None,
            }
    secondaries["S2/month-end-in"]["signed_month_end_return_correlation"] = {
        sample: _eom_correlation(pairs, sample) for sample in SAMPLES
    }
    exclusions = _exclusions(outcomes)
    payload = {
        "study": "SEAS-3",
        "level": "L1",
        "run_id": RUN_ID,
        "decision_cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "dv01_usd_per_order": DV01_USD,
        "windows_by_hold_month": {s: [str(a), str(b)] for s, (a, b) in windows.items()},
        "n_variants_evaluated": len(SIGNALS),
        "n_logged_rules": len(VARIANTS),
        "n_secondary_tests_per_window": len(SECONDARIES),
        "n_trial_records": len(VARIANTS) * len(SAMPLES),
        "H1": results[H1.id],
        "benchmarks": {
            "a_zero": {s: {"mean_net_bp": 0.0, "mean_net_usd": 0.0} for s in SAMPLES},
            **{v.id: results[v.id] for v in BENCHMARKS},
        },
        "secondaries": secondaries,
        "deflated_sharpe": {s: _deflated_sharpe(results, outcomes, s, stats) for s in SAMPLES},
        "kill_criteria": _kill_criteria(results),
        "exclusion_table": exclusions,
        "data_and_causality": audit,
    }
    (OUT / "results.json").write_text(
        json.dumps(payload, indent=2, default=_serializable, allow_nan=False) + "\n"
    )
    _write_holds(outcomes[H1.id])
    _write_trials(results)
    print("candidate | window | disposition | holds | excluded months")
    for row in exclusions:
        print(
            row["candidate_id"],
            row["sample"],
            row["reason"],
            row["count"],
            row["months"],
            sep=" | ",
        )


def main() -> None:
    """Run the registered development and validation windows, then write study artifacts."""
    stats = cast(
        "AlphaStats",
        runpy.run_path(str(REPO / ".claude/skills/quant-alpha-research/scripts/qar.py")),
    )
    _audit_known_answers(stats)
    windows = _windows()
    sessions = _session_set(seas3.sessions())
    rolls = _read_rolls()
    instruments = _read_instruments()
    quality = _read_quality()
    costs = desk_cost.load(seas3.study_dir() / "desk_cost.toml")
    outcomes: dict[str, tuple[Outcome, ...]] = {}
    pairs: tuple[EomPair, ...] = ()
    grid: MonthGrid = {}
    audit: dict[str, object] = {
        "known_answer_checks": "pass",
        "extract_manifest_sha256": hashlib.sha256(
            (seas3.study_dir() / "MANIFEST.json").read_bytes()
        ).hexdigest(),
    }
    for root in DURATION:
        timestamps, prices, marks = _load_bars(root)
        market = Market(root=root, rolls=rolls[root], instruments=instruments[root], marks=marks)
        front = _front_marks(market)
        assert front.keys() <= sessions
        if root == "ZN":
            grid = _grid(front)
            _audit_positions(front, grid, windows, prices)
            audit["calendar_position_assert_causal_cutoffs"] = 24
            audit["zn_reference_sessions"] = len(sessions)
            audit["zn_missing_front_c1_sessions"] = [
                str(d) for d in sorted(sessions - front.keys())
            ]
        cost_bp = 2 * costs[root].order_cost_bp(3.0)
        variants = tuple(v for v in VARIANTS if v.root == root)
        baseline = {
            v.id: _evaluate(
                v, grid, windows, market, prices=prices, quality=quality, round_trip_bp=cost_bp
            )
            for v in variants
        }
        replay = _audit_future_prices(
            variants,
            baseline,
            grid,
            windows,
            market,
            timestamps=timestamps,
            prices=prices,
            quality=quality,
            cost_bp=cost_bp,
        )
        audit[root] = {
            "all_hours_bars": len(timestamps),
            "front_c1_sessions": len(front),
            "front_c1_exact": sum(m.exact for m in front.values()),
            "front_c1_fallback": sum(not m.exact for m in front.values()),
            "causality_replay": replay,
        }
        outcomes.update(baseline)
        if root == "ZN":
            pairs = _eom_pairs(baseline["S2/month-end-in"], baseline[H1.id], grid, market, prices)
            audit["h1_contract_audit"] = _audit_h1_contracts(baseline[H1.id], rolls[root])
            h1 = baseline[H1.id]
            audit["h1_fallback_entry_months"] = [
                _month_label(x.hold.schedule.month)
                for x in h1
                if x.hold.entry and not x.hold.entry.exact
            ]
            audit["h1_fallback_exit_months"] = [
                _month_label(x.hold.schedule.month)
                for x in h1
                if x.hold.exit and not x.hold.exit.exact
            ]
        del prices, timestamps
    _publish(windows, outcomes, pairs, audit, stats)


if __name__ == "__main__":
    main()
