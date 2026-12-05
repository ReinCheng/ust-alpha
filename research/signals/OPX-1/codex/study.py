"""Run the registered OPX-1 development and validation study on its frozen extract.

Run with `uv run --locked python research/signals/OPX-1/codex/study.py`.
The public outputs contain only derived results and no strike levels or order cost parameters.
"""

import argparse
import hashlib
import json
import math
import tomllib
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from itertools import chain
from pathlib import Path
from typing import TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import binomtest, norm
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.sandwich_covariance import S_hac_simple

from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import opx1
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
CHICAGO = ZoneInfo("America/Chicago")
OPENING = 10 * 60
CLOSE = 15 * 60
BAND_MIN_POINTS = 1 / 32
BAND_MAX_POINTS = 3 / 8
DECISION_RADIUS_POINTS = 1.0
SETTLE_RADIUS_POINTS = 1.5
DURATION = {"ZN": 6.3, "ZF": 4.1}
DV01_USD = 1000 * DECISION_K
PRICE_COLS = ["open", "high", "low", "close"]
GROUPS = ("standard", "Friday", "Monday-Thursday")
RUN_ID = "codex-r1-20261205"
REGULAR_WITHOUT_SETTLEMENT = date(2020, 6, 30)
H1 = "OPX-1/H1/base"
BENCH_B = "OPX-1/B/small-oi-strike"
BENCH_C = "OPX-1/C/non-expiry-days"
SECONDARIES = (
    "OPX-1/S1/entry1200",
    "OPX-1/S2/oi-size",
    "OPX-1/S3/events-in",
    "OPX-1/S4/standard-only",
    "OPX-1/S5/zf",
    "OPX-1/S6/oi-change",
)

type Contract = tuple[int, str]
type DayContract = tuple[date, int, str]
type DayOI = Mapping[tuple[date, date], pd.DataFrame]
type Strikes = dict[float, int]
type Floats = npt.NDArray[np.float64]
type Ints = npt.NDArray[np.int64]


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """An inclusive window by source expiry date."""

    start: date
    end: date

    @property
    def years(self) -> range:
        """Calendar years in the evaluation window."""
        return range(self.start.year, self.end.year + 1)

    def contains(self, day: date) -> bool:
        """Test whether a date belongs to this window."""
        return self.start <= day <= self.end


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionSeries:
    """The definition of a series, including the dated futures contract."""

    root: str
    name: str
    group: str
    contract: Contract
    early: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Expiry:
    """All definitions on one exchange expiry date."""

    day: date
    definitions: tuple[OptionSeries, ...]

    @property
    def names(self) -> tuple[str, ...]:
        """Distinct option series codes."""
        return tuple(sorted({item.name for item in self.definitions}))

    @property
    def group(self) -> str:
        """A pooled mixed day is attributed to its standard series, if present."""
        return next(group for group in GROUPS if any(x.group == group for x in self.definitions))


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """CME session dates, calendar flags and the registered month-end window."""

    sessions: tuple[date, ...]
    session_ends: dict[date, int]
    early_control_sessions: frozenset[date]
    bls: frozenset[date]
    statements: frozenset[date]
    minutes: frozenset[date]
    auctions: frozenset[date]
    eom: frozenset[date]


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    """Volume front and second on a given session."""

    front: Contract
    second: Contract | None
    rolled: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TickLife:
    """Dated instrument definition with its tick increment in points."""

    start: date
    end: date
    tick_points: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One exact contract and CME session, keyed by New York bar-start minute."""

    minutes: Ints
    opens: Floats
    closes: Floats

    def first(self, start: int, end: int) -> int | None:
        """Index of the first bar starting in [start, end), or no fill."""
        i = int(np.searchsorted(self.minutes, start))
        return i if i < len(self.minutes) and self.minutes[i] < end else None

    def last(self, start: int, end: int) -> int | None:
        """Index of the last bar starting in [start, end), or no mark."""
        i = int(np.searchsorted(self.minutes, end)) - 1
        return i if i >= 0 and self.minutes[i] >= start else None


type BarBook = dict[DayContract, Bars]


@dataclass(frozen=True, slots=True, kw_only=True)
class PanelCheck:
    """Overlap of exact-contract bars and auxiliary front/second-derived inputs."""

    compared_bars: int
    reference_bars: int
    unmatched_reference_bars: int
    regular_eom_sessions: tuple[date, ...]
    eom_marks: frozenset[DayContract]
    mean_volume20: dict[date, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Family:
    """Inputs for a single product with no stitched contract prices."""

    root: str
    expiries: tuple[Expiry, ...]
    futures_sessions: tuple[date, ...]
    change_sessions: tuple[date, ...]
    rolls: dict[date, Roll]
    oi: DayOI
    bars: BarBook
    tick_lives: dict[Contract, tuple[TickLife, ...]]
    desk_round_trip_bp: float
    panel: PanelCheck


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """The variants that need their own replay of inputs at the decision."""

    decision_minute: int = OPENING
    include_events: bool = False
    standard_only: bool = False
    oi_change: bool = False
    benchmark_and_diagnostics: bool = False


BASE_RULE = Variant(benchmark_and_diagnostics=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class PriorOI:
    """Known open interest in contracts and previous settlement in points."""

    contract: Contract
    strikes: Strikes
    revised: Strikes
    settle_points: float | None
    source_rows: pd.DataFrame
    split_underlying: bool
    n_known_series: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Pick:
    """A strike selection and signed unit exposure determined at the cutoff."""

    strike_points: float | None
    distance_points: float | None
    side: int
    reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """Registered entry open and exit close, in futures points."""

    entry_points: float
    exit_points: float
    entry_minute: int
    exit_minute: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Trade outcomes in yield bp per USD 3k of reference DV01."""

    gross_bp: float
    net_bp: float
    stress_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One same-contract fill pair and its signal, with price distance in points."""

    expiry: Expiry
    day: date
    contract: Contract
    pick: Pick
    distance_change_points: float
    pnl: Pnl


@dataclass(frozen=True, slots=True, kw_only=True)
class DayResult:
    """Complete disposition of one expiry, including calendar and data exclusions."""

    expiry: Expiry
    eligible: bool = False
    reasons: tuple[str, ...] = ()
    previous: date | None = None
    contract: Contract | None = None
    pick: Pick | None = None
    trade: Trade | None = None
    small_pick: Pick | None = None
    small_trade: Trade | None = None
    decision_bar: int | None = None
    fill: Fill | None = None
    known_series: int = 0
    late_oi_rows: int = 0
    split_underlying: bool = False
    revised_oi: bool = False
    revised_strike: bool = False
    truncated: bool = False
    near_oi: int = 0
    share: float | None = None
    dominance: str = "undefined"
    small_zero_oi: bool = False


def at_minute(day: date, minute: int) -> pd.Timestamp:
    """Return a UTC timestamp at the specified New York clock minute."""
    local = datetime.combine(day, time(*divmod(minute, 60)), tzinfo=NY)
    return pd.Timestamp(local.astimezone(UTC))


def date_column(frame: pd.DataFrame, column: str) -> pd.Series[date]:
    """Normalize a calendar date column without treating it as an instant."""
    return pd.to_datetime(frame[column]).dt.date


def date_set(frame: pd.DataFrame, column: str = "date") -> frozenset[date]:
    """Return the distinct dates in a calendar column."""
    return frozenset(date_column(frame, column))


def check_cutoff(
    frame: pd.DataFrame, cutoff: date, *, dates: Sequence[str], times: Sequence[str]
) -> None:
    """Reject inputs with date or receipt keys at or beyond the masked boundary."""
    stop = pd.Timestamp(cutoff, tz="UTC")
    for col in dates:
        assert not date_column(frame, col).ge(cutoff).any(), (col, "date reaches holdout")
    for col in times:
        assert not pd.to_datetime(frame[col], utc=True).ge(stop).any(), (
            col,
            "timestamp reaches holdout",
        )


def load_windows(manifest: Mapping[str, object]) -> tuple[dict[str, Window], date]:
    """Verify that the frozen extract and pre-registration point to the same windows."""
    config = tomllib.loads((HERE.parents[3] / "configs" / "holdouts.toml").read_text())["opx1"]
    assert manifest["study"] == "OPX-1"
    assert manifest["windows"] == config
    cutoff = date.fromisoformat(config["holdout"][0])
    assert manifest["span"] == ["2010-06-07", cutoff.isoformat()]
    windows = {
        name: Window(
            start=date.fromisoformat(config[name][0]), end=date.fromisoformat(config[name][1])
        )
        for name in ("development", "validation")
    }
    assert (
        windows["development"].end
        < windows["validation"].start
        <= windows["validation"].end
        < cutoff
    )
    return windows, cutoff


def load_calendar(cutoff: date) -> Calendar:
    """Read the extract calendars and construct E-3 through E from CME sessions."""
    sessions, bls, events, fomc, auctions = (
        opx1.sessions(),
        opx1.bls_0830(),
        opx1.fomc_events(),
        opx1.fomc_dates(),
        opx1.auctions(),
    )
    for frame, date_col in (
        (sessions, "session_date"),
        (bls, "date"),
        (events, "date"),
        (fomc, "date"),
        (auctions, "auction_date"),
    ):
        check_cutoff(frame, cutoff, dates=(date_col,), times=())
    dates = date_column(sessions, "session_date")
    assert dates.is_unique
    schedule = sessions.loc[pd.to_datetime(dates).dt.day_of_week.lt(5)].assign(day=dates)
    last = schedule["last_bar_ny"].dt.hour * 60 + schedule["last_bar_ny"].dt.minute
    session_ends = dict(zip(schedule["day"], last, strict=True))
    monthly = schedule.sort_values("day").groupby(pd.to_datetime(dates).dt.to_period("M"))
    # Non-expiry sessions have no option definition. Infer scheduled early closes from the
    # session summary and keep the registered June 2020 regular session with an archive gap.
    early = frozenset(
        d
        for d, minute in session_ends.items()
        if minute < 14 * 60 and d != REGULAR_WITHOUT_SETTLEMENT
    )
    return Calendar(
        sessions=tuple(sorted(session_ends)),
        session_ends=session_ends,
        early_control_sessions=early,
        bls=date_set(bls),
        statements=date_set(events),
        minutes=date_set(fomc.loc[fomc["kind"].eq("minutes")]),
        auctions=date_set(
            auctions.loc[auctions["closing_time_comp"].eq("01:00 PM")], "auction_date"
        ),
        eom=date_set(monthly.tail(4), "session_date"),
    )


def series_group(root: str, family: str) -> str:
    """Group by the option root, retaining holiday shifts within their series family."""
    if root == f"O{family}":
        return "standard"
    if root in {f"{family}{n}" for n in (1, 2, 4)}:
        return "Friday"
    allowed = ("VY", "GY", "WY", "HY") if family == "ZN" else ("VF", "GF", "WF", "HF")
    assert root[:-1] in allowed, (root, family)
    assert root[-1] in "12345", (root, family)
    return "Monday-Thursday"


def parse_expiries(frame: pd.DataFrame, family: str) -> tuple[Expiry, ...]:
    """Preserve every expiry date and every definition of its listed series."""
    view = frame.loc[frame["family"].eq(family)].assign(
        day=date_column(frame, "expiry_date"),
        early=frame["expiry_at"]
        .dt.tz_convert(CHICAGO)
        .dt.strftime("%H:%M")
        .isin(("12:00", "12:15")),
    )
    return tuple(
        Expiry(
            day=cast(date, day),
            definitions=tuple(
                OptionSeries(
                    root=root,
                    name=series,
                    group=series_group(root, family),
                    contract=(iid, symbol),
                    early=early,
                )
                for root, series, iid, symbol, early in cast(
                    Sequence[tuple[str, str, int, str, bool]],
                    list(
                        group[
                            ["option_root", "series", "underlying_id", "underlying", "early"]
                        ].itertuples(index=False, name=None)
                    ),
                )
            ),
        )
        for day, group in view.groupby("day", sort=True)
    )


def load_ticks(cutoff: date) -> dict[Contract, tuple[TickLife, ...]]:
    """Index reference tick sizes by instrument ID, raw symbol and date range."""
    definitions = opx1.instruments()
    ticks = definitions.loc[
        definitions["security_type"].eq("FUT") & definitions["root"].isin(DURATION),
        ["instrument_id", "raw_symbol", "first_seen", "last_seen", "min_price_increment"],
    ]
    del definitions
    ticks = ticks.loc[ticks["min_price_increment"].gt(0)].assign(
        first_seen=date_column(ticks, "first_seen"), last_seen=date_column(ticks, "last_seen")
    )
    ticks = ticks.loc[ticks["first_seen"].lt(cutoff)]
    lifespan = ["first_seen", "last_seen", "min_price_increment"]
    return {
        cast(Contract, key): tuple(
            TickLife(start=start, end=end, tick_points=increment)
            for start, end, increment in cast(
                Sequence[tuple[date, date, float]],
                list(group[lifespan].itertuples(index=False, name=None)),
            )
        )
        for key, group in ticks.groupby(["instrument_id", "raw_symbol"], sort=False)
    }


def tick_on(family: Family, contract: Contract, day: date) -> float:
    """Resolve the exchange tick in points for this exact contract and date."""
    ticks = {
        life.tick_points
        for life in family.tick_lives.get(contract, ())
        if life.start <= day <= life.end
    }
    assert len(ticks) == 1, (family.root, day, contract, "missing or ambiguous dated tick")
    return ticks.pop()


def parse_rolls(frame: pd.DataFrame, root: str) -> dict[date, Roll]:
    """Read the front and second contracts by paired IDs and symbols."""
    view = frame.loc[frame["root"].eq(root)].assign(day=date_column(frame, "session_date"))
    assert view["day"].is_unique
    keys = ["day", "front_id", "front_symbol", "second_id", "second_symbol", "rolled"]
    rows = cast(
        Sequence[tuple[date, int, str, float, str, bool]],
        list(view[keys].itertuples(index=False, name=None)),
    )
    return {
        day: Roll(
            front=(front_id, front),
            second=(int(second_id), second) if pd.notna(second_id) else None,
            rolled=rolled,
        )
        for day, front_id, front, second_id, second, rolled in rows
    }


def with_bar_clock(frame: pd.DataFrame) -> pd.DataFrame:
    """Interpret the extract's bar-start stamps as UTC and attach the New York clock."""
    utc = pd.to_datetime(frame["ts"], utc=True)
    assert utc.eq(utc.dt.floor("min")).all()
    local = utc.dt.tz_convert(NY)
    return frame.assign(
        ts=utc,
        day=date_column(frame, "session_date"),
        minute=local.dt.hour.astype(int) * 60 + local.dt.minute.astype(int),
    )


def make_bar_book(frame: pd.DataFrame) -> BarBook:
    """Index same-session bars by the full dated instrument key."""
    assert frame["minute"].between(9 * 60, 15 * 60 + 30).all()
    assert frame["ts"].dt.tz_convert(NY).dt.date.eq(frame["day"]).all()
    group_keys = ["day", "underlying_id", "underlying"]
    assert not frame.duplicated([*group_keys, "minute"]).any()
    prices = frame[PRICE_COLS].to_numpy(dtype=np.float64)
    assert np.isfinite(prices).all()
    assert (prices > 0).all()
    ordered = frame.sort_values([*group_keys, "minute"])
    return {
        cast(DayContract, key): Bars(
            minutes=g["minute"].to_numpy(dtype=np.int64),
            opens=g["open"].to_numpy(dtype=np.float64),
            closes=g["close"].to_numpy(dtype=np.float64),
        )
        for key, g in ordered.groupby(group_keys, sort=False)
    }


def compare_front_panel(
    root: str, underlying: pd.DataFrame, calendar: Calendar, cutoff: date
) -> PanelCheck:
    """Compare overlapping OHLCV bars and derive trailing volume by full CME session."""
    raw = opx1.bars_1m(root)
    check_cutoff(raw, cutoff, dates=("session_date",), times=("ts",))
    panel = with_bar_clock(raw).rename(
        columns={"instrument_id": "underlying_id", "symbol": "underlying"}
    )
    del raw
    front = panel.loc[panel["is_front"]]
    vols = front.groupby("day", sort=True)["volume"].sum().reindex(calendar.sessions)
    window_volume = vols.rolling(20, min_periods=20).mean().dropna()
    own_date = panel["ts"].dt.tz_convert(NY).dt.date.eq(panel["day"])
    today = panel.loc[own_date & panel["minute"].between(9 * 60, 15 * 60 + 30)]
    keys = ["day", "underlying_id", "underlying", "ts"]
    values = [*PRICE_COLS, "volume"]
    keys_and_values = [*keys, *values]
    reference = today[keys_and_values].merge(
        underlying[keys].drop(columns="ts").drop_duplicates(), on=keys[:-1], validate="many_to_one"
    )
    matched = underlying[keys_and_values].merge(
        reference, on=keys, suffixes=("_underlying", "_reference"), validate="one_to_one"
    )
    for col in values:
        assert matched[f"{col}_underlying"].eq(matched[f"{col}_reference"]).all(), (root, col)
    days = (
        panel.loc[own_date & panel["is_front"] & panel["day"].isin(calendar.sessions)]
        .groupby("day")["minute"]
        .agg(["size", "max"])
    )
    regular_eom = tuple(days.index[days["size"].gt(300) & days["max"].ge(13 * 60)])
    marks = today.loc[today["minute"].between(CLOSE - 60, CLOSE - 1), keys[:-1]].drop_duplicates()
    return PanelCheck(
        compared_bars=len(matched),
        reference_bars=len(reference),
        unmatched_reference_bars=len(reference) - len(matched),
        regular_eom_sessions=regular_eom,
        eom_marks=cast(frozenset[DayContract], frozenset(marks.itertuples(index=False, name=None))),
        mean_volume20=cast(dict[date, float], window_volume.to_dict()),
    )


def group_oi(frame: pd.DataFrame) -> DayOI:
    """Index OI by the two distinct date keys, keeping revisions separate."""
    keys = ["expiry_date", "trade_date"]
    return cast(DayOI, dict(iter(frame.groupby(keys, sort=False))))


def load_family(
    root: str,
    exp: pd.DataFrame,
    rolls: pd.DataFrame,
    ticks: dict[Contract, tuple[TickLife, ...]],
    *,
    calendar: Calendar,
    cutoff: date,
    desk_round_trip_bp: float,
) -> tuple[Family, pd.DataFrame, pd.DataFrame]:
    """Load market inputs and retain the source frames for perturbation checks."""
    oi = opx1.option_oi(root)
    check_cutoff(
        oi,
        cutoff,
        dates=("expiry_date", "trade_date"),
        times=(
            "ts_recv",
            "available_at",
            "last_changed_at",
            "future_settle_at",
            "expiry_at",
            "definition_at",
        ),
    )
    assert oi["trade_date"].lt(oi["expiry_date"]).all()
    oi_keys = [
        "expiry_date",
        "trade_date",
        "option_root",
        "series",
        "underlying_id",
        "underlying",
        "strike_px",
        "side",
    ]
    assert not oi.duplicated(oi_keys).any()
    assert oi["side"].isin(["C", "P"]).all()
    assert oi["available_at"].ge(oi["ts_recv"]).all()
    assert oi["available_at"].ge(oi["definition_at"]).all()
    assert oi["open_interest"].ge(0).all()
    assert oi["open_interest_last"].ge(0).all()
    assert oi["strike_px"].gt(0).all()
    assert oi["last_changed_at"].ge(oi["available_at"]).all()
    flagged = date_set(oi.loc[oi["futures_session"]], "trade_date")
    prior_dates = (flagged & set(calendar.sessions)) | {REGULAR_WITHOUT_SETTLEMENT}
    # S6 counts sessions, including full trading dates with no expiring-series OI rows.
    regular_dates = {d for d in calendar.sessions if d not in calendar.early_control_sessions}
    raw = opx1.underlying_1m(root)
    check_cutoff(raw, cutoff, dates=("session_date",), times=("ts",))
    bars = with_bar_clock(raw)
    del raw
    family = Family(
        root=root,
        expiries=parse_expiries(exp, root),
        futures_sessions=tuple(sorted(prior_dates)),
        change_sessions=tuple(sorted(prior_dates | regular_dates)),
        rolls=parse_rolls(rolls, root),
        oi=group_oi(oi),
        bars=make_bar_book(bars),
        tick_lives=ticks,
        desk_round_trip_bp=desk_round_trip_bp,
        panel=compare_front_panel(root, bars, calendar, cutoff),
    )
    return family, oi, bars


def previous_session(calendar: tuple[date, ...], day: date) -> date | None:
    """Return the preceding registered futures reference date."""
    i = bisect_left(calendar, day)
    return calendar[i - 1] if i else None


def calendar_exclusions(
    expiry: Expiry, family: Family, cal: Calendar, variant: Variant
) -> tuple[str, ...]:
    """Keep all coincident registered calendar exclusion reasons."""
    d = expiry.day
    flags = (
        (not variant.include_events and d in cal.bls, "BLS_0830"),
        (not variant.include_events and d in cal.statements, "FOMC_statement"),
        (any(item.early for item in expiry.definitions), "definition_early_close"),
        (d not in cal.session_ends or d not in family.rolls, "no_CME_session_or_roll_gap"),
    )
    return tuple(reason for applies, reason in flags if applies)


def select_contract(rows: pd.DataFrame, roll: Roll) -> Contract:
    """Choose the contract with most timely rows, breaking a count tie with the front."""
    counts = rows.groupby(["underlying_id", "underlying"], sort=False).size()
    leaders = [(int(i), s) for i, s in counts.index[counts.eq(counts.max())]]
    if len(leaders) == 1:
        return leaders[0]
    assert roll.front in leaders, "ambiguous series underlying and no front-contract tie break"
    return roll.front


def by_strike(frame: pd.DataFrame, col: str) -> Strikes:
    """Sum the known sides only, preserving the distinction between absent keys and zero."""
    return {
        cast(float, strike): int(oi)
        for strike, oi in frame.groupby("strike_px", sort=True)[col].sum().items()
    }


def prior_snapshot(
    expiry: Expiry, rows: pd.DataFrame, roll: Roll, cutoff: pd.Timestamp
) -> PriorOI | str:
    """Select exact-contract, first-received OI known by 10:00 New York."""
    timely = rows.loc[rows["available_at"].le(cutoff)]
    if timely.empty:
        return "no_OI_received_by_1000"
    contracts_by_series: dict[tuple[str, str], set[Contract]] = {}
    for item in expiry.definitions:
        contracts_by_series.setdefault((item.root, item.name), set()).add(item.contract)
    kept = []
    selected = set()
    split_underlying = False
    for key, group in timely.groupby(["option_root", "series"], sort=True):
        allowed = contracts_by_series.get(cast(tuple[str, str], key))
        if allowed is None:  # S4 restricts a pooled expiry to its standard definitions.
            continue
        contract = select_contract(group, roll)
        assert contract in allowed, (expiry.day, key, "underlying absent from series definitions")
        split_underlying |= group[["underlying_id", "underlying"]].drop_duplicates().shape[0] > 1
        iid, symbol = contract
        kept.append(group.loc[group["underlying_id"].eq(iid) & group["underlying"].eq(symbol)])
        selected.add(contract)
    if not selected:
        return "no_OI_for_selected_series"
    if len(selected) != 1:
        return "pooled_series_have_different_underlyings"
    chosen = pd.concat(kept, ignore_index=True)
    settled = (
        chosen.loc[chosen["future_settle_at"].le(cutoff), "future_settle_px"].dropna().unique()
    )
    assert len(settled) <= 1, (expiry.day, "ambiguous prior settlement")
    assert (settled > 0).all(), (expiry.day, "invalid prior settlement")
    last = chosen["open_interest_last"].where(
        chosen["last_changed_at"].le(cutoff),
        chosen["open_interest"],
    )
    return PriorOI(
        contract=selected.pop(),
        strikes=by_strike(chosen, "open_interest"),
        revised=by_strike(chosen.assign(revision_known=last), "revision_known"),
        settle_points=float(settled[0]) if len(settled) else None,
        source_rows=chosen,
        split_underlying=split_underlying,
        n_known_series=len(kept),
    )


def decision_at(bars: Bars, decision_minute: int) -> tuple[int, float] | None:
    """Use the close of the latest completed minute in the registered lookback."""
    i = bars.last(decision_minute - 15, decision_minute)
    return None if i is None else (int(bars.minutes[i]), float(bars.closes[i]))


def fills_at(bars: Bars, decision_minute: int) -> tuple[Fill | None, tuple[str, ...]]:
    """Fill on the first permissible open and last close strictly before 15:00."""
    i = bars.first(decision_minute, decision_minute + 15)
    j = bars.last(CLOSE - 60, CLOSE)
    reasons = tuple(
        reason
        for index, reason in ((i, "missing_entry_bar"), (j, "missing_exit_bar"))
        if index is None
    )
    if i is None or j is None:
        return None, reasons
    assert bars.minutes[i] < bars.minutes[j]
    return Fill(
        entry_points=float(bars.opens[i]),
        exit_points=float(bars.closes[j]),
        entry_minute=int(bars.minutes[i]),
        exit_minute=int(bars.minutes[j]),
    ), ()


def candidate_strikes(strikes: Strikes, decision_points: float, settle_points: float) -> Strikes:
    """Keep observed strikes within both registered point radii, including boundaries."""
    return {
        strike: oi
        for strike, oi in strikes.items()
        if abs(strike - decision_points) <= DECISION_RADIUS_POINTS
        and abs(strike - settle_points) <= SETTLE_RADIUS_POINTS
    }


def signed_pick(
    strike_points: float, decision_points: float, *, positive_score: bool = True
) -> Pick:
    """Get the signed unit position toward a strike if the distance band allows it."""
    distance = decision_points - strike_points
    if not positive_score:
        return Pick(
            strike_points=strike_points,
            distance_points=distance,
            side=0,
            reason="nonpositive_OI_score",
        )
    if not BAND_MIN_POINTS <= abs(distance) <= BAND_MAX_POINTS:
        return Pick(
            strike_points=strike_points,
            distance_points=distance,
            side=0,
            reason="outside_distance_band",
        )
    return Pick(
        strike_points=strike_points,
        distance_points=distance,
        side=-1 if distance > 0 else 1,
        reason=None,
    )


def largest_pick(candidates: Strikes, decision_points: float) -> Pick:
    """Rank by OI score, then by absolute distance, then by strike."""
    if not candidates:
        return Pick(strike_points=None, distance_points=None, side=0, reason="no_candidate_strike")
    strike = min(candidates, key=lambda k: (-candidates[k], abs(decision_points - k), k))
    return signed_pick(strike, decision_points, positive_score=candidates[strike] > 0)


def small_pick(candidates: Strikes, decision_points: float, main: Pick) -> Pick:
    """Find the nearest distinct strike in the bottom OI tercile, keeping boundary ties."""
    if candidates:
        threshold = sorted(candidates.values())[math.ceil(len(candidates) / 3) - 1]
        small = [k for k, oi in candidates.items() if oi <= threshold and k != main.strike_points]
        if small:
            strike = min(small, key=lambda k: (abs(decision_points - k), candidates[k], k))
            return signed_pick(strike, decision_points)
    return Pick(strike_points=None, distance_points=None, side=0, reason="no_small_OI_candidate")


def oi_increase(
    snapshot: PriorOI,
    candidates: Strikes,
    family: Family,
    expiry: Expiry,
    *,
    p: date,
    cutoff: pd.Timestamp,
) -> Strikes:
    """Compute positive OI increases from five futures sessions before p, as known by 10:00."""
    prior_index = bisect_left(family.change_sessions, p)
    if prior_index < 5:
        return {}
    old = family.oi.get((expiry.day, family.change_sessions[prior_index - 5]))
    if old is None:
        return {k: oi for k, oi in candidates.items() if oi > 0}
    series = ["option_root", "series"]
    known = old.loc[old["available_at"].le(cutoff)].merge(
        snapshot.source_rows[series].drop_duplicates(), on=series, validate="many_to_one"
    )
    if known.empty:
        return {k: oi for k, oi in candidates.items() if oi > 0}
    iid, symbol = snapshot.contract
    known = known.loc[known["underlying_id"].eq(iid) & known["underlying"].eq(symbol)]
    levels = by_strike(known, "open_interest")
    return {k: oi - levels[k] for k, oi in candidates.items() if k in levels and oi > levels[k]}


def dominance_status(strikes: Strikes, strike: float | None) -> str:
    """Classify the registered dominant-strike condition from eight observed neighbors."""
    if strike is None:
        return "undefined"
    if strikes[strike] < 50_000:
        return "below_level_threshold"
    lower = sorted((k for k in strikes if k < strike), reverse=True)[:4]
    upper = sorted(k for k in strikes if k > strike)[:4]
    if len(lower) < 4 or len(upper) < 4:
        return "eight_neighbors_unavailable"
    median = float(np.median([strikes[k] for k in (*lower, *upper)]))
    return "dominant" if strikes[strike] >= 2.5 * median else "below_neighbor_multiple"


def trade_at(
    expiry: Expiry, day: date, family: Family, contract: Contract, pick: Pick, *, fill: Fill
) -> Trade | None:
    """Score a same-contract round trip from the registered clocks and frozen costs."""
    if pick.side == 0:
        return None
    assert pick.strike_points is not None
    assert pick.distance_points is not None
    return Trade(
        expiry=expiry,
        day=day,
        contract=contract,
        pick=pick,
        distance_change_points=abs(fill.exit_points - pick.strike_points)
        - abs(pick.distance_points),
        pnl=trade_pnl(
            fill,
            pick.side,
            duration=DURATION[family.root],
            point_usd=spec(family.root).point_usd,
            tick_points=tick_on(family, contract, day),
            desk_round_trip_bp=family.desk_round_trip_bp,
        ),
    )


def trade_pnl(
    fill: Fill,
    side: int,
    *,
    duration: float,
    point_usd: float,
    tick_points: float,
    desk_round_trip_bp: float,
) -> Pnl:
    """Compute yield-bp P&L. Convert the tick stress through entry-price DV01 per contract."""
    dv01_per_contract_usd = fill.entry_points * duration * point_usd / 10_000
    gross_bp = side * 10_000 * (fill.exit_points - fill.entry_points) / fill.entry_points / duration
    stress_bp = (2 * tick_points * point_usd + 2.50) / dv01_per_contract_usd
    return Pnl(
        gross_bp=gross_bp, net_bp=gross_bp - desk_round_trip_bp, stress_bp=gross_bp - stress_bp
    )


def score_expiry(
    setup: DayResult,
    family: Family,
    snapshot: PriorOI,
    bars: Bars,
    *,
    variant: Variant,
    cutoff: pd.Timestamp,
) -> DayResult:
    """Score the fixed 10:00 OI snapshot and the requested same-contract clock."""
    expiry, p = setup.expiry, setup.previous
    assert p is not None
    fill, reasons = fills_at(bars, variant.decision_minute)
    decision = decision_at(bars, variant.decision_minute)
    if decision is None:
        return replace(setup, reasons=("missing_decision_bar", *reasons))
    minute, decision_points = decision
    settle_points = snapshot.settle_points
    assert settle_points is not None
    candidates = candidate_strikes(snapshot.strikes, decision_points, settle_points)
    scores = (
        oi_increase(snapshot, candidates, family, expiry, p=p, cutoff=cutoff)
        if variant.oi_change
        else candidates
    )
    pin = largest_pick(scores, decision_points)
    if variant.oi_change and candidates and not scores:
        pin = replace(pin, reason="no_positive_five_session_OI_increase")
    if fill is None:
        return replace(setup, reasons=reasons, pick=pin, decision_bar=minute)
    primary = replace(
        setup,
        eligible=True,
        reasons=(pin.reason,) if pin.reason else (),
        pick=pin,
        trade=trade_at(expiry, expiry.day, family, snapshot.contract, pin, fill=fill),
        decision_bar=minute,
        fill=fill,
    )
    if not variant.benchmark_and_diagnostics:
        return primary
    small = small_pick(candidates, decision_points, pin)
    revised = largest_pick(
        candidate_strikes(snapshot.revised, decision_points, settle_points), decision_points
    )
    series_oi = sum(snapshot.strikes.values())
    share = (
        snapshot.strikes[pin.strike_points] / series_oi
        if pin.strike_points is not None and series_oi > 0
        else None
    )
    return replace(
        primary,
        small_pick=small,
        small_trade=trade_at(expiry, expiry.day, family, snapshot.contract, small, fill=fill),
        revised_oi=snapshot.revised != snapshot.strikes,
        revised_strike=pin.strike_points != revised.strike_points,
        truncated=abs(decision_points - settle_points)
        > SETTLE_RADIUS_POINTS - DECISION_RADIUS_POINTS,
        near_oi=sum(oi for k, oi in snapshot.strikes.items() if abs(k - decision_points) <= 0.5),
        share=share,
        dominance=dominance_status(snapshot.strikes, pin.strike_points),
        small_zero_oi=small.strike_points is not None and candidates[small.strike_points] == 0,
    )


def run_expiry(expiry: Expiry, family: Family, cal: Calendar, variant: Variant) -> DayResult:
    """Evaluate one date, keeping the first unavailable input and all calendar flags."""
    reasons = calendar_exclusions(expiry, family, cal, variant)
    if reasons:
        return DayResult(expiry=expiry, reasons=reasons)
    p = previous_session(family.futures_sessions, expiry.day)
    rows = family.oi.get((expiry.day, p)) if p is not None else None
    if rows is None or p is None:
        return DayResult(expiry=expiry, previous=p, reasons=("no_previous_session_OI_rows",))
    rows = rows.loc[rows["futures_session"] | rows["trade_date"].eq(REGULAR_WITHOUT_SETTLEMENT)]
    cutoff = at_minute(expiry.day, OPENING)
    late_oi_rows = int(rows["available_at"].gt(cutoff).sum())
    snapshot = prior_snapshot(expiry, rows, family.rolls[expiry.day], cutoff)
    if isinstance(snapshot, str):
        return DayResult(expiry=expiry, previous=p, reasons=(snapshot,), late_oi_rows=late_oi_rows)
    setup = DayResult(
        expiry=expiry,
        previous=p,
        contract=snapshot.contract,
        known_series=snapshot.n_known_series,
        late_oi_rows=late_oi_rows,
        split_underlying=snapshot.split_underlying,
    )
    if snapshot.settle_points is None:
        return replace(setup, reasons=("no_known_previous_settlement",))
    bars = family.bars.get((expiry.day, *snapshot.contract))
    if bars is None:
        return replace(setup, reasons=("no_underlying_bars",))
    return score_expiry(setup, family, snapshot, bars, variant=variant, cutoff=cutoff)


def run_expiries(
    family: Family,
    cal: Calendar,
    variant: Variant,
    window: Window | None = None,
) -> list[DayResult]:
    """Replay expiries in date order, including all flats and unavailable dates."""
    expiries = [x for x in family.expiries if window is None or window.contains(x.day)]
    if variant.standard_only:
        expiries = [
            replace(x, definitions=tuple(d for d in x.definitions if d.group == "standard"))
            for x in expiries
            if x.group == "standard"
        ]
    results = [run_expiry(expiry, family, cal, variant) for expiry in expiries]
    assert len({r.expiry.day for r in results}) == len(results) == len(expiries)
    assert sum(r.trade is not None for r in results) + sum(bool(r.reasons) for r in results) == len(
        expiries
    )
    assert all(
        t is None or (t.day == r.expiry.day and t.contract == r.contract)
        for r in results
        for t in (r.trade, r.small_trade)
    )
    return results


def resize(trade: Trade, weight: float) -> Trade:
    """Apply the registered exposure weight to return and fixed reference cost together."""
    pnl = trade.pnl
    return replace(
        trade,
        pnl=Pnl(
            gross_bp=weight * pnl.gross_bp,
            net_bp=weight * pnl.net_bp,
            stress_bp=weight * pnl.stress_bp,
        ),
    )


def oi_sizing(
    base: Sequence[DayResult], volume20: Mapping[date, float], dev: Window
) -> list[DayResult]:
    """Run the S2 expanding median, allowing earlier 2010 expiries into its history."""
    history: list[float] = []
    outcomes: list[DayResult] = []
    for r in base:
        day = r.expiry.day
        if day > dev.end:
            break
        out = r
        if r.eligible:
            v20 = volume20.get(r.previous) if r.previous is not None else None
            if v20 is None or v20 <= 0.0:
                out = replace(
                    r, eligible=False, trade=None, reasons=("no_previous_20_session_volume",)
                )
            else:
                x = r.near_oi / v20
                median = float(np.median(history)) if len(history) >= 20 else 0.0
                if median <= 0.0:
                    out = replace(
                        r,
                        eligible=False,
                        trade=None,
                        reasons=("no_positive_warmed_up_OI_volume_median",),
                    )
                elif r.trade is not None:
                    out = replace(r, trade=resize(r.trade, float(np.clip(x / median, 0.25, 2.0))))
                history.append(x)
        if dev.contains(day):
            outcomes.append(out)
    return outcomes


def share_terciles(base: Sequence[DayResult]) -> dict[date, str]:
    """Classify each observed OI share using strictly earlier eligible expiry days."""
    history: list[float] = []
    buckets: dict[date, str] = {}
    for r in base:
        if r.eligible and r.share is not None:
            if history:
                first, second = np.quantile(history, [1 / 3, 2 / 3])
                buckets[r.expiry.day] = (
                    "low" if r.share <= first else "middle" if r.share <= second else "high"
                )
            history.append(r.share)
    return buckets


@dataclass(frozen=True, slots=True, kw_only=True)
class Control:
    """A subsequent non-expiry session with its original expiry as the sampling unit."""

    expiry: Expiry
    day: date
    trade: Trade | None = None
    usable: bool = False
    reason: str | None = None


def control_at(original: Trade, d: date, family: Family) -> Control:
    """Evaluate benchmark C against the source strike and unchanged contract."""
    row = Control(expiry=original.expiry, day=d)
    bars = family.bars.get((d, *original.contract))
    if bars is None:
        return replace(row, reason="no_original_underlying_bars")
    decision = decision_at(bars, OPENING)
    fill, reasons = fills_at(bars, OPENING)
    if decision is None or fill is None:
        return replace(
            row, reason="missing_decision_bar" if decision is None else "+".join(reasons)
        )
    strike = original.pick.strike_points
    assert strike is not None
    pick = signed_pick(strike, decision[1])
    trade = trade_at(original.expiry, d, family, original.contract, pick, fill=fill)
    return replace(row, trade=trade, usable=True, reason=pick.reason)


def run_controls(
    base: Sequence[DayResult],
    family: Family,
    cal: Calendar,
) -> list[Control]:
    """Take the first two calendar-qualified controls within sixteen calendar days."""
    expiry_days = {x.day for x in family.expiries}
    qualified = tuple(
        d
        for d in cal.sessions
        if d not in expiry_days | cal.bls | cal.statements
        and d in family.rolls
        and d not in cal.early_control_sessions
    )
    return [
        control_at(r.trade, d, family)
        for r in base
        if r.trade is not None
        for d in qualified[
            bisect_right(qualified, r.expiry.day) : bisect_right(qualified, r.expiry.day) + 2
        ]
        if d <= r.expiry.day + timedelta(days=16)
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class Value:
    """An observed trade or daily difference for ordered, possibly clustered inference."""

    expiry: Expiry
    day: date
    bp: float
    side: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Estimate:
    """Mean and Newey-West inference, with the sample count and applied lag."""

    n: int
    n_dates: int
    mean_bp: float | None
    lag: int | None = None
    nw_se_bp: float | None = None
    nw_t: float | None = None


def estimate(rows: Sequence[Value]) -> Estimate:
    """Estimate the mean in yield bp, clustering reused C controls by their actual date."""
    if not rows:
        return Estimate(n=0, n_dates=0, mean_bp=None)
    mean_bp = math.fsum(r.bp for r in rows) / len(rows)
    scores: defaultdict[date, float] = defaultdict(float)
    for r in rows:
        scores[r.day] += r.bp - mean_bp
    n_dates = len(scores)
    lag = max(math.floor(4 * (n_dates / 100) ** (2 / 9)), 2)
    est = Estimate(n=len(rows), n_dates=n_dates, mean_bp=mean_bp, lag=lag)
    if n_dates < 2:
        return est
    score_array = np.array([scores[d] for d in sorted(scores)], dtype=np.float64)
    variance = float(S_hac_simple(score_array, nlags=lag)[0, 0]) / len(rows) ** 2
    if not math.isfinite(variance) or variance <= 0:
        return est
    se = math.sqrt(variance)
    return replace(est, nw_se_bp=se, nw_t=mean_bp / se)


def view_estimate(est: Estimate) -> dict[str, object]:
    """Serialize inference with a two-sided asymptotic 95% interval in yield bp."""
    mean, se = est.mean_bp, est.nw_se_bp
    return {
        "n_obs": est.n,
        "n_dates": est.n_dates,
        "mean_bp": mean,
        "nw_lag": est.lag,
        "nw_se_bp": se,
        "nw_t": est.nw_t,
        "nw_ci95_bp": [mean - 1.959963984540054 * se, mean + 1.959963984540054 * se]
        if mean is not None and se is not None
        else None,
    }


def show_tail(value: Value | None) -> dict[str, object] | None:
    """Identify a concentration date without publishing its price or strike."""
    if value is None:
        return None
    return {
        "date": value.day.isoformat(),
        "source_expiry": value.expiry.day.isoformat(),
        "series": value.expiry.names,
        "group": value.expiry.group,
        "side": value.side,
        "bp": value.bp,
    }


def concentration(rows: Sequence[Value]) -> dict[str, object]:
    """Report tails and leave-one-year-out t values at the source-expiry year."""
    values = [r.bp for r in rows]
    best = max(rows, key=lambda r: r.bp, default=None)
    worst = min(rows, key=lambda r: r.bp, default=None)
    years = sorted({r.expiry.day.year for r in rows})
    omitted = {str(y): estimate([r for r in rows if r.expiry.day.year != y]).nw_t for y in years}
    valid = [value for value in omitted.values() if value is not None]
    return {
        "best": show_tail(best),
        "worst": show_tail(worst),
        "mean_without_best_bp": (math.fsum(values) - best.bp) / (len(rows) - 1)
        if best is not None and len(rows) > 1
        else None,
        "mean_without_worst_bp": (math.fsum(values) - worst.bp) / (len(rows) - 1)
        if worst is not None and len(rows) > 1
        else None,
        "leave_one_year_out_nw_t": omitted,
        "leave_one_year_out_nw_t_range": [min(valid), max(valid)] if valid else None,
    }


def summarize_values(
    rows: Sequence[Value],
    years: int,
    *,
    with_concentration: bool,
    allow_annual_sharpe: bool,
) -> dict[str, object]:
    """Summarize one P&L series in yield bp and USD per reference DV01."""
    est = estimate(rows)
    sd = float(np.std([r.bp for r in rows], ddof=1)) if len(rows) > 1 else None
    sr = est.mean_bp / sd if est.mean_bp is not None and sd is not None and sd > 0 else None
    summary = view_estimate(est)
    summary.update(
        {
            "sd_bp": sd,
            "hit_rate": sum(r.bp > 0 for r in rows) / len(rows) if rows else None,
            "usd_per_observation": est.mean_bp * DV01_USD if est.mean_bp is not None else None,
            "usd_per_year": math.fsum(r.bp for r in rows) * DV01_USD / years,
            "annualized_sharpe": sr * math.sqrt(len(rows) / years)
            if sr is not None and allow_annual_sharpe
            else None,
        }
    )
    if with_concentration:
        summary["concentration"] = concentration(rows)
    return summary


def pnl_values(trades: Sequence[Trade], get: Callable[[Pnl], float]) -> list[Value]:
    """Build ordered observations, with source expiry retained on matched controls."""
    return [Value(expiry=t.expiry, day=t.day, side=t.pick.side, bp=get(t.pnl)) for t in trades]


def trade_summary(
    trades: Sequence[Trade],
    eligible_days: int,
    years: int,
    *,
    full: bool = False,
    controls: bool = False,
) -> dict[str, object]:
    """Report gross, desk-net and stressed trade statistics and net per eligible day."""
    gross = pnl_values(trades, lambda p: p.gross_bp)
    net = pnl_values(trades, lambda p: p.net_bp)
    stress = pnl_values(trades, lambda p: p.stress_bp)
    views = {
        name: summarize_values(
            rows, years, with_concentration=full, allow_annual_sharpe=not controls
        )
        for name, rows in (("gross", gross), ("desk_net", net), ("stress", stress))
    }
    assert len(trades) <= eligible_days
    return {
        "eligible_days": eligible_days,
        "trades": len(trades),
        "share_long": sum(t.pick.side > 0 for t in trades) / len(trades) if trades else None,
        "net_bp_per_eligible_day": math.fsum(r.bp for r in net) / eligible_days
        if eligible_days
        else None,
        **views,
    }


def expiry_trades(rows: Sequence[DayResult], *, small: bool = False) -> list[Trade]:
    """Get executed trades in expiry-date order."""
    return [t for r in rows if (t := r.small_trade if small else r.trade) is not None]


def rule_summary(
    rows: Sequence[DayResult], window: Window, *, small: bool = False
) -> dict[str, object]:
    """Summarize the expiry rule, retaining year, group and side views."""
    trades = expiry_trades(rows, small=small)
    eligible = sum(r.eligible for r in rows)
    years = len(window.years)
    return {
        **trade_summary(trades, eligible, years, full=True),
        "by_year": {
            str(y): trade_summary(
                [t for t in trades if t.day.year == y],
                sum(r.eligible and r.expiry.day.year == y for r in rows),
                1,
            )
            for y in window.years
        },
        "by_group": {
            g: trade_summary(
                [t for t in trades if t.expiry.group == g],
                sum(r.eligible and r.expiry.group == g for r in rows),
                years,
            )
            for g in GROUPS
        },
        "by_side": {
            side: trade_summary([t for t in trades if t.pick.side == sign], eligible, years)
            for side, sign in (("long", 1), ("short", -1))
        },
    }


def difference_values(rows: Sequence[DayResult], *, both_trade: bool = False) -> list[Value]:
    """Form daily H1 minus B at desk cost, booking zero for either flat rule."""
    return [
        Value(
            expiry=r.expiry,
            day=r.expiry.day,
            bp=(r.trade.pnl.net_bp if r.trade is not None else 0.0)
            - (r.small_trade.pnl.net_bp if r.small_trade is not None else 0.0),
        )
        for r in rows
        if r.eligible and (not both_trade or (r.trade is not None and r.small_trade is not None))
    ]


def identifying_summary(rows: Sequence[DayResult], window: Window) -> dict[str, object]:
    """Report the registered eligible-day spread and the same-day co-trade comparison."""
    diff = difference_values(rows)
    both = [r for r in rows if r.trade is not None and r.small_trade is not None]
    return {
        **summarize_values(
            diff, len(window.years), with_concentration=True, allow_annual_sharpe=True
        ),
        "by_year": {
            str(y): view_estimate(estimate([v for v in diff if v.day.year == y]))
            for y in window.years
        },
        "by_group": {
            g: view_estimate(estimate([v for v in diff if v.expiry.group == g])) for g in GROUPS
        },
        "on_same_trade_days": {
            "H1": trade_summary(expiry_trades(both), len(both), len(window.years), full=True),
            "B": trade_summary(
                expiry_trades(both, small=True), len(both), len(window.years), full=True
            ),
            "difference": summarize_values(
                difference_values(both, both_trade=True),
                len(window.years),
                with_concentration=True,
                allow_annual_sharpe=True,
            ),
        },
    }


def control_summary(
    controls: Sequence[Control], base: Sequence[DayResult], window: Window
) -> dict[str, object]:
    """Summarize benchmark C by source year and by exact-control date for inference."""
    qualified = [c for c in controls if c.usable]
    trades = [c.trade for c in qualified if c.trade is not None]
    origins = Counter(c.expiry.day for c in controls)
    years = len(window.years)
    return {
        **trade_summary(trades, len(qualified), years, full=True, controls=True),
        "control_sessions_found": len(controls),
        "distinct_control_dates_found": len({c.day for c in controls}),
        "source_expiries": sum(r.trade is not None for r in base),
        "source_expiries_with_no_control": sum(
            r.trade is not None and r.expiry.day not in origins for r in base
        ),
        "source_expiries_with_one_control": sum(n == 1 for n in origins.values()),
        "source_expiries_with_two_controls": sum(n == 2 for n in origins.values()),
        "controls_outside_source_window": sum(not window.contains(c.day) for c in controls),
        "observed_control_status_counts": dict(
            sorted(Counter(c.reason or "traded" for c in controls).items())
        ),
        "per_usable_control_including_flats": summarize_values(
            control_values(qualified), years, with_concentration=True, allow_annual_sharpe=False
        ),
        "unusable_controls": [
            {
                "source_expiry": c.expiry.day.isoformat(),
                "date": c.day.isoformat(),
                "reason": c.reason,
            }
            for c in controls
            if not c.usable
        ],
        "by_year": {
            str(y): trade_summary(
                [t for t in trades if t.expiry.day.year == y],
                sum(c.expiry.day.year == y for c in qualified),
                1,
                controls=True,
            )
            for y in window.years
        },
        "by_group": {
            g: trade_summary(
                [t for t in trades if t.expiry.group == g],
                sum(c.expiry.group == g for c in qualified),
                years,
                controls=True,
            )
            for g in GROUPS
        },
    }


def control_values(controls: Sequence[Control]) -> list[Value]:
    """Book zero for a priced control outside the distance band, skipping unavailable prices."""
    return [
        Value(
            expiry=c.expiry,
            day=c.day,
            bp=c.trade.pnl.net_bp if c.trade else 0.0,
            side=c.trade.pick.side if c.trade else 0,
        )
        for c in controls
        if c.usable
    ]


def split_summary(rows: Sequence[DayResult], window: Window) -> dict[str, object]:
    """Show H1 and B on the same diagnostic subset, including both directions."""
    eligible = sum(r.eligible for r in rows)
    views: dict[str, object] = {}
    for name, small in (("H1", False), ("B", True)):
        trades = expiry_trades(rows, small=small)
        views[name] = {
            **trade_summary(trades, eligible, len(window.years)),
            "by_side": {
                side: trade_summary(
                    [t for t in trades if t.pick.side == sign], eligible, len(window.years)
                )
                for side, sign in (("long", 1), ("short", -1))
            },
        }
    return views


def binomial_p(successes: int, n: int) -> float | None:
    """Exact two-sided binomial p under a one-half null, with no test for zero trials."""
    return float(binomtest(successes, n, p=0.5).pvalue) if n else None


def sign_summary(rows: Sequence[DayResult]) -> dict[str, object]:
    """Compare strict convergence frequencies and test paired discordances."""
    result: dict[str, object] = {}
    for name, small in (("H1", False), ("B", True)):
        changes = [t.distance_change_points for t in expiry_trades(rows, small=small)]
        closer = sum(x < 0 for x in changes)
        result[name] = {
            "trades": len(changes),
            "closer": closer,
            "equal": sum(x == 0 for x in changes),
            "share_closer": closer / len(changes) if changes else None,
            "mean_exit_minus_decision_abs_distance_points": math.fsum(changes) / len(changes)
            if changes
            else None,
            "p_two_sided_vs_half": binomial_p(closer, len(changes)),
        }
    pairs = [
        (r.trade.distance_change_points < 0, r.small_trade.distance_change_points < 0)
        for r in rows
        if r.trade is not None and r.small_trade is not None
    ]
    h_only = pairs.count((True, False))
    b_only = pairs.count((False, True))
    result["paired_on_both_trade_days"] = {
        "days": len(pairs),
        "H1_only_closer": h_only,
        "B_only_closer": b_only,
        "H1_minus_B_share_closer": (h_only - b_only) / len(pairs) if pairs else None,
        "p_exact_two_sided_discordances": binomial_p(h_only, h_only + b_only),
    }
    return result


def eom_exposure(family: Family) -> tuple[frozenset[date], int, int]:
    """Reconstruct EOM-1's intraday overlap from the available front and second marks."""
    months: dict[tuple[int, int], list[date]] = {}
    for d in family.panel.regular_eom_sessions:
        months.setdefault((d.year, d.month), []).append(d)
    active = set()
    attempted = filled = 0
    for days in months.values():
        if len(days) < 4:
            continue
        entry, *overlap = days[-4:]
        exit_day = overlap[-1]
        attempted += 1
        roll = family.rolls.get(entry)
        if roll is None:
            continue
        delivery_month = {"H": 3, "M": 6, "U": 9, "Z": 12}[roll.front[1][2]]
        contract = roll.second if exit_day.month == delivery_month - 1 else roll.front
        if (
            contract is not None
            and {(entry, *contract), (exit_day, *contract)} <= family.panel.eom_marks
        ):
            filled += 1
            active.update(overlap)
    return frozenset(active), attempted, filled


def portfolio_fit(rows: Sequence[DayResult], eom_active: frozenset[date]) -> dict[str, object]:
    """Compute expiry-day Pearson position overlap when the sleeve inputs are present."""
    opx = [r.trade.pick.side if r.trade is not None else 0 for r in rows]
    eom = [int(r.expiry.day in eom_active) for r in rows]
    rho = float(np.corrcoef(opx, eom)[0, 1]) if len(set(opx)) > 1 and len(set(eom)) > 1 else None
    return {
        "EOM-1": {
            "rho": rho,
            "expiry_days": len(rows),
            "EOM_long_days": sum(eom),
            "both_active_days": sum(o != 0 and e == 1 for o, e in zip(opx, eom, strict=True)),
            "measure": "Historical intraday positions reconstructed from available matched marks.",
        },
        "OFI-1b": {
            "rho": None,
            "status": "unavailable",
            "reason": "The extract lacks tick-rule signed flow and the UB leg required by OFI-1b.",
        },
    }


def roll_week(d: date) -> date:
    """Return the Monday starting the date's calendar week."""
    return d - timedelta(days=d.weekday())


def diagnostics(
    rows: Sequence[DayResult],
    window: Window,
    cal: Calendar,
    family: Family,
    *,
    terciles: dict[date, str],
    eom_active: frozenset[date],
) -> dict[str, object]:
    """Compute the seven preregistered descriptive diagnostics without rule selection."""
    weeks = {roll_week(d) for d, roll in family.rolls.items() if roll.rolled}
    eligible = [r for r in rows if r.eligible]
    masks: dict[str, Callable[[DayResult], bool]] = {
        "FOMC_minutes": lambda r: r.expiry.day in cal.minutes,
        "Treasury_1300_auction": lambda r: r.expiry.day in cal.auctions,
        "standard_in_quarterly_roll_week": lambda r: (
            r.expiry.group == "standard" and roll_week(r.expiry.day) in weeks
        ),
        "OI_candidate_set_truncated": lambda r: r.truncated,
    }
    subsets = {
        name: {
            "yes": split_summary([r for r in eligible if test(r)], window),
            "no": split_summary([r for r in eligible if not test(r)], window),
        }
        for name, test in masks.items()
    }
    return {
        "contrary_instruction": {
            **{
                g: split_summary([r for r in eligible if r.expiry.group == g], window)
                for g in GROUPS
            },
            "standard_plus_Friday": split_summary(
                [r for r in eligible if r.expiry.group != GROUPS[2]], window
            ),
        },
        "month_end": {
            "inside_E_minus_3_through_E": split_summary(
                [r for r in eligible if r.expiry.day in cal.eom], window
            ),
            "outside_E_minus_3_through_E": split_summary(
                [r for r in eligible if r.expiry.day not in cal.eom], window
            ),
        },
        "sign_test": sign_summary(eligible),
        "calendar_and_truncation_splits": subsets,
        "OI_revisions": {
            "eligible_days": len(eligible),
            "OI_changed_days": sum(r.revised_oi for r in eligible),
            "pin_changed_days": sum(r.revised_strike for r in eligible),
            "pin_changed_dates": [r.expiry.day.isoformat() for r in eligible if r.revised_strike],
            "eligible_days_with_late_first_rows": sum(r.late_oi_rows > 0 for r in eligible),
        },
        "dominance": {
            "dominant": split_summary([r for r in eligible if r.dominance == "dominant"], window),
            "other_or_unknown": split_summary(
                [r for r in eligible if r.dominance != "dominant"], window
            ),
            "status_counts": dict(sorted(Counter(r.dominance for r in eligible).items())),
        },
        "OI_share_terciles": {
            label: split_summary(
                [r for r in eligible if terciles.get(r.expiry.day, "unclassified") == label],
                window,
            )
            for label in ("low", "middle", "high", "unclassified")
        },
        "portfolio_fit": portfolio_fit(rows, eom_active),
    }


def exclusion_table(rows: Sequence[DayResult], *, small: bool = False) -> list[dict[str, object]]:
    """Include every non-trade explicitly, including eligible flats."""
    output = []
    for r in rows:
        reasons: tuple[str, ...]
        if small and r.eligible:
            assert r.small_pick is not None
            reasons = (r.small_pick.reason,) if r.small_pick.reason else ()
        else:
            reasons = r.reasons
        if reasons:
            output.append(
                {
                    "date": r.expiry.day.isoformat(),
                    "series": r.expiry.names,
                    "group": r.expiry.group,
                    "eligible": r.eligible,
                    "reasons": reasons,
                }
            )
    n_trades = sum((r.small_trade if small else r.trade) is not None for r in rows)
    assert len(rows) == n_trades + len(output)
    return output


def event_trace(rows: Sequence[DayResult]) -> list[dict[str, object]]:
    """Export aligned eligible-day decisions with rounded distances and derived returns."""
    output = []
    for r in rows:
        if not r.eligible:
            continue
        row: dict[str, object] = {
            "date": r.expiry.day.isoformat(),
            "series": r.expiry.names,
            "group": r.expiry.group,
        }
        for name, pick, trade in (("H1", r.pick, r.trade), ("B", r.small_pick, r.small_trade)):
            assert pick is not None
            distance = pick.distance_points
            pnl = trade.pnl if trade is not None else Pnl(gross_bp=0.0, net_bp=0.0, stress_bp=0.0)
            row[name] = {
                "side": pick.side,
                "position_dv01_usd": pick.side * DV01_USD,
                "distance_points": round(distance * 64) / 64 if distance is not None else None,
                "gross_bp": pnl.gross_bp,
                "net_bp": pnl.net_bp,
                "stress_bp": pnl.stress_bp,
            }
        output.append(row)
    return output


def coverage(rows: Sequence[DayResult], family: Family, cal: Calendar) -> dict[str, object]:
    """Summarize the calendar, actual input coverage and fallback use."""
    eligible = [r for r in rows if r.eligible]
    calendar_ok = [r for r in rows if not calendar_exclusions(r.expiry, family, cal, Variant())]
    regular = tuple(
        d for d in cal.sessions if cal.session_ends[d] >= 14 * 60 or d == REGULAR_WITHOUT_SETTLEMENT
    )
    older = [
        {
            "expiry": r.expiry.day.isoformat(),
            "flagged_previous": r.previous.isoformat(),
            "prior_regular_bar_day": bar_prev.isoformat(),
        }
        for r in rows
        if r.previous is not None
        and (bar_prev := previous_session(regular, r.expiry.day)) is not None
        and r.previous < bar_prev
    ]
    labels: Counter[str] = Counter()
    for r in rows:
        roll = family.rolls.get(r.expiry.day)
        if r.contract is not None and roll is not None:
            labels[
                "front"
                if r.contract == roll.front
                else "second"
                if r.contract == roll.second
                else "other"
            ] += 1
    return {
        "expiry_dates": len(rows),
        "expiry_sessions_in_calendar": sum(r.expiry.day in cal.session_ends for r in rows),
        "calendar_eligible": len(calendar_ok),
        "calendar_eligible_EOM": sum(r.expiry.day in cal.eom for r in calendar_ok),
        "calendar_eligible_by_group": dict(
            sorted(Counter(r.expiry.group for r in calendar_ok).items())
        ),
        "eligible_with_inputs_by_group": dict(
            sorted(Counter(r.expiry.group for r in eligible).items())
        ),
        "exclusion_reason_counts": dict(
            sorted(Counter(chain.from_iterable(r.reasons for r in rows)).items())
        ),
        "exclusions_by_missing_input": len(calendar_ok) - len(eligible),
        "late_first_OI_rows_on_calendar_eligible_dates": sum(r.late_oi_rows for r in rows),
        "decision_bar_fallbacks": sum(r.decision_bar != OPENING - 1 for r in eligible),
        "entry_bar_fallbacks": sum(
            r.fill is not None and r.fill.entry_minute != OPENING for r in eligible
        ),
        "exit_bar_fallbacks": sum(
            r.fill is not None and r.fill.exit_minute != CLOSE - 1 for r in eligible
        ),
        "dated_underlying_rank": dict(sorted(labels.items())),
        "same_day_multiple_series": [
            {
                "date": r.expiry.day.isoformat(),
                "series": r.expiry.names,
                "series_with_timely_OI": r.known_series,
            }
            for r in rows
            if len(r.expiry.names) > 1
        ],
        "multiple_underlying_definition_dates": [
            r.expiry.day.isoformat()
            for r in rows
            if any(
                len({item.contract for item in r.expiry.definitions if item.name == name}) > 1
                for name in r.expiry.names
            )
        ],
        "selected_from_multiple_underlying_rows": [
            r.expiry.day.isoformat() for r in rows if r.split_underlying
        ],
        "flagged_previous_precedes_previous_regular_bar_day": older,
        "B_zero_OI_selections": sum(r.small_zero_oi for r in eligible),
        "B_zero_OI_trades": sum(r.small_zero_oi and r.small_trade is not None for r in eligible),
    }


def decision_signature(
    result: DayResult,
) -> tuple[date, date | None, Contract | None, Pick | None, bool]:
    """Compare the date, contract, K*, band decision and side, before economic outcomes."""
    return result.expiry.day, result.previous, result.contract, result.pick, result.eligible


def corrupt_oi(frame: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
    """Corrupt the strike, OI and settlement values of every selected row."""
    altered = frame.copy()
    columns = ["strike_px", "open_interest", "open_interest_last", "future_settle_px"]
    altered.loc[mask, columns] = altered.loc[mask, columns].mul(11).add(1234)
    return altered


def verify_causality(
    family: Family,
    cal: Calendar,
    oi: pd.DataFrame,
    bars: pd.DataFrame,
    base: Sequence[DayResult],
) -> dict[str, object]:
    """Perturb all expiry-day future prices, late OI, and OI on times outside the prior session."""
    dates = {x.day for x in family.expiries}
    after = bars["day"].isin(dates) & bars["minute"].ge(OPENING)
    bumped = bars.copy()
    bumped.loc[after, PRICE_COLS] = bumped.loc[after, PRICE_COLS].mul(1.37).add(0.375)
    changed = run_expiries(replace(family, bars=make_bar_book(bumped)), cal, BASE_RULE)
    assert list(map(decision_signature, base)) == list(map(decision_signature, changed))
    del bumped, changed

    cutoffs = {day: at_minute(day, OPENING) for day in dates}
    late = oi["available_at"].gt(oi["expiry_date"].map(cutoffs))
    alternate = replace(family, oi=group_oi(corrupt_oi(oi, late)))
    assert list(base) == run_expiries(alternate, cal, BASE_RULE)

    prior = {r.expiry.day: previous_session(family.futures_sessions, r.expiry.day) for r in base}
    on_or_after = oi["trade_date"].ge(oi["expiry_date"])
    older = pd.to_datetime(oi["trade_date"]).lt(pd.to_datetime(oi["expiry_date"].map(prior)))
    assert not on_or_after.any()
    affected = corrupt_oi(oi, older | on_or_after)
    # Inject timely-looking rows dated on and after expiry into the clean extract.
    injected = oi.loc[oi["trade_date"].eq(oi["expiry_date"].map(prior)) & ~late].head(2).copy()
    assert len(injected) == 2
    injected["trade_date"] = [d + timedelta(days=i) for i, d in enumerate(injected["expiry_date"])]
    injected = corrupt_oi(injected, pd.Series(True, index=injected.index))
    alternate = replace(family, oi=group_oi(pd.concat([affected, injected], ignore_index=True)))
    assert list(base) == run_expiries(alternate, cal, BASE_RULE)
    return {
        "H1_dates_checked_including_burn_in": len(base),
        "future_price_bars_corrupted": int(after.sum()),
        "future_price_fields_corrupted": int(after.sum()) * len(PRICE_COLS),
        "OI_rows_received_after_cutoff_corrupted": int(late.sum()),
        "OI_rows_before_previous_session_corrupted": int(older.sum()),
        "observed_OI_rows_on_or_after_expiry": int(on_or_after.sum()),
        "synthetic_OI_rows_at_or_after_expiry_ignored": len(injected),
        "passed": True,
    }


def verify_known_answers() -> None:
    """Check boundary fills, rank rules, Newey-West, and causality on synthetic inputs."""
    d = date(2018, 6, 13)
    assert at_minute(d, OPENING).hour == 14
    assert at_minute(date(2018, 12, 5), OPENING).hour == 15
    bars = Bars(
        minutes=np.array([584, 585, 599, 600, 614, 615, 839, 840, 898, 900], dtype=np.int64),
        opens=np.arange(100, 110, dtype=np.float64),
        closes=np.arange(100.25, 110.25, dtype=np.float64),
    )
    assert decision_at(bars, OPENING) == (599, 102.25)
    fill, reasons = fills_at(bars, OPENING)
    assert fill == Fill(entry_points=103, exit_points=108.25, entry_minute=600, exit_minute=898)
    assert not reasons
    assert bars.first(601, 615) == 4
    assert bars.first(615, 615) is None
    early = Bars(minutes=bars.minutes[:2], opens=bars.opens[:2], closes=bars.closes[:2])
    assert decision_at(early, OPENING) == (585, 101.25)
    assert fills_at(early, OPENING) == (None, ("missing_entry_bar", "missing_exit_bar"))
    assert signed_pick(100, 100 + 1 / 32).side == -1
    assert signed_pick(100, 100 - 3 / 8).side == 1
    assert signed_pick(100, 100 + 1 / 64).side == 0
    assert signed_pick(100, 100 - 25 / 64).side == 0
    candidates = candidate_strikes(
        {99.5: 5, 100.0: 10, 100.5: 10, 101.0: 5, 101.25: 100}, 100.25, 99.5
    )
    assert candidates == {99.5: 5, 100.0: 10, 100.5: 10, 101.0: 5}
    pin = largest_pick(candidates, 100.25)
    assert pin.strike_points == 100
    assert small_pick(candidates, 100.25, pin).strike_points == 99.5
    assert largest_pick({100: 0}, 100.25).side == 0
    two_ticks = Fill(entry_points=100, exit_points=100 + 2 / 64, entry_minute=600, exit_minute=899)
    pnl = trade_pnl(
        two_ticks, 1, duration=6.3, point_usd=1000, tick_points=1 / 64, desk_round_trip_bp=0.24
    )
    assert math.isclose(pnl.gross_bp, 31.25 / 63)
    assert math.isclose(pnl.net_bp, 31.25 / 63 - 0.24)
    assert math.isclose(pnl.stress_bp, -2.50 / 63)
    clock = pd.date_range(at_minute(d, 584), periods=27, freq="min")
    fixture = pd.DataFrame({"close": 100.125}, index=clock)
    cutoff = at_minute(d, OPENING)

    def decision_feature(data: pd.DataFrame) -> pd.Series:
        local = pd.DatetimeIndex(data.index).tz_convert(NY)
        vals = data["close"].to_numpy(dtype=np.float64)
        book = Bars(
            minutes=(local.hour * 60 + local.minute).to_numpy(dtype=np.int64),
            opens=vals,
            closes=vals,
        )
        decision = decision_at(book, OPENING)
        out = pd.Series(np.nan, index=data.index)
        if decision is not None:
            out.loc[out.index == cutoff] = float(
                largest_pick({100.0: 50, 100.5: 25}, decision[1]).side
            )
        return out

    assert_causal(decision_feature, fixture, cut_points=7)
    # For nets [0, 1, 2, 3], the centered scores have lag-0, lag-1, lag-2 products 5, 1.25, -1.5.
    values = [
        Value(
            expiry=Expiry(day=d + timedelta(days=i), definitions=()),
            day=d + timedelta(days=i),
            bp=float(i),
        )
        for i in range(4)
    ]
    est = estimate(values)
    assert est.nw_t is not None
    assert math.isclose(est.nw_t, 1.5 / math.sqrt((5 + 5 / 3 - 1) / 16))
    verify_oi_boundary(d, cutoff)


def verify_oi_boundary(day: date, cutoff: pd.Timestamp) -> None:
    """Require the exact 10:00 update, reject post-cutoff OI and pool same-contract series."""
    contract = (7, "ZNU8")
    front = (8, "ZNM8")
    roll = Roll(front=front, second=contract, rolled=False)
    expiry = Expiry(
        day=day,
        definitions=(
            OptionSeries(
                root="OZN", name="OZNQ8", group="standard", contract=contract, early=False
            ),
            OptionSeries(
                root="WY2", name="WY2M8", group="Monday-Thursday", contract=contract, early=False
            ),
        ),
    )
    late = cutoff + pd.Timedelta(nanoseconds=1)
    rows = pd.DataFrame(
        {
            "option_root": ["OZN", "OZN", "OZN", "WY2"],
            "series": ["OZNQ8"] * 3 + ["WY2M8"],
            "underlying_id": [contract[0]] * 4,
            "underlying": [contract[1]] * 4,
            "strike_px": [100, 100, 100.25, 100],
            "open_interest": [20, 30, 10_000, 50],
            "available_at": [cutoff, cutoff, late, cutoff],
            "open_interest_last": [200, 300, 10_000, 50],
            "last_changed_at": [late, cutoff, late, cutoff],
            "future_settle_at": cutoff - pd.Timedelta(hours=17),
            "future_settle_px": 100.0,
        }
    )
    snapshot = prior_snapshot(expiry, rows, roll, cutoff)
    assert isinstance(snapshot, PriorOI)
    assert snapshot.contract == contract
    assert snapshot.n_known_series == 2
    assert snapshot.strikes == {100.0: 100}
    assert snapshot.revised == {100.0: 370}
    tied = pd.DataFrame({"underlying_id": [*range(7, 9)], "underlying": [contract[1], front[1]]})
    assert select_contract(tied, roll) == front


class Trial(TypedDict):
    """One registered candidate-window trial, with its primary desk-net metric."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def net_estimate(trades: Sequence[Trade]) -> Estimate:
    """Estimate desk-net performance in yield bp per executed trade."""
    return estimate(pnl_values(trades, lambda p: p.net_bp))


def trial(
    candidate_id: str,
    sample: str,
    est: Estimate,
    code: str,
    note: str = "",
    *,
    metric: str = "net_bp_per_trade",
) -> Trial:
    """Log a candidate-window evaluation, including a failed metric if no trade printed."""
    return Trial(
        candidate_id=candidate_id,
        run_id=RUN_ID,
        sample=sample,
        metric=metric,
        value=est.mean_bp,
        unit="yield_bp",
        n_obs=est.n,
        cost_id="desk-v1",
        code=code,
        status="ok" if est.mean_bp is not None else "failed",
        note=note,
    )


def secondary_results(
    base: Sequence[DayResult],
    zn: Family,
    zf: Family,
    cal: Calendar,
    dev: Window,
    *,
    code: str,
) -> tuple[dict[str, object], list[Trial]]:
    """Score the six development-only tests with a single Holm correction."""
    replays = (
        run_expiries(zn, cal, Variant(decision_minute=12 * 60), dev),
        oi_sizing(base, zn.panel.mean_volume20, dev),
        run_expiries(zn, cal, Variant(include_events=True), dev),
        run_expiries(zn, cal, Variant(standard_only=True), dev),
        run_expiries(zf, cal, Variant(), dev),
        run_expiries(zn, cal, Variant(oi_change=True), dev),
    )
    estimates = [net_estimate(expiry_trades(rows)) for rows in replays]
    pvalues = [float(norm.sf(e.nw_t)) if e.nw_t is not None else None for e in estimates]
    adjusted = multipletests([p if p is not None else 1.0 for p in pvalues], method="holm")[1]
    result: dict[str, object] = {
        key: {
            **rule_summary(rows, dev),
            "p_one_sided": p,
            "p_holm_six_tests": float(adj) if p is not None else None,
            "expiry_dates": len(rows),
            "exclusions": exclusion_table(rows),
            "late_first_OI_rows": sum(r.late_oi_rows for r in rows),
        }
        for key, rows, p, adj in zip(SECONDARIES, replays, pvalues, adjusted, strict=True)
    }
    trial_notes = (
        "Noon decision price and entry, with the same 10:00 OI cutoff.",
        "Weighted payoff per USD 3k reference DV01, with the fixed cost scaled by the weight.",
        "BLS and FOMC statement days included. Other exclusions still apply.",
        "Standard ZN option series only.",
        "ZF option series and their own underlying contracts.",
        "Largest positive OI increase over five futures sessions.",
    )
    logs = [
        trial(key, "development", est, code, note)
        for key, est, note in zip(SECONDARIES, estimates, trial_notes, strict=True)
    ]
    return result, logs


def evaluate_gates(
    dev_rows: Sequence[DayResult],
    val_rows: Sequence[DayResult],
    cal: Calendar,
) -> tuple[dict[str, object], str]:
    """Apply the frozen gates in order. The validation window only vetoes."""
    dev_trades = expiry_trades(dev_rows)
    dev = net_estimate(dev_trades)
    diff = estimate(difference_values(dev_rows))
    val = net_estimate(expiry_trades(val_rows))
    first = dev.mean_bp is not None and dev.mean_bp > 0 and dev.nw_t is not None and dev.nw_t >= 1.5
    second = diff.mean_bp is not None and diff.mean_bp > 0
    third = val.mean_bp is not None and val.mean_bp > 0
    reached = first and second and third
    outside = net_estimate([t for t in dev_trades if t.day not in cal.eom]).mean_bp
    longs = net_estimate([t for t in dev_trades if t.pick.side == 1]).mean_bp
    shorts = net_estimate([t for t in dev_trades if t.pick.side == -1]).mean_bp
    split_ok = all(m is not None and m > 0 for m in (outside, longs, shorts))
    gates = {
        "1_development": {
            "status": "pass" if first else "reject",
            "mean_net_bp_per_trade": dev.mean_bp,
            "nw_t": dev.nw_t,
        },
        "2_identification": {
            "status": "pass" if second else "reject",
            "H1_minus_B_net_bp_per_eligible_day": diff.mean_bp,
        },
        "3_validation": {
            "status": "pass" if third else "reject",
            "mean_net_bp_per_trade": val.mean_bp,
        },
        "4_confounder": {
            "status": ("pass" if split_ok else "watch_ceiling") if reached else "not_applicable",
            "outside_EOM_mean_net_bp_per_trade": outside,
            "long_mean_net_bp_per_trade": longs,
            "short_mean_net_bp_per_trade": shorts,
        },
        "5_L1_to_L2": {
            "status": "eligible_for_blind_replication" if reached else "not_reached",
            "holdout": "unspent",
        },
        "anti_pinning_rule": {
            "threshold_met": dev.nw_t is not None
            and dev.nw_t <= -1.5
            and diff.mean_bp is not None
            and diff.mean_bp < 0,
        },
    }
    verdict = "rejected" if not reached else ("eligible_for_L2" if split_ok else "watch")
    return gates, verdict


def window_results(
    name: str,
    window: Window,
    base: Sequence[DayResult],
    controls: Sequence[Control],
    family: Family,
    *,
    cal: Calendar,
    buckets: dict[date, str],
    eom_active: frozenset[date],
    code: str,
) -> tuple[dict[str, object], list[Trial]]:
    """Collect the window's two expiry rules, matched controls and all required diagnostics."""
    h1 = {**rule_summary(base, window), "exclusions": exclusion_table(base)}
    b = {**rule_summary(base, window, small=True), "exclusions": exclusion_table(base, small=True)}
    c = control_summary(controls, base, window)
    result: dict[str, object] = {
        "window": [window.start.isoformat(), window.end.isoformat()],
        "H1": h1,
        "benchmark_B": b,
        "benchmark_C": c,
        "H1_minus_B": identifying_summary(base, window),
        "diagnostics": diagnostics(
            base, window, cal, family, terciles=buckets, eom_active=eom_active
        ),
        "coverage": coverage(base, family, cal),
        "eligible_daily": event_trace(base),
    }
    logs = [
        trial(H1, name, net_estimate(expiry_trades(base)), code),
        trial(BENCH_B, name, net_estimate(expiry_trades(base, small=True)), code),
        trial(
            BENCH_C,
            name,
            estimate(control_values(controls)),
            code,
            "Per usable matched session, including flats. NW clusters on the actual control date.",
            metric="net_bp_per_day",
        ),
    ]
    return result, logs


def run_study() -> None:
    """Load the frozen extract, run the registered rules and write deterministic results."""
    manifest = opx1.manifest()
    windows, cutoff = load_windows(manifest)
    cal = load_calendar(cutoff)
    expiries, rolls, ticks = opx1.expiries(), opx1.rolls(), load_ticks(cutoff)
    check_cutoff(expiries, cutoff, dates=("expiry_date",), times=("expiry_at", "listed_from"))
    check_cutoff(rolls, cutoff, dates=("session_date",), times=())
    desk = load(opx1.study_dir() / "desk_cost.toml")
    desk_round_trip = {root: 3.0 * desk[root].order_cost_bp(DECISION_K) for root in DURATION}

    zn, oi, bars = load_family(
        "ZN",
        expiries,
        rolls,
        ticks,
        calendar=cal,
        cutoff=cutoff,
        desk_round_trip_bp=desk_round_trip["ZN"],
    )
    base = run_expiries(zn, cal, BASE_RULE)
    checks = verify_causality(zn, cal, oi, bars, base)
    del oi, bars
    zf, _, _ = load_family(
        "ZF",
        expiries,
        rolls,
        ticks,
        calendar=cal,
        cutoff=cutoff,
        desk_round_trip_bp=desk_round_trip["ZF"],
    )
    controls = run_controls(base, zn, cal)
    assert all(
        c.trade is None
        or c.trade.contract == next(r.contract for r in base if r.expiry.day == c.expiry.day)
        for c in controls
    )
    buckets = share_terciles(base)
    eom_active, eom_months, eom_matches = eom_exposure(zn)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    blocks: dict[str, object] = {}
    trials: list[Trial] = []
    base_by_window = {
        name: [r for r in base if w.contains(r.expiry.day)] for name, w in windows.items()
    }
    for name, window in windows.items():
        block, logs = window_results(
            name,
            window,
            base_by_window[name],
            [c for c in controls if window.contains(c.expiry.day)],
            zn,
            cal=cal,
            buckets=buckets,
            eom_active=eom_active,
            code=code,
        )
        blocks[name] = block
        trials.extend(logs)
    secondary, secondary_trials = secondary_results(
        base, zn, zf, cal, windows["development"], code=code
    )
    trials.extend(secondary_trials)
    gates, verdict = evaluate_gates(
        base_by_window["development"], base_by_window["validation"], cal
    )
    output = {
        "study": "OPX-1",
        "run_id": RUN_ID,
        "code_sha256": code,
        "extract_manifest_sha256": hashlib.sha256(
            json.dumps(manifest, sort_keys=True).encode()
        ).hexdigest(),
        "verdict": verdict,
        "holdout": "declared_and_unspent",
        "decision_cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "reference_order": "USD 3k DV01",
        "n_variants_evaluated": 1 + len(SECONDARIES),
        "n_secondary_tests": len(SECONDARIES),
        "n_benchmarks_evaluated": 2,
        "n_candidate_window_trial_records": len(trials),
        "windows": blocks,
        "secondary_development": secondary,
        "kill_criteria": gates,
        "causality": checks,
        "data_checks": {
            "EOM_months_in_extract": eom_months,
            "EOM_months_with_entry_and_exit_marks": eom_matches,
            "bars_crosscheck": {
                f.root: {
                    "compared_OHLCV_rows": f.panel.compared_bars,
                    "reference_rows_in_exact_contract_sessions": f.panel.reference_bars,
                    "unmatched_reference_rows": f.panel.unmatched_reference_bars,
                }
                for f in (zn, zf)
            },
        },
    }
    (HERE / "results.json").write_text(
        json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(t, allow_nan=False) + "\n" for t in trials),
        encoding="utf-8",
    )


def main() -> None:
    """Check known answers and run the study unless only the synthetic tests were requested."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--self-test", action="store_true", help="run boundary tests without study data"
    )
    args = parser.parse_args()
    verify_known_answers()
    if not args.self_test:
        run_study()


if __name__ == "__main__":
    main()
