"""Reproduce the SEAS-2 registration and the development-only exploratory search.

Run from the worktree with its study extract configured:
    uv run --locked python research/signals/SEAS-2/codex/study.py
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import os
import tomllib
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import seas2

OUT = Path(__file__).resolve().parent
NY = "America/New_York"
ROOTS = seas2.ROOTS
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
POINT_USD = {root: 2_000 if root == "ZT" else 1_000 for root in ROOTS}
DV01_USD = 3_000
SESSIONS_PER_YEAR = 252
STRESS_FEE_USD = 2.50
TN_START = pd.Timestamp("2016-01-12")
LEGACY_END = pd.Timestamp("2015-11-19")
FND_BUSINESS_DAY = pd.offsets.CustomBusinessDay(
    calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
)
START_NY_MIN = 18 * 60
DAY_MIN = 24 * 60
END_MIN = 23 * 60
STRIDE = DAY_MIN + 1
QUALITY_MIN = 1200
MIN_EXPLORE_TRADE_DAYS = 50
VOL_SESSIONS = 20
MOVE_SESSIONS = 60
PLACEBO_DRAWS = 999
SEED = 21602

type Array = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Json = dict[str, Any]
type Terms = dict[tuple[int, str], list[tuple[date, date, date, float]]]
type Leg = tuple[str, int]


def clock(hour: int, minute: int = 0) -> int:
    """Return minutes after the 18:00 New York session open."""
    return (hour * 60 + minute - START_NY_MIN) % DAY_MIN


def label(minute: int) -> str:
    """Render a session-relative minute as a New York clock."""
    h, m = divmod((minute + START_NY_MIN) % DAY_MIN, 60)
    return f"{h:02d}:{m:02d}"


AT_820, AT_835, AT_9, AT_10, AT_12, AT_15, AT_16 = (
    clock(8, 20),
    clock(8, 35),
    clock(9),
    clock(10),
    clock(12),
    clock(15),
    clock(16),
)
DECISIONS = (AT_820, AT_835, AT_9, AT_10)
CLOCKS = np.union1d(np.arange(0, END_MIN + 1, 5), np.arange(1, END_MIN, 5))
CLOCK_INDEX = {int(mark): j for j, mark in enumerate(CLOCKS)}
ASOF_INDEX = {mark: j for j, mark in enumerate(DECISIONS)}
LEGS: dict[str, tuple[Leg, ...]] = {
    **{root: ((root, 1),) for root in ROOTS},
    "long_end": (("ZB", 1), ("UB", 1)),
    "duration_strip": (("ZT", 1), ("ZF", 1), ("ZN", 1), ("ZB", 1)),
    "2s10s": (("ZT", 1), ("ZN", -1)),
    "5s30s": (("ZF", 1), ("UB", -1)),
    "10s30s": (("ZN", 1), ("UB", -1)),
    "2s5s10s": (("ZT", -1), ("ZF", 2), ("ZN", -1)),
    "5s10s30s": (("ZF", -1), ("ZN", 2), ("UB", -1)),
}


@dataclass(frozen=True, slots=True)
class BookSpec:
    """A nonoverlapping clock grid and its development selection rule."""

    structure: str
    width_min: int
    offset_min: int
    rule: str
    gate: str = "all"

    def buckets(self) -> tuple[tuple[int, int], ...]:
        """Return complete in-session buckets, in temporal order."""
        return tuple(
            (start, start + self.width_min)
            for start in range(self.offset_min, END_MIN - self.width_min + 1, self.width_min)
        )

    def key(self) -> str:
        """Return the study-wide strategy identifier."""
        return f"clock/{self.structure}/{self.width_min}/{self.offset_min}/{self.rule}/{self.gate}"


@dataclass(frozen=True, slots=True)
class GapSpec:
    """Fade or follow the previous 15:00 to decision-time price move."""

    structure: str
    start: int
    end: int
    sign: int = -1
    gate: str = "all"

    def key(self) -> str:
        """Return the study-wide strategy identifier."""
        direction = "fade" if self.sign < 0 else "follow"
        return f"gap/{self.structure}/{label(self.start)}-{label(self.end)}/{direction}/{self.gate}"


type Spec = BookSpec | GapSpec
H1 = BookSpec("ZN", 60, 0, "gross_t2")
H2 = GapSpec("ZN", AT_820, AT_15)
REGISTERED = (
    *(
        BookSpec(root, width, 0, rule)
        for root, width, rule in itertools.product(ROOTS, (60, 30), ("gross_t2", "gross_t3"))
    ),
    *(GapSpec(root, AT_820, end) for root, end in itertools.product(ROOTS, (AT_10, AT_12, AT_15))),
)
BUCKET_GRIDS = {
    15: (0, 5, 10),
    30: (0, 10, 20),
    60: (0, 15, 30, 45),
    90: (0, 30, 60),
    120: (0, 30, 60, 90),
    180: (0, 60, 120),
    240: (0, 60, 120),
}
BOOK_RULES = ("gross_t1.5", "gross_t2", "gross_t3", "net_t1.5", "net_top1", "net_top3", "net_top6")
WEEKDAY_GATES = ("mon", "tue", "wed", "thu", "fri")
EVENT_GATES = ("skip_scheduled_fomc", "scheduled_fomc", "skip_first_friday", "first_friday")
MOVE_GATES = ("prior_up", "prior_down", "prior_large", "prior_small")
GAP_GATES = (
    "all",
    "skip_scheduled_fomc",
    "skip_first_friday",
    "gap_large",
    "gap_small",
    "gap_agrees_prior",
)


def exploration() -> tuple[Spec, ...]:
    """Declare the grid before any P&L is calculated and omit registered duplicates."""
    unconditional = (
        BookSpec(structure, width, offset, rule)
        for structure in LEGS
        for width, offsets in BUCKET_GRIDS.items()
        for offset, rule in itertools.product(offsets, BOOK_RULES)
    )
    conditioned = (
        BookSpec(structure, width, offset, rule, gate)
        for structure, (width, offset), rule, gate in itertools.product(
            LEGS,
            ((30, 0), (60, 0), (90, 30), (120, 0)),
            ("gross_t2", "net_top1", "net_top3"),
            (*WEEKDAY_GATES, *EVENT_GATES, *MOVE_GATES),
        )
    )
    gap = (
        GapSpec(structure, start, end, sign, gate)
        for structure, start, end, sign, gate in itertools.product(
            LEGS, DECISIONS, (AT_9, AT_10, AT_12, AT_15, AT_16), (-1, 1), GAP_GATES
        )
        if end > start
    )
    return tuple(
        spec for spec in itertools.chain(unconditional, conditioned, gap) if spec not in REGISTERED
    )


@dataclass(frozen=True, slots=True)
class Fitted:
    """An immutable strategy and its development-selected buckets, if applicable."""

    spec: Spec
    active: tuple[tuple[int, int, int], ...] = ()

    def describe(self) -> Json:
        """Describe clocks, fixed leg quantities and decision rule without price data."""
        spec = self.spec
        base: Json = {
            "id": spec.key(),
            "structure": spec.structure,
            "legs_in_decision_units": dict(LEGS[spec.structure]),
            "gate": spec.gate,
        }
        if isinstance(spec, BookSpec):
            return {
                **base,
                "width_min": spec.width_min,
                "offset_min": spec.offset_min,
                "rule": spec.rule,
                "selected": [
                    {"entry_et": label(a), "exit_et": label(b), "direction": s}
                    for a, b, s in self.active
                ],
            }
        return {
            **base,
            "entry_et": label(spec.start),
            "exit_et": label(spec.end),
            "rule": "fade" if spec.sign < 0 else "follow",
        }


def require(condition: bool, message: str) -> None:
    """Fail on a violated data or protocol invariant."""
    if not condition:
        raise ValueError(message)


def first_notice(expiration: pd.Timestamp) -> date:
    """Return the business day before the delivery month under the SEAS-1 calendar."""
    return (expiration.replace(day=1) - FND_BUSINESS_DAY).date()


def definition_map(definitions: pd.DataFrame) -> Terms:
    """Collect as-dated expiration and tick points keyed by ID and raw symbol."""
    cols = (
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "expiration",
        "min_price_increment",
    )
    definitions = definitions.loc[
        definitions["root"].isin(ROOTS) & definitions["instrument_class"].eq("F"), list(cols)
    ].dropna()
    terms: Terms = {}
    for ident, symbol, first, last, expiry, tick in definitions.itertuples(index=False, name=None):
        if np.isfinite(tick) and tick > 0:
            terms.setdefault((int(ident), str(symbol)), []).append(
                (first.date(), last.date(), first_notice(expiry), float(tick))
            )
    return terms


def terms_on(terms: Terms, ident: float, symbol: str, day: date) -> tuple[date, float] | None:
    """Return an unambiguous specification effective on this CME date."""
    if pd.isna(ident) or pd.isna(symbol):
        return None
    choices = {
        (notice, tick)
        for a, b, notice, tick in terms.get((int(ident), symbol), ())
        if a <= day <= b
    }
    require(len(choices) <= 1, f"Conflicting dated specifications for {symbol} on {day}")
    return next(iter(choices), None)


@dataclass(frozen=True, slots=True)
class Calendar:
    """CME session labels, the registered population, and prior-session pointers."""

    sessions: pd.DataFrame
    full: BoolArray
    close_1459: BoolArray

    @property
    def days(self) -> pd.DatetimeIndex:
        """Return chronological exchange-session labels."""
        return pd.DatetimeIndex(self.sessions.index)

    def predecessors(self, sample: IntArray, *, full_only: bool = False) -> IntArray:
        """Find the immediately preceding trading date, without skipping missing contract marks."""
        candidates = np.flatnonzero(self.close_1459 & self.full if full_only else self.close_1459)
        require(len(candidates) > 0, "No trading dates with a 14:59 close")
        j = np.searchsorted(candidates, sample, side="left") - 1
        return np.where(j >= 0, candidates[np.maximum(j, 0)], -1)


def read_calendar(sessions: pd.DataFrame | None = None) -> Calendar:
    """Apply the registered ZN bar count and first/last hour flags verbatim."""
    if sessions is None:
        sessions = seas2.sessions()
    sessions = sessions.assign(session_date=pd.to_datetime(sessions["session_date"]))
    sessions = sessions.set_index("session_date").sort_index()
    index = pd.DatetimeIndex(sessions.index)
    require(
        index.is_unique and index.max() < pd.Timestamp("2023-01-01"),
        "Unexpected duplicate session or session in the holdout",
    )
    full = (
        sessions["n_bars"].ge(QUALITY_MIN) & sessions["has_first_hour"] & sessions["has_last_hour"]
    )
    last = sessions["last_bar_ny"]
    close_1459 = (
        (index.day_of_week < 5)
        & last.dt.normalize().eq(sessions.index)
        & (last.dt.hour.mul(60).add(last.dt.minute).ge(14 * 60 + 59))
    )
    return Calendar(sessions, full.to_numpy(dtype=bool), close_1459.to_numpy(dtype=bool))


@dataclass(frozen=True, slots=True)
class Events:
    """Scheduled filters and retrospective calendar labels."""

    scheduled_fomc: BoolArray
    realized_fomc: BoolArray
    release_0830: BoolArray
    degraded: BoolArray
    quality_exclusion: BoolArray


def read_events(days: pd.DatetimeIndex) -> Events:
    """Read supplied calendars and vendor quality flags on the scored CME dates."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars/fomc_events.csv", parse_dates=["date"])
    bls = pd.read_csv(CONFIG_DIR / "events/us_bls_0830_2009_2026.csv", parse_dates=["date"])
    vendor = pd.read_parquet(
        seas2.study_dir() / "dataset_condition.parquet", columns=["date", "condition"]
    )
    quality = pd.read_csv(seas2.study_dir() / "quality.csv", parse_dates=["date_from", "date_to"])
    excluded = np.zeros(len(days), dtype=bool)
    for row in quality.loc[quality["action"].eq("exclude") & quality["root"].eq("*")].itertuples():
        excluded |= (days >= row.date_from) & (days <= row.date_to)
    return Events(
        days.isin(fomc.loc[fomc["scheduled"].eq(1), "date"]),
        days.isin(fomc["date"]),
        days.isin(bls.loc[bls["time_et"].eq("08:30"), "date"]),
        days.isin(pd.to_datetime(vendor.loc[vendor["condition"].eq("degraded"), "date"])),
        excluded,
    )


def roll_choices(
    root: str, rolls: pd.DataFrame, days: pd.DatetimeIndex, terms: Terms
) -> tuple[IntArray, Array, Counter[str]]:
    """Map dates to the causal previous-volume front, with the first-notice guard."""
    chosen = np.full(len(days), -1, dtype=np.int64)
    ticks = np.full(len(days), np.nan)
    counts: Counter[str] = Counter()
    cols = ["front_id", "front_symbol", "second_id", "second_symbol"]
    for i, row in enumerate(rolls.reindex(days)[cols].itertuples(index=False, name=None)):
        day = days[i].date()
        if root == "TN" and days[i] < TN_START:
            counts["before_tn_launch"] += 1
            continue
        front_id, front_symbol, second_id, second_symbol = row
        front = terms_on(terms, front_id, front_symbol, day)
        if front is None:
            counts["missing_roll_or_front_definition"] += 1
            continue
        chosen[i], ticks[i] = 2 * i, front[1]
        if day >= front[0]:
            second = terms_on(terms, second_id, second_symbol, day)
            if second is None or day >= second[0]:
                chosen[i], ticks[i] = -1, np.nan
                counts["unavailable_second_after_notice"] += 1
            else:
                chosen[i], ticks[i] = 2 * i + 1, second[1]
                counts["second_after_notice"] += 1
    return chosen, ticks, counts


def matching_roles(rolls: pd.DataFrame, days: pd.DatetimeIndex) -> npt.NDArray[np.object_]:
    """Return joint dated identity for each valid front and second address."""
    cols = ["front_id", "front_symbol", "second_id", "second_symbol"]
    return rolls.reindex(days)[cols].to_numpy().reshape(len(days), 2, 2)


def previous_role(current: IntArray, prev: IntArray, roles: npt.NDArray[np.object_]) -> IntArray:
    """Find today's dated ID/symbol on the predecessor, front or second, without splicing."""
    safe_current = np.maximum(current, 0)
    own = roles[safe_current // 2, safe_current % 2]
    past = roles[np.maximum(prev, 0)]
    front = (past[:, 0] == own).all(axis=1)
    second = (past[:, 1] == own).all(axis=1)
    return np.where((current >= 0) & (prev >= 0) & (front | second), 2 * prev + ~front, -1)


@dataclass(frozen=True, slots=True)
class Marks:
    """Price marks, their age from end of minute, and exact-clock flags."""

    price: Array
    age_min: npt.NDArray[np.int16]
    exact: BoolArray


@dataclass(frozen=True, slots=True)
class Tape:
    """Numerically indexed session/role/minute bars, excluding the halt."""

    key: IntArray
    open: Array
    close: Array
    counts: IntArray
    n_halt_bars: int

    def mark(self, address: IntArray, minutes: IntArray, *, prefer_open: bool) -> Marks:
        """Find new minute opens or strictly prior closes, within the same session and role."""
        key = address[:, None] * STRIDE + minutes[None, :]
        right = np.searchsorted(self.key, key, side="left")
        left = np.maximum(right - 1, 0)
        usable_left = (right > 0) & (self.key[left] // STRIDE == address[:, None])
        age = np.where(usable_left, key - self.key[left] - 1, -1)
        value = np.where(usable_left, self.close[left], np.nan)
        exact = usable_left & (age == 0)
        if prefer_open:
            i = np.minimum(right, len(self.key) - 1)
            new_open = self.key[i] == key
            value = np.where(new_open, self.open[i], value)
            age = np.where(new_open, 0, age)
            exact = new_open | ((minutes == END_MIN) & exact)
        return Marks(value, age.astype(np.int16), exact)

    def corrupt(self, day: int, minute: int) -> tuple[Tape, int]:
        """Corrupt all OHLC inputs consumed by the study at and after a single decision."""
        role, local_minute = np.divmod(self.key, STRIDE)
        bar_day = role // 2
        future = (bar_day > day) | ((bar_day == day) & (local_minute >= minute))
        return replace(
            self,
            open=np.where(future, 3 * self.open + 7, self.open),
            close=np.where(future, 5 * self.close + 11, self.close),
        ), int(future.sum())


def verify_roles(bars: pd.DataFrame, days: pd.Series, rolls: pd.DataFrame) -> None:
    """Ensure each group's bar identity agrees with the roll reference, independent of prices."""
    distinct = (
        bars[["is_front", "instrument_id", "symbol"]].assign(session_date=days).drop_duplicates()
    )
    check = distinct.join(rolls, on="session_date", validate="many_to_one")
    front = check["instrument_id"].eq(check["front_id"]) & check["symbol"].eq(check["front_symbol"])
    second = check["instrument_id"].eq(check["second_id"]) & check["symbol"].eq(
        check["second_symbol"]
    )
    require(
        bool(((check["is_front"] & front) | (~check["is_front"] & second)).all()),
        "Found a bar whose identity or role disagrees with the reference",
    )


def load_tape(
    root: str,
    calendar: Calendar,
    rolls: pd.DataFrame,
    last_day: pd.Timestamp,
    *,
    bars: pd.DataFrame | None = None,
) -> Tape:
    """Read only permitted session dates into the calculation, sorted by session/role/minute."""
    if bars is None:
        bars = seas2.bars_1m(root)
    dates = pd.to_datetime(bars["session_date"])
    require(bool(dates.lt(pd.Timestamp("2023-01-01")).all()), f"{root}: holdout bars present")
    mask = dates.le(last_day)
    if root == "TN":
        mask &= dates.ge(TN_START)
    bars, dates = bars.loc[mask], dates.loc[mask]
    verify_roles(bars, dates, rolls)
    ts = bars["ts"]
    require(
        str(ts.dt.tz) == "UTC"
        and ts.is_monotonic_increasing
        and bool(ts.eq(ts.dt.floor("min")).all()),
        f"{root}: unordered or non-UTC minute bars",
    )
    ny = ts.dt.tz_convert(NY).dt.tz_localize(None)
    wall = ny.dt.hour.mul(60).add(ny.dt.minute)
    expected_day = ny.dt.normalize() + pd.to_timedelta(wall.ge(START_NY_MIN).astype(int), unit="D")
    require(bool(dates.eq(expected_day).all()), f"{root}: bar in wrong CME session")
    day_index = calendar.days.get_indexer(dates)
    require(bool((day_index >= 0).all()), f"{root}: bar date missing from ZN session table")
    minute = (wall.to_numpy(dtype=np.int64) - START_NY_MIN) % DAY_MIN
    addresses = 2 * day_index + (~bars["is_front"].to_numpy(dtype=bool))
    inside = minute < END_MIN
    keys = addresses[inside] * STRIDE + minute[inside]
    order = np.argsort(keys, kind="stable")
    keys = keys[order]
    prices = bars[["open", "close"]].to_numpy(dtype=float)[inside][order]
    require(len(keys) > 0 and bool((np.diff(keys) > 0).all()), f"{root}: empty or duplicate bars")
    require(bool(np.isfinite(prices).all() and (prices > 0).all()), f"{root}: invalid trade price")
    return Tape(
        keys,
        prices[:, 0],
        prices[:, 1],
        np.bincount(addresses[inside], minlength=2 * len(calendar.days)),
        int((~inside).sum()),
    )


@dataclass(frozen=True, slots=True)
class Instrument:
    """A single root's active dated contracts and in-memory price marks."""

    root: str
    marks: Marks
    asof: Marks
    previous: Marks
    previous_full: Marks
    ticks: Array
    bar_count: IntArray
    audit: Json

    def prior_move_bp(self) -> Array:
        """Return the prior trading session's 08:20 open to 14:59 close in long-side yield bp."""
        return long_bp(self.previous.price[:, 1], self.previous.price[:, 0], self.root)

    def gap_bp(self, decision: int, *, predecessor_full: bool = False) -> Array:
        """Return same-contract close-to-predecision move in long-side yield bp."""
        past = self.previous_full if predecessor_full else self.previous
        return long_bp(self.asof.price[:, ASOF_INDEX[decision]], past.price[:, 1], self.root)


def long_bp(end: Array, start: Array, root: str) -> Array:
    """Convert a same-contract price ratio to duration-normalized bp, positive for a long gain."""
    return (end / start - 1) * (10_000 / DURATION[root])


def previous_marks(tape: Tape, previous: IntArray) -> Marks:
    """Get the prior trading day's 08:20 open and close strictly before 15:00."""
    start = tape.mark(previous, np.array([AT_820]), prefer_open=True)
    end = tape.mark(previous, np.array([AT_15]), prefer_open=False)
    return Marks(
        np.column_stack((start.price, end.price)),
        np.column_stack((start.age_min, end.age_min)),
        np.column_stack((start.exact, end.exact)),
    )


def check_tape_causality(
    tape: Tape,
    sample: IntArray,
    current: IntArray,
    previous: IntArray,
    *,
    previous_full: IntArray,
    instrument: Instrument,
) -> Json:
    """Recompute the actual signal inputs after corrupting every bar from each test cutoff."""
    usable = np.flatnonzero((current >= 0) & (previous >= 0))
    root = instrument.root
    require(len(usable) > 10, f"{root}: too few decisions for causality audit")
    tested = []
    cuts = usable[np.linspace(len(usable) // 4, len(usable) - 2, len(DECISIONS), dtype=int)]
    decisions = np.array(DECISIONS)
    for i, decision in zip(cuts, DECISIONS, strict=True):
        row = np.array([i])
        changed, n_corrupted = tape.corrupt(int(sample[i]), decision)
        alternate = replace(
            instrument,
            asof=changed.mark(current[row], decisions, prefer_open=False),
            previous=previous_marks(changed, previous[row]),
            previous_full=previous_marks(changed, previous_full[row]),
        )
        base_gap = instrument.gap_bp(decision)[row]
        changed_gap = alternate.gap_bp(decision)
        np.testing.assert_array_equal(base_gap, changed_gap)
        np.testing.assert_array_equal(h2_directions(base_gap, -1), h2_directions(changed_gap, -1))
        np.testing.assert_array_equal(
            instrument.gap_bp(decision, predecessor_full=True)[row],
            alternate.gap_bp(decision, predecessor_full=True),
        )
        base_fill = tape.mark(current[row], np.array([decision + 5]), prefer_open=True).price
        alternate_fill = changed.mark(
            current[row], np.array([decision + 5]), prefer_open=True
        ).price
        require(
            n_corrupted > 0
            and np.isfinite(base_gap).all()
            and not np.array_equal(base_fill, alternate_fill, equal_nan=True),
            f"{root}: causality perturbation did not exercise an observed decision and fill",
        )
        tested.append({"decision_et": label(decision), "bars_corrupted": n_corrupted})
    i = int(cuts[0])
    changed, n_corrupted = tape.corrupt(int(sample[i]), 0)
    past = np.array([previous[i]])
    changed_prior = replace(instrument, previous=previous_marks(changed, past))
    np.testing.assert_array_equal(
        instrument.prior_move_bp()[i : i + 1], changed_prior.prior_move_bp()
    )
    return {
        "gap_decisions": tested,
        "bars_corrupted_from_1800": n_corrupted,
        "previous_session_marks_unchanged": True,
    }


def load_instrument(
    root: str, calendar: Calendar, rolls: pd.DataFrame, terms: Terms, sample: IntArray
) -> Instrument:
    """Build the active contract tape, marks and predecessor joins without price splices."""
    last = calendar.days[sample[-1]]
    roles = matching_roles(rolls, calendar.days)
    selected, ticks, counts = roll_choices(root, rolls, calendar.days[: sample[-1] + 1], terms)
    tape = load_tape(root, calendar, rolls, last)
    address = selected[sample]
    linked = previous_role(address, calendar.predecessors(sample), roles)
    linked_full = previous_role(address, calendar.predecessors(sample, full_only=True), roles)
    count = np.where(address >= 0, tape.counts[np.maximum(address, 0)], 0)
    audit = {
        **dict(counts),
        "halt_bars_excluded_through_stage_end": tape.n_halt_bars,
        "previous_role_different_under_full_only_rule_days": int((linked != linked_full).sum()),
    }
    instrument = Instrument(
        root,
        tape.mark(address, CLOCKS, prefer_open=True),
        tape.mark(address, np.array(DECISIONS), prefer_open=False),
        previous_marks(tape, linked),
        previous_marks(tape, linked_full),
        ticks[sample],
        count,
        audit,
    )
    audit["raw_bar_perturbation"] = check_tape_causality(
        tape, sample, address, linked, previous_full=linked_full, instrument=instrument
    )
    return instrument


@dataclass(frozen=True, slots=True)
class Grid:
    """Long-side outcomes and execution availability for one synchronized set of buckets."""

    gross_bp: Array
    stress_bp: Array
    desk_bp: float
    exact: BoolArray
    eligible: BoolArray

    def columns(self, columns: IntArray) -> Grid:
        """Take fitted buckets from a complete grid."""
        return replace(
            self,
            gross_bp=self.gross_bp[:, columns],
            stress_bp=self.stress_bp[:, columns],
            exact=self.exact[:, columns],
        )


@dataclass(frozen=True, slots=True)
class Outcome:
    """Trade and session results in bp per reference DV01, with risk-budget flats kept."""

    days: pd.DatetimeIndex
    eligible: BoolArray
    trade: BoolArray
    gross_bp: Array
    desk_bp: Array
    stress_bp: Array
    available: BoolArray
    signaled: BoolArray

    def subset(self, rows: BoolArray) -> Outcome:
        """Restrict all output columns to the same ordered dates."""
        return Outcome(
            self.days[rows],
            self.eligible[rows],
            self.trade[rows],
            self.gross_bp[rows],
            self.desk_bp[rows],
            self.stress_bp[rows],
            self.available[rows],
            self.signaled[rows],
        )


def at_size(models: dict[str, desk_cost.DeskCost]) -> dict[Leg, float]:
    """Price only the prescribed DV01 per order, failing outside the model's fitted range."""
    roundtrips = {}
    for root, weight in sorted({(root, abs(w)) for legs in LEGS.values() for root, w in legs}):
        dv01_k = abs(weight) * DV01_USD / 1000
        model = models[root]
        require(
            model.dv01_min_k <= dv01_k <= model.dv01_max_k,
            f"{root}: decision order outside the fitted desk model",
        )
        roundtrips[root, weight] = weight * model.round_trip_bp(dv01_k)
    return roundtrips


@dataclass(frozen=True, slots=True)
class Market:
    """Causal marks with history and a separate scoring population for one window."""

    days: pd.DatetimeIndex
    rows: BoolArray
    calendar: Calendar
    events: Events
    roots: dict[str, Instrument]
    roundtrips: dict[Leg, float]

    @property
    def scored_days(self) -> pd.DatetimeIndex:
        """Return only this window's scored exchange dates."""
        return self.days[self.rows]

    def eligible(self, structure: str) -> BoolArray:
        """Require observed trades on all selected dated instruments of the structure."""
        return np.logical_and.reduce(
            [self.roots[root].bar_count[self.rows] > 0 for root, _ in LEGS[structure]]
        )

    def prior_bp(self, structure: str) -> Array:
        """Combine previous intraday price moves in signed DV01 units."""
        return np.add.reduce([w * self.roots[root].prior_move_bp() for root, w in LEGS[structure]])

    def gap_bp(self, spec: GapSpec, *, predecessor_full: bool = False) -> Array:
        """Combine same-contract as-of gap returns, using the original decision time."""
        return np.add.reduce(
            [
                w * self.roots[root].gap_bp(spec.start, predecessor_full=predecessor_full)
                for root, w in LEGS[spec.structure]
            ]
        )

    def gate(self, structure: str, gate: str, gap_bp: Array | None = None) -> BoolArray:
        """Evaluate a known calendar rule or an earlier-day move threshold."""
        if gate == "all":
            return np.ones(int(self.rows.sum()), dtype=bool)
        if gate in WEEKDAY_GATES:
            return self.scored_days.day_of_week == WEEKDAY_GATES.index(gate)
        if gate in EVENT_GATES:
            first_friday = (self.days.day_of_week == 4) & (self.days.day <= 7)
            events = {
                "skip_scheduled_fomc": ~self.events.scheduled_fomc,
                "scheduled_fomc": self.events.scheduled_fomc,
                "skip_first_friday": ~first_friday,
                "first_friday": first_friday,
            }
            return events[gate][self.rows]
        prior_bp = self.prior_bp(structure)
        return move_gate(gate, prior_bp, gap_bp)[self.rows]

    def grid(self, structure: str, buckets: tuple[tuple[int, int], ...]) -> Grid:
        """Compute same-dated-contract outcomes and one-tick-plus-fee stress per leg."""
        shape = (int(self.rows.sum()), len(buckets))
        gross_bp, stress_bp = np.zeros(shape), np.zeros(shape)
        exact = np.ones(shape, dtype=bool)
        desk_bp = 0.0
        starts = [CLOCK_INDEX[entry] for entry, _ in buckets]
        ends = [CLOCK_INDEX[exit_] for _, exit_ in buckets]
        for root, weight in LEGS[structure]:
            instrument = self.roots[root]
            entry = instrument.marks.price[np.ix_(self.rows, starts)]
            exit_ = instrument.marks.price[np.ix_(self.rows, ends)]
            points = instrument.ticks[self.rows] + STRESS_FEE_USD / POINT_USD[root]
            gross_bp += weight * long_bp(exit_, entry, root)
            stress_bp += abs(weight) * (10_000 / DURATION[root]) * points[:, None] / entry
            exact &= (
                instrument.marks.exact[np.ix_(self.rows, starts)]
                & instrument.marks.exact[np.ix_(self.rows, ends)]
            )
            desk_bp += self.roundtrips[root, abs(weight)]
        return Grid(gross_bp, stress_bp, desk_bp, exact, self.eligible(structure))


def load_market(
    window: list[str],
    calendar: Calendar,
    rolls: pd.DataFrame,
    terms: Terms,
    roundtrips: dict[Leg, float],
) -> Market:
    """Prepare the requested window and only older history for its causal features."""
    first, last = map(pd.Timestamp, window)
    sample = np.flatnonzero(calendar.full & (calendar.days <= last))
    days = calendar.days[sample]
    rows = (days >= first) & (days <= last)
    require(bool(rows.any()), "No sessions in the scoring window")
    roots = {
        root: load_instrument(root, calendar, rolls.xs(root, level="root"), terms, sample)
        for root in ROOTS
    }
    return Market(days, rows, calendar, read_events(days), roots, roundtrips)


def lagged_quantile(values: Array, q: float) -> Array:
    """Quantile of past absolute moves, with at least 20 observations in 60 earlier sessions."""
    return (
        pd.Series(np.abs(values))
        .shift(1)
        .rolling(MOVE_SESSIONS, min_periods=20)
        .quantile(q)
        .to_numpy()
    )


def move_gate(gate: str, prior_bp: Array, gap_bp: Array | None = None) -> BoolArray:
    """Select direction, tail, or agreement from observable moves and lagged thresholds."""
    if gate == "prior_up":
        return prior_bp > 0
    if gate == "prior_down":
        return prior_bp < 0
    if gate == "gap_agrees_prior" and gap_bp is not None:
        return (gap_bp * prior_bp) > 0
    values = prior_bp if gate.startswith("prior_") else gap_bp
    if values is None or gate not in {"prior_large", "prior_small", "gap_large", "gap_small"}:
        raise ValueError(f"Unknown trading gate: {gate}")
    cutoff = lagged_quantile(values, 2 / 3)
    magnitude = np.abs(values)
    return magnitude >= cutoff if gate.endswith("_large") else magnitude < cutoff


def h2_directions(gap_bp: Array, sign: int) -> Array:
    """Fade or follow the completed-bar gap with no position for a zero move."""
    return sign * np.sign(gap_bp)


def daily_volatility(returns_bp: Array) -> tuple[Array, BoolArray]:
    """Compare lagged 20-session realized volatility with its own earlier expanding median."""
    squared_bp = np.where(
        np.isfinite(returns_bp).all(axis=1), np.square(returns_bp).sum(axis=1), np.nan
    )
    vol = (
        pd.Series(squared_bp)
        .shift(1)
        .rolling(VOL_SESSIONS, min_periods=VOL_SESSIONS)
        .mean()
        .pow(0.5)
    )
    median = vol.shift(1).expanding(min_periods=VOL_SESSIONS).median()
    return median.to_numpy(), vol.gt(median).to_numpy(dtype=bool)


@dataclass(frozen=True, slots=True)
class Profile:
    """Development bucket means, Newey-West t values, and observations."""

    n: IntArray
    gross_mean_bp: Array
    gross_t: Array
    net_t_in_gross_direction: Array


def hac_se(x: Array) -> float:
    """Newey-West standard error using the desk library's daily Bartlett lag convention."""
    n = len(x)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    centered = x - x.mean()
    variance = float(centered @ centered)
    for k in range(1, lag + 1):
        variance += 2 * (1 - k / (lag + 1)) * float(centered[k:] @ centered[:-k])
    return math.sqrt(variance) / n if variance > 0 else math.nan


def profile(grid: Grid, gate: BoolArray) -> Profile:
    """Fit each bucket on available in-gate sessions in the supplied window."""
    values = grid.gross_bp[grid.eligible & gate]
    n = np.isfinite(values).sum(axis=0)
    mean = np.full(values.shape[1], np.nan)
    se = mean.copy()
    for i, column in enumerate(values.T):
        sample = column[np.isfinite(column)]
        if len(sample):
            mean[i] = sample.mean()
            se[i] = hac_se(sample)
    return Profile(n, mean, mean / se, (abs(mean) - grid.desk_bp) / se)


def fit_clock(spec: BookSpec, p: Profile) -> tuple[Fitted, IntArray]:
    """Lock the grid's directions and rule-selected buckets from development statistics."""
    if spec.rule.startswith("gross_t"):
        selected = np.flatnonzero(abs(p.gross_t) >= float(spec.rule.removeprefix("gross_t")))
    elif spec.rule.startswith("net_top"):
        ranked = np.argsort(-p.net_t_in_gross_direction, kind="stable")
        positive = ranked[p.net_t_in_gross_direction[ranked] > 0]
        selected = np.sort(positive[: int(spec.rule.removeprefix("net_top"))])
    elif spec.rule.startswith("net_t"):
        selected = np.flatnonzero(
            p.net_t_in_gross_direction >= float(spec.rule.removeprefix("net_t"))
        )
    else:
        raise ValueError(f"Unknown bucket-selection rule: {spec.rule}")
    buckets = spec.buckets()
    active = tuple((*buckets[i], int(np.sign(p.gross_mean_bp[i]))) for i in selected)
    return Fitted(spec, active), selected


def clock_positions(fit: Fitted, gate: BoolArray) -> Array:
    """Return the development-frozen directions on every session that passes the gate."""
    return gate[:, None] * np.array([s for _, _, s in fit.active], dtype=float)[None, :]


def settle(
    days: pd.DatetimeIndex, grid: Grid, directions: Array, *, exact_only: bool = False
) -> Outcome:
    """Apply each round trip individually and add trades to their CME session."""
    available = grid.eligible[:, None] & np.isfinite(grid.gross_bp) & np.isfinite(grid.stress_bp)
    if exact_only:
        available &= grid.exact
    signaled = grid.eligible[:, None] & np.isfinite(directions) & (directions != 0)
    trade = available & signaled
    gross_bp = np.where(trade, directions * grid.gross_bp, 0.0)
    return Outcome(
        days,
        grid.eligible,
        trade,
        gross_bp,
        gross_bp - trade * grid.desk_bp,
        gross_bp - np.where(trade, grid.stress_bp, 0.0),
        available,
        signaled,
    )


@dataclass(frozen=True, slots=True)
class Execution:
    """Execution or sample sensitivity applied to already-frozen decisions."""

    exact: bool = False
    entry_shift_min: int = 0
    exit_shift_min: int = 0
    predecessor_full: bool = False


def evaluate(
    market: Market,
    fit: Fitted,
    execution: Execution = Execution(),
    positions: Array | None = None,
) -> Outcome:
    """Score an immutable strategy with no rule fitting on this market's scoring sample."""
    spec = fit.spec
    if isinstance(spec, BookSpec):
        buckets = tuple((a, b) for a, b, _ in fit.active)
        directions = clock_positions(fit, market.gate(spec.structure, spec.gate))
    else:
        buckets = ((spec.start, spec.end),)
        gap_bp = market.gap_bp(spec, predecessor_full=execution.predecessor_full)
        gate = market.gate(spec.structure, spec.gate, gap_bp)
        directions = (h2_directions(gap_bp[market.rows], spec.sign) * gate)[:, None]
    if positions is not None:
        directions = positions
    kept = [
        (i, a + execution.entry_shift_min, min(b + execution.exit_shift_min, END_MIN))
        for i, (a, b) in enumerate(buckets)
        if 0 <= (a + execution.entry_shift_min) < min(b + execution.exit_shift_min, END_MIN)
    ]
    grid = market.grid(spec.structure, tuple((a, b) for _, a, b in kept))
    if execution.exact and isinstance(spec, GapSpec):
        exact_inputs = []
        for root, _ in LEGS[spec.structure]:
            inst = market.roots[root]
            previous = inst.previous_full if execution.predecessor_full else inst.previous
            exact_inputs.append(previous.exact[:, 1] & inst.asof.exact[:, ASOF_INDEX[spec.start]])
        grid = replace(
            grid, exact=grid.exact & np.logical_and.reduce(exact_inputs)[market.rows, None]
        )
    return settle(
        market.scored_days, grid, directions[:, [i for i, _, _ in kept]], exact_only=execution.exact
    )


def training(market: Market, specs: tuple[Spec, ...]) -> tuple[dict[str, Fitted], dict[str, Json]]:
    """Fit and score the complete declared strategy grid on development."""
    fitted: dict[str, Fitted] = {}
    ledger: dict[str, Json] = {}
    books = sorted(
        (s for s in specs if isinstance(s, BookSpec)),
        key=lambda s: (s.structure, s.width_min, s.offset_min, s.gate),
    )
    for _, group in itertools.groupby(
        books, key=lambda s: (s.structure, s.width_min, s.offset_min)
    ):
        same_grid = list(group)
        basis = same_grid[0]
        grid = market.grid(basis.structure, basis.buckets())
        for gate, same_gate in itertools.groupby(same_grid, key=lambda s: s.gate):
            gate_days = market.gate(basis.structure, gate)
            p = profile(grid, gate_days)
            for spec in same_gate:
                fit, columns = fit_clock(spec, p)
                result = settle(
                    market.scored_days, grid.columns(columns), clock_positions(fit, gate_days)
                )
                fitted[spec.key()] = fit
                ledger[spec.key()] = score(result)
    for spec in (s for s in specs if isinstance(s, GapSpec)):
        fit = Fitted(spec)
        fitted[spec.key()] = fit
        ledger[spec.key()] = score(evaluate(market, fit))
    return fitted, ledger


def performance(daily_bp: Array, trades_bp: Array) -> Json:
    """Summarize one daily P&L series at the fixed reference DV01."""
    n = len(daily_bp)
    mean_bp = float(daily_bp.mean()) if n else math.nan
    sd_bp = float(daily_bp.std(ddof=1)) if n > 1 else math.nan
    return {
        "mean_bp_per_day": mean_bp,
        "mean_usd_per_day": mean_bp * DV01_USD,
        "mean_bp_per_trade": float(trades_bp.mean()) if len(trades_bp) else None,
        "mean_usd_per_trade": float(trades_bp.mean() * DV01_USD) if len(trades_bp) else None,
        "nw_t": desk_cost.nw_t(daily_bp),
        "annual_sharpe": mean_bp * math.sqrt(SESSIONS_PER_YEAR) / sd_bp if sd_bp > 0 else math.nan,
        "daily_hit_rate": float((daily_bp > 0).mean()) if n else None,
        "trade_hit_rate": float((trades_bp > 0).mean()) if len(trades_bp) else None,
    }


def concentration(daily_bp: Array, days: pd.DatetimeIndex) -> Json:
    """Show outlier, top-five, and winsorized daily P&L sensitivity."""
    if not len(daily_bp):
        return {}
    winners = np.sort(daily_bp[daily_bp > 0])
    top_bp = float(winners[-5:].sum())
    n_top = min(len(winners), 5)
    low_bp, high_bp = np.quantile(daily_bp, [0.05, 0.95])
    largest = int(np.argmax(abs(daily_bp)))
    net_total_bp = float(daily_bp.sum())
    return {
        "median_usd_per_day": float(np.median(daily_bp) * DV01_USD),
        "winsorized_5pct_usd_per_day": float(daily_bp.clip(low_bp, high_bp).mean() * DV01_USD),
        "top_five_positive_days_share_of_gains": top_bp / float(winners.sum())
        if len(winners)
        else None,
        "top_five_positive_days_share_of_net": top_bp / net_total_bp if net_total_bp > 0 else None,
        "without_top_five_positive_days_usd_per_day": (net_total_bp - top_bp)
        * DV01_USD
        / (len(daily_bp) - n_top)
        if len(daily_bp) > n_top
        else None,
        "largest_absolute_day": str(days[largest].date()) if daily_bp[largest] else None,
        "largest_absolute_day_usd": float(daily_bp[largest] * DV01_USD),
    }


def score(outcome: Outcome, *, detail: bool = False) -> Json:
    """Report daily and trade statistics, counting filtered days as zero-risk days."""
    n = int(outcome.eligible.sum())
    trades = int(outcome.trade.sum())
    row: Json = {
        "eligible_days": n,
        "trade_days": int(outcome.trade.any(axis=1).sum()),
        "trades": trades,
        "trades_per_day": trades / n if n else None,
        "unfilled_signals": int((outcome.signaled & ~outcome.available).sum()),
    }
    for name, pnl_bp in (
        ("gross", outcome.gross_bp),
        ("desk", outcome.desk_bp),
        ("stress", outcome.stress_bp),
    ):
        daily_bp = pnl_bp.sum(axis=1)[outcome.eligible]
        metrics = performance(daily_bp, pnl_bp[outcome.trade])
        if detail:
            half_width_bp = stats.norm.ppf(0.975) * hac_se(daily_bp)
            metrics["ci95_mean_bp_per_day"] = [
                metrics["mean_bp_per_day"] - half_width_bp,
                metrics["mean_bp_per_day"] + half_width_bp,
            ]
            metrics["concentration"] = concentration(daily_bp, outcome.days[outcome.eligible])
        row[name] = metrics
    return row


def by_year(outcome: Outcome) -> Json:
    """Score the frozen strategy separately by year without refitting."""
    return {
        str(year): score(outcome.subset(outcome.days.year == year), detail=True)
        for year in outcome.days.year.unique()
    }


def p_value(nw_t: float, *, two_sided: bool = False) -> float:
    """Use asymptotic normal Newey-West p-values and retain empty cells at p=1."""
    if not np.isfinite(nw_t):
        return 1.0
    return float(2 * stats.norm.sf(abs(nw_t)) if two_sided else stats.norm.sf(nw_t))


def holm(p_values: list[float]) -> Array:
    """Return the Holm step-down adjusted values in the original test order."""
    raw = np.asarray(p_values)
    order = np.argsort(raw, kind="stable")
    adjusted = np.empty_like(raw)
    adjusted[order] = np.maximum.accumulate(raw[order] * np.arange(len(raw), 0, -1)).clip(0, 1)
    return adjusted


def deflated_sharpe(outcome: Outcome, annual_sharpes: list[float], n_trials: int) -> Json:
    """Deflate daily desk Sharpe using the cross-sectional variance of trial Sharpes."""
    pnl_bp = outcome.desk_bp.sum(axis=1)[outcome.eligible]
    sample = np.asarray(annual_sharpes) / math.sqrt(SESSIONS_PER_YEAR)
    finite = sample[np.isfinite(sample)]
    variance = float(finite.var(ddof=1))
    expected = math.sqrt(variance) * (
        (1 - np.euler_gamma) * stats.norm.ppf(1 - 1 / n_trials)
        + np.euler_gamma * stats.norm.ppf(1 - 1 / (n_trials * math.e))
    )
    std_bp = float(pnl_bp.std(ddof=1)) if len(pnl_bp) > 1 else math.nan
    daily_sharpe = float(pnl_bp.mean() / std_bp) if std_bp > 0 else math.nan
    skew = float(stats.skew(pnl_bp, bias=False)) if std_bp > 0 else math.nan
    kurtosis = float(stats.kurtosis(pnl_bp, fisher=False, bias=False)) if std_bp > 0 else math.nan
    denominator = 1 - skew * daily_sharpe + (kurtosis - 1) * daily_sharpe**2 / 4
    z = (
        (daily_sharpe - expected) * math.sqrt(max(len(pnl_bp) - 1, 0) / denominator)
        if denominator > 0
        else math.nan
    )
    return {
        "probability": float(stats.norm.cdf(z)),
        "n_trials": n_trials,
        "n_finite_trial_sharpes": len(finite),
        "n_eligible_days": len(pnl_bp),
        "daily_sharpe": daily_sharpe,
        "skew": skew,
        "pearson_kurtosis": kurtosis,
        "cross_sectional_daily_sharpe_variance": variance,
        "expected_max_daily_sharpe_under_null": expected,
    }


def raw_hour_profile(market: Market) -> list[Json]:
    """Show all 23 raw long-price ZN hour estimates, independent of the traded signs."""
    buckets = H1.buckets()
    grid = market.grid("ZN", buckets)
    p = profile(grid, np.ones(len(grid.eligible), dtype=bool))
    return [
        {
            "entry_et": label(a),
            "exit_et": label(b),
            "n": int(p.n[i]),
            "mean_gross_bp": p.gross_mean_bp[i],
            "gross_nw_t": p.gross_t[i],
        }
        for i, (a, b) in enumerate(buckets)
    ]


def kill(fit: Fitted, dev: Json, val: Json) -> Json:
    """Apply only the registered gates, with holdout evaluation reserved for the owner."""
    if isinstance(fit.spec, BookSpec):
        has_signal = bool(fit.active)
        first = {"has_selected_hour": has_signal}
        first_pass = has_signal and dev["desk"]["mean_bp_per_day"] > 0
    else:
        first_pass = dev["desk"]["nw_t"] >= 2 and dev["desk"]["mean_bp_per_day"] > 0
        first = {"nw_t_at_least_2": bool(dev["desk"]["nw_t"] >= 2)}
    val_desk = val["desk"]["mean_bp_per_day"] > 0
    val_stress = val["stress"]["mean_bp_per_day"] > 0
    return {
        "1_development": {
            **first,
            "desk_positive": bool(dev["desk"]["mean_bp_per_day"] > 0),
            "passed": bool(first_pass),
        },
        "2_validation": {
            "desk_positive": bool(val_desk),
            "stress_positive": bool(val_stress),
            "passed": bool(val_desk and val_stress),
        },
        "3_holdout": "eligible_for_owner"
        if first_pass and val_desk and val_stress
        else "gate_closed",
        "verdict": "holdout_eligible" if first_pass and val_desk and val_stress else "reject",
    }


def selected_hours(market: Market, fit: Fitted) -> list[Json]:
    """Show each selected H1 hour separately at its development-frozen direction."""
    return [
        {
            "entry_et": label(a),
            "exit_et": label(b),
            "direction": sign,
            **score(evaluate(market, replace(fit, active=((a, b, sign),))), detail=True),
        }
        for a, b, sign in fit.active
    ]


def gap_evidence(market: Market) -> Json:
    """Measure the signed relation of the registered gap to the US-session gross return."""
    gap_bp = market.gap_bp(H2)[market.rows]
    outcome_bp = market.grid("ZN", ((AT_820, AT_15),)).gross_bp[:, 0]
    valid = np.isfinite(gap_bp) & np.isfinite(outcome_bp) & market.eligible("ZN")
    prior_bp, forward_bp = gap_bp[valid], outcome_bp[valid]
    return {
        "observed_gaps": int(np.isfinite(gap_bp).sum()),
        "paired_sessions": int(valid.sum()),
        "flat_gaps": int((prior_bp == 0).sum()),
        "positive_gaps": int((prior_bp > 0).sum()),
        "pearson_r": float(stats.pearsonr(prior_bp, forward_bp).statistic),
        "spearman_r": float(stats.spearmanr(prior_bp, forward_bp).statistic),
    }


def compare_conditions(outcome: Outcome, known: BoolArray, condition: BoolArray, cost: str) -> Json:
    """Compute the flagged minus other-day mean with HAC on the chronological influence series."""
    pnl_bp = outcome.desk_bp if cost == "desk" else outcome.stress_bp
    valid = known & outcome.eligible
    y = pnl_bp.sum(axis=1)[valid]
    x = condition[valid]
    if not x.any() or x.all():
        return {"difference_bp_per_day": None, "nw_t": math.nan, "two_sided_p": 1.0}
    mean_yes_bp, mean_no_bp = float(y[x].mean()), float(y[~x].mean())
    difference_bp = mean_yes_bp - mean_no_bp
    fraction = float(x.mean())
    influence = np.where(x, (y - mean_yes_bp) / fraction, -(y - mean_no_bp) / (1 - fraction))
    standard_error_bp = hac_se(influence)
    t = difference_bp / standard_error_bp if standard_error_bp > 0 else math.nan
    half_width_bp = stats.norm.ppf(0.975) * standard_error_bp
    return {
        "difference_bp_per_day": difference_bp,
        "nw_t": t,
        "two_sided_p": p_value(t, two_sided=True),
        "ci95_difference_bp_per_day": [
            difference_bp - half_width_bp,
            difference_bp + half_width_bp,
        ],
    }


def conditioners(market: Market, outcome: Outcome) -> Json:
    """Measure the five registered H1 contrasts, with separate Holm per window and cost."""
    raw = (
        replace(market, rows=np.ones(len(market.days), dtype=bool))
        .grid("ZN", H1.buckets())
        .gross_bp
    )
    median, high = daily_volatility(raw)
    # The month-end label describes the evaluated population. It is never used to trade.
    trading_days = market.calendar.days[market.calendar.close_1459]
    month = pd.Series(trading_days.to_period("M"), index=trading_days)
    final_three = month.groupby(month).tail(3).index
    known = np.ones(len(market.scored_days), dtype=bool)
    flags = {
        "fomc_realized": (known, market.events.realized_fomc[market.rows]),
        "bls_0830": (known, market.events.release_0830[market.rows]),
        "last_three_trading_sessions_of_month": (known, market.scored_days.isin(final_three)),
        "monday": (known, market.scored_days.day_of_week == 0),
        "trailing_vol_above_past_median": (np.isfinite(median[market.rows]), high[market.rows]),
    }
    rows = {
        name: {
            "flagged": score(outcome.subset(valid & flag), detail=True),
            "other": score(outcome.subset(valid & ~flag), detail=True),
            "desk_contrast": compare_conditions(outcome, valid, flag, "desk"),
            "stress_contrast": compare_conditions(outcome, valid, flag, "stress"),
        }
        for name, (valid, flag) in flags.items()
    }
    for field in ("desk_contrast", "stress_contrast"):
        for row, adjusted in zip(
            rows.values(), holm([r[field]["two_sided_p"] for r in rows.values()]), strict=True
        ):
            row[field]["holm_p"] = float(adjusted)
    return rows


def randomization(observed_bp: float, draws_bp: Array) -> Json:
    """Report the one-sided randomization reference for gross mean daily P&L."""
    return {
        "draws": len(draws_bp),
        "observed_mean_gross_bp_per_day": observed_bp,
        "null_mean_gross_bp_per_day": float(draws_bp.mean()),
        "null_95th_pct_gross_bp_per_day": float(np.quantile(draws_bp, 0.95)),
        "one_sided_gross_p": float(
            (1 + (draws_bp >= observed_bp - 1e-12).sum()) / (len(draws_bp) + 1)
        ),
    }


def hour_placebos(market: Market, h1: Fitted) -> tuple[Json, dict[str, Json]]:
    """Compare the H1 clocks with a matched random circular rotation and a sign flip."""
    all_buckets = H1.buckets()
    all_grid = market.grid("ZN", all_buckets)
    rotate_rng = np.random.default_rng(SEED)
    n_days, n_buckets = all_grid.gross_bp.shape
    columns = np.array([all_buckets.index((a, b)) for a, b, _ in h1.active], dtype=np.int64)
    directions = np.array([s for _, _, s in h1.active], dtype=float)
    complete = all_grid.eligible & np.isfinite(all_grid.gross_bp).all(axis=1)
    seed_rotation = rotate_rng.integers(n_buckets, size=n_days)
    placebo = np.zeros((n_days, n_buckets))
    placebo[np.arange(n_days)[:, None], (seed_rotation[:, None] + columns) % n_buckets] = directions
    selected = clock_positions(h1, np.ones(n_days, dtype=bool))
    random = settle(market.scored_days, all_grid, placebo).subset(complete)
    flipped = evaluate(market, h1, positions=-selected)
    paired = evaluate(market, h1).subset(complete)
    gross_bp = all_grid.gross_bp[complete]
    shifts = rotate_rng.integers(n_buckets, size=(PLACEBO_DRAWS, len(gross_bp)))
    rotated = gross_bp[
        np.arange(len(gross_bp))[None, :, None], (shifts[:, :, None] + columns) % n_buckets
    ]
    null_bp = (rotated @ directions).mean(axis=1)
    scores = {
        "h1_clock_rotation_seed": score(random, detail=True),
        "h1_sign_flip": score(flipped, detail=True),
    }
    return {
        "comparators": scores,
        "observed_on_complete_panel": score(paired, detail=True),
        "permutation": randomization(float(paired.gross_bp.sum(axis=1).mean()), null_bp),
    }, scores


def gap_placebos(market: Market) -> tuple[Json, dict[str, Json]]:
    """Shuffle gap signals across eligible sessions within the window and reverse their sign."""
    h2 = Fitted(H2)
    directions = h2_directions(market.gap_bp(H2)[market.rows], H2.sign)
    grid = market.grid("ZN", ((AT_820, AT_15),))
    valid = grid.eligible & np.isfinite(directions) & np.isfinite(grid.gross_bp[:, 0])
    scores = {
        "h2_sign_flip": score(evaluate(market, h2, positions=-directions[:, None]), detail=True)
    }
    rng = np.random.default_rng(SEED + 1)
    permuted = directions.copy()
    permuted[valid] = rng.permutation(directions[valid])
    shuffled = evaluate(market, h2, positions=permuted[:, None]).subset(valid)
    scores["h2_gap_shuffle_seed"] = score(shuffled, detail=True)
    orders = np.argsort(rng.random((PLACEBO_DRAWS, valid.sum())), axis=1)
    target_bp = grid.gross_bp[valid, 0]
    null_bp = (directions[valid][orders] @ target_bp) / int(valid.sum())
    observed = evaluate(market, h2).subset(valid)
    return {
        "comparators": scores,
        "observed_on_complete_panel": score(observed, detail=True),
        "permutation": randomization(float(observed.gross_bp.sum(axis=1).mean()), null_bp),
    }, scores


def audit_market(market: Market, window: list[str]) -> Json:
    """Describe missing data, staleness and the gap between raw counts and trade coverage."""
    days, rows = market.scored_days, market.rows
    data = {}
    for root, inst in market.roots.items():
        count = inst.bar_count[rows]
        observed = count > 0
        end_age = inst.marks.age_min[rows, CLOCK_INDEX[END_MIN]]
        data[root] = {
            "eligible_with_contract_bars": int(observed.sum()),
            "missing_selected_contract_or_bars": int((~observed).sum()),
            "fewer_than_1200_selected_minutes_on_observed_days": int(
                (observed & (count < QUALITY_MIN)).sum()
            ),
            "median_selected_minute_coverage": float(np.median(count[observed]) / END_MIN),
            "missing_1800_open_on_observed_days": int(
                (observed & ~inst.marks.exact[rows, CLOCK_INDEX[0]]).sum()
            ),
            "1700_close_staleness_at_least_5m_days": int((observed & (end_age >= 5)).sum()),
            "1700_close_staleness_at_least_30m_days": int((observed & (end_age >= 30)).sum()),
            "missing_same_contract_previous_1500_on_observed_days": int(
                (observed & ~np.isfinite(inst.previous.price[rows, 1])).sum()
            ),
            "nonexact_previous_1500_on_observed_days": int(
                (
                    observed
                    & np.isfinite(inst.previous.price[rows, 1])
                    & ~inst.previous.exact[rows, 1]
                ).sum()
            ),
            "nonexact_current_0819_on_observed_days": int(
                (observed & ~inst.asof.exact[rows, ASOF_INDEX[AT_820]]).sum()
            ),
            "load_audit_for_history_and_window": inst.audit,
        }
    source = market.calendar.sessions.loc[window[0] : window[1]]
    return {
        "registered_full_sessions": len(days),
        "source_session_dates": len(source),
        "trading_days_at_1459": int(
            market.calendar.close_1459[market.calendar.days.isin(source.index)].sum()
        ),
        "registered_days_with_source_bar_count_above_1380": int(
            market.calendar.sessions.loc[days, "n_bars"].gt(END_MIN).sum()
        ),
        "vendor_degraded_full_sessions": int(market.events.degraded[rows].sum()),
        "vendor_blacklisted_full_sessions": int(market.events.quality_exclusion[rows].sum()),
        "mdp2_full_sessions": int((days <= LEGACY_END).sum()),
        "scheduled_fomc_days": int(market.events.scheduled_fomc[rows].sum()),
        "realized_fomc_days": int(market.events.realized_fomc[rows].sum()),
        "bls_0830_days": int(market.events.release_0830[rows].sum()),
        "by_root": data,
    }


def sensitivity(market: Market, fit: Fitted, baseline: Outcome) -> Json:
    """Score fixed clocks under exact fills, small clock changes and basic data checks."""
    rows = market.rows
    cover = np.logical_and.reduce(
        [market.roots[r].bar_count[rows] >= QUALITY_MIN for r, _ in LEGS[fit.spec.structure]]
    )
    clean = ~(market.events.quality_exclusion | market.events.degraded)[rows]
    masks = {
        "selected_leg_1200_minutes": cover,
        "exclude_flagged_and_degraded_dates": clean,
        "mdp3_only": market.scored_days > LEGACY_END,
        "without_realized_fomc_and_bls_0830": ~(
            market.events.realized_fomc | market.events.release_0830
        )[rows],
    }
    choices = {
        "exact_minutes": Execution(exact=True),
        "one_minute_later": Execution(entry_shift_min=1, exit_shift_min=1),
        "exit_15min_earlier": Execution(exit_shift_min=-15),
        "exit_15min_later": Execution(exit_shift_min=15),
    }
    if isinstance(fit.spec, BookSpec):
        choices |= {
            "15min_later": Execution(entry_shift_min=15, exit_shift_min=15),
            "5min_later": Execution(entry_shift_min=5, exit_shift_min=5),
            "5min_earlier": Execution(entry_shift_min=-5, exit_shift_min=-5),
        }
    else:
        choices["previous_full_session"] = Execution(predecessor_full=True)
    result = {
        name: score(evaluate(market, fit, adjustment), detail=True)
        for name, adjustment in choices.items()
    }
    result.update({name: score(baseline.subset(mask), detail=True) for name, mask in masks.items()})
    if fit.spec.gate != "all":
        parent = replace(fit, spec=replace(fit.spec, gate="all"))
        result["same_directions_without_gate"] = score(evaluate(market, parent), detail=True)
    return result


def fixture() -> None:
    """Exercise halt, exact open, strict previous close and missing-role boundaries."""
    a, b, c = AT_820, AT_820 + 2, END_MIN - 1
    key = np.array([a - 1, a, b, c, STRIDE + a - 1, 2 * STRIDE + a])
    tape = Tape(
        key,
        np.array([90.0, 101.0, 121.0, 130.0, 300.0, 105.0]),
        np.array([100.0, 105.0, 125.0, 140.0, 310.0, 112.0]),
        np.array([4, 1, 1, 0]),
        0,
    )
    expected = np.array([[101, 105, 140], [310, 310, 310], [105, 112, 112], [np.nan] * 3])
    marked = tape.mark(np.array([0, 1, 2, -1]), np.array([a, a + 1, END_MIN]), prefer_open=True)
    np.testing.assert_array_equal(marked.price, expected)
    np.testing.assert_array_equal(marked.exact[0], [True, False, True])
    before = tape.mark(np.array([0, 1, 2]), np.array([a]), prefer_open=False)
    np.testing.assert_array_equal(before.price[:, 0], [100, 310, np.nan])
    np.testing.assert_array_equal(before.exact[:, 0], [True, True, False])
    changed, n = tape.corrupt(0, a)
    np.testing.assert_equal(n, 4)
    np.testing.assert_array_equal(
        changed.mark(np.array([0]), np.array([a]), prefer_open=False).price, before.price[:1]
    )
    roles = np.array([[[1, "ZNH1"], [2, "ZNM1"]], [[2, "ZNM1"], [1, "ZNH2"]]], dtype=object)
    np.testing.assert_array_equal(previous_role(np.array([2, 3]), np.array([0, 0]), roles), [1, -1])
    np.testing.assert_array_equal(h2_directions(np.array([-1.0, 0.0, 1.0]), -1), [1, 0, -1])
    calendar = Calendar(
        pd.DataFrame(index=pd.date_range("2022-01-03", periods=4)),
        np.array([True, False, False, True]),
        np.array([True, False, True, True]),
    )
    np.testing.assert_array_equal(calendar.predecessors(np.arange(4)), [-1, 0, 0, 2])
    np.testing.assert_array_equal(
        calendar.predecessors(np.arange(4), full_only=True), [-1, 0, 0, 0]
    )


def history_causality(market: Market, fit: Fitted) -> None:
    """Check chronological forecasts with the repository's corruption and truncation test."""
    days = market.scored_days
    hours_bp = market.grid("ZN", H1.buckets()).gross_bp
    gap_bp = market.gap_bp(H2)[market.rows]
    prior_bp = market.prior_bp("ZN")[market.rows]
    # Use a 17:00 index because all of the input columns exist by then. The tested
    # transformations use only the gap and prior move for 08:20, and lag hours for vol.
    dates = (days + pd.Timedelta(hours=17)).tz_localize(NY).tz_convert("UTC")
    columns = [f"hour_{i}_bp" for i in range(hours_bp.shape[1])]
    inputs = pd.DataFrame(hours_bp, index=dates, columns=columns).assign(
        gap_bp=gap_bp, prior_bp=prior_bp
    )

    def decisions(frame: pd.DataFrame) -> pd.DataFrame:
        """Combine the real H2, optional gates and fixed H1 decisions in a causal frame."""
        prior, gap = frame["prior_bp"].to_numpy(), frame["gap_bp"].to_numpy()
        med, high = daily_volatility(frame[columns].to_numpy())
        deterministic = clock_positions(fit, np.ones(len(frame), dtype=bool))
        return pd.DataFrame(
            {
                "fade": h2_directions(gap, -1),
                "prior_large": move_gate("prior_large", prior),
                "gap_large": move_gate("gap_large", prior, gap),
                "gap_agrees_prior": move_gate("gap_agrees_prior", prior, gap),
                "vol_median": med,
                "vol_high": high,
                "h1_direction_sum": deterministic.sum(axis=1),
            },
            index=frame.index,
        )

    assert_causal(decisions, inputs, cut_points=5, seed=SEED)


def pick_exploration(specs: tuple[Spec, ...], ledger: dict[str, Json]) -> dict[str, str]:
    """Choose the desk Sharpe, dollar P&L and stress-positive leaders on development."""
    eligible = [
        spec.key()
        for spec in specs
        if ledger[spec.key()]["trade_days"] >= MIN_EXPLORE_TRADE_DAYS
        and np.isfinite(ledger[spec.key()]["desk"]["annual_sharpe"])
    ]
    require(bool(eligible), "Exploratory grid has no qualifying book")

    def best(keys: list[str], model: str, criterion: str) -> str:
        return min(keys, key=lambda k: (-ledger[k][model][criterion], k))

    first = best(eligible, "desk", "annual_sharpe")
    highest_usd = best(eligible, "desk", "mean_usd_per_day")
    stressed = [k for k in eligible if ledger[k]["stress"]["mean_usd_per_day"] > 0]
    winners = {"desk_sharpe": first, "desk_usd_per_day": highest_usd}
    if stressed:
        winners["desk_sharpe_among_stress_positive"] = best(stressed, "desk", "annual_sharpe")
    return winners


def phase_summary(
    market: Market, frozen: dict[str, Fitted], winners: dict[str, str], window: list[str]
) -> Json:
    """Score only registered strategies, frozen winners, and declared diagnostics in this window."""
    h1 = frozen[H1.key()]
    leaders = {H1.key(), H2.key(), *winners.values()}
    outcomes = {spec.key(): evaluate(market, frozen[spec.key()]) for spec in REGISTERED}
    outcomes.update({key: evaluate(market, frozen[key]) for key in leaders - outcomes.keys()})
    scores = {key: score(outcome, detail=True) for key, outcome in outcomes.items()}
    main = {
        key: {
            "summary": scores[key],
            "by_year": by_year(outcomes[key]),
            "sensitivity": sensitivity(market, frozen[key], outcomes[key]),
        }
        for key in sorted(leaders)
    }
    hour_test, hour_controls = hour_placebos(market, h1)
    gap_test, gap_controls = gap_placebos(market)
    history_causality(market, h1)
    return {
        "registered_and_finalists": scores,
        "main": main,
        "outcomes": outcomes,
        "placebo": {"H1": hour_test, "H2": gap_test},
        "controls": hour_controls | gap_controls,
        "conditioners": conditioners(market, outcomes[H1.key()]),
        "raw_hour_profile": raw_hour_profile(market),
        "selected_hours": selected_hours(market, h1),
        "gap_evidence": gap_evidence(market),
        "data_audit": audit_market(market, window),
    }


def registered_family(
    frozen: dict[str, Fitted], dev: Json, val: Json
) -> tuple[list[Json], list[Json]]:
    """Adjust all 42 one-sided validation tests and surface their positive desk cells."""
    raw = [p_value(val[spec.key()]["desk"]["nw_t"]) for spec in REGISTERED]
    family = [
        {
            "specification": frozen[spec.key()].describe(),
            "development": dev[spec.key()],
            "validation": val[spec.key()],
            "one_sided_p": p,
            "holm_p": float(adj),
        }
        for spec, p, adj in zip(REGISTERED, raw, holm(raw), strict=True)
    ]
    positive = []
    for row in family:
        if (
            max(
                row["development"]["desk"]["mean_usd_per_day"],
                row["validation"]["desk"]["mean_usd_per_day"],
            )
            > 0
        ):
            positive.append(
                {
                    "id": row["specification"]["id"],
                    "holm_p": row["holm_p"],
                    "positive_desk_windows": [
                        w
                        for w in ("development", "validation")
                        if row[w]["desk"]["mean_usd_per_day"] > 0
                    ],
                    **{
                        w: {cost: row[w][cost] for cost in ("desk", "stress")}
                        | {"trades_per_day": row[w]["trades_per_day"]}
                        for w in ("development", "validation")
                    },
                }
            )
    positive.sort(key=lambda cell: (-cell["development"]["desk"]["mean_usd_per_day"], cell["id"]))
    return family, positive


def exploratory_results(
    frozen: dict[str, Fitted],
    winners: dict[str, str],
    phases: dict[str, Json],
    annual_sharpes: list[float],
    n_trials: int,
) -> tuple[Json, Json]:
    """Attach validation to the development-frozen exploratory finalists."""
    finalists = {}
    for objective, key in winners.items():
        finalists[objective] = {
            "specification": frozen[key].describe(),
            **{name: phase["main"][key] for name, phase in phases.items()},
            "deflated_sharpe_development": deflated_sharpe(
                phases["development"]["outcomes"][key], annual_sharpes, n_trials
            ),
        }
    return finalists["desk_sharpe"], finalists


def trial_fields(row: Json) -> Json:
    """Flatten training statistics for the local variant ledger, at decision size only."""
    fields = {k: row[k] for k in ("eligible_days", "trade_days", "trades", "trades_per_day")}
    for cost in ("gross", "desk", "stress"):
        for key in ("mean_usd_per_day", "mean_bp_per_trade", "nw_t", "annual_sharpe"):
            value = row[cost][key]
            fields[f"{cost}_{key}"] = (
                f"{value:.8g}" if value is not None and np.isfinite(value) else ""
            )
    return fields


def write_trials(
    specs: tuple[Spec, ...],
    frozen: dict[str, Fitted],
    ledger: dict[str, Json],
    controls: dict[str, Json],
) -> None:
    """Log every tradable rule and one seeded example of each predeclared placebo."""
    rows = [
        {
            "id": spec.key(),
            "group": "registered" if spec in REGISTERED else "exploratory",
            "window": "development",
            "selected_buckets": len(frozen[spec.key()].active),
            **trial_fields(ledger[spec.key()]),
        }
        for spec in specs
    ]
    rows.extend(
        {
            "id": key,
            "group": "placebo",
            "window": "development",
            "selected_buckets": "",
            **trial_fields(row),
        }
        for key, row in controls.items()
    )
    with (OUT / "trials.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def clean_json(value: Any) -> Any:
    """Write strict JSON with null for undefined statistics."""
    if isinstance(value, dict):
        return {k: clean_json(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean_json(v) for v in value]
    if isinstance(value, (np.bool_, np.integer)):
        return value.item()
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    return value


def assemble(
    frozen: dict[str, Fitted],
    ledger: dict[str, Json],
    phases: dict[str, Json],
    windows: Json,
    *,
    exploratory: tuple[Spec, ...],
    winners: dict[str, str],
) -> Json:
    """Collect decision-size outputs and the full, predeclared search count."""
    dev, val = phases["development"], phases["validation"]
    controls = dev["controls"]
    annual_sharpes = [
        row["desk"]["annual_sharpe"] for row in (*ledger.values(), *controls.values())
    ]
    n_trials = len(annual_sharpes)
    family, positives = registered_family(
        frozen, dev["registered_and_finalists"], val["registered_and_finalists"]
    )
    best, finalists = exploratory_results(frozen, winners, phases, annual_sharpes, n_trials)
    hypotheses = {}
    for name, spec in (("H1", H1), ("H2", H2)):
        key = spec.key()
        row = {w: phase["main"][key] for w, phase in phases.items()}
        hypotheses[name] = {
            "specification": frozen[key].describe(),
            **row,
            "kill_criteria": kill(
                frozen[key], row["development"]["summary"], row["validation"]["summary"]
            ),
            "deflated_sharpe_development": deflated_sharpe(
                dev["outcomes"][key], annual_sharpes, n_trials
            ),
        }
    return {
        "signal": "SEAS-2",
        "windows": {name: windows[name] for name in ("development", "validation", "holdout")},
        "holdout_bars_read": 0,
        "decision_dv01_usd_per_unit": DV01_USD,
        "scope": "Eligible calendar days per window and available structure. Flat days count "
        "as zero. Each bucket is a separate complete round trip in every leg.",
        "prior_close_and_month_end_calendar": "Weekday extract dates with an own-date ZN bar "
        "starting at 14:59 ET or later. The prior close itself uses the last completed bar at "
        "15:00 of the current contract, matched by dated ID and symbol.",
        "strategy_count": {
            "registered": len(REGISTERED),
            "exploratory": len(exploratory),
            "seeded_placebos": len(controls),
            "monte_carlo_draws_per_placebo_per_window": PLACEBO_DRAWS,
            "normalization": "Clock members are fitted inputs. Mark, year, condition contrasts and "
            "randomization resamples are repeated diagnostics on fixed rules.",
            "ledger": "trials.csv",
        },
        "n_variants_evaluated": n_trials,
        **hypotheses,
        "raw_zn_hour_profiles": {w: phase["raw_hour_profile"] for w, phase in phases.items()},
        "selected_h1_hours": {w: phase["selected_hours"] for w, phase in phases.items()},
        "h2_gap_evidence": {w: phase["gap_evidence"] for w, phase in phases.items()},
        "family": family,
        "desk_view_positive_cells": positives,
        "conditioners": {w: phase["conditioners"] for w, phase in phases.items()},
        "placebo": {w: phase["placebo"] for w, phase in phases.items()},
        "data_audit": {w: phase["data_audit"] for w, phase in phases.items()},
        "causality_checks": {
            "raw_tape_by_root": True,
            "assert_causal_on_decision_transforms": True,
            "boundary_fixture": True,
        },
        "exploration": {
            "selection_window": "development",
            "minimum_trade_days_for_winner": MIN_EXPLORE_TRADE_DAYS,
            "variants_searched": len(exploratory),
            "by_strategy": dict(
                Counter("clock_book" if isinstance(s, BookSpec) else "gap" for s in exploratory)
            ),
            "unconditional_bucket_widths_and_offsets_min": BUCKET_GRIDS,
            "unconditional_clock_rules": BOOK_RULES,
            "weekday_gates": WEEKDAY_GATES,
            "event_gates": EVENT_GATES,
            "previous_session_move_gates": MOVE_GATES,
            "gap_gates": GAP_GATES,
            "sizing": "Binary participation. Every active leg trades one decision unit, "
            "with two units on fly bellies.",
            "eligible_for_winner": sum(
                ledger[s.key()]["trade_days"] >= MIN_EXPLORE_TRADE_DAYS
                and np.isfinite(ledger[s.key()]["desk"]["annual_sharpe"])
                for s in exploratory
            ),
        },
        "exploratory_best": best,
        "exploratory_finalists": finalists,
    }


def main() -> None:
    """Run the offline study and write only aggregate P&L and the local ledger."""
    require(
        bool(os.environ.get("USTALPHA_DATA_DIR")), "Set USTALPHA_DATA_DIR to the SEAS-2 extract"
    )
    window = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["seas2"]
    extract = seas2.manifest()
    require(
        extract["study"] == "SEAS-2" and extract["span"][-1] == window["holdout"][0],
        "The manifest must describe the holdout-stripped SEAS-2 extract",
    )
    require(
        extract["windows"] == window and tuple(extract["roots"]) == ROOTS,
        "Extract roots or dates disagree with the registration",
    )
    calendar = read_calendar()
    base = seas2.study_dir()
    rolls = pd.read_parquet(base / "rolls.parquet").set_index(["root", "session_date"]).sort_index()
    require(rolls.index.is_unique, "Duplicate roll dates")
    terms = definition_map(pd.read_parquet(base / "instruments.parquet"))
    costs = at_size(desk_cost.load(seas2.study_dir() / "desk_cost.toml"))
    fixture()
    exploratory = exploration()
    specs = (*REGISTERED, *exploratory)
    require(
        len(REGISTERED) == 42 and len({s.key() for s in specs}) == len(specs),
        "Strategy declaration or de-duplication does not match the protocol",
    )

    development = load_market(window["development"], calendar, rolls, terms, costs)
    frozen, ledger = training(development, specs)
    winners = pick_exploration(exploratory, ledger)
    phases = {"development": phase_summary(development, frozen, winners, window["development"])}
    del development

    validation = load_market(window["validation"], calendar, rolls, terms, costs)
    phases["validation"] = phase_summary(validation, frozen, winners, window["validation"])
    results = assemble(frozen, ledger, phases, window, exploratory=exploratory, winners=winners)
    write_trials(specs, frozen, ledger, phases["development"]["controls"])
    (OUT / "results.json").write_text(
        json.dumps(clean_json(results), indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
