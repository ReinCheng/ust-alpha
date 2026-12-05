"""Run the frozen OPS-1 L1 study and write derived evidence beside this script."""

import calendar
import hashlib
import json
import math
import runpy
import tomllib
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Protocol, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import ops1
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
EXTRACT_CUT = date(2023, 1, 1)
TN_LAUNCH = date(2016, 1, 11)
MBS_START = date(2013, 12, 1)
CRISIS_START, CRISIS_END = date(2020, 3, 12), date(2020, 4, 30)
RUN_ID = "codex-r1-20261205"
MIN_PAR_USD = 100_000_000
UNIT_DV01_USD = int(1000 * desk_cost.DECISION_K)
PURCHASE, SALE, TBA = "Outright Coupon Purchase", "Outright Coupon Sale", "Outright TBA Purchase"
DIRECTIONS = {PURCHASE: 1, SALE: -1, TBA: 1}
MIN_TERM_MONTHS: dict[str, int] = dict(zip(ops1.ROOTS, (21, 50, 78, 113, 180, 300), strict=True))
DURATION: dict[str, float] = dict(zip(ops1.ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
SETTLE, MORNING, SPLIT = time(15), time(8, 45), time(9)
H1_ID = "OPS-1/H1/base"
B_ID = "OPS-1/B/matched-days"
SECONDARIES = (
    "OPS-1/S1/outright",
    "OPS-1/S2/entry0845",
    "OPS-1/S3/post-op",
    "OPS-1/S4/size",
    "OPS-1/S5/mbs",
    "OPS-1/S6/purchases-only",
)

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Json = bool | int | float | str | list[Json] | dict[str, Json] | None
type Fronts = dict[date, dict[str, Contract]]
type Coverage = dict[date, dict[str, tuple[Operation, ...]]]
type BarKey = tuple[date, str, int, str]
type TrialRow = tuple[str, str, Summary, str]
type SecondaryInput = tuple[Sequence[PnlRow], Sequence[date], Window, str, Sequence[Skip]]


class Mode(StrEnum):
    """Registered entry and exit schemes priced by the same mark engine."""

    BASE = "base"
    OUTRIGHT = "outright"
    MORNING = "entry0845"
    REVERSED = "post-op"


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive New York operation dates."""

    name: str
    start: date
    end: date

    def contains(self, day: date) -> bool:
        """Return eligibility by operation date."""
        return self.start <= day <= self.end


@dataclass(frozen=True, slots=True, kw_only=True)
class Operation:
    """Scheduled fields only. The results-time accepted amount lives separately."""

    operation_id: str
    day: date
    kind: str
    close: time
    start_maturity: date
    end_maturity: date

    @property
    def direction(self) -> int:
        """Return +1 for a purchase and -1 for a sale."""
        return DIRECTIONS[self.kind]


@dataclass(frozen=True, slots=True, kw_only=True)
class Exclusion:
    """One published operation with no scored position in its registered test."""

    operation_id: str
    date: str
    operation_type: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationInput:
    """Filtered rows, separate amounts for S4, and an audit of the original input."""

    eligible: tuple[Operation, ...]
    amounts_usd: dict[str, int]
    non_control_days: frozenset[date]
    excluded: tuple[Exclusion, ...]
    n_rows: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """A dated outright and its metadata valid for the operation session."""

    root: str
    instrument_id: int
    symbol: str
    first_date: date
    expiration: date
    tick_points: float

    @property
    def sector_maturity(self) -> date:
        """Return the registered shortest deliverable maturity from delivery month start."""
        start_month = self.expiration.year * 12 + self.expiration.month - 1
        year, month = divmod(start_month + MIN_TERM_MONTHS[self.root], 12)
        return date(year, month + 1, 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """One direction-signed exposure by day and purchased future, before scoring marks."""

    day: date
    legs: tuple[Contract, ...]
    direction: int
    close: time
    operation_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Skip:
    """One unpriced or ineligible day/future, with contributing operations."""

    date: str
    future: str
    operation_ids: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Planning:
    """Daily coverage, pair and outright plans, and exclusions before mark lookup."""

    coverage: Coverage
    pair: tuple[Plan, ...]
    outright: tuple[Plan, ...]
    skips: tuple[Skip, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """Close in points, known at the bar end in UTC epoch seconds."""

    end_utc_s: int
    close_points: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Minutes:
    """Completed 1-minute closes for a single dated contract in one CME session."""

    ends_utc_s: IntArray
    closes_points: FloatArray

    def trailing(self, deadline_utc_s: int, minutes: int, poison_after: int | None) -> Mark | None:
        """Get the latest completed close in the backward window, with an optional price overlay."""
        index = int(np.searchsorted(self.ends_utc_s, deadline_utc_s, side="right")) - 1
        if index < 0 or self.ends_utc_s[index] <= deadline_utc_s - 60 * minutes:
            return None
        end = int(self.ends_utc_s[index])
        close = float(self.closes_points[index])
        if poison_after is not None and end > poison_after:
            close = close * 1.71 + 101.0
        return Mark(end_utc_s=end, close_points=close)


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Session-partitioned price arrays with a lazy corruption of every future close."""

    calendar: tuple[date, ...]
    blocks: dict[BarKey, Minutes]
    poison_after: int | None = None

    def marks(
        self, legs: tuple[Contract, ...], day: date, clock: time, minutes: int
    ) -> tuple[Mark, ...] | None:
        """Return a completed close per dated leg on one common session."""
        deadline = epoch(day, clock)
        found: list[Mark] = []
        for leg in legs:
            block = self.blocks.get((day, leg.root, leg.instrument_id, leg.symbol))
            mark = None if block is None else block.trailing(deadline, minutes, self.poison_after)
            if mark is None:
                return None
            found.append(mark)
        return tuple(found)

    def prior_settle(self, plan: Plan) -> tuple[Mark, ...] | None:
        """Find C1's last marked session strictly before the trade, within each contract."""
        earliest = max(leg.first_date for leg in plan.legs)
        index = bisect_left(self.calendar, plan.day) - 1
        while index >= 0 and (day := self.calendar[index]) >= earliest:
            if marks := self.marks(plan.legs, day, SETTLE, 60):
                return marks
            index -= 1
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Trade or day P&L in yield bp per USD 3k DV01 unit."""

    gross_bp: float
    net_bp: float
    stress_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Observation:
    """One priced position or one pair's matched-control mean."""

    day: date
    pnl: Pnl


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """Priced plan with bar-end timestamps. Marks are retained in memory only."""

    plan: Plan
    entry: tuple[Mark, ...]
    exit: tuple[Mark, ...]
    pnl: Pnl
    split_bp: tuple[float, float] | None

    @property
    def day(self) -> date:
        """Return the operation date."""
        return self.plan.day


class PnlRow(Protocol):
    """A pair observation used by the same daily inference and accounting."""

    @property
    def day(self) -> date:
        """Return the date used in the daily sum."""
        ...

    @property
    def pnl(self) -> Pnl:
        """Return yield-bp P&L under each cost basis."""
        ...


class Inference(Protocol):
    """Narrow interface to the repository's tested research statistics."""

    def long_run_var(self, x: FloatArray, lags: int) -> float:
        """Return the Bartlett long-run variance of daily P&L."""
        ...

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Return adjusted p-values in original candidate order."""
        ...

    def dsr(self, r: FloatArray, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Return deflated Sharpe diagnostics at the supplied trial dispersion."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Statistics:
    """Yield-bp metrics with marked denominators and dependence-aware inference."""

    n_pairs: int
    n_days: int
    mean_bp_per_pair: float | None
    mean_bp_per_day: float | None
    mean_usd_per_pair: float | None
    mean_usd_per_day: float | None
    total_bp: float
    daily_sd_bp: float | None
    nw_lag: int | None
    nw_se_bp_per_day: float | None
    nw_t: float | None
    ci95_bp_per_day: tuple[float, float] | None
    p_one_sided: float | None
    daily_sharpe: float | None
    annualised_sharpe: float | None
    hit_rate_per_pair: float | None
    hit_rate_per_day: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """Window statistics and an aligned daily series for Sharpe deflation."""

    statistics: dict[str, Statistics]
    daily_net_bp: FloatArray
    evidence: dict[str, object]


@cache
def epoch(day: date, clock: time) -> int:
    """Convert an operation date and Eastern clock to a UTC epoch second using DST."""
    return int(datetime.combine(day, clock, NY).astimezone(UTC).timestamp())


def local_day(end_utc_s: int) -> date:
    """Recover the New York calendar day of a daytime mark."""
    return datetime.fromtimestamp(end_utc_s, tz=UTC).astimezone(NY).date()


def load_windows() -> tuple[Window, Window]:
    """Read registered dates and fail if the worker manifest disagrees."""
    config = tomllib.loads((REPO / "configs" / "holdouts.toml").read_text())["ops1"]
    manifest = ops1.manifest()
    assert manifest["study"] == "OPS-1"
    assert tuple(manifest["roots"]) == ops1.ROOTS
    assert config == manifest["windows"]
    assert manifest["span"][1] == EXTRACT_CUT.isoformat()
    dev_start, dev_end = map(date.fromisoformat, config["development"])
    val_start, val_end = map(date.fromisoformat, config["validation"])
    assert dev_start <= dev_end < val_start <= val_end < EXTRACT_CUT
    return (
        Window(name="development", start=dev_start, end=dev_end),
        Window(name="validation", start=val_start, end=val_end),
    )


def load_inference() -> Inference:
    """Use the checked-in research toolkit for HAC, Holm and deflated Sharpe."""
    functions = runpy.run_path(str(REPO / ".claude/skills/quant-alpha-research/scripts/qar.py"))

    class Toolkit:
        long_run_var = staticmethod(functions["long_run_var"])
        adjust_pvalues = staticmethod(functions["adjust_pvalues"])
        dsr = staticmethod(functions["dsr"])

    return cast("Inference", Toolkit())


def parse_operations(
    frame: pd.DataFrame, start: date, end: date, *, mbs: bool = False
) -> OperationInput:
    """Account for every source row and separate H1's cutoff from its scheduled inputs."""
    amount_column = "totalAmtAcceptedPar" if mbs else "totalParAmtAccepted"
    kinds = (TBA,) if mbs else (PURCHASE, SALE)
    dates = pd.to_datetime(frame["operationDate"], format="%Y-%m-%d").dt.date
    amounts = pd.to_numeric(frame[amount_column].str.replace(",", "", regex=False), errors="raise")
    assert not frame["operationId"].duplicated().any()
    assert dates.notna().all()
    assert dates.max() < EXTRACT_CUT
    nominal_days = frozenset(dates.loc[frame["operationType"].isin(kinds)])
    columns = ["operationId", "operationType", "closeTime"]
    rows = frame[columns].assign(day=dates, amount_usd=amounts)
    if not mbs:
        rows = rows.assign(low=frame["maturityRangeStart"], high=frame["maturityRangeEnd"])
    else:
        rows = rows.assign(low=date.min.isoformat(), high=date.max.isoformat())
    eligible: list[Operation] = []
    sizes: dict[str, int] = {}
    excluded: list[Exclusion] = []
    for operation_id, kind, close, day, amount_usd, low, high in rows.itertuples(
        index=False, name=None
    ):
        reason = ""
        if not start <= day <= end:
            reason = "outside_registered_operation_window"
        elif kind not in kinds:
            reason = "operation_type_excluded"
        elif pd.isna(amount_usd):
            reason = "accepted_par_missing"
        elif amount_usd < MIN_PAR_USD:
            reason = "accepted_par_below_threshold"
        elif pd.isna(close):
            reason = "operation_close_missing"
        elif pd.isna(low) or pd.isna(high) or low > high:
            reason = "maturity_range_invalid"
        if reason:
            excluded.append(
                Exclusion(
                    operation_id=operation_id,
                    date=day.isoformat(),
                    operation_type=kind,
                    reason=reason,
                )
            )
            continue
        eligible.append(
            Operation(
                operation_id=operation_id,
                day=day,
                kind=kind,
                close=time.fromisoformat(close),
                start_maturity=date.fromisoformat(low),
                end_maturity=date.fromisoformat(high),
            )
        )
        sizes[operation_id] = int(amount_usd)
    assert len(frame) == len(excluded) + len(eligible) == len(excluded) + len(sizes)
    return OperationInput(
        eligible=tuple(sorted(eligible, key=lambda op: (op.day, op.close, op.operation_id))),
        amounts_usd=sizes,
        non_control_days=nominal_days,
        excluded=tuple(excluded),
        n_rows=len(frame),
    )


def load_fronts() -> Fronts:
    """Join each roll-calendar front to a date-valid id, symbol and outright definition."""
    rolls = ops1.rolls()
    rolls = rolls.loc[
        rolls["root"].ne("TN") | rolls["session_date"].ge(pd.Timestamp(TN_LAUNCH)),
        ["session_date", "root", "front_id", "front_symbol"],
    ]
    assert rolls["session_date"].max().date() < EXTRACT_CUT
    assert not rolls.duplicated(["session_date", "root"]).any()
    definitions = ops1.instruments()
    fields = [
        "root",
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "activation",
        "expiration",
        "min_price_increment",
    ]
    refs = definitions.loc[
        definitions["root"].isin(ops1.ROOTS) & definitions["security_type"].eq("FUT"), fields
    ]
    del definitions
    mapped = rolls.merge(
        refs,
        left_on=["root", "front_id", "front_symbol"],
        right_on=["root", "instrument_id", "raw_symbol"],
        how="inner",
    )
    day = pd.to_datetime(mapped["session_date"], utc=True)
    first = pd.to_datetime(mapped["first_seen"], utc=True)
    last = pd.to_datetime(mapped["last_seen"], utc=True)
    active = pd.to_datetime(mapped["activation"], utc=True)
    expires = pd.to_datetime(mapped["expiration"], utc=True)
    # The reference builder uses date tolerances for definitions around session boundaries.
    valid = (
        first.le(day + pd.Timedelta(days=1))
        & last.ge(day - pd.Timedelta(days=3))
        & active.dt.normalize().le(day)
        & expires.gt(day)
        & mapped["min_price_increment"].gt(0)
    )
    dated = mapped.loc[valid].assign(
        first_date=(first - pd.Timedelta(days=1)).dt.date, expiry=expires.dt.date
    )
    assert len(dated) == len(rolls), "Every calendar front needs a date-valid tick and expiration"
    assert not dated.duplicated(["session_date", "root"]).any(), "Ambiguous dated definitions"
    fields = [
        "session_date",
        "root",
        "instrument_id",
        "raw_symbol",
        "first_date",
        "expiry",
        "min_price_increment",
    ]
    fronts: Fronts = defaultdict(dict)
    for dt, root, instrument, symbol, first_date, expiry, tick in dated[fields].itertuples(
        index=False, name=None
    ):
        fronts[dt.date()][root] = Contract(
            root=root,
            instrument_id=int(instrument),
            symbol=symbol,
            first_date=first_date,
            expiration=expiry,
            tick_points=float(tick),
        )
    return dict(fronts)


def load_tape(fronts: Fronts) -> tuple[Tape, dict[str, int]]:
    """Validate bar identity and retain UTC bar ends and closes in memory by session."""
    sessions = pd.to_datetime(ops1.sessions()["session_date"]).dt.date
    calendar_days = tuple(sorted(sessions))
    calendar_set = set(calendar_days)
    assert len(calendar_set) == len(calendar_days)
    assert calendar_days[-1] < EXTRACT_CUT
    blocks: dict[BarKey, Minutes] = {}
    counts: dict[str, int] = {}
    manifest_counts = ops1.manifest()["counts"]
    for root in ops1.ROOTS:
        frame = ops1.bars_1m(root)
        n = len(frame)
        assert n == manifest_counts[f"bars_1m/{root}"]
        counts[root] = n
        ts = pd.DatetimeIndex(frame["ts"])
        assert ts.tz is not None
        assert ts.is_monotonic_increasing
        starts_ns = ts.tz_convert(UTC).as_unit("ns").asi8
        assert np.all(starts_ns % 60_000_000_000 == 0)
        ends = starts_ns // 1_000_000_000 + 60
        closes = frame["close"].to_numpy(dtype=np.float64)
        assert np.all(np.isfinite(closes) & (closes > 0))
        front_flags = frame["is_front"].to_numpy(dtype=bool)
        groups = frame.groupby(["session_date", "instrument_id", "symbol"], sort=False).indices
        for key, index in groups.items():
            raw_day, instrument, symbol = cast("tuple[date, int, str]", key)
            day = raw_day if type(raw_day) is date else pd.Timestamp(raw_day).date()
            assert day in calendar_set
            assert root != "TN" or day >= TN_LAUNCH
            front = fronts[day][root]
            expected = (int(instrument), symbol) == (front.instrument_id, front.symbol)
            assert np.all(front_flags[index] == expected)
            ends_group = ends[index]
            assert np.all(np.diff(ends_group) > 0), "Duplicate or unsorted outright minutes"
            blocks[day, root, int(instrument), symbol] = Minutes(
                ends_utc_s=ends_group, closes_points=closes[index]
            )
        assert sum(map(len, groups.values())) == n
    return Tape(calendar=calendar_days, blocks=blocks), counts


def group_operations(operations: Iterable[Operation]) -> dict[date, list[Operation]]:
    """Group eligible schedule rows by date without consulting amounts or prices."""
    groups: dict[date, list[Operation]] = defaultdict(list)
    for operation in operations:
        groups[operation.day].append(operation)
    return dict(sorted(groups.items()))


def make_skip(day: date, root: str, operations: Iterable[Operation], reason: str) -> Skip:
    """Record a failed mapping or pricing decision with contributing operation IDs."""
    return Skip(
        date=day.isoformat(),
        future=root,
        reason=reason,
        operation_ids=tuple(op.operation_id for op in operations),
    )


def treasury_plans(operations: Iterable[Operation], fronts: Fronts) -> Planning:
    """Map inclusive sectors and use the nearest entirely uncovered future as the hedge."""
    coverage: Coverage = {}
    pairs: list[Plan] = []
    outright: list[Plan] = []
    skips: list[Skip] = []
    for day, rows in group_operations(operations).items():
        available = fronts.get(day, {})
        expected = {root for root in ops1.ROOTS if root != "TN" or day >= TN_LAUNCH}
        if set(available) != expected:
            coverage[day] = {}
            skips.append(make_skip(day, "", rows, "incomplete_session_front_reference"))
            continue
        sectors = {root: leg.sector_maturity for root, leg in available.items()}
        covered = {
            root: tuple(op for op in rows if op.start_maturity <= maturity <= op.end_maturity)
            for root, maturity in sectors.items()
        }
        coverage[day] = covered
        unmatched = [op for op in rows if not any(op in group for group in covered.values())]
        if unmatched:
            skips.append(make_skip(day, "", unmatched, "no_future_in_maturity_range"))
        open_roots = [root for root in ops1.ROOTS if root in covered and not covered[root]]
        for root in ops1.ROOTS:
            if not (sector_ops := covered.get(root)):
                continue
            directions = {op.direction for op in sector_ops}
            if len(directions) != 1:
                skips.append(make_skip(day, root, sector_ops, "mixed_operation_directions"))
                continue
            plan = Plan(
                day=day,
                legs=(available[root],),
                direction=directions.pop(),
                close=max(op.close for op in sector_ops),
                operation_ids=tuple(op.operation_id for op in sector_ops),
            )
            outright.append(plan)
            if not open_roots:
                skips.append(make_skip(day, root, sector_ops, "no_uncovered_hedge"))
                continue
            term = MIN_TERM_MONTHS[root]
            hedge = min(
                open_roots, key=lambda g: (abs(MIN_TERM_MONTHS[g] - term), MIN_TERM_MONTHS[g])
            )
            pairs.append(replace(plan, legs=(*plan.legs, available[hedge])))
    return Planning(
        coverage=coverage, pair=tuple(pairs), outright=tuple(outright), skips=tuple(skips)
    )


def mbs_plans(operations: Iterable[Operation], fronts: Fronts) -> tuple[list[Plan], list[Skip]]:
    """Use the latest qualifying TBA window per day for one long-ZN/short-ZF pair."""
    pairs: list[Plan] = []
    skips: list[Skip] = []
    for day, rows in group_operations(operations).items():
        available = fronts.get(day, {})
        if not {"ZN", "ZF"}.issubset(available):
            skips.append(make_skip(day, "ZN", rows, "incomplete_session_front_reference"))
            continue
        pairs.append(
            Plan(
                day=day,
                legs=(available["ZN"], available["ZF"]),
                direction=1,
                close=max(op.close for op in rows),
                operation_ids=tuple(op.operation_id for op in rows),
            )
        )
    return pairs, skips


def pair_return_bp(
    plan: Plan, first: tuple[Mark, ...], last: tuple[Mark, ...], bases: tuple[Mark, ...]
) -> float:
    """Return direction-signed P&L in yield bp, with positive P&L for a rising long leg."""
    legs_bp = [
        10_000 * (end.close_points - start.close_points) / (base.close_points * DURATION[leg.root])
        for leg, start, end, base in zip(plan.legs, first, last, bases, strict=True)
    ]
    return plan.direction * (legs_bp[0] - sum(legs_bp[1:]))


def trade_marks(
    plan: Plan, tape: Tape, mode: Mode
) -> tuple[tuple[Mark, ...], tuple[Mark, ...]] | str:
    """Return the scheme's entry and exit marks or a named coverage failure."""
    operation_mark = tape.marks(plan.legs, plan.day, plan.close, 15)
    if operation_mark is None:
        return "missing_operation_exit_mark"
    if mode == Mode.REVERSED:
        if plan.close >= SETTLE:
            return "operation_close_at_or_after_1500"
        end = tape.marks(plan.legs, plan.day, SETTLE, 60)
        return "missing_same_day_c1_exit_mark" if end is None else (operation_mark, end)
    if mode == Mode.MORNING:
        if plan.close <= MORNING:
            return "operation_close_at_or_before_0845"
        start = tape.marks(plan.legs, plan.day, MORNING, 1)
        reason = "missing_0845_entry_mark"
    else:
        start = tape.prior_settle(plan)
        reason = "no_prior_same_contract_c1_mark"
    return reason if start is None else (start, operation_mark)


def score_trade(plan: Plan, tape: Tape, order_bp: Mapping[str, float], mode: Mode) -> Trade | str:
    """Price one plan on its fixed dated contracts or return a specific unpriced reason."""
    marks = trade_marks(plan, tape, mode)
    if isinstance(marks, str):
        return marks
    entry, exit_marks = marks
    if any(a.end_utc_s >= b.end_utc_s for a, b in zip(entry, exit_marks, strict=True)):
        return "exit_mark_not_after_entry"
    if mode == Mode.REVERSED:
        plan = replace(plan, direction=-plan.direction)
    gross_bp = pair_return_bp(plan, entry, exit_marks, entry)
    desk_bp = 2 * sum(order_bp[leg.root] for leg in plan.legs)
    stress_bp = 0.0
    for leg, mark in zip(plan.legs, entry, strict=True):
        point_usd = spec(leg.root).point_usd
        contract_dv01_usd = mark.close_points * point_usd * DURATION[leg.root] / 10_000
        stress_bp += (leg.tick_points * point_usd + 2.50) / contract_dv01_usd
    split = None
    if mode == Mode.BASE and plan.close >= SPLIT:
        middle = tape.marks(plan.legs, plan.day, SPLIT, 1)
        if middle is not None and all(
            a.end_utc_s < m.end_utc_s <= b.end_utc_s
            for a, m, b in zip(entry, middle, exit_marks, strict=True)
        ):
            split = (
                pair_return_bp(plan, entry, middle, entry),
                pair_return_bp(plan, middle, exit_marks, entry),
            )
            assert math.isclose(sum(split), gross_bp, abs_tol=1e-12)
    return Trade(
        plan=plan,
        entry=entry,
        exit=exit_marks,
        split_bp=split,
        pnl=Pnl(gross_bp=gross_bp, net_bp=gross_bp - desk_bp, stress_bp=gross_bp - stress_bp),
    )


def score_plans(
    plans: Iterable[Plan], tape: Tape, order_bp: Mapping[str, float], mode: Mode
) -> tuple[list[Trade], list[Skip]]:
    """Retain every scoring failure alongside the successful pair or outright observations."""
    trades: list[Trade] = []
    skips: list[Skip] = []
    for plan in plans:
        scored = score_trade(plan, tape, order_bp, mode)
        if isinstance(scored, Trade):
            trades.append(scored)
        else:
            skips.append(
                Skip(
                    date=plan.day.isoformat(),
                    future=plan.legs[0].root,
                    operation_ids=plan.operation_ids,
                    reason=scored,
                )
            )
    return trades, skips


def size_diagnostic(
    base: Sequence[Trade], coverage: Coverage, amounts_usd: Mapping[str, int]
) -> list[Observation]:
    """Scale fixed-size unit P&L by published size against strictly earlier same-root amounts."""
    days = tuple(coverage)
    indices = {day: index for index, day in enumerate(days)}
    weighted: list[Observation] = []
    for trade in base:
        i = indices[trade.day]
        root = trade.plan.legs[0].root
        prior = [coverage[day].get(root, ()) for day in days[max(i - 60, 0) : i]]
        if sum(bool(rows) for rows in prior) < 20:
            continue
        denominator_usd = float(
            np.median([amounts_usd[o.operation_id] for rows in prior for o in rows])
        )
        amount_usd = sum(amounts_usd[o.operation_id] for o in coverage[trade.day][root])
        weight = float(np.clip(amount_usd / denominator_usd, 0.25, 2))
        pnl = trade.pnl
        weighted.append(
            Observation(
                day=trade.day,
                pnl=Pnl(
                    gross_bp=weight * pnl.gross_bp,
                    net_bp=weight * pnl.net_bp,
                    stress_bp=weight * pnl.stress_bp,
                ),
            )
        )
    return weighted


def nw_se(values: FloatArray, inference: Inference) -> tuple[int | None, float | None]:
    """Return the registered lag and HAC standard error of the daily mean, in yield bp."""
    n = len(values)
    if n < 3:
        return None, None
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    variance = inference.long_run_var(values, lag)
    return lag, math.sqrt(variance / n) if variance > 0 else None


def score_statistics(
    pairs_bp: FloatArray, days_bp: FloatArray, annual_days: float, inference: Inference
) -> Statistics:
    """Compute pair and operation-day P&L, plus HAC inference on the latter."""
    pair_mean = float(pairs_bp.mean()) if len(pairs_bp) else None
    day_mean = float(days_bp.mean()) if len(days_bp) else None
    sd = float(days_bp.std(ddof=1)) if len(days_bp) > 1 else None
    daily_sharpe = day_mean / sd if sd is not None and sd > 0 and day_mean is not None else None
    lag, se = nw_se(days_bp, inference)
    nw_t = day_mean / se if se is not None and day_mean is not None else None
    ci = None
    if day_mean is not None and se is not None:
        ci = day_mean - 1.95996398454 * se, day_mean + 1.95996398454 * se
    return Statistics(
        n_pairs=len(pairs_bp),
        n_days=len(days_bp),
        mean_bp_per_pair=pair_mean,
        mean_bp_per_day=day_mean,
        total_bp=float(days_bp.sum()),
        daily_sd_bp=sd,
        mean_usd_per_pair=None if pair_mean is None else pair_mean * UNIT_DV01_USD,
        mean_usd_per_day=None if day_mean is None else day_mean * UNIT_DV01_USD,
        nw_lag=lag,
        nw_se_bp_per_day=se,
        nw_t=nw_t,
        ci95_bp_per_day=ci,
        p_one_sided=None if nw_t is None else 0.5 * math.erfc(nw_t / math.sqrt(2)),
        daily_sharpe=daily_sharpe,
        annualised_sharpe=None if daily_sharpe is None else daily_sharpe * math.sqrt(annual_days),
        hit_rate_per_pair=float((pairs_bp > 0).mean()) if len(pairs_bp) else None,
        hit_rate_per_day=float((days_bp > 0).mean()) if len(days_bp) else None,
    )


def concentration(
    values: FloatArray, dates: Sequence[date], pair_counts: IntArray, inference: Inference
) -> dict[str, object]:
    """Measure the influence of each extreme day and of leaving an operation year out."""
    if not dates:
        return {"best_day": None, "worst_day": None, "leave_one_year_out_nw_t_range": None}
    day_total_bp = float(values.sum())
    n_pairs = int(pair_counts.sum())

    def extreme(index: int) -> dict[str, object]:
        observed_bp = float(values[index])
        rest_bp = day_total_bp - observed_bp
        remaining_pairs = n_pairs - int(pair_counts[index])
        return {
            "date": dates[index].isoformat(),
            "pnl_bp": observed_bp,
            "mean_without_day_bp_per_day": rest_bp / (len(dates) - 1) if len(dates) > 1 else None,
            "mean_without_day_bp_per_pair": rest_bp / remaining_pairs if remaining_pairs else None,
        }

    years = np.array([day.year for day in dates])
    leave_out: dict[str, float | None] = {}
    for year in np.unique(years):
        kept = values[years != year]
        _, se = nw_se(kept, inference)
        leave_out[str(year)] = None if se is None else float(kept.mean()) / se
    valid_t = [t for t in leave_out.values() if t is not None]
    return {
        "best_day": extreme(int(np.argmax(values))),
        "worst_day": extreme(int(np.argmin(values))),
        "leave_one_year_out_nw_t": leave_out,
        "leave_one_year_out_nw_t_range": [min(valid_t), max(valid_t)] if valid_t else None,
    }


def elapsed_years(window: Window) -> float:
    """Express the inclusive sample's elapsed calendar time in years, including idle periods."""
    return sum(
        ((min(window.end, date(year, 12, 31)) - max(window.start, date(year, 1, 1))).days + 1)
        / (365 + calendar.isleap(year))
        for year in range(window.start.year, window.end.year + 1)
    )


def summarize(
    rows: Sequence[PnlRow], dates: Sequence[date], window: Window, inference: Inference
) -> Summary:
    """Aggregate same-day legs and pairs before HAC, including eligible days with zero trades."""
    index_by_day = {day: i for i, day in enumerate(dates)}
    assert len(index_by_day) == len(dates)
    assert list(index_by_day) == sorted(index_by_day)
    index = np.array([index_by_day[row.day] for row in rows], dtype=np.int64)
    pair_counts = np.bincount(index, minlength=len(dates))
    annual_days = len(dates) / elapsed_years(window)
    statistics: dict[str, Statistics] = {}
    exposures: dict[str, object] = {}
    daily_net_bp: FloatArray = np.zeros(len(dates), dtype=np.float64)
    for basis, field in (
        ("gross", "gross_bp"),
        ("desk_net", "net_bp"),
        ("stress_net", "stress_bp"),
    ):
        pairs_bp = np.array([getattr(row.pnl, field) for row in rows], dtype=np.float64)
        days_bp = np.bincount(index, weights=pairs_bp, minlength=len(dates)).astype(np.float64)
        assert math.isclose(float(pairs_bp.sum()), float(days_bp.sum()), abs_tol=1e-10)
        statistics[basis] = score_statistics(pairs_bp, days_bp, annual_days, inference)
        exposures[basis] = concentration(days_bp, dates, pair_counts, inference)
        if basis == "desk_net":
            daily_net_bp = days_bp
    return Summary(
        statistics=statistics,
        daily_net_bp=daily_net_bp,
        evidence={
            "operation_days": len(dates),
            "traded_days": int((pair_counts > 0).sum()),
            "annualisation_days_per_year": annual_days,
            "pairs": len(rows),
            **{basis: asdict(metrics) for basis, metrics in statistics.items()},
            "concentration": exposures,
        },
    )


def yearly(
    rows: Sequence[PnlRow], dates: Sequence[date], window: Window, inference: Inference
) -> dict[str, object]:
    """Report year slices on eligible operation days, including zero-activity years."""
    out: dict[str, object] = {}
    for year in range(window.start.year, window.end.year + 1):
        year_window = Window(
            name=window.name,
            start=max(window.start, date(year, 1, 1)),
            end=min(window.end, date(year, 12, 31)),
        )
        out[str(year)] = summarize(
            [row for row in rows if row.day.year == year],
            [day for day in dates if day.year == year],
            year_window,
            inference,
        ).evidence
    return out


def trade_days(rows: Iterable[PnlRow]) -> list[date]:
    """Return distinct dates of the supplied priced observations, in ascending order."""
    return sorted({row.day for row in rows})


def split_returns(trades: Sequence[Trade]) -> dict[str, int | float | None]:
    """Measure the gross two-part return on pairs with exact 09:00 split marks for both legs."""
    parts = [t.split_bp for t in trades if t.split_bp is not None]
    return {
        "pairs_with_split": len(parts),
        "pairs_without_split": len(trades) - len(parts),
        "overnight_gross_bp_per_pair": float(np.mean([p[0] for p in parts])) if parts else None,
        "intraday_gross_bp_per_pair": float(np.mean([p[1] for p in parts])) if parts else None,
        "complete_pairs_gross_bp_per_pair": float(np.mean([sum(p) for p in parts]))
        if parts
        else None,
    }


def daily_positions(trades: Sequence[Trade], dates: Sequence[date]) -> list[dict[str, object]]:
    """Share dates, unit positions and derived daily returns without writing bar marks."""
    by_date: dict[date, list[Trade]] = defaultdict(list)
    for trade in trades:
        by_date[trade.day].append(trade)
    return [
        {
            "date": day.isoformat(),
            "positions": [
                {
                    "purchased_future": trade.plan.legs[0].root,
                    "hedge_future": trade.plan.legs[1].root,
                    "direction": trade.plan.direction,
                    "purchased_dv01_usd": trade.plan.direction * UNIT_DV01_USD,
                    "hedge_dv01_usd": -trade.plan.direction * UNIT_DV01_USD,
                }
                for trade in by_date[day]
            ],
            "gross_bp": sum(t.pnl.gross_bp for t in by_date[day]),
            "net_bp": sum(t.pnl.net_bp for t in by_date[day]),
            "stress_net_bp": sum(t.pnl.stress_bp for t in by_date[day]),
        }
        for day in dates
    ]


def h1_evidence(
    trades: Sequence[Trade],
    dates: Sequence[date],
    window: Window,
    inference: Inference,
    summary: Summary,
) -> dict[str, object]:
    """Attach H1 breakdowns and the public day-level record to the registered window headline."""
    by_future = {root: [t for t in trades if t.plan.legs[0].root == root] for root in ops1.ROOTS}
    by_direction = {
        "purchases": [t for t in trades if t.plan.direction == 1],
        "sales": [t for t in trades if t.plan.direction == -1],
    }
    return {
        **summary.evidence,
        "share_of_sales": len(by_direction["sales"]) / len(trades) if trades else None,
        "by_year": yearly(trades, dates, window, inference),
        "by_future": {
            root: summarize(ts, trade_days(ts), window, inference).evidence
            for root, ts in by_future.items()
        },
        "by_direction": {
            kind: summarize(ts, trade_days(ts), window, inference).evidence
            for kind, ts in by_direction.items()
        },
        "overnight_and_intraday": split_returns(trades),
        "daily": daily_positions(trades, dates),
    }


def mean_control(rows: Sequence[Trade]) -> Pnl:
    """Average equally within a treated pair, giving every matched pair one contrast."""
    n = len(rows)
    return Pnl(
        gross_bp=sum(r.pnl.gross_bp for r in rows) / n,
        net_bp=sum(r.pnl.net_bp for r in rows) / n,
        stress_bp=sum(r.pnl.stress_bp for r in rows) / n,
    )


def benchmark(
    trades: Sequence[Trade],
    window: Window,
    ineligible_days: frozenset[date],
    *,
    fronts: Fronts,
    tape: Tape,
    order_bp: Mapping[str, float],
    inference: Inference,
) -> tuple[Summary, Summary, dict[str, object]]:
    """Price all four registered matched dates for each pair on its control-day contracts."""
    sessions = set(tape.calendar)
    treated: list[Trade] = []
    matched: list[Observation] = []
    differences: list[Observation] = []
    controls_per_pair: Counter[int] = Counter()
    rejected_controls: Counter[str] = Counter()
    control_days: set[date] = set()
    for trade in trades:
        plan = trade.plan
        controls: list[Trade] = []
        for offset in (-14, -7, 7, 14):
            day = plan.day + timedelta(days=offset)
            if not window.contains(day):
                rejected_controls["outside_sample"] += 1
            elif day not in sessions:
                rejected_controls["not_a_session"] += 1
            elif day in ineligible_days:
                rejected_controls["nominal_coupon_operation_any_size"] += 1
            elif not all(leg.root in fronts.get(day, {}) for leg in plan.legs):
                rejected_controls["missing_control_front"] += 1
            else:
                legs = tuple(fronts[day][leg.root] for leg in plan.legs)
                control = score_trade(replace(plan, day=day, legs=legs), tape, order_bp, Mode.BASE)
                if isinstance(control, Trade):
                    controls.append(control)
                    control_days.add(day)
                else:
                    rejected_controls[control] += 1
        controls_per_pair[len(controls)] += 1
        if not controls:
            continue
        average = mean_control(controls)
        raw = trade.pnl
        contrast = Pnl(
            gross_bp=raw.gross_bp - average.gross_bp,
            net_bp=raw.net_bp - average.net_bp,
            stress_bp=raw.stress_bp - average.stress_bp,
        )
        assert math.isclose(contrast.gross_bp, contrast.net_bp, abs_tol=1e-12)
        treated.append(trade)
        matched.append(Observation(day=plan.day, pnl=average))
        differences.append(Observation(day=plan.day, pnl=contrast))

    assert sum(rejected_controls.values()) + sum(
        k * n for k, n in controls_per_pair.items()
    ) == 4 * len(trades)
    days = trade_days(matched)
    summary = summarize(matched, days, window, inference)
    difference = summarize(differences, days, window, inference)
    return (
        summary,
        difference,
        {
            "eligible_h1_pairs": len(trades),
            "matched_h1_pairs": len(matched),
            "control_pairs": sum(k * n for k, n in controls_per_pair.items()),
            "unique_control_days": len(control_days),
            "controls_per_pair": dict(sorted(controls_per_pair.items())),
            "control_exclusions": dict(sorted(rejected_controls.items())),
            "h1_matched_subset": summarize(treated, days, window, inference).evidence,
            "matched_days_b": {
                **summary.evidence,
                "by_year": yearly(matched, days, window, inference),
            },
            "h1_minus_b": {
                **difference.evidence,
                "by_year": yearly(differences, days, window, inference),
            },
        },
    )


def audit_operations(
    source: OperationInput, trades: Sequence[Trade], skips: Sequence[Skip]
) -> dict[str, object]:
    """Assert every source operation is mapped to a scored position or explicitly excluded."""
    mapped = {i for trade in trades for i in trade.plan.operation_ids}
    reasons_by_op: dict[str, set[str]] = defaultdict(set)
    for skip in skips:
        for i in skip.operation_ids:
            reasons_by_op[i].add(skip.reason)
    eligible_excluded = [
        Exclusion(
            operation_id=op.operation_id,
            date=op.day.isoformat(),
            operation_type=op.kind,
            reason=" | ".join(sorted(reasons_by_op[op.operation_id])),
        )
        for op in source.eligible
        if op.operation_id not in mapped
    ]
    exclusions = sorted(
        (*source.excluded, *eligible_excluded), key=lambda row: (row.date, row.operation_id)
    )
    excluded_ids = {e.operation_id for e in exclusions}
    assert all(e.reason for e in exclusions)
    assert len(excluded_ids) == len(exclusions)
    assert mapped.isdisjoint(excluded_ids)
    assert source.n_rows == len(mapped) + len(exclusions)
    return {
        "source_operations": source.n_rows,
        "eligible_operations": len(source.eligible),
        "mapped_operations": len(mapped),
        "excluded_operations": len(exclusions),
        "eligible_excluded_operations": len(eligible_excluded),
        "excluded_by_reason": dict(sorted(Counter(e.reason for e in exclusions).items())),
        "exclusions": [asdict(e) for e in exclusions],
        "day_future_mapping_or_mark_failures": [asdict(s) for s in skips],
    }


def audit_marks(trades: Sequence[Trade], tape: Tape, fronts: Fronts) -> dict[str, int]:
    """Count fallback use and exposure to the scheduled roll at the prior 15:00 mark."""
    totals: Counter[str] = Counter(
        dict.fromkeys(
            (
                "entry_fallback_pairs",
                "entry_fallback_legs",
                "exit_fallback_pairs",
                "exit_fallback_legs",
                "pairs_skipping_unmarked_preceding_session",
                "pairs_entering_nonfront_leg",
                "legs_entering_nonfront",
                "pairs_with_operation_day_front_switch",
                "pairs_on_any_active_front_switch_day",
            ),
            0,
        )
    )
    for trade in trades:
        day = trade.day
        entry_day = local_day(trade.entry[0].end_utc_s)
        previous = tape.calendar[bisect_left(tape.calendar, day) - 1]
        assert all(local_day(mark.end_utc_s) == entry_day for mark in trade.entry)
        assert all(local_day(mark.end_utc_s) == day for mark in trade.exit)
        assert entry_day <= previous < day
        assert all(fronts[day][leg.root] == leg for leg in trade.plan.legs)
        entry_fallback = sum(mark.end_utc_s != epoch(entry_day, SETTLE) for mark in trade.entry)
        exit_fallback = sum(mark.end_utc_s != epoch(day, trade.plan.close) for mark in trade.exit)
        nonfront = sum(fronts.get(entry_day, {}).get(leg.root) != leg for leg in trade.plan.legs)
        switch = any(fronts.get(previous, {}).get(leg.root) != leg for leg in trade.plan.legs)
        market_switch = any(
            fronts.get(previous, {}).get(root) != current for root, current in fronts[day].items()
        )
        totals["entry_fallback_pairs"] += entry_fallback > 0
        totals["entry_fallback_legs"] += entry_fallback
        totals["exit_fallback_pairs"] += exit_fallback > 0
        totals["exit_fallback_legs"] += exit_fallback
        totals["pairs_skipping_unmarked_preceding_session"] += entry_day < previous
        totals["pairs_entering_nonfront_leg"] += nonfront > 0
        totals["legs_entering_nonfront"] += nonfront
        totals["pairs_with_operation_day_front_switch"] += switch
        totals["pairs_on_any_active_front_switch_day"] += market_switch
    return dict(totals)


def assert_boundaries(order_bp: Mapping[str, float]) -> None:
    """Check known-answer sign, DST, fallback and roll boundaries without any vendor prices."""
    thu, fri, mon = date(2021, 11, 4), date(2021, 11, 5), date(2021, 11, 8)

    def block(day: date, closes: Sequence[tuple[time, float]]) -> Minutes:
        return Minutes(
            ends_utc_s=np.array([epoch(day, t) for t, _ in closes], dtype=np.int64),
            closes_points=np.array([p for _, p in closes], dtype=np.float64),
        )

    zn = Contract(
        root="ZN",
        instrument_id=1,
        symbol="ZNH2",
        first_date=thu,
        expiration=date(2022, 3, 22),
        tick_points=1 / 64,
    )
    zf = replace(zn, root="ZF", instrument_id=2, symbol="ZFZ1", expiration=date(2021, 12, 31))
    old_zn = replace(zn, instrument_id=3, symbol="ZNZ1", expiration=date(2021, 12, 21))
    tape = Tape(
        calendar=(thu, fri, mon),
        blocks={
            (thu, "ZN", 1, "ZNH2"): block(thu, [(SETTLE, 100)]),
            (thu, "ZF", 2, "ZFZ1"): block(thu, [(SETTLE, 100)]),
            (fri, "ZN", 1, "ZNH2"): block(fri, [(time(14, 46), 101), (time(15, 1), 543)]),
            (fri, "ZN", 3, "ZNZ1"): block(fri, [(SETTLE, 10)]),
            (mon, "ZN", 1, "ZNH2"): block(
                mon, [(SPLIT, 100.5), (time(11), 101), (time(11, 1), 999)]
            ),
            (mon, "ZF", 2, "ZFZ1"): block(mon, [(SPLIT, 100), (time(10, 46), 100)]),
        },
    )
    plan = Plan(day=mon, legs=(zn, zf), direction=1, close=time(11), operation_ids=())
    trade = score_trade(plan, tape, order_bp, Mode.BASE)
    assert isinstance(trade, Trade)
    assert trade.split_bp is not None
    assert [m.end_utc_s for m in trade.entry] == [epoch(thu, SETTLE)] * 2
    assert trade.exit[0].end_utc_s == epoch(mon, time(11))
    assert trade.exit[1].end_utc_s == epoch(mon, time(10, 46))
    assert math.isclose(trade.pnl.gross_bp, 100 / DURATION["ZN"])
    assert math.isclose(sum(trade.split_bp), trade.pnl.gross_bp)
    reversed_sign = score_trade(replace(plan, direction=-1), tape, order_bp, Mode.BASE)
    assert isinstance(reversed_sign, Trade)
    assert reversed_sign.pnl.gross_bp == -trade.pnl.gross_bp
    assert tape.marks((old_zn,), mon, time(11), 15) is None
    expired_fallback = block(mon, [(time(10, 45), 100), (time(11, 1), 1)])
    assert expired_fallback.trailing(epoch(mon, time(11)), 15, None) is None
    assert epoch(mon, SETTLE) - epoch(fri, SETTLE) == 73 * 3600
    poison = replace(tape, poison_after=epoch(mon, time(11)))
    assert poison.marks((zn,), mon, time(11, 1), 1) != tape.marks((zn,), mon, time(11, 1), 1)
    assert score_trade(plan, poison, order_bp, Mode.BASE) == trade
    assert zn.sector_maturity == date(2028, 9, 1)

    available = {root: replace(zn, root=root) for root in ops1.ROOTS}
    op = Operation(
        operation_id="one",
        day=mon,
        kind=PURCHASE,
        close=time(10),
        start_maturity=zn.sector_maturity,
        end_maturity=zn.sector_maturity,
    )
    later = replace(op, operation_id="two", close=time(11))
    planned = treasury_plans([op, later], {mon: available})
    assert len(planned.pair) == 1
    assert planned.pair[0].close == time(11)
    assert planned.pair[0].legs[1].root == "ZF"
    conflicted = treasury_plans([op, replace(later, kind=SALE)], {mon: available})
    assert not conflicted.pair
    assert conflicted.skips[0].reason == "mixed_operation_directions"
    all_sectors = replace(op, start_maturity=date(2000, 1, 1), end_maturity=date(2055, 1, 1))
    all_covered = treasury_plans([all_sectors], {mon: available})
    assert not all_covered.pair
    assert len(all_covered.outright) == len(ops1.ROOTS)

    ends = pd.date_range("2021-03-15 13:00", freq="min", periods=20, tz=UTC)
    probe = pd.DataFrame({"points": np.arange(20, dtype=np.float64) + 100}, index=ends)

    def completed(frame: pd.DataFrame) -> pd.Series[float]:
        seconds = pd.DatetimeIndex(frame.index).as_unit("s").asi8
        series = Minutes(
            ends_utc_s=seconds, closes_points=frame["points"].to_numpy(dtype=np.float64)
        )
        values = [
            m.close_points for s in seconds if (m := series.trailing(int(s), 1, None)) is not None
        ]
        return pd.Series(values, index=frame.index, dtype=np.float64)

    assert_causal(completed, probe)


def assert_replay_causal(
    raw_ops: pd.DataFrame,
    source: OperationInput,
    planning: Planning,
    trades: Sequence[Trade],
    windows: tuple[Window, Window],
    *,
    fronts: Fronts,
    tape: Tape,
    order_bp: Mapping[str, float],
) -> dict[str, int | bool]:
    """Reprice H1 under full post-exit close overlays and acceptance-size corruption."""
    for trade in trades:
        cutoff = max(mark.end_utc_s for mark in trade.exit)
        poisoned = replace(tape, poison_after=cutoff)
        assert score_trade(trade.plan, poisoned, order_bp, Mode.BASE) == trade

    raw_par = pd.to_numeric(raw_ops["totalParAmtAccepted"].str.replace(",", "", regex=False))
    replacement = pd.Series(
        np.where(raw_par.ge(MIN_PAR_USD), 9_876_543_210, 42), index=raw_ops.index
    )
    poisoned_par = (replacement + replacement.eq(raw_par)).where(raw_par.notna())
    changed = raw_ops.assign(totalParAmtAccepted=poisoned_par.astype(str))
    poisoned_ops = parse_operations(changed, windows[0].start, windows[1].end)
    assert poisoned_ops.eligible == source.eligible
    assert poisoned_ops.excluded == source.excluded
    assert poisoned_ops.non_control_days == source.non_control_days
    assert all(usd != poisoned_ops.amounts_usd[key] for key, usd in source.amounts_usd.items())
    poisoned_plans = treasury_plans(poisoned_ops.eligible, fronts)
    assert poisoned_plans == planning
    poisoned_trades, _ = score_plans(poisoned_plans.pair, tape, order_bp, Mode.BASE)
    assert list(trades) == poisoned_trades
    return {
        "post_exit_price_corruption_pairs": len(trades),
        "distinct_price_corruption_cutoffs_utc": len(
            {max(m.end_utc_s for m in t.exit) for t in trades}
        ),
        "accepted_par_rows_corrupted": int(raw_par.notna().sum()),
        "eligible_accepted_par_rows_corrupted": len(source.amounts_usd),
        "accepted_par_corruption_preserves_threshold_membership": True,
        "positions_entries_and_returns_unchanged": True,
        "synthetic_boundary_and_library_assert_causal_passed": True,
    }


def distinct_trial_deflation(
    development: Mapping[str, Summary], validation: Summary, inference: Inference
) -> dict[str, object]:
    """Estimate the DSR benchmark on the seven development candidates, then hold it fixed."""
    raw = {candidate: s.statistics["desk_net"].daily_sharpe for candidate, s in development.items()}
    observed = [sr for sr in raw.values() if sr is not None]
    assert len(observed) >= 2
    dispersion = float(np.std(observed, ddof=1))

    def deflate(s: Summary) -> dict[str, object]:
        metrics = inference.dsr(s.daily_net_bp, len(development), dispersion)
        return {key: value if math.isfinite(value) else None for key, value in metrics.items()}

    return {
        "distinct_candidates": len(development),
        "candidates_with_sharpes": len(observed),
        "development_cross_trial_daily_sharpe_sd": dispersion,
        "development": {candidate: deflate(s) for candidate, s in development.items()},
        "validation_h1_at_development_dispersion": deflate(validation),
        "interpretation": (
            "Moment-based DSR uses a reference with independent days and trials. HAC decides H1."
        ),
    }


def judge(development: Summary, validation: Summary, contrast: Summary) -> dict[str, object]:
    """Apply only the four registered sequential gates at desk-v1."""
    dev, val = development.statistics["desk_net"], validation.statistics["desk_net"]
    diff_bp = contrast.statistics["desk_net"].mean_bp_per_pair
    dev_ok = (
        dev.mean_bp_per_pair is not None
        and dev.mean_bp_per_pair > 0
        and (dev.nw_t is not None and dev.nw_t >= 1.5)
    )
    val_ok = val.mean_bp_per_pair is not None and val.mean_bp_per_pair > 0
    passed = dev_ok and val_ok
    better_than_control = diff_bp is not None and diff_bp > 0
    return {
        "verdict": ("eligible_for_l2" if better_than_control else "watch")
        if passed
        else "rejected",
        "1_development": {
            "status": "passed" if dev_ok else "triggered",
            "threshold_nw_t": 1.5,
            "mean_net_bp_per_pair": dev.mean_bp_per_pair,
            "nw_t": dev.nw_t,
        },
        "2_validation": {
            "status": "passed" if val_ok else "triggered",
            "mean_net_bp_per_pair": val.mean_bp_per_pair,
        },
        "3_development_benchmark": {
            "status": ("passed" if better_than_control else "triggered")
            if passed
            else "not_applicable",
            "mean_h1_minus_b_net_bp_per_pair": diff_bp,
        },
        "4_l1_to_l2": {
            "status": "eligible_for_blind_replication" if passed else "not_applicable",
            "holdout": "unrun",
        },
    }


def write_evidence(results: dict[str, object], trials: Sequence[TrialRow]) -> None:
    """Write deterministic JSON and one hash-linked trial record per candidate and window."""
    digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    records: list[dict[str, Json]] = []
    for candidate, sample, summary, note in trials:
        metrics = summary.statistics["desk_net"]
        value = metrics.mean_bp_per_pair
        records.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": "net_bp_per_pair",
                "value": value,
                "unit": "bp",
                "n_obs": metrics.n_pairs,
                "cost_id": "desk-v1",
                "code": digest,
                "status": "ok" if value is not None else "failed",
                "note": note,
            }
        )
    (HERE / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in records)
    )


def evaluate_secondaries(
    development: Window,
    primary: Summary,
    source: OperationInput,
    mbs_source: OperationInput,
    planning: Planning,
    *,
    base: Sequence[Trade],
    fronts: Fronts,
    tape: Tape,
    order_bp: Mapping[str, float],
    inference: Inference,
) -> tuple[dict[str, dict[str, object]], dict[str, Summary], list[TrialRow], dict[str, object]]:
    """Evaluate the six registered development tests and their one-sided Holm family."""
    dev_plans = [plan for plan in planning.pair if development.contains(plan.day)]
    outright_plans = [plan for plan in planning.outright if development.contains(plan.day)]
    outright, skips_s1 = score_plans(outright_plans, tape, order_bp, Mode.OUTRIGHT)
    morning, skips_s2 = score_plans(dev_plans, tape, order_bp, Mode.MORNING)
    reversed_trades, skips_s3 = score_plans(dev_plans, tape, order_bp, Mode.REVERSED)
    dev_base = [trade for trade in base if development.contains(trade.day)]
    dev_coverage = {d: cover for d, cover in planning.coverage.items() if development.contains(d)}
    sized = size_diagnostic(dev_base, dev_coverage, source.amounts_usd)
    mbs, mbs_mapping_skips = mbs_plans(mbs_source.eligible, fronts)
    mbs_trades, mbs_price_skips = score_plans(mbs, tape, order_bp, Mode.BASE)
    purchases = [trade for trade in dev_base if trade.plan.direction == 1]
    mbs_dates = sorted(group_operations(mbs_source.eligible))
    purchase_dates = sorted(
        {o.day for o in source.eligible if development.contains(o.day) and o.direction == 1}
    )
    dev_dates = list(dev_coverage)
    mbs_window = replace(development, start=MBS_START)
    secondary_inputs: tuple[SecondaryInput, ...] = (
        (outright, dev_dates, development, "One outright leg with two orders.", skips_s1),
        (morning, dev_dates, development, "Exact close of the 08:44 ET bar.", skips_s2),
        (reversed_trades, dev_dates, development, "Reverse from operation mark to C1.", skips_s3),
        (
            sized,
            dev_dates,
            development,
            "Diagnostic using published size and fixed-size unit P&L.",
            (),
        ),
        (
            mbs_trades,
            mbs_dates,
            mbs_window,
            "One pair at the latest eligible TBA close each day.",
            mbs_price_skips,
        ),
        (
            purchases,
            purchase_dates,
            development,
            "H1 purchase pairs only on purchase-operation days.",
            (),
        ),
    )
    dev_trials = {H1_ID: primary}
    secondary_results: dict[str, dict[str, object]] = {}
    trial_rows: list[TrialRow] = []
    for candidate, (rows, dates, window, note, skips) in zip(
        SECONDARIES, secondary_inputs, strict=True
    ):
        summary = summarize(rows, dates, window, inference)
        dev_trials[candidate] = summary
        secondary_results[candidate] = {
            **summary.evidence,
            "by_year": yearly(rows, dates, window, inference),
            "p_one_sided": summary.statistics["desk_net"].p_one_sided,
            "note": note,
            "pricing_exclusions_by_reason": dict(sorted(Counter(s.reason for s in skips).items())),
        }
        trial_rows.append((candidate, window.name, summary, note))
    secondary_results[SECONDARIES[3]]["base_pairs_without_trailing_history"] = len(dev_base) - len(
        sized
    )
    raw_p = [dev_trials[c].statistics["desk_net"].p_one_sided for c in SECONDARIES]
    adjusted = inference.adjust_pvalues([1.0 if p is None else p for p in raw_p], "holm")
    for candidate, p, holm_p in zip(SECONDARIES, raw_p, adjusted, strict=True):
        secondary_results[candidate]["p_holm"] = None if p is None else holm_p
    audit = audit_operations(mbs_source, mbs_trades, (*mbs_mapping_skips, *mbs_price_skips))
    return secondary_results, dev_trials, trial_rows, audit


def main() -> None:
    """Reproduce results and audit files from only the frozen OPS-1 extract."""
    windows = load_windows()
    development, validation = windows
    inference = load_inference()
    models = desk_cost.load(ops1.study_dir() / "desk_cost.toml")
    order_bp = {root: models[root].order_cost_bp(desk_cost.DECISION_K) for root in ops1.ROOTS}
    del models
    assert_boundaries(order_bp)
    raw_ops = ops1.fed_tsy_ops()
    raw_mbs = ops1.fed_ambs_ops()
    expected_rows = ops1.manifest()["counts"]
    assert len(raw_ops) == expected_rows["ops/fed_tsy_ops"]
    assert len(raw_mbs) == expected_rows["ops/fed_ambs_ops"]
    source = parse_operations(raw_ops, development.start, validation.end)
    mbs_source = parse_operations(raw_mbs, MBS_START, development.end, mbs=True)
    fronts = load_fronts()
    tape, bar_counts = load_tape(fronts)
    planning = treasury_plans(source.eligible, fronts)
    base, base_skips = score_plans(planning.pair, tape, order_bp, Mode.BASE)
    causal = assert_replay_causal(
        raw_ops, source, planning, base, windows, fronts=fronts, tape=tape, order_bp=order_bp
    )

    h1: dict[str, object] = {}
    benchmark_results: dict[str, object] = {}
    mark_audits: dict[str, object] = {}
    summaries: dict[str, Summary] = {}
    contrasts: dict[str, Summary] = {}
    trial_rows: list[TrialRow] = []
    for window in windows:
        trades = [trade for trade in base if window.contains(trade.day)]
        dates = [day for day in planning.coverage if window.contains(day)]
        summary = summarize(trades, dates, window, inference)
        matched, contrast, comparison = benchmark(
            trades,
            window,
            source.non_control_days,
            fronts=fronts,
            tape=tape,
            order_bp=order_bp,
            inference=inference,
        )
        mark_audits[window.name] = audit_marks(trades, tape, fronts)
        summaries[window.name] = summary
        contrasts[window.name] = contrast
        h1[window.name] = h1_evidence(trades, dates, window, inference, summary)
        benchmark_results[window.name] = comparison
        trial_rows.extend(
            (
                (
                    H1_ID,
                    window.name,
                    summary,
                    "One signed DV01-neutral position per mapped future.",
                ),
                (
                    B_ID,
                    window.name,
                    matched,
                    "Within-pair mean of available controls. Reported benchmark.",
                ),
            )
        )

    secondary_results, dev_trials, secondary_rows, mbs_audit = evaluate_secondaries(
        development,
        summaries[development.name],
        source,
        mbs_source,
        planning,
        base=base,
        fronts=fronts,
        tape=tape,
        order_bp=order_bp,
        inference=inference,
    )
    trial_rows.extend(secondary_rows)

    crisis_omitted = [
        d
        for d in planning.coverage
        if validation.contains(d) and not CRISIS_START <= d <= CRISIS_END
    ]
    dates_set = set(crisis_omitted)
    crisis_omitted_trades = [t for t in base if t.day in dates_set]
    trimmed = summarize(crisis_omitted_trades, crisis_omitted, validation, inference)
    results: dict[str, object] = {
        "study": "OPS-1",
        "run_id": RUN_ID,
        "decision_cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "decision_unit_dv01_usd_per_leg": UNIT_DV01_USD,
        "holdout": "unrun",
        "windows": {w.name: [w.start.isoformat(), w.end.isoformat()] for w in windows},
        "n_variants_evaluated": len(dev_trials),
        "n_secondary_tests": len(SECONDARIES),
        "h1": h1,
        "benchmark_a": 0.0,
        "benchmark_b": benchmark_results,
        "secondary_development": secondary_results,
        "deflated_sharpe": distinct_trial_deflation(
            dev_trials, summaries[validation.name], inference
        ),
        "kill_criteria": judge(
            summaries[development.name], summaries[validation.name], contrasts[development.name]
        ),
        "diagnostics": {
            "validation_excluding_2020_03_12_through_2020_04_30": {
                **trimmed.evidence,
                "by_year": yearly(crisis_omitted_trades, crisis_omitted, validation, inference),
                "removed_operation_days": summaries[validation.name].statistics["desk_net"].n_days
                - len(crisis_omitted),
                "removed_pairs": summaries[validation.name].statistics["desk_net"].n_pairs
                - len(crisis_omitted_trades),
            },
            "sup1_monthly_position_correlation": {
                "status": "unavailable",
                "development": None,
                "validation": None,
                "reason": (
                    "The OPS-1 extract lacks both SUP-1 supply inputs and its monthly positions."
                ),
            },
            "bar_rows_by_future": bar_counts,
            "h1_marks": mark_audits,
            "causality": causal,
        },
        "exclusion_table": {
            "treasury": audit_operations(source, base, (*planning.skips, *base_skips)),
            "agency_mbs": mbs_audit,
        },
    }
    write_evidence(results, trial_rows)


if __name__ == "__main__":
    main()
