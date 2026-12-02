"""REF-1 development and validation on the holdout-trimmed SEAS-2 extract."""

from __future__ import annotations

import csv
import json
import math
import tomllib
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta
from itertools import product
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import ref1

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
ONE_DAY = timedelta(days=1)
ROOTS = ref1.ROOTS
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
DV01_USD = 3_000
POINT_USD = {root: 2_000 if root == "ZT" else 1_000 for root in ROOTS}
FEE_USD = 2.50
MIN_SEARCH_TRADES = 12
MIN_SEARCH_COVERAGE = 0.90
EVENTS_PER_YEAR = 4
N_BOOT = 20_000
BOOT_SEED = 20261202
TN_START = date(2016, 1, 12)
RELEASE = "15:00"
BUSINESS_DAY = pd.offsets.CustomBusinessDay(
    calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
)

# Activation (public letter or reinstatement) and relief (signed law) dates for a proxy.
# See REPORT.md for sources. Take the state at the last calendar day before entry.
DEBT_PERIODS = (
    ("2011-05-16", "2011-08-02"),
    ("2012-12-31", "2013-02-04"),
    ("2013-05-20", "2013-10-17"),
    ("2014-02-08", "2014-02-15"),
    ("2015-03-16", "2015-11-02"),
    ("2017-03-16", "2017-09-08"),
    ("2017-12-09", "2018-02-09"),
    ("2019-03-02", "2019-08-02"),
    ("2021-08-02", "2021-10-14"),
    ("2021-11-16", "2021-12-16"),
)

type Json = dict[str, Any]
type FloatArray = npt.NDArray[np.float64]
type Contract = tuple[int, str]
type DateRole = Literal["previous", "pre_tra", "tra"]
type Cost = Literal["gross", "desk", "stress"]
COSTS: tuple[Cost, ...] = ("gross", "desk", "stress")


def utc_clock(day: date, hm: str) -> pd.Timestamp:
    """Translate a scheduled New York clock to a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time.fromisoformat(hm), tzinfo=NY)).tz_convert("UTC")


@dataclass(frozen=True)
class Event:
    """An estimates date or pseudo-release date and its two prior regular trading dates."""

    tra: date
    pre_tra: date
    previous: date
    month_end: bool
    scheduled_month_end: bool
    debt_pressure: bool = False
    prior_offering_sign: int | None = None
    prior_offering_known_on: date | None = None
    source_url: str | None = None

    def day(self, role: DateRole) -> date:
        """Return the session date associated with the scheduled time reference."""
        return getattr(self, role)


@dataclass(frozen=True)
class Window:
    """An entry and exit on event-relative ET clocks, with strictly pre-clock exits."""

    entry_day: DateRole
    entry_et: str
    exit_day: DateRole
    exit_et: str
    entry_close: bool = False
    max_exit_age_min: int | None = None

    def label(self) -> str:
        """Identify a clock rule, including the close-mark exception to opening fills."""
        entry_mark = "close" if self.entry_close else "open"
        freshness = f"|exit_age_le_{self.max_exit_age_min}m" if self.max_exit_age_min else ""
        entry = f"{self.entry_day}_{self.entry_et}_{entry_mark}"
        return f"{entry}|{self.exit_day}_{self.exit_et}{freshness}"


@dataclass(frozen=True)
class Spec:
    """A structure, fixed clock rule, and calendar gate for one development test."""

    structure: str
    window: Window
    gate: str = "all"

    def label(self) -> str:
        """Stable ledger key for the distinct strategy."""
        return f"{self.structure}|{self.window.label()}|{self.gate}"


STRUCTURES = {
    **{root: ((root, 1),) for root in ROOTS},
    "ZN_TN_ZB_UB": (("ZN", 1), ("TN", 1), ("ZB", 1), ("UB", 1)),
    "ZB_UB": (("ZB", 1), ("UB", 1)),
    "ZN_ZB": (("ZN", 1), ("ZB", 1)),
    "ZB_minus_ZN": (("ZB", 1), ("ZN", -1)),
    "UB_minus_ZF": (("UB", 1), ("ZF", -1)),
}

SETTLE = Window("previous", "15:00", "pre_tra", "15:00", entry_close=True)
NEW_YORK = Window("pre_tra", "07:30", "pre_tra", "15:00")
BEFORE_TRA = Window("previous", "15:00", "tra", "15:00", entry_close=True)
H1 = Spec("ZB", SETTLE)

EXECUTABLE_H1 = Window("previous", "15:00", "pre_tra", "15:00", max_exit_age_min=2)
WEEKEND = Window("pre_tra", "15:00", "tra", "07:30", max_exit_age_min=2)
THROUGH_TRA = Window("previous", "15:00", "tra", "15:05", max_exit_age_min=2)
SEARCH_CLOCKS = (
    EXECUTABLE_H1,
    Window("previous", "15:00", "pre_tra", "07:30", max_exit_age_min=2),
    Window("pre_tra", "07:30", "pre_tra", "10:00", max_exit_age_min=2),
    Window("pre_tra", "08:20", "pre_tra", "11:30", max_exit_age_min=2),
    NEW_YORK,
    Window("pre_tra", "09:30", "pre_tra", "15:00", max_exit_age_min=2),
    Window("pre_tra", "12:00", "pre_tra", "15:00", max_exit_age_min=2),
    WEEKEND,
    Window("pre_tra", "15:00", "tra", "15:00", max_exit_age_min=2),
    Window("pre_tra", "15:00", "tra", "15:30", max_exit_age_min=2),
    Window("previous", "15:00", "tra", "07:30", max_exit_age_min=2),
    THROUGH_TRA,
    Window("previous", "15:00", "tra", "15:30", max_exit_age_min=2),
    Window("tra", "07:30", "tra", "15:05", max_exit_age_min=2),
    Window("tra", "14:55", "tra", "15:05", max_exit_age_min=2),
)
CONDITIONED_STRUCTURES = ("ZN", "ZB", "UB", "ZB_UB", "ZB_minus_ZN")
CONDITIONED_CLOCKS = (EXECUTABLE_H1, NEW_YORK, WEEKEND, THROUGH_TRA)
CONDITIONERS = (
    "scheduled_eom_only",
    "scheduled_non_eom_only",
    "prior_offering_up",
    "prior_offering_not_up",
    "prior_offering_flat",
    "prior_offering_down",
    "debt_pressure",
    "no_debt_pressure",
    "debt_pressure_and_scheduled_non_eom",
)


def gates(event: Event) -> dict[str, bool]:
    """Map known-at-entry observations to full-size participation decisions."""
    sign = event.prior_offering_sign
    return {
        "all": True,
        "scheduled_eom_only": event.scheduled_month_end,
        "scheduled_non_eom_only": not event.scheduled_month_end,
        "prior_offering_up": sign == 1,
        "prior_offering_not_up": sign in (-1, 0),
        "prior_offering_flat": sign == 0,
        "prior_offering_down": sign == -1,
        "debt_pressure": event.debt_pressure,
        "no_debt_pressure": not event.debt_pressure,
        "debt_pressure_and_scheduled_non_eom": (
            event.debt_pressure and not event.scheduled_month_end
        ),
    }


def lagged_coupon_sign(frame: pd.DataFrame) -> pd.Series:
    """At cycle q, use the sign of the offering USD change from q-2 to q-1."""
    return np.sign(frame["offering_usd"].diff().shift(1))


def debt_state(frame: pd.DataFrame) -> pd.Series:
    """Carry the latest publicly dated debt state as of the prior calendar day."""
    return frame["public_update"].ffill().shift(1).fillna(0)


def coupon_history(releases: pd.DataFrame) -> pd.DataFrame:
    """Collect original 10y and 30y auction offering sizes after each financing statement."""
    auctions = pd.read_csv(
        CONFIG_DIR / "calendars/treasury_auctions_notes_bonds.csv", parse_dates=["auction_date"]
    )
    terms = {"10-Year", "30-Year"}
    outright = auctions.loc[
        auctions["reopening"].eq("No")
        & auctions["inflation_index_security"].eq("No")
        & auctions["floating_rate"].eq("No")
        & auctions["original_security_term"].isin(terms)
        & auctions["offering_amt"].gt(0)
    ]
    offerings: list[Json] = []
    for row in releases.itertuples():
        after_statement = outright["auction_date"].gt(row.statement_date)
        within_20_days = outright["auction_date"].le(row.statement_date + timedelta(days=20))
        basket = outright.loc[after_statement & within_20_days]
        complete = len(basket) == 2 and set(basket["original_security_term"]) == terms
        offerings.append(
            {
                "cycle": row.estimates_date,
                "offering_usd": float(basket["offering_amt"].sum()) if complete else np.nan,
                "known_on": basket["auction_date"].max() + ONE_DAY if complete else pd.NaT,
            }
        )
    frame = pd.DataFrame(offerings).set_index("cycle").sort_index()
    assert_causal(lagged_coupon_sign, frame[["offering_usd"]], seed=BOOT_SEED)
    frame["sign"] = lagged_coupon_sign(frame)
    frame["known_on"] = frame["known_on"].shift(1)
    return frame


@dataclass(frozen=True)
class Calendar:
    """Observed 15:00 sessions, EOM-1 sessions, and a separately projected EOM calendar."""

    days: tuple[date, ...]
    scheduled_days: tuple[date, ...]
    month_ends: frozenset[date]
    scheduled_month_ends: frozenset[date]

    def event(self, tra: date) -> Event:
        """Label a release by the prior two observed regular sessions."""
        previous_index = bisect_left(self.days, tra)
        if previous_index < 2:
            msg = f"Regular session history is unavailable for {tra}"
            raise ValueError(msg)
        previous, pre_tra = self.days[previous_index - 2 : previous_index]
        return Event(
            tra, pre_tra, previous, pre_tra in self.month_ends, pre_tra in self.scheduled_month_ends
        )


def last_three(days: list[date]) -> frozenset[date]:
    """Use the last three session dates in each month on an ordered calendar."""
    months: dict[tuple[int, int], list[date]] = defaultdict(list)
    for day in days:
        months[day.year, day.month].append(day)
    return frozenset(day for month in months.values() for day in month[-3:])


def make_calendar(zn: pd.DataFrame, sessions: pd.DataFrame, cutoff: date) -> tuple[Calendar, Json]:
    """Rebuild the own-date ZN front calendar used by SEAS-1 and EOM-1."""
    dates = pd.to_datetime(sessions["session_date"]).dt.date
    if dates.duplicated().any() or dates.max() >= cutoff:
        msg = "Duplicate session dates or holdout sessions in the extract"
        raise ValueError(msg)
    front = zn.loc[zn["is_front"], ["session_date", "ts"]]
    local = front["ts"].dt.tz_convert(NY)
    front = front.assign(local=local)
    front = front.loc[local.dt.date.eq(front["session_date"])]
    own_date = front.groupby("session_date")["local"].agg(["size", "max"])
    own_date = own_date.loc[own_date.index.isin(dates) & own_date["size"].gt(300)]
    last_minute = own_date["max"].dt.hour * 60 + own_date["max"].dt.minute
    regular = sorted(own_date.index[last_minute.ge(14 * 60 + 59)])
    eom_days = sorted(own_date.index[last_minute.ge(13 * 60)])
    scheduled = list(pd.date_range(dates.min(), cutoff - ONE_DAY, freq=BUSINESS_DAY).date)
    cal = Calendar(tuple(regular), tuple(scheduled), last_three(eom_days), last_three(scheduled))
    audit = {
        "sessions_in_extract": len(sessions),
        "regular_sessions_through_1459_et": len(regular),
        "eom1_sessions_through_1300_et": len(eom_days),
        "first_session": dates.min().isoformat(),
        "last_session": dates.max().isoformat(),
    }
    return cal, audit


def make_events(
    releases: pd.DataFrame, calendar: Calendar, spans: dict[str, list[str]]
) -> tuple[dict[str, list[Event]], dict[str, list[Event]], int]:
    """Assign events by estimates date and build all other calendar Mondays in those months."""
    cutoff = spans["holdout"][0]
    history = coupon_history(releases.loc[releases["estimates_date"].lt(cutoff)])
    pressure = pd.DataFrame(
        {"public_update": np.nan}, index=pd.date_range("2010-01-01", cutoff, inclusive="left")
    )
    for start, end in DEBT_PERIODS:
        pressure.loc[start, "public_update"] = 1.0
        pressure.loc[end, "public_update"] = 0.0
    published_debt_state = debt_state(pressure)

    events, controls = {}, {}
    estimates_dates = set(releases["estimates_date"])
    for name in ("development", "validation"):
        start, end = spans[name]
        rows = releases.loc[releases["estimates_date"].between(start, end)]
        entries = []
        for row in rows.itertuples():
            event = calendar.event(row.estimates_date.date())
            i = bisect_left(calendar.scheduled_days, event.tra)
            if calendar.scheduled_days[i - 2 : i] != (event.previous, event.pre_tra):
                msg = f"Unscheduled trading-date change before the {event.tra} release"
                raise ValueError(msg)
            sign, known = history.loc[row.estimates_date, ["sign", "known_on"]]
            if pd.notna(sign) and (pd.isna(known) or known.date() >= event.previous):
                msg = f"Lagged offering inputs are late for {event.tra}"
                raise ValueError(msg)
            entries.append(
                replace(
                    event,
                    debt_pressure=bool(published_debt_state.loc[pd.Timestamp(event.previous)]),
                    prior_offering_sign=int(sign) if pd.notna(sign) else None,
                    prior_offering_known_on=known.date() if pd.notna(sign) else None,
                    source_url=row.source_url,
                )
            )
        if not entries:
            msg = f"Empty REF-1 release calendar for {name}"
            raise ValueError(msg)
        events[name] = entries
        months = sorted({pd.Period(event.tra, freq="M") for event in entries})
        control_mondays = [
            ts.date()
            for month in months
            for ts in pd.date_range(month.start_time, month.end_time, freq="W-MON")
            if ts not in estimates_dates
        ]
        controls[name] = [calendar.event(tra) for tra in control_mondays]
    holdout_expected = int(releases["estimates_date"].between(*spans["holdout"]).sum())
    return events, controls, holdout_expected


@dataclass(frozen=True)
class Terms:
    """A dated contract's first notice and minimum tick in futures price points."""

    start: date
    end: date
    notice: date
    tick_points: float


def first_notice(expiration: pd.Timestamp) -> date:
    """Use the last scheduled business day before delivery, as in SEAS-1."""
    return (expiration.replace(day=1) - BUSINESS_DAY).date()


def index_terms(frame: pd.DataFrame) -> dict[Contract, list[Terms]]:
    """Match vendor definitions by instrument ID, raw symbol and validity interval."""
    columns = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "expiration",
        "min_price_increment",
    ]
    valid = frame[columns].dropna()
    valid = valid.loc[
        np.isfinite(valid["min_price_increment"]) & valid["min_price_increment"].gt(0)
    ]
    out: dict[Contract, list[Terms]] = defaultdict(list)
    for ident, symbol, first, last, expiration, tick in valid.itertuples(index=False, name=None):
        out[(int(ident), str(symbol))].append(
            Terms(first.date(), last.date(), first_notice(expiration), float(tick))
        )
    return dict(out)


@dataclass(frozen=True)
class Tape:
    """A single dated contract's own-local-date UTC bar starts and trade prices in points."""

    starts: pd.DatetimeIndex
    opens: FloatArray
    closes: FloatArray

    def mark(self, clock: pd.Timestamp, *, close: bool) -> tuple[float, int] | None:
        """Return price points and age in minutes from bar start to the UTC clock."""
        index = int(self.starts.searchsorted(clock, side="left"))
        if close:
            index -= 1
            if index < 0:
                return None
            return float(self.closes[index]), int((clock - self.starts[index]) / MINUTE)
        if index >= len(self.starts) or self.starts[index] != clock:
            return None
        return float(self.opens[index]), 0


@dataclass(frozen=True)
class Leg:
    """One trade's long-side move and public stress in yield bp, with no raw prices."""

    contract: str
    gross_bp: float
    stress_bp: float
    entry_age_min: int
    exit_age_min: int
    second_on_notice: bool


@dataclass(frozen=True)
class Market:
    """Metadata and selected raw bars for a root, keyed by session and contract."""

    root: str
    rolls: dict[date, tuple[Contract, Contract | None]]
    terms: dict[Contract, list[Terms]]
    tapes: dict[tuple[date, Contract], Tape]

    def terms_at(self, contract: Contract, day: date) -> tuple[date, float]:
        """Return first notice and tick points known for the entry contract on day."""
        choices = {
            (t.notice, t.tick_points)
            for t in self.terms.get(contract, ())
            if t.start <= day <= t.end
        }
        if len(choices) != 1:
            msg = f"Missing or inconsistent dated definition for {contract[1]} on {day}"
            raise ValueError(msg)
        return next(iter(choices))

    def contract_for_hold(
        self, entry_day: date, exit_day: date
    ) -> tuple[Contract, float, bool] | str:
        """Choose a delivery-safe contract using entry roles and the known exit date."""
        if entry_day not in self.rolls:
            return "missing_entry_roll_row"
        front, second = self.rolls[entry_day]
        notice, tick_points = self.terms_at(front, entry_day)
        if notice > exit_day:
            return front, tick_points, False
        if second is None:
            return "no_second_at_first_notice"
        notice, tick_points = self.terms_at(second, entry_day)
        if notice > exit_day:
            return second, tick_points, True
        return "second_at_first_notice_by_exit"

    def leg(self, entry_day: date, exit_day: date, window: Window) -> Leg | str:
        """Price the pinned contract using its roles known at entry and targets after entry."""
        selected = self.contract_for_hold(entry_day, exit_day)
        if isinstance(selected, str):
            return selected
        contract, tick_points, use_second = selected
        entry_tape = self.tapes.get((entry_day, contract))
        exit_tape = self.tapes.get((exit_day, contract))
        if entry_tape is None or exit_tape is None:
            return (
                "entry_contract_unavailable"
                if entry_tape is None
                else "pinned_contract_unavailable_on_exit"
            )
        entry_clock = utc_clock(entry_day, window.entry_et)
        exit_clock = utc_clock(exit_day, window.exit_et)
        if entry_clock >= exit_clock:
            msg = "Trade entry must be strictly earlier than exit"
            raise ValueError(msg)
        entry = entry_tape.mark(entry_clock, close=window.entry_close)
        exit_ = exit_tape.mark(exit_clock, close=True)
        if entry is None or exit_ is None:
            return "missing_entry_mark" if entry is None else "missing_exit_mark"
        entry_points, entry_age_min = entry
        exit_points, exit_age_min = exit_
        if window.max_exit_age_min is not None and exit_age_min > window.max_exit_age_min:
            return "stale_exit_mark"
        post_release = window.exit_day == "tra" and window.exit_et > RELEASE
        earliest_bar = (
            max(entry_clock, utc_clock(exit_day, RELEASE)) if post_release else entry_clock
        )
        if exit_clock - exit_age_min * MINUTE < earliest_bar:
            return "no_post_release_bar" if post_release else "no_exit_bar_after_entry"

        bp_per_point = 10_000 / entry_points / DURATION[self.root]
        gross_bp = (exit_points - entry_points) * bp_per_point
        stress_bp = (tick_points + FEE_USD / POINT_USD[self.root]) * bp_per_point
        return Leg(contract[1], gross_bp, stress_bp, entry_age_min, exit_age_min, use_second)


def read_bars(root: str, manifest: Json, cutoff: date) -> pd.DataFrame:
    """Load a root through REF-1 and verify the extract bounds, row count, and UTC order."""
    bars = ref1.bars_1m(root)
    dates = bars["session_date"]
    times = bars["ts"]
    if (
        len(bars) != manifest["counts"][f"bars_1m/{root}"]
        or dates.max() >= cutoff
        or times.max() >= utc_clock(cutoff, "00:00")
        or str(times.dt.tz) != "UTC"
        or not times.is_monotonic_increasing
    ):
        msg = f"Unexpected row count, UTC ordering, or holdout overlap for {root}"
        raise ValueError(msg)
    return bars


def load_market(
    root: str,
    bars: pd.DataFrame,
    rolls: pd.DataFrame,
    terms: dict[Contract, list[Terms]],
    days: set[date],
) -> Market:
    """Keep prices only for named events and controls, preserving the full contract key."""
    date_cols = ["session_date", "instrument_id", "symbol"]
    root_rolls = rolls.loc[rolls["root"].eq(root)]
    if root_rolls["session_date"].duplicated().any():
        msg = f"Duplicate roll rows for {root}"
        raise ValueError(msg)
    roles: dict[date, tuple[Contract, Contract | None]] = {}
    columns = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    for day, front, front_sym, second, second_sym in root_rolls[columns].itertuples(
        index=False, name=None
    ):
        roles[day.date()] = (
            (int(front), str(front_sym)),
            (int(second), str(second_sym)) if pd.notna(second) and pd.notna(second_sym) else None,
        )

    selected = bars.loc[bars["session_date"].isin(days)]
    local = selected["ts"].dt.tz_convert(NY)
    own_date = selected.loc[local.dt.date.eq(selected["session_date"])]
    tapes = {}
    for (day, ident, symbol), group in own_date.groupby(date_cols, sort=False):
        key = (int(ident), str(symbol))
        starts = pd.DatetimeIndex(group["ts"])
        opens = group["open"].to_numpy(dtype=float)
        closes = group["close"].to_numpy(dtype=float)
        if (
            starts.has_duplicates
            or not starts.equals(starts.floor("min"))
            or not np.all(np.isfinite(opens) & np.isfinite(closes) & (opens > 0) & (closes > 0))
            or key not in roles[day]
            or not group["is_front"].eq(key == roles[day][0]).all()
        ):
            msg = f"Bad minute bar or roll identity for {root} {symbol} on {day}"
            raise ValueError(msg)
        tapes[day, key] = Tape(starts, opens, closes)
    return Market(root, roles, terms, tapes)


def read_desk_costs() -> dict[str, float]:
    """Compute in-range round trips at decision size, in yield bp, for internal use."""
    models = desk_cost.load(ref1.study_dir() / "desk_cost.toml")
    dv01_k = DV01_USD / 1_000
    out = {}
    for root in ROOTS:
        model = models[root]
        if not model.dv01_min_k <= dv01_k <= model.dv01_max_k:
            msg = f"Decision order size is outside the fitted range for {root}"
            raise ValueError(msg)
        out[root] = model.round_trip_bp(dv01_k)
    return out


@dataclass(frozen=True)
class Observation:
    """One eligible trade, deliberate flat, or unpriceable trade for a calendar event."""

    event: Event
    status: str
    entry: date
    exit: date
    usd: dict[Cost, float] | None
    legs: tuple[tuple[str, Leg], ...] = ()
    reason: str | None = None

    def exact(self, window: Window) -> bool:
        """Check each bar starts exactly at entry or one minute before a close mark."""
        return all(
            leg.entry_age_min == int(window.entry_close) and leg.exit_age_min == 1
            for _, leg in self.legs
        )


@dataclass(frozen=True)
class Research:
    """Internal market data and confidential fixed-size round-trip charges."""

    markets: dict[str, Market]
    charges_bp: dict[str, float]

    def observe(self, spec: Spec, event: Event) -> Observation:
        """Evaluate one opportunity at USD 3k DV01 on each active signed leg."""
        entry, exit_ = event.day(spec.window.entry_day), event.day(spec.window.exit_day)
        zero = dict.fromkeys(COSTS, 0.0)
        if spec.gate == "exclude_realized_eom" and event.month_end:
            return Observation(event, "excluded_month_end", entry, exit_, zero)
        if spec.gate.startswith("prior_offering") and event.prior_offering_sign is None:
            return Observation(event, "flat_unknown_offering", entry, exit_, zero)
        if spec.gate != "exclude_realized_eom" and not gates(event)[spec.gate]:
            return Observation(event, "flat_condition", entry, exit_, zero)
        weights = STRUCTURES[spec.structure]
        if entry < TN_START and any(root == "TN" for root, _ in weights):
            return Observation(event, "flat_before_tn_launch", entry, exit_, zero)

        legs = []
        gross_bp = desk_bp = stress_bp = 0.0
        for root, side in weights:
            outcome = self.markets[root].leg(entry, exit_, spec.window)
            if isinstance(outcome, str):
                return Observation(
                    event, "unpriced", entry, exit_, None, reason=f"{root}:{outcome}"
                )
            legs.append((root, outcome))
            move_bp = side * outcome.gross_bp
            gross_bp += move_bp
            desk_bp += move_bp - self.charges_bp[root]
            stress_bp += move_bp - outcome.stress_bp
        return Observation(
            event,
            "traded",
            entry,
            exit_,
            {
                "gross": gross_bp * DV01_USD,
                "desk": desk_bp * DV01_USD,
                "stress": stress_bp * DV01_USD,
            },
            tuple(legs),
        )

    def evaluate(self, spec: Spec, events: list[Event]) -> list[Observation]:
        """Price one strategy on a single window only."""
        return [self.observe(spec, event) for event in events]


def trial_specs() -> tuple[tuple[Spec, ...], tuple[Spec, ...]]:
    """Declare the 30 registered cells and the distinct exploratory search before scoring."""
    registered = tuple(
        Spec(root, window, gate)
        for root, window, gate in product(
            ("ZN", "TN", "ZB", "UB", "ZN_TN_ZB_UB"),
            (SETTLE, NEW_YORK, BEFORE_TRA),
            ("all", "exclude_realized_eom"),
        )
    )
    search = [Spec(root, window) for root, window in product(STRUCTURES, SEARCH_CLOCKS)]
    search.extend(
        Spec(root, window, gate)
        for root, window, gate in product(CONDITIONED_STRUCTURES, CONDITIONED_CLOCKS, CONDITIONERS)
    )
    return registered, tuple(spec for spec in search if spec not in registered)


def weights_usd(spec: Spec) -> int:
    """Normalize yield bp by gross leg DV01, while dollars are summed across the legs."""
    return DV01_USD * len(STRUCTURES[spec.structure])


def specification(spec: Spec) -> Json:
    """Serialize a public rule with signed legs, ET clocks, and the gate."""
    return {
        "id": spec.label(),
        "structure": spec.structure,
        "legs": {
            root: "long" if side > 0 else "short" for root, side in STRUCTURES[spec.structure]
        },
        "window": asdict(spec.window),
        "gate": spec.gate,
    }


def stream(rows: list[Observation], cost: Cost) -> FloatArray:
    """Return observed USD P&L including rule flats, ignoring explicitly missing outcomes."""
    return np.array([row.usd[cost] for row in rows if row.usd is not None], dtype=float)


def draw_means(values: FloatArray, rng: np.random.Generator) -> FloatArray:
    """Draw deterministic iid bootstrap means of dollars per basic sampling unit."""
    return values[rng.integers(len(values), size=(N_BOOT, len(values)))].mean(axis=1)


def percentile_ci(draws: FloatArray) -> list[float]:
    """Return a 95% percentile interval for a vector of bootstrap draws."""
    return np.quantile(draws, [0.025, 0.975]).tolist()


def metrics(
    values: FloatArray,
    labels: list[date],
    norm_usd: int,
    *,
    annual: bool = True,
    bootstrap: bool = False,
    alternative: Literal["greater", "two-sided"] = "greater",
) -> Json:
    """Calculate the plain mean t, concentration, P&L and Sharpe of an event-level stream."""
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "mean_usd": None,
            "mean_bp": None,
            "t": None,
            "p": None,
            "sharpe_per_event": None,
            "sharpe_annual": None,
        }
    mean_usd = float(values.mean())
    sd_usd = float(values.std(ddof=1)) if n > 1 else 0.0
    sharpe = mean_usd / sd_usd if sd_usd > 0 else None
    t = None if sharpe is None else sharpe * math.sqrt(n)
    if t is None:
        p = None
    elif alternative == "greater":
        p = float(stats.t.sf(t, n - 1))
    else:
        p = float(2 * stats.t.sf(abs(t), n - 1))

    def tail(index: int) -> Json:
        pnl_usd = float(values[index])
        without = (mean_usd * n - pnl_usd) / (n - 1) if n > 1 else None
        return {
            "date": labels[index].isoformat(),
            "pnl_usd": pnl_usd,
            "pnl_bp": pnl_usd / norm_usd,
            "mean_without_usd": without,
            "mean_without_bp": without / norm_usd if without is not None else None,
        }

    med_usd = float(np.median(values))
    out: Json = {
        "n": n,
        "mean_usd": mean_usd,
        "mean_bp": mean_usd / norm_usd,
        "median_usd": med_usd,
        "median_bp": med_usd / norm_usd,
        "std_bp": sd_usd / norm_usd if n > 1 else None,
        "t": t,
        "p": p,
        "alternative": alternative,
        "hit_rate": float((values > 0).mean()),
        "sharpe_per_event": sharpe,
        "sharpe_annual": sharpe * math.sqrt(EVENTS_PER_YEAR)
        if sharpe is not None and annual
        else None,
        "largest_absolute": tail(int(np.abs(values).argmax())),
        "largest_gain": tail(int(values.argmax())),
    }
    if bootstrap:
        interval_usd = (
            percentile_ci(draw_means(values, np.random.default_rng(BOOT_SEED))) if n > 1 else None
        )
        out["bootstrap_ci95_usd"] = interval_usd
        out["bootstrap_ci95_bp"] = [x / norm_usd for x in interval_usd] if interval_usd else None
    return out


def scenario_stats(
    spec: Spec, rows: list[Observation], *, bootstrap: bool = False, annual: bool = True
) -> Json:
    """Compute gross, desk and stress statistics on the same set of event observations."""
    dates = [row.event.pre_tra for row in rows if row.usd is not None]
    return {
        cost: metrics(
            stream(rows, cost), dates, weights_usd(spec), annual=annual, bootstrap=bootstrap
        )
        for cost in COSTS
    }


def event_record(row: Observation, spec: Spec) -> Json:
    """Provide the calendar, marks' ages, and P&L of one event without raw prices."""
    record: Json = {
        "estimates_date": row.event.tra.isoformat(),
        "pre_tra_date": row.event.pre_tra.isoformat(),
        "entry_session": row.entry.isoformat(),
        "exit_session": row.exit.isoformat(),
        "month_end": row.event.month_end,
        "scheduled_month_end": row.event.scheduled_month_end,
        "debt_pressure": row.event.debt_pressure,
        "prior_offering_sign": row.event.prior_offering_sign,
        "prior_offering_known_on": (
            row.event.prior_offering_known_on.isoformat()
            if row.event.prior_offering_known_on
            else None
        ),
        "status": row.status,
        "reason": row.reason,
        "source_url": row.event.source_url,
        "legs": {
            key: {
                "contract": leg.contract,
                "entry_bar_age_min": leg.entry_age_min,
                "exit_bar_age_min": leg.exit_age_min,
                "second_on_first_notice": leg.second_on_notice,
            }
            for key, leg in row.legs
        },
    }
    for cost in COSTS:
        key = "gross" if cost == "gross" else f"net_{cost}"
        record[f"{key}_usd"] = row.usd[cost] if row.usd is not None else None
        record[f"{key}_bp"] = row.usd[cost] / weights_usd(spec) if row.usd is not None else None
    if spec.structure in ROOTS and row.usd is not None:
        record["gross_pbps"] = record["gross_bp"] * DURATION[spec.structure]
    return record


def summarize(
    spec: Spec,
    rows: list[Observation],
    *,
    traded_only: bool = False,
    annual: bool = True,
    detailed: bool = False,
    bootstrap: bool = True,
    exact_sensitivity: bool = False,
) -> Json:
    """Summarize opportunities, with separate statistics for priced trades and exclusions."""
    trades = [row for row in rows if row.status == "traded"]
    sample = trades if traded_only else rows
    result: Json = {
        "n_calendar_events": len(rows),
        "n_events": sum(row.usd is not None for row in sample),
        "n_trades": len(trades),
        "status_counts": dict(Counter(row.status for row in rows)),
        "unpriced": [
            {"estimates_date": row.event.tra.isoformat(), "reason": row.reason}
            for row in rows
            if row.usd is None
        ],
        **scenario_stats(spec, sample, bootstrap=bootstrap, annual=annual),
    }
    if detailed or exact_sensitivity:
        result["exact_minute"] = scenario_stats(
            spec,
            [row for row in sample if row.exact(spec.window)],
            bootstrap=bootstrap,
            annual=annual,
        )
        result["n_trades_with_exact_marks"] = sum(row.exact(spec.window) for row in trades)
        result["non_exact_trade_dates"] = [
            row.event.pre_tra.isoformat() for row in trades if not row.exact(spec.window)
        ]
    if detailed:
        result["per_trade"] = scenario_stats(spec, trades, bootstrap=bootstrap, annual=False)
        result["by_year"] = {
            str(year): scenario_stats(
                spec, [row for row in sample if row.event.tra.year == year], annual=False
            )
            for year in sorted({row.event.tra.year for row in sample})
        }
        result["events"] = [event_record(row, spec) for row in rows]
    return result


def full_year_pnl(summary: Json, years: float) -> Json:
    """Translate observed aggregate P&L to dollars per calendar year and 252-session day."""
    output = {"years": years}
    for cost in COSTS:
        total_usd = sum(
            row[f"net_{cost}_usd" if cost != "gross" else "gross_usd"] or 0.0
            for row in summary["events"]
        )
        output[cost] = {
            "observed_usd_per_year": total_usd / years,
            "observed_usd_per_252_session_day": total_usd / years / 252,
        }
    return output


def holm(probabilities: list[float | None]) -> list[float]:
    """Holm-adjust the specified raw p-values, counting unavailable tests at p=1."""
    ps = np.array([1.0 if p is None else p for p in probabilities])
    order = np.argsort(ps, kind="stable")
    adjusted = np.empty_like(ps)
    adjusted[order] = np.minimum(1.0, np.maximum.accumulate(ps[order] * np.arange(len(ps), 0, -1)))
    return adjusted.tolist()


def matched_placebo(
    actual: list[Observation], controls: list[Observation], *, match_eom: bool = False
) -> Json:
    """Compare H1 against its control mean in each release month, optionally matching EOM."""
    matched = []
    for row in actual:
        group = [
            c
            for c in controls
            if c.usd is not None
            and (c.event.tra.year, c.event.tra.month) == (row.event.tra.year, row.event.tra.month)
            and (not match_eom or c.event.month_end == row.event.month_end)
        ]
        if row.usd is not None and group:
            matched.append((row, group))
    dates = [row.event.pre_tra for row, _ in matched]
    result: Json = {
        "n_paired_release_months": len(matched),
        "unmatched_estimates_dates": [
            row.event.tra.isoformat() for row in actual if row.event.pre_tra not in dates
        ],
        "pairs": [
            {
                "pre_tra_date": row.event.pre_tra.isoformat(),
                "control_pre_tra_dates": [c.event.pre_tra.isoformat() for c in group],
            }
            for row, group in matched
        ],
    }
    for cost in COSTS:
        differences = np.array(
            [row.usd[cost] - stream(group, cost).mean() for row, group in matched]
        )
        result[cost] = metrics(
            differences, dates, DV01_USD, annual=False, bootstrap=True, alternative="two-sided"
        )
    return result


def welch_contrast(in_: list[Observation], out: list[Observation]) -> Json:
    """Compute the two-sided Welch test and stratified event bootstrap for EOM less non-EOM."""
    result: Json = {}
    for cost in COSTS:
        x = stream(in_, cost)
        y = stream(out, cost)
        desk_rows: Json = {"n_month_end": len(x), "n_other": len(y), "p": None, "t": None}
        if len(x) and len(y):
            difference_usd = float(x.mean() - y.mean())
            desk_rows.update(mean_usd=difference_usd, mean_bp=difference_usd / DV01_USD)
        if len(x) >= 2 and len(y) >= 2:
            test = stats.ttest_ind(x, y, equal_var=False)
            rng = np.random.default_rng(BOOT_SEED)
            ci_usd = percentile_ci(draw_means(x, rng) - draw_means(y, rng))
            desk_rows.update(
                t=float(test.statistic) if np.isfinite(test.statistic) else None,
                p=float(test.pvalue) if np.isfinite(test.pvalue) else None,
                bootstrap_ci95_usd=ci_usd,
                bootstrap_ci95_bp=[x / DV01_USD for x in ci_usd],
            )
        result[cost] = desk_rows
    return result


def controls_and_split(actual: list[Observation], controls: list[Observation]) -> tuple[Json, Json]:
    """Report the registered placebo and EOM split with release-month matched contrasts."""
    eom = [row for row in actual if row.event.month_end]
    other = [row for row in actual if not row.event.month_end]
    eom_controls = [row for row in controls if row.event.month_end]
    other_controls = [row for row in controls if not row.event.month_end]
    paired = matched_placebo(actual, controls)
    paired_eom = matched_placebo(actual, controls, match_eom=True)
    difference = welch_contrast(eom, other)
    contrasts = [paired, paired_eom, difference]
    for cost in ("desk", "stress"):
        adj_p = holm([c[cost]["p"] for c in contrasts])
        for contrast, adjusted in zip(contrasts, adj_p, strict=True):
            contrast[cost]["holm_p"] = adjusted
    placebo = {
        "all_other_mondays": summarize(H1, controls, annual=False, detailed=True),
        "month_end_controls": summarize(H1, eom_controls, annual=False),
        "other_controls": summarize(H1, other_controls, annual=False),
        "h1_minus_mean_control_same_release_month": paired,
        "h1_minus_mean_control_same_release_month_and_month_end_flag": paired_eom,
    }
    month_end = {
        "in_eom1_window": summarize(H1, eom, annual=False),
        "outside_eom1_window": summarize(H1, other, annual=False),
        "in_minus_out": difference,
        "scheduled_month_end_sensitivity": {
            "in_projected_window": summarize(
                H1, [row for row in actual if row.event.scheduled_month_end], annual=False
            ),
            "outside_projected_window": summarize(
                H1, [row for row in actual if not row.event.scheduled_month_end], annual=False
            ),
        },
    }
    return placebo, month_end


def deflated_sharpe(values: FloatArray, trial_sharpes: list[float | None]) -> Json:
    """Deflate per-event Sharpe using nominal trials and their cross-sectional Sharpe variance."""
    finite = [s for s in trial_sharpes if s is not None]
    n_trials = len(trial_sharpes)
    variance = float(np.var(finite, ddof=1)) if len(finite) > 1 else None
    out = {
        "n_trials": n_trials,
        "n_sharpes_for_cross_section": len(finite),
        "trial_sharpe_variance_per_event": variance,
        "probability": None,
    }
    if variance is None or len(values) < 4 or values.std(ddof=1) <= 0:
        return out
    expected = math.sqrt(variance) * (
        (1.0 - np.euler_gamma) * stats.norm.ppf(1.0 - 1.0 / n_trials)
        + np.euler_gamma * stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e))
    )
    sr = float(values.mean() / values.std(ddof=1))
    skew = float(stats.skew(values, bias=False))
    kurtosis = float(stats.kurtosis(values, fisher=False, bias=False))
    denominator_squared = 1.0 - skew * sr + (kurtosis - 1.0) * sr**2 / 4.0
    if denominator_squared <= 0 or not math.isfinite(denominator_squared):
        return out
    z = (sr - expected) * math.sqrt(len(values) - 1) / math.sqrt(denominator_squared)
    return {
        **out,
        "selection_sample_n": len(values),
        "strategy_sharpe_per_event": sr,
        "strategy_skewness": skew,
        "strategy_pearson_kurtosis": kurtosis,
        "expected_max_sharpe_per_event": float(expected),
        "probability": float(stats.norm.cdf(z)),
    }


def select_exploratory(records: list[Json]) -> Json:
    """Freeze the best development-only Sharpe on the declared coverage and activity floor."""
    candidates = [record for record in records if record["eligible_for_selection"]]
    if not candidates:
        msg = "No exploratory candidate has the required development support"
        raise ValueError(msg)
    return min(candidates, key=lambda r: (-r["desk"]["sharpe_annual"], r["specification"]["id"]))


def shift_et(hm: str, minutes: int) -> str:
    """Shift an ET clock by minutes within the same calendar day."""
    return (
        datetime.combine(date(2000, 1, 1), time.fromisoformat(hm)) + timedelta(minutes=minutes)
    ).strftime("%H:%M")


def neighbor_specs(winner: Spec) -> dict[str, Spec]:
    """Declare fixed development-only clock diagnostics, without reopening selection."""
    window = winner.window
    return {
        label: replace(winner, window=shifted)
        for label, shifted in (
            ("exit_minus_10m", replace(window, exit_et=shift_et(window.exit_et, -10))),
            ("exit_plus_10m", replace(window, exit_et=shift_et(window.exit_et, 10))),
            ("entry_delay_1m", replace(window, entry_et=shift_et(window.entry_et, 1))),
        )
        if shifted.entry_day != shifted.exit_day or shifted.entry_et < shifted.exit_et
    }


def trial_record(spec: Spec, group: str, rows: list[Observation]) -> Json:
    """Give every development trial its estimate, support and reason for any selection bar."""
    registered = group == "registered"
    record = summarize(
        spec,
        rows,
        traded_only=registered,
        annual=not registered,
        bootstrap=registered,
        exact_sensitivity=registered,
    )
    opportunities = scenario_stats(spec, rows) if registered else None
    if group == "exploratory":
        if record["n_trades"] < MIN_SEARCH_TRADES:
            reason = "fewer_than_minimum_priced_trades"
        elif record["n_events"] < MIN_SEARCH_COVERAGE * record["n_calendar_events"]:
            reason = "less_than_minimum_observed_coverage"
        elif record["desk"]["sharpe_annual"] is None:
            reason = "undefined_sharpe"
        else:
            reason = None
    else:
        reason = "registered_test" if registered else "post_selection_sensitivity"
    return {
        "group": group,
        "specification": specification(spec),
        **record,
        "opportunity_desk": opportunities["desk"] if opportunities else record["desk"],
        "opportunity_stress": opportunities["stress"] if opportunities else record["stress"],
        "eligible_for_selection": reason is None,
        "selection_exclusion": reason,
    }


def comparator_specs(records: dict[Spec, Json]) -> dict[str, Spec]:
    """Find development leaders in selected subsets of the same search for comparison."""
    eligible = [spec for spec, row in records.items() if row["eligible_for_selection"]]
    candidates = {
        "unfiltered": [spec for spec in eligible if spec.gate == "all"],
        "weekend_only": [spec for spec in eligible if spec.window == WEEKEND],
        "through_release": [
            spec
            for spec in eligible
            if spec.window.exit_day == "tra" and spec.window.exit_et > RELEASE
        ],
        "dv01_neutral_curve": [spec for spec in eligible if "_minus_" in spec.structure],
    }
    return {
        label: min(specs, key=lambda s: (-records[s]["desk"]["sharpe_annual"], s.label()))
        for label, specs in candidates.items()
        if specs
    }


def develop(research: Research, events: list[Event]) -> tuple[Json, Json, Spec, list[Json]]:
    """Run all development trials and freeze one exploratory rule before validation."""
    registered, exploratory = trial_specs()
    assert len(registered) == 30
    assert len(set(registered + exploratory)) == len(registered + exploratory)
    records: dict[Spec, Json] = {}
    outcomes: dict[Spec, list[Observation]] = {}
    for group, specs in (("registered", registered), ("exploratory", exploratory)):
        for spec in specs:
            outcomes[spec] = research.evaluate(spec, events)
            records[spec] = trial_record(spec, group, outcomes[spec])

    winner_record = select_exploratory([records[spec] for spec in exploratory])
    winner = next(spec for spec in exploratory if records[spec] is winner_record)
    neighbors = neighbor_specs(winner)
    for spec in neighbors.values():
        if spec not in records:
            outcomes[spec] = research.evaluate(spec, events)
            records[spec] = trial_record(spec, "diagnostic", outcomes[spec])
    all_trials = list(records.values())
    registered_trials = [records[spec] for spec in registered]
    for row, p in zip(
        registered_trials, holm([r["desk"]["p"] for r in registered_trials]), strict=True
    ):
        row["holm_p"] = p
    for row, p in zip(
        registered_trials, holm([r["stress"]["p"] for r in registered_trials]), strict=True
    ):
        row["holm_p_stress"] = p
    for row, p in zip(all_trials, holm([r["desk"]["p"] for r in all_trials]), strict=True):
        row["holm_p_all_strategy_trials"] = p

    trial_sr = [r["opportunity_desk"]["sharpe_per_event"] for r in all_trials]
    registered_sr = [r["opportunity_desk"]["sharpe_per_event"] for r in registered_trials]
    lead = max(
        (
            spec
            for spec in registered
            if records[spec]["opportunity_desk"]["sharpe_annual"] is not None
        ),
        key=lambda spec: records[spec]["opportunity_desk"]["sharpe_annual"],
    )
    family = {
        "n_cells": len(registered),
        "n_holm_p_le_0_05": sum(row["holm_p"] <= 0.05 for row in registered_trials),
        "h1_holm_p": records[H1]["holm_p"],
        "cells": registered_trials,
        "highest_opportunity_sharpe_id": lead.label(),
        "highest_opportunity_sharpe_dsr_family": deflated_sharpe(
            stream(outcomes[lead], "desk"), registered_sr
        ),
        "highest_opportunity_sharpe_dsr_full_study": deflated_sharpe(
            stream(outcomes[lead], "desk"), trial_sr
        ),
    }

    parent = replace(winner, gate="all")
    comparators = comparator_specs(records)
    if parent in records:
        comparators["unconditioned_parent"] = parent
    comparators.update(neighbors)
    exploration = {
        "n_variants_searched": len(exploratory),
        "n_eligible_for_selection": sum(
            records[spec]["eligible_for_selection"] for spec in exploratory
        ),
        "n_post_selection_diagnostics": sum(row["group"] == "diagnostic" for row in all_trials),
        "selection_rule": "Maximize development desk-net annualized Sharpe over calendar events; "
        "break ties by sorted specification ID.",
        "minimum_priced_development_trades": MIN_SEARCH_TRADES,
        "minimum_development_opportunity_coverage": MIN_SEARCH_COVERAGE,
        "specification": specification(winner),
        "development": summarize(winner, outcomes[winner], detailed=True),
        "winner_development_holm_p_full_study": winner_record["holm_p_all_strategy_trials"],
        "winner_development_dsr_full_study": deflated_sharpe(
            stream(outcomes[winner], "desk"), trial_sr
        ),
        "unconditioned_parent_id": parent.label() if parent in records else None,
        "clock_diagnostic_ids": {label: spec.label() for label, spec in neighbors.items()},
        "development_comparators": {
            label: {
                "specification": specification(spec),
                **summarize(spec, outcomes[spec], exact_sensitivity=True),
            }
            for label, spec in comparators.items()
        },
        "trial_ids": [spec.label() for spec in exploratory],
    }
    return family, exploration, winner, all_trials


def kill_verdict(h1: dict[str, Json]) -> Json:
    """Apply only the registered desk-cost gates in their declared sequence."""
    dev, val = h1["development"]["desk"], h1["validation"]["desk"]
    if dev["mean_bp"] is None or dev["t"] is None:
        first = "unassessable"
    else:
        first = "stop" if dev["mean_bp"] <= 0.0 or dev["t"] < 1.5 else "pass"
    second = (
        "unassessable" if val["mean_bp"] is None else ("stop" if val["mean_bp"] <= 0.0 else "pass")
    )
    return {
        "development_gate_1": first,
        "validation_gate_2_standalone": second,
        "validation_gate_2_sequential": second if first == "pass" else "not_reached",
        "holdout_gate_3": "deferred_to_owner_no_bars"
        if first == second == "pass"
        else "not_reached",
        "decision": (
            "reject" if first == "stop" or (first == "pass" and second == "stop") else "watch"
        ),
    }


def data_checks(
    manifest: Json,
    audit: Json,
    markets: dict[str, Market],
    events: dict[str, list[Event]],
    cutoff: date,
) -> tuple[Json, set[date], date]:
    """Summarize known extract caveats and return the pre-cutoff quality flags."""
    quality = pd.read_csv(ref1.study_dir() / "quality.csv", parse_dates=["date_from", "date_to"])
    condition = pd.read_parquet(
        ref1.study_dir() / "dataset_condition.parquet", columns=["date", "condition"]
    )
    condition = condition.loc[condition["date"].lt(cutoff.isoformat())]
    degraded = set(
        pd.to_datetime(condition.loc[condition["condition"].ne("available"), "date"]).dt.date
    )
    mdp2 = quality.loc[quality["reason"].str.startswith("MDP 2 era"), "date_to"].item().date()
    return (
        {
            **audit,
            "extract_label": manifest["study"],
            "ambiguous_or_duplicate_selected_bars": 0,
            "bar_rows_verified_against_manifest": manifest["counts"],
            "included_utc_dates_by_vendor_condition": condition["condition"]
            .value_counts()
            .to_dict(),
            "quality_rules_overlapping_period": quality.loc[
                quality["date_from"].lt(cutoff.isoformat()) & quality["root"].isin([*ROOTS, "*"]),
                ["date_from", "date_to", "root", "action", "reason"],
            ]
            .astype({"date_from": str, "date_to": str})
            .to_dict("records"),
            "mdp2_flag_through": mdp2.isoformat(),
            "roll_rows": {root: len(market.rolls) for root, market in markets.items()},
            "event_different_realized_eom_vs_schedule": [
                event.pre_tra.isoformat()
                for window in events.values()
                for event in window
                if event.month_end != event.scheduled_month_end
            ],
            "synthetic_boundary_and_causality_checks": "pass",
        },
        degraded,
        mdp2,
    )


def untouched_after_quality_flags(rows: list[Observation], degraded: set[date], mdp2: date) -> Json:
    """Show H1 on the unchanged rule after removing flagged endpoint observations."""
    flagged = [row for row in rows if row.entry in degraded or row.exit in degraded]
    modern = [row for row in rows if row.entry > mdp2 and row not in flagged]
    return {
        "degraded_mark_utc_dates_pre_tra": [row.event.pre_tra.isoformat() for row in flagged],
        "post_mdp2_and_no_degraded_endpoint": summarize(H1, modern),
    }


def synthetic_checks() -> None:
    """Exercise deadline equality, pinned-contract rolls, DST, and causal gate histories."""
    day, next_day = date(2021, 3, 11), date(2021, 3, 12)
    clock = utc_clock(day, "15:00")
    tape = Tape(
        pd.date_range(clock - 2 * MINUTE, periods=3, freq="min"),
        np.array([98.0, 99.0, 101.0]),
        np.array([98.0, 100.0, 999.0]),
    )
    assert tape.mark(clock, close=True) == (100.0, 1)
    assert tape.mark(clock, close=False) == (101.0, 0)
    assert tape.mark(clock + MINUTE, close=False) is None
    assert tape.mark(clock - 2 * MINUTE, close=True) is None
    assert utc_clock(date(2021, 3, 15), "15:00") - utc_clock(next_day, "15:00") == pd.Timedelta(
        hours=71
    )

    front, second = (1, "ZBM1"), (2, "ZBU1")
    rolls = {day: (front, second), next_day: (second, None)}
    assert first_notice(pd.Timestamp("2021-06-21")) == date(2021, 5, 28)
    terms = {c: [Terms(day, next_day, date(2021, 5, 28), 0.03125)] for c in (front, second)}
    exit_clock = utc_clock(next_day, "15:00")
    exit_tape = Tape(
        pd.DatetimeIndex([exit_clock - MINUTE, exit_clock]),
        np.array([100.0, 800.0]),
        np.array([101.0, 900.0]),
    )
    market = Market("ZB", rolls, terms, {(day, front): tape, (next_day, front): exit_tape})
    tied = market.leg(day, next_day, SETTLE)
    assert isinstance(tied, Leg)
    assert tied.contract == front[1]
    assert math.isclose(tied.gross_bp, 100 / DURATION["ZB"])
    assert math.isclose(
        tied.stress_bp, (0.03125 + FEE_USD / POINT_USD["ZB"]) * 100 / DURATION["ZB"]
    )
    replacement_only = Market(
        "ZB", rolls, terms, {(day, front): tape, (next_day, second): exit_tape}
    )
    assert replacement_only.leg(day, next_day, SETTLE) == "pinned_contract_unavailable_on_exit"
    noticed = {**terms, front: [Terms(day, next_day, next_day, 0.03125)]}
    switched = Market("ZB", rolls, noticed, {(day, second): tape, (next_day, second): exit_tape})
    second_trade = switched.leg(day, next_day, SETTLE)
    assert isinstance(second_trade, Leg)
    assert second_trade.second_on_notice

    idx = pd.date_range("2010-01-01", periods=16, tz="UTC")
    debt = pd.DataFrame(
        {"public_update": [np.nan, 1.0, *([np.nan] * 6), 0.0, *([np.nan] * 7)]}, index=idx
    )
    assert_causal(debt_state, debt)
    assert debt_state(debt).iloc[[1, 2, 8, 9]].tolist() == [0.0, 1.0, 1.0, 0.0]
    assert holm([0.01, None, 0.03]) == [0.03, 1.0, 0.06]


def write_trials(trials: list[Json]) -> None:
    """Log every strategy trial, including empty and excluded cells, in the scoped directory."""
    columns = (
        "signal",
        "window",
        "group",
        "id",
        "n_calendar_events",
        "n_test_events",
        "n_trades",
        "n_unpriced",
        "desk_mean_bp",
        "desk_mean_usd",
        "desk_t",
        "desk_one_sided_p",
        "stress_mean_bp",
        "stress_mean_usd",
        "stress_t",
        "opportunity_desk_sharpe_annual",
        "opportunity_stress_sharpe_annual",
        "holm_p_registered",
        "holm_p_all_strategy_trials",
        "eligible_for_exploratory_selection",
        "selection_exclusion",
    )
    with (OUT / "trials.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in trials:
            desk, stress = row["desk"], row["stress"]
            writer.writerow(
                {
                    "signal": "REF-1",
                    "window": "development",
                    "group": row["group"],
                    "id": row["specification"]["id"],
                    "n_calendar_events": row["n_calendar_events"],
                    "n_test_events": row["n_events"],
                    "n_trades": row["n_trades"],
                    "n_unpriced": len(row["unpriced"]),
                    "desk_mean_bp": desk["mean_bp"],
                    "desk_mean_usd": desk["mean_usd"],
                    "desk_t": desk["t"],
                    "desk_one_sided_p": desk["p"],
                    "stress_mean_bp": stress["mean_bp"],
                    "stress_mean_usd": stress["mean_usd"],
                    "stress_t": stress["t"],
                    "opportunity_desk_sharpe_annual": row["opportunity_desk"]["sharpe_annual"],
                    "opportunity_stress_sharpe_annual": row["opportunity_stress"]["sharpe_annual"],
                    "holm_p_registered": row.get("holm_p"),
                    "holm_p_all_strategy_trials": row["holm_p_all_strategy_trials"],
                    "eligible_for_exploratory_selection": row["eligible_for_selection"],
                    "selection_exclusion": row["selection_exclusion"],
                }
            )


def run() -> tuple[Json, list[Json]]:
    """Run REF-1 from the authorized extract, freezing development before validation P&L."""
    synthetic_checks()
    config = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["ref1"]
    spans = {name: config[name] for name in ("development", "validation", "holdout")}
    cutoff = date.fromisoformat(spans["holdout"][0])
    manifest = ref1.manifest()
    if manifest["span"] != [spans["development"][0], cutoff.isoformat()]:
        msg = "Expected the holdout-trimmed REF-1 extract"
        raise ValueError(msg)
    releases = pd.read_csv(
        CONFIG_DIR / "calendars/treasury_refunding.csv",
        parse_dates=["estimates_date", "statement_date"],
    ).sort_values("estimates_date")
    if releases["estimates_date"].duplicated().any():
        msg = "Duplicate TRA dates"
        raise ValueError(msg)

    zn = read_bars("ZN", manifest, cutoff)
    calendar, audit = make_calendar(zn, ref1.sessions(), cutoff)
    events, controls, holdout_expected = make_events(releases, calendar, spans)
    days = {
        day
        for sample in (events, controls)
        for rows in sample.values()
        for event in rows
        for day in (event.previous, event.pre_tra, event.tra)
    }
    extract = ref1.study_dir()
    rolls = pd.read_parquet(extract / "rolls.parquet")
    definitions = pd.read_parquet(
        extract / "instruments.parquet", filters=[("root", "in", list(ROOTS))]
    )
    terms = index_terms(definitions)
    markets = {"ZN": load_market("ZN", zn, rolls, terms, days)}
    del zn, definitions
    for root in ROOTS:
        if root != "ZN":
            markets[root] = load_market(root, read_bars(root, manifest, cutoff), rolls, terms, days)
    research = Research(markets, read_desk_costs())
    data, degraded, mdp2 = data_checks(manifest, audit, markets, events, cutoff)
    data["tra_dates_without_regular_15_et_session"] = [
        ev.tra.isoformat() for rows in events.values() for ev in rows if ev.tra not in calendar.days
    ]
    data["tra_clock_values_in_calendar"] = (
        releases.loc[
            releases["estimates_date"].between(spans["development"][0], spans["validation"][1]),
            "estimates_time_et",
        ]
        .value_counts()
        .to_dict()
    )

    family, explore, winner, trials = develop(research, events["development"])
    # The specification is frozen above. Validation is scored only for H1 and that rule.
    explore["validation"] = summarize(
        winner, research.evaluate(winner, events["validation"]), detailed=True
    )
    h1, placebo, month_end = {}, {}, {}
    for window in ("development", "validation"):
        rows = research.evaluate(H1, events[window])
        controls_rows = research.evaluate(H1, controls[window])
        h1[window] = summarize(H1, rows, detailed=True)
        h1[window]["quality_sensitivity"] = untouched_after_quality_flags(rows, degraded, mdp2)
        placebo[window], month_end[window] = controls_and_split(rows, controls_rows)
        first_date, last_date = map(date.fromisoformat, spans[window])
        years = ((last_date - first_date).days + 1) / 365.25
        h1[window]["observed_pnl_rate"] = full_year_pnl(h1[window], years)
        explore[window]["observed_pnl_rate"] = full_year_pnl(explore[window], years)

    pre_holdout_windows = ("development", "validation")
    holdout = {
        "n_calendar_events": holdout_expected,
        "n_events_measured": 0,
        "status": "absent_from_extract",
    }
    out = {
        "signal": "REF-1",
        "decision_order_dv01_usd": DV01_USD,
        "tra_date_windows_inclusive": spans,
        "n_variants_evaluated": len(trials),
        "trial_counts": dict(Counter(row["group"] for row in trials)),
        "statistical_conventions": {
            "event_label": "TRA estimates date assigns the sample. Tail dates identify pre-TRA D.",
            "marks": "Registered 15:00 marks use the final same-day minute strictly before 15:00. "
            "Timed entries use the exact open.",
            "contract": "Choose the entry-session front. Use its second if the front reaches "
            "first notice on or before the scheduled exit. Hold the chosen contract throughout.",
            "normalization": "USD P&L sums the legs. Yield-equivalent bp uses gross absolute DV01.",
            "stress": "One dated outright tick plus USD 2.50 per contract per round trip.",
            "opportunities": "Count policy flats as zero. Unpriceable trades are missing. "
            "Registered tests use priced trades in the named subset.",
            "annual_sharpe": "sqrt(4) times Sharpe across the quarterly calendar opportunities.",
            "bootstrap_resamples": N_BOOT,
            "bootstrap_seed": BOOT_SEED,
            "bootstrap": "Resample whole events or paired release-month contrasts.",
            "multiplicity": "One-sided Holm for strategy cells. Two-sided Holm for three contrasts "
            "in each window. Distinct post-selection clock diagnostics count as trials.",
        },
        "H1": {"specification": specification(H1), **h1, "holdout": holdout},
        "kill_criteria": kill_verdict(h1),
        "placebo": placebo,
        "month_end_split": month_end,
        "family": family,
        "exploratory": explore,
        "data_audit": data,
    }
    assert all(
        len(h1[w]["events"]) == len(explore[w]["events"]) == len(events[w])
        for w in pre_holdout_windows
    )
    return out, trials


def main() -> None:
    """Write the reproducible audit outputs beside this script."""
    output, trials = run()
    (OUT / "results.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    write_trials(trials)


if __name__ == "__main__":
    main()
