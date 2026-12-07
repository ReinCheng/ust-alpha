"""Run the registered batch 12 auction and BLS curve screens on development sessions."""

import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time
from itertools import pairwise
from pathlib import Path
from typing import Final, TypedDict

import matplotlib
import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib import pyplot as plt
from scipy.stats import norm
from statsmodels.stats.multitest import multipletests

from ustalpha import decisions
from ustalpha.eval import desk_cost
from ustalpha.ta.bars import NY
from ustalpha.ta.engine import DURATION as TA_DURATION
from ustalpha.ta.stats import SUBPERIODS, nw_se
from ustalpha.units import spec

DEV_START: Final = date(2010, 6, 7)
DEV_STOP: Final = date(2019, 1, 1)
TN_START: Final = date(2016, 1, 11)
RUN_ID: Final = "codex-r0-20261207"
# Amendment 1 (batch file): the amended J4 rows are a separate run with the edited script's hash.
# The strict-reading rows keep the sha256 of study.py as Codex ran it; their numbers are unchanged.
AMENDED_RUN_ID: Final = "claude-r0-20261207"
STRICT_CODE: Final = "18dc3d8cc892622a691060db2ebdb57f7722662df62eba9f78c72e0633e13151"
DURATION: Final = {"ZT": 1.9, **TA_DURATION}
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB")
PCA_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
PCA_WINDOW: Final = 120
PCA_MINIMUM: Final = 60
SIGNAL_WINDOW: Final = 40
VALIDATION_YEARS: Final = 4.0
MINUTE_NS: Final = 60_000_000_000
OHLC: Final = ["open", "high", "low", "close"]
PERIODS: Final = {"2010-15": (2010, 2015), "2016-18": (2016, 2018)}
AUCTION_PAIRS: Final = {"2-Year": ("ZT", "ZF"), "5-Year": ("ZF", "ZN"),
                        "10-Year": ("ZN", "ZF"), "30-Year": ("ZB", "ZN")}  # fmt: skip
AUCTION_ID: Final = "AUCRV-1/H1/pooled"
RELEASE_ID: Final = "EVCRV-1/H1/2s10s"
AMENDED_ID: Final = "EVCRV-1/H1a/2s10s"
RELEASE_H1_IDS: Final = (RELEASE_ID, AMENDED_ID)
H1_IDS: Final = (AUCTION_ID, *RELEASE_H1_IDS)
COST_ID: Final = "desk-v1"
UNIT: Final = "yield bp/trade per USD 3k DV01 per leg"
CPINF: Final = frozenset({"cpi", "empsit"})


type Floats = npt.NDArray[np.float64]
type Ints = npt.NDArray[np.int64]
type Pair = tuple[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """A scheduled auction tenor or one BLS release date, with release tags."""

    day: date
    group: str
    tags: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True, kw_only=True)
class RootBars:
    """Unfilled minute closes on their UTC availability timestamps and dated front identities."""

    close_ns: Ints
    session_ord: Ints
    identity: Ints
    points: Floats
    front: Mapping[date, int]

    def lookup(self, close_ns: Ints, session_ord: Ints) -> tuple[Floats, Ints]:
        """Return exact close prices and identities, NaN and -1 on absent minute/session keys."""
        pos = np.searchsorted(self.close_ns, close_ns)
        rows = np.minimum(pos, len(self.close_ns) - 1)
        exact = (self.close_ns[rows] == close_ns) & (self.session_ord[rows] == session_ord)
        return np.where(exact, self.points[rows], np.nan), np.where(exact, self.identity[rows], -1)

    def mark(self, close_ns: int, session: date) -> tuple[float, int] | None:
        """Return an exact bar's price in points and contract key at its UTC close, if present."""
        row = int(np.searchsorted(self.close_ns, close_ns))
        if (
            row == len(self.close_ns)
            or self.close_ns[row] != close_ns
            or self.session_ord[row] != session.toordinal()
        ):
            return None
        return float(self.points[row]), int(self.identity[row])


type Tape = Mapping[str, RootBars]


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """One two-leg trade decision, with clock labels in New York bar-start minutes."""

    event: Event
    pair: Pair  # first root long when side = +1
    side: int
    decision_ns: int
    entry_minute: int
    exit_minute: int
    exit_day: date | None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuctionRule:
    """Registered auction trade specification, including the two fixed bar labels."""

    id: str
    pairs: Mapping[str, Pair]
    decision_minute: int = 13 * 60
    entry_minute: int = 13 * 60 + 1
    exit_minute: int = 15 * 60
    side: int = 1
    overnight: bool = False
    first_day: date = DEV_START


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseRule:
    """Registered BLS curve reversal specification with a choice of pair and filter."""

    id: str
    pair: Pair = ("ZN", "ZT")
    exit_minute: int = 10 * 60
    size_filter: bool = True
    tags: frozenset[str] = frozenset()
    amended: bool = False  # Amendment 1: median over the 40 previous defined, non-zero moves


AUCTION_RULES: Final = (
    AuctionRule(id=AUCTION_ID, pairs=AUCTION_PAIRS),
    AuctionRule(
        id="AUCRV-1/Sa/pre",
        pairs=AUCTION_PAIRS,
        decision_minute=10 * 60 - 1,
        entry_minute=10 * 60,
        exit_minute=13 * 60 - 1,
        side=-1,
    ),
    AuctionRule(id="AUCRV-1/Sb/overnight", pairs=AUCTION_PAIRS, overnight=True, exit_minute=600),
    AuctionRule(
        id="AUCRV-1/Sc/10y30y", pairs={k: AUCTION_PAIRS[k] for k in ("10-Year", "30-Year")}
    ),
    AuctionRule(id="AUCRV-1/Sd/tn", pairs={"10-Year": ("TN", "ZF")}, first_day=TN_START),
)
RELEASE_RULES: Final = (
    ReleaseRule(id=RELEASE_ID),
    ReleaseRule(id="EVCRV-1/Sa/1130", exit_minute=11 * 60 + 30),
    ReleaseRule(id="EVCRV-1/Sb/5s30s", pair=("ZB", "ZF")),
    ReleaseRule(id="EVCRV-1/Sc/allmoves", size_filter=False),
    ReleaseRule(id="EVCRV-1/Sd/nfpcpi", tags=CPINF),
)
RELEASE_PAIRS: Final = tuple(dict.fromkeys(rule.pair for rule in RELEASE_RULES))
AMENDED_RULES: Final = (
    ReleaseRule(id=AMENDED_ID, amended=True),
    ReleaseRule(id="EVCRV-1/Saa/exit1130", exit_minute=11 * 60 + 30, amended=True),
    ReleaseRule(id="EVCRV-1/Sba/5s30s", pair=("ZB", "ZF"), amended=True),
    ReleaseRule(id="EVCRV-1/Sca/nofilter", size_filter=False, amended=True),
    ReleaseRule(id="EVCRV-1/Sda/nfpcpi", tags=CPINF, amended=True),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """Internal priced trade. Gross and costs are yield bp per USD 3k DV01 per leg."""

    order: Order
    entry: tuple[float, float]
    identity: tuple[int, int]
    gross_bp: float
    desk_bp: float
    stress_bp: float

    @property
    def net_bp(self) -> float:
        """Gross less four desk orders, in yield bp."""
        return self.gross_bp - self.desk_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Execution:
    """Filled trade or rejected execution with observable endpoint flags."""

    trade: Trade | None = None
    missing_entry: bool = False
    missing_exit: bool = False
    rolled: bool = False
    no_next_session: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """Trade-weighted statistics in yield bp at the fixed research size."""

    n_obs: int
    gross_bp_per_trade: float | None
    net_bp_per_trade: float | None
    stress_net_bp_per_trade: float | None
    gross_nw_t: float | None
    net_nw_t: float | None
    stress_net_nw_t: float | None
    gross_cost_ratio: float | None
    net_sd_bp: float | None
    net_ci95_bp: tuple[float, float] | None


def bar_close_ns(day: date, start_minute: int) -> int:
    """Return UTC ns when the named NY start-labelled bar finishes."""
    hour, minute = divmod(start_minute, 60)
    start = pd.Timestamp(datetime.combine(day, time(hour, minute), tzinfo=NY))
    return int(start.tz_convert("UTC").value) + MINUTE_NS


def _dev(day: date) -> bool:
    return DEV_START <= day < DEV_STOP


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def load_events(data: Path) -> tuple[list[Event], list[Event], dict[str, int]]:
    """Read dev-only scheduled events and count calendar ambiguities and duplicates."""
    nominal = [
        row
        for row in _csv(data / "calendars/coupon_auctions_to_2018.csv")
        if _dev(date.fromisoformat(row["auction_date"]))
        and row["security_type"] in {"Note", "Bond"}
        and row["inflation_index_security"] == row["floating_rate"] == "No"
        and row["closing_time_comp"] == "01:00 PM"
    ]
    selected = [row for row in nominal if row["security_term"] in AUCTION_PAIRS]
    auctions = sorted(
        (
            Event(day=date.fromisoformat(row["auction_date"]), group=row["security_term"])
            for row in selected
        ),
        key=lambda event: (event.day, int(event.group.split("-")[0])),
    )
    if len(set(auctions)) != len(auctions):
        raise ValueError("duplicate eligible auction date and tenor")
    release_rows = [
        row
        for row in _csv(data / "calendars/us_bls_0830.csv")
        if _dev(date.fromisoformat(row["date"]))
    ]
    if any(row["time_et"] != "08:30" for row in release_rows):
        raise ValueError("a development BLS row is outside the registered 08:30 clock")
    by_date: defaultdict[date, set[str]] = defaultdict(set)
    for row in release_rows:
        by_date[date.fromisoformat(row["date"])].add(row["event"])
    releases = [
        Event(day=day, group="+".join(sorted(tags)), tags=frozenset(tags))
        for day, tags in sorted(by_date.items())
    ]
    return (
        auctions,
        releases,
        {
            "auction_rows": len(auctions),
            "auction_reopenings_at_exact_terms": sum(row["reopening"] == "Yes" for row in selected),
            "excluded_10y_30y_remaining_term_rows": sum(
                row["security_term"].startswith(("9-Year ", "29-Year "))
                and row["reopening"] == "Yes"
                for row in nominal
            ),
            "release_rows": len(release_rows),
            "release_dates": len(releases),
        },
    )


def _ordinals(days: Sequence[date]) -> Ints:
    return np.fromiter((day.toordinal() for day in days), dtype=np.int64, count=len(days))


def _closes(days: Sequence[date], start_minute: int) -> Ints:
    return np.fromiter(
        (bar_close_ns(day, start_minute) for day in days), dtype=np.int64, count=len(days)
    )


def _tick_points(root: str) -> float:
    # All dev ZT session grids show the historical quarter of a 32nd (vs today's spec).
    return 1 / 128 if root == "ZT" else spec(root).tick


def _read_root(data: Path, root: str, rolls: pd.DataFrame) -> tuple[RootBars, dict[str, int]]:
    start = TN_START if root == "TN" else DEV_START
    raw = pd.read_parquet(
        data / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "symbol", *OHLC, "volume"],
        filters=[("session_date", ">=", start), ("session_date", "<", DEV_STOP)],
    )
    ts = pd.DatetimeIndex(raw["ts"]).as_unit("ns")
    if raw.empty or str(ts.tz) != "UTC" or ts.hasnans or not ts.is_unique:
        raise ValueError(f"{root} requires nonempty, unique UTC timestamps")
    if not ts.is_monotonic_increasing or np.any(ts.asi8 % MINUTE_NS):
        raise ValueError(f"{root} timestamps are unordered or off the minute grid")
    schedule = rolls.loc[rolls["root"].eq(root)].set_index("session_date")
    if not schedule.index.is_unique:
        raise ValueError(f"{root} has duplicate front entries in rolls.parquet")
    ids = raw["session_date"].map(schedule["front_id"])
    symbols = raw["session_date"].map(schedule["front_symbol"])
    if not ((raw["instrument_id"] == ids) & raw["symbol"].eq(symbols)).all():
        raise ValueError(f"{root} bars disagree with the dated front in rolls.parquet")
    prices = raw[OHLC].to_numpy(dtype=float)
    tick_units = prices / _tick_points(root)
    if not np.isfinite(prices).all() or (prices <= 0).any() or (raw["volume"] <= 0).any():
        raise ValueError(f"{root} has invalid OHLC or volume")
    if not np.array_equal(tick_units, np.rint(tick_units)):
        raise ValueError(f"{root} has OHLC off its historical stress tick grid")
    if ((prices[:, 1] < prices.max(axis=1)) | (prices[:, 2] > prices.min(axis=1))).any():
        raise ValueError(f"{root} has inconsistent high or low")
    raw_days = raw["session_date"].to_numpy(dtype="datetime64[D]").astype(np.int64)
    session_ord = raw_days + date(1970, 1, 1).toordinal()
    # Validate minimum observed grids separately in each dated contract/session.
    if (np.diff(session_ord) < 0).any():
        raise ValueError(f"{root} session dates are unordered")
    first = np.r_[0, np.flatnonzero(np.diff(session_ord)) + 1]
    by_bar = np.gcd.reduce(np.rint(tick_units).astype(np.int64), axis=1)
    observed_grids = np.gcd.reduceat(by_bar, first)
    codes, _ = pd.factorize(pd.MultiIndex.from_frame(schedule[["front_id", "front_symbol"]]))
    front = dict(zip(schedule.index, map(int, codes), strict=True))
    return RootBars(
        close_ns=ts.asi8 + MINUTE_NS,
        session_ord=session_ord,
        identity=raw["session_date"].map(front).to_numpy(dtype=np.int64),
        points=prices[:, 3].copy(),
        front=front,
    ), {
        "bars": len(raw),
        "sessions": len(first),
        "sessions_with_coarser_observed_grid": int(np.count_nonzero(observed_grids != 1)),
    }


def load_tape(data: Path) -> tuple[dict[str, RootBars], list[date], dict[str, dict[str, int]]]:
    """Validate manifest and front identities, then read only registered development bars."""
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    if manifest["span"] != [DEV_START.isoformat(), DEV_STOP.isoformat()]:
        raise ValueError("the extract must be the frozen development-only manifest")
    rolls = pd.read_parquet(
        data / "rolls.parquet", columns=["root", "session_date", "front_id", "front_symbol"]
    )
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    rolls = rolls.loc[(rolls["session_date"] >= DEV_START) & (rolls["session_date"] < DEV_STOP)]
    sessions = sorted(set(rolls.loc[rolls["root"].eq("ZN"), "session_date"]))
    loaded = {root: _read_root(data, root, rolls) for root in ROOTS}
    return {r: loaded[r][0] for r in ROOTS}, sessions, {r: loaded[r][1] for r in ROOTS}


def _long_bp(start: Floats, end: Floats, root: str) -> Floats:
    return (end / start - 1.0) * 10_000 / DURATION[root]


def _long_scalar_bp(start: float, end: float, root: str) -> float:
    return (end / start - 1.0) * 10_000 / DURATION[root]


def _market_bp(tape: Tape, root: str, days: Ints, a: Ints, b: Ints) -> Floats:
    first, first_id = tape[root].lookup(a, days)
    last, last_id = tape[root].lookup(b, days)
    return np.where(first_id == last_id, _long_bp(first, last, root), np.nan)


def prior_nonzero_median(curve_bp: Floats, window: int = SIGNAL_WINDOW) -> Floats:
    """Amendment 1 threshold: median |c5| of the previous `window` defined, non-zero moves.

    Strictly before each event; NaN until `window` such moves exist. Absent or zero moves are
    skipped rather than voiding the window.
    """
    absolute = np.abs(curve_bp)
    usable = np.isfinite(absolute) & (absolute > 0)
    medians = pd.Series(absolute[usable]).rolling(window, min_periods=window).median().to_numpy()
    before = np.cumsum(usable) - usable  # usable moves strictly before each event
    ready = before >= window
    out = np.full(len(curve_bp), np.nan)
    out[ready] = medians[before[ready] - 1]
    return out


def release_signals(
    tape: Tape, events: Sequence[Event], pair: Pair, *, amended: bool = False
) -> pd.DataFrame:
    """Compute c5 (long-tenor less short-tenor yield bp) and causal 40-event fade orders."""
    days = [event.day for event in events]
    ords = _ordinals(days)
    a, b = _closes(days, 8 * 60 + 29), _closes(days, 8 * 60 + 35)
    long, short = pair
    curve = _market_bp(tape, short, ords, a, b) - _market_bp(tape, long, ords, a, b)
    absolute = pd.Series(np.abs(curve))
    if amended:
        threshold = pd.Series(prior_nonzero_median(curve))
    else:
        threshold = absolute.shift(1).rolling(SIGNAL_WINDOW, min_periods=SIGNAL_WINDOW).median()
    side = np.sign(np.nan_to_num(curve, nan=0.0)).astype(np.int64)
    return pd.DataFrame(
        {
            "curve_bp": curve,
            "threshold_bp": threshold.to_numpy(dtype=float),
            "unfiltered": side,
            "filtered": np.where(absolute >= threshold, side, 0),
        },
        index=pd.to_datetime(b, utc=True, unit="ns"),
    )


def _signal_bar_missing(tape: Tape, events: Sequence[Event]) -> dict[str, dict[str, int]]:
    days = [event.day for event in events]
    ords = _ordinals(days)
    clocks = {"08:29": _closes(days, 8 * 60 + 29), "08:35": _closes(days, 8 * 60 + 35)}
    return {
        root: {
            label: int(np.isnan(tape[root].lookup(ns, ords)[0]).sum())
            for label, ns in clocks.items()
        }
        for root in sorted({root for pair in RELEASE_PAIRS for root in pair})
    }


def auction_orders(
    events: Sequence[Event], rule: AuctionRule, next_session: Mapping[date, date]
) -> list[Order]:
    """Return scheduled auction orders without consulting realized prices or results."""
    return [
        Order(
            event=event,
            pair=rule.pairs[event.group],
            side=rule.side,
            decision_ns=bar_close_ns(event.day, rule.decision_minute),
            entry_minute=rule.entry_minute,
            exit_minute=rule.exit_minute,
            exit_day=next_session.get(event.day) if rule.overnight else event.day,
        )
        for event in events
        if event.group in rule.pairs and event.day >= rule.first_day
    ]


def release_orders(
    events: Sequence[Event], signals: pd.DataFrame, rule: ReleaseRule
) -> tuple[list[Order], Counter[str]]:
    """Turn scheduled release signals into orders; missing moves never enter the threshold."""
    include = [i for i, event in enumerate(events) if not rule.tags or event.tags & rule.tags]
    selected = signals.iloc[include]
    valid = selected["curve_bp"].notna()
    nonzero = valid & selected["unfiltered"].ne(0)
    has_history = selected["threshold_bp"].notna() if rule.size_filter else valid
    side = selected["filtered" if rule.size_filter else "unfiltered"]
    positions = [
        Order(
            event=events[i],
            pair=rule.pair,
            side=int(direction),
            decision_ns=int(ts.value),
            entry_minute=8 * 60 + 36,
            exit_minute=rule.exit_minute,
            exit_day=events[i].day,
        )
        for i, ts, direction in zip(include, selected.index, side, strict=True)
        if direction
    ]
    indices = np.asarray(include, dtype=np.int64)
    # Under Amendment 1 a missing threshold can only mean fewer than 40 usable prior moves.
    early = indices >= 0 if rule.amended else indices < SIGNAL_WINDOW
    return positions, Counter(
        {
            "events": len(selected),
            "missing_signal": int((~valid).sum()),
            "zero_signal": int((valid & ~nonzero).sum()),
            "warmup": int((nonzero & ~has_history & early).sum()),
            "incomplete_history": int((nonzero & ~has_history & ~early).sum()),
            "below_threshold": int((nonzero & has_history & side.eq(0)).sum()),
        }
    )


def _stress_leg_bp(root: str, entry_points: float) -> float:
    tick_and_fees_points = _tick_points(root) + 2.50 / spec(root).point_usd
    return tick_and_fees_points * 10_000 / (entry_points * DURATION[root])


def _switched(front: Mapping[date, int], before: date, after: date) -> bool:
    return before in front and after in front and front[before] != front[after]


def execute(order: Order, tape: Tape, round_trip_bp: Mapping[str, float]) -> Execution:
    """Settle an exact close-to-close order in yield bp, with both legs fixed over the hold."""
    if order.exit_day is None:
        return Execution(no_next_session=True)
    entry_ns = bar_close_ns(order.event.day, order.entry_minute)
    exit_ns = bar_close_ns(order.exit_day, order.exit_minute)
    if not order.decision_ns + MINUTE_NS <= entry_ns < exit_ns:
        raise ValueError("order requires a full bar of decision latency and a later exit")
    first, second = order.pair
    a, b = (tape[root].mark(entry_ns, order.event.day) for root in order.pair)
    c, d = (tape[root].mark(exit_ns, order.exit_day) for root in order.pair)
    rolled = any(
        _switched(tape[root].front, order.event.day, order.exit_day) for root in order.pair
    )
    if a is None or b is None or c is None or d is None or rolled:
        return Execution(missing_entry=a is None or b is None, missing_exit=c is None or d is None,
                         rolled=rolled)  # fmt: skip
    gross = order.side * (_long_scalar_bp(a[0], c[0], first) - _long_scalar_bp(b[0], d[0], second))
    return Execution(
        trade=Trade(
            order=order,
            entry=(a[0], b[0]),
            identity=(a[1], b[1]),
            gross_bp=gross,
            desk_bp=round_trip_bp[first] + round_trip_bp[second],
            stress_bp=_stress_leg_bp(first, a[0]) + _stress_leg_bp(second, b[0]),
        )
    )


def book(
    orders: Sequence[Order],
    tape: Tape,
    round_trip_bp: Mapping[str, float],
    selected: Mapping[str, int],
) -> tuple[list[Trade], dict[str, int]]:
    """Execute the selected orders and count missing/rolled fills, including overlapping flags."""
    fills = [execute(order, tape, round_trip_bp) for order in orders]
    trades = [fill.trade for fill in fills if fill.trade is not None]
    return trades, dict(selected) | {
        "orders": len(orders),
        "trades": len(trades),
        "unfilled": len(orders) - len(trades),
        "missing_entry": sum(fill.missing_entry for fill in fills),
        "missing_exit": sum(fill.missing_exit for fill in fills),
        "rolled": sum(fill.rolled for fill in fills),
        "no_next_session": sum(fill.no_next_session for fill in fills),
    }


def _stats(values: Floats) -> tuple[float | None, float | None, tuple[float, float] | None]:
    if not len(values):
        return None, None, None
    mean = float(values.mean())
    se = nw_se(values, lag=5)
    if not math.isfinite(se):
        return mean, None, None
    return mean, mean / se, (mean - 1.96 * se, mean + 1.96 * se)


def _summary(gross: Floats, desk: Floats, stress: Floats) -> Summary:
    net = gross - desk
    gross_mean, gross_t, _ = _stats(gross)
    net_mean, net_t, ci = _stats(net)
    stress_mean, stress_t, _ = _stats(gross - stress)
    ratio = float(gross.sum() / desk.sum()) if desk.sum() > 0 else None
    return Summary(
        n_obs=len(gross),
        gross_bp_per_trade=gross_mean,
        net_bp_per_trade=net_mean,
        stress_net_bp_per_trade=stress_mean,
        gross_nw_t=gross_t,
        net_nw_t=net_t,
        stress_net_nw_t=stress_t,
        gross_cost_ratio=ratio,
        net_sd_bp=float(net.std(ddof=1)) if len(net) > 1 else None,
        net_ci95_bp=ci,
    )


def summarize(trades: Sequence[Trade]) -> Summary:
    """Report gross, desk and stress trade means, with Bartlett NW t at lag five."""
    return _summary(
        np.array([t.gross_bp for t in trades]),
        np.array([t.desk_bp for t in trades]),
        np.array([t.stress_bp for t in trades]),
    )


def _periods(trades: Sequence[Trade], groups: Mapping[str, tuple[int, int]]) -> dict[str, Summary]:
    return {
        label: summarize([t for t in trades if a <= t.order.event.day.year <= b])
        for label, (a, b) in groups.items()
    }


def _share(values: Sequence[float], total: float) -> float | None:
    return math.fsum(values) / total if total != 0 else None


def concentration(trades: Sequence[Trade]) -> dict[str, object]:
    """Measure signed net concentration and recompute stats after removing large winners."""
    days: defaultdict[date, float] = defaultdict(float)
    years: defaultdict[int, float] = defaultdict(float)
    for trade in trades:
        days[trade.order.event.day] += trade.net_bp
        years[trade.order.event.day.year] += trade.net_bp
    ranked = sorted(range(len(trades)), key=lambda i: trades[i].net_bp, reverse=True)
    winners = [trades[i].net_bp for i in ranked[:5]]
    total = math.fsum(trade.net_bp for trade in trades)
    winning_total = math.fsum(trade.net_bp for trade in trades if trade.net_bp > 0)
    best_year = max(years, key=lambda year: (years[year], -year), default=None)
    removed = set(ranked[: math.ceil(0.01 * len(trades))])
    leave_out = {
        str(year): asdict(summarize([t for t in trades if t.order.event.day.year != year]))
        for year in sorted(years)
    }
    return {
        "net_total_positive": total > 0,
        "top5_signed_net_share": _share(winners, total) if winners else None,
        "top5_share_of_winning_net": _share([x for x in winners if x > 0], winning_total),
        "best_event_signed_net_share": _share(winners[:1], total) if winners else None,
        "best_day_signed_net_share": _share([max(days.values())], total) if days else None,
        "best_year": best_year,
        "without_best_year": leave_out[str(best_year)] if best_year is not None else None,
        "leave_one_year_out": leave_out,
        "top_one_percent_removed": len(removed),
        "without_top_one_percent": asdict(
            summarize([t for i, t in enumerate(trades) if i not in removed])
        ),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class PathClock:
    """A plotted minute offset from order entry or exit, with optional overnight alignment."""

    anchor: str
    minutes: int


class ImpulsePoint(TypedDict):
    """One aggregate impulse mark in yield bp, including its contributing trade count."""

    anchor: str
    minutes: int
    n_obs: int
    gross_bp: float | None
    ci95_bp: tuple[float, float] | None


def _path_clocks(entry: int, exit: int, *, overnight: bool, context: bool) -> list[PathClock]:
    if overnight:
        return [PathClock(anchor="entry", minutes=m) for m in range(0, 240, 15)] + [
            PathClock(anchor="exit", minutes=m) for m in range(-16 * 60, 1, 15)
        ]
    duration = exit - entry
    inside = [*range(0, duration, 15), duration]
    if context:
        inside = [*range(-60, 0, 15), *inside, *(duration + m for m in range(15, 61, 15))]
    return [PathClock(anchor="entry", minutes=m) for m in inside]


def _path_value(tape: Tape, trade: Trade, clock: PathClock) -> float | None:
    order = trade.order
    day = order.event.day if clock.anchor == "entry" else order.exit_day
    if day is None:
        return None
    minute = order.entry_minute if clock.anchor == "entry" else order.exit_minute
    moment = bar_close_ns(day, minute) + clock.minutes * MINUTE_NS
    first, second = (tape[root].mark(moment, day) for root in order.pair)
    if first is None or second is None or (first[1], second[1]) != trade.identity:
        return None
    a, b = order.pair
    return order.side * (
        _long_scalar_bp(trade.entry[0], first[0], a) - _long_scalar_bp(trade.entry[1], second[0], b)
    )


def impulse(tape: Tape, trades: Sequence[Trade], clocks: Sequence[PathClock]) -> list[ImpulsePoint]:
    """Mean gross signed path in yield bp, at exact marks on each filled-trade cohort."""
    path: list[ImpulsePoint] = []
    for clock in clocks:
        values = np.array(
            [value for trade in trades if (value := _path_value(tape, trade, clock)) is not None]
        )
        mean, _, ci = _stats(values)
        if len(values) and clock.anchor == "entry" and clock.minutes == 0:
            ci = (0.0, 0.0)
        path.append(
            ImpulsePoint(
                anchor=clock.anchor,
                minutes=clock.minutes,
                n_obs=len(values),
                gross_bp=mean,
                ci95_bp=ci,
            )
        )
    return path


def _pca_slope(tape: Tape, sessions: Sequence[date]) -> dict[date, Floats]:
    # A prior-session panel uses intraday differences and never splices a roll or a daily break.
    ords = _ordinals(sessions)
    a, b = _closes(sessions, 10 * 60), _closes(sessions, 14 * 60)
    y = -np.column_stack([_market_bp(tape, root, ords, a, b) for root in PCA_ROOTS])
    loadings = {}
    for i, day in enumerate(sessions):
        prior = y[max(0, i - PCA_WINDOW) : i]
        complete = prior[np.isfinite(prior).all(axis=1)]
        if len(complete) >= PCA_MINIMUM:
            _, basis = np.linalg.eigh(np.cov(complete, rowvar=False))
            slope = basis[:, -2]
            loadings[day] = slope if slope[-1] >= slope[0] else -slope
    return loadings


def _window_yield_bp(tape: Tape, root: str, order: Order) -> float:
    if order.exit_day is None:
        return math.nan
    a = tape[root].mark(bar_close_ns(order.event.day, order.entry_minute), order.event.day)
    b = tape[root].mark(bar_close_ns(order.exit_day, order.exit_minute), order.exit_day)
    if a is None or b is None or a[1] != b[1]:
        return math.nan
    return -_long_scalar_bp(a[0], b[0], root)


def exposure(tape: Tape, trades: Sequence[Trade], pca: Mapping[date, Floats]) -> dict[str, object]:
    """Estimate ex-post H1 P&L exposures and level-residual trade stats from causal inputs."""
    y = np.array([[_window_yield_bp(tape, root, t.order) for root in PCA_ROOTS] for t in trades])
    if len(y) == 0:
        y = y.reshape(0, len(PCA_ROOTS))
    level = y[:, PCA_ROOTS.index("ZN")]
    slope = np.array(
        [
            float(row @ pca[t.order.event.day]) if t.order.event.day in pca else math.nan
            for t, row in zip(trades, y, strict=True)
        ]
    )
    net = np.array([t.net_bp for t in trades])
    lmask = np.isfinite(level)
    both = lmask & np.isfinite(slope)
    joint = None
    if both.sum() >= 3:
        design = np.column_stack((np.ones(int(both.sum())), level[both], slope[both]))
        coefficients, _, rank, _ = np.linalg.lstsq(design, net[both], rcond=None)
        if rank == 3:
            joint = dict(
                zip(
                    ("intercept_bp", "level_beta", "slope_beta"),
                    map(float, coefficients),
                    strict=True,
                )
            )
    level_beta, residual = None, None
    level_values = level[lmask]
    if len(level_values) >= 2 and level_values.std() > 0:
        demeaned = level_values - level_values.mean()
        level_beta = float(demeaned @ net[lmask] / (demeaned @ demeaned))
        usable = [t for t, ok in zip(trades, lmask, strict=True) if ok]
        residual = asdict(
            _summary(
                np.array([t.gross_bp for t in usable]) - level_beta * level_values,
                np.array([t.desk_bp for t in usable]),
                np.array([t.stress_bp for t in usable]),
            )
        )
    return {
        "level_n": int(lmask.sum()),
        "joint_n": int(both.sum()),
        "level_only_beta": level_beta,
        "net_joint_regression": joint,
        "level_residual": residual,
    }


def _selection_same(
    tape: Tape,
    events: Sequence[Event],
    baseline: Mapping[Pair, pd.DataFrame],
    cut: int,
    *,
    amended: bool,
) -> None:
    cutoff = pd.Timestamp(cut, unit="ns", tz="UTC")
    for pair, expected in baseline.items():
        replay = release_signals(tape, events, pair, amended=amended)
        pd.testing.assert_frame_equal(replay.loc[:cutoff], expected.loc[:cutoff], check_exact=True)


def audit_causality(
    tape: Tape,
    releases: Sequence[Event],
    baseline: Mapping[Pair, pd.DataFrame],
    auction_decisions: Sequence[int],
    *,
    amended: bool = False,
) -> dict[str, int]:
    """Physically corrupt each later loaded close and identity at every decision cutoff."""
    release_cuts = set(map(int, _closes([event.day for event in releases], 8 * 60 + 35)))
    cuts = set(auction_decisions) | release_cuts
    copy = {
        root: replace(bars, points=bars.points.copy(), identity=bars.identity.copy())
        for root, bars in tape.items()
    }
    cursor = {root: len(bars.close_ns) for root, bars in copy.items()}
    rng = np.random.default_rng(20261207)
    checks = 0
    # Each iteration changes the next strip of rows. All later strips remain corrupted.
    for cut in sorted(cuts, reverse=True):
        for root, bars in copy.items():
            first = int(np.searchsorted(bars.close_ns, cut, side="right"))
            block = slice(first, cursor[root])
            bars.points[block] = 3.7 * bars.points[block] + rng.uniform(
                1, 31, size=cursor[root] - first
            )
            bars.identity[block] = -bars.identity[block] - 2
            cursor[root] = first
        checks += sum(len(bars.close_ns) - cursor[root] for root, bars in copy.items())
        _selection_same(copy, releases, baseline, cut, amended=amended)
    return {
        "all_cutoffs": len(cuts),
        "release_cutoffs": len(release_cuts),
        "calendar_only_auction_cutoffs": len(set(auction_decisions)),
        "distinct_bars_corrupted": sum(len(bars.close_ns) - cursor[r] for r, bars in copy.items()),
        "suffix_bars_checked_across_cutoffs": checks,
        "curve_pairs": len(baseline),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Power:
    """Development-rate validation power projection, using no validation prices."""

    projected_trades: float
    mde_bp: float | None
    mde_80pct_two_sided_bp: float | None


def project_power(summary: Summary) -> Power:
    """Project four years at the observed trade rate and PROCESS's two-SE MDE."""
    years = (DEV_STOP - DEV_START).days / 365.2425
    n = VALIDATION_YEARS * summary.n_obs / years
    se = summary.net_sd_bp / math.sqrt(n) if summary.net_sd_bp is not None and n > 0 else None
    return Power(
        projected_trades=n,
        mde_bp=2 * se if se is not None else None,
        mde_80pct_two_sided_bp=2.8016 * se if se is not None else None,
    )


def gate(summary: Summary, periods: Mapping[str, Summary]) -> dict[str, bool]:
    """Evaluate the batch's four conjunctive L1 gates on H1 only."""
    signs = {period: (s.net_bp_per_trade or 0.0) > 0 for period, s in periods.items()}
    mde = project_power(summary).mde_bp
    return {
        "net_nw_t_ge_2": summary.net_nw_t is not None and summary.net_nw_t >= 2.0,
        "positive_at_least_two_subperiods_and_2016_18": sum(signs.values()) >= 2
        and signs["2016-18"],
        "gross_ge_3x_desk_round_trip": summary.gross_cost_ratio is not None
        and summary.gross_cost_ratio >= 3,
        "validation_mde_le_dev_net_mean": mde is not None
        and summary.net_bp_per_trade is not None
        and mde <= summary.net_bp_per_trade,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """One variant's development fills and its event-to-execution counts."""

    id: str
    orders: Sequence[Order]
    trades: Sequence[Trade]
    counts: Mapping[str, int]
    groups: Sequence[str]
    summary: Summary


def _evaluate(
    cid: str,
    orders: Sequence[Order],
    tape: Tape,
    costs: Mapping[str, float],
    selected: Mapping[str, int],
    *,
    groups: Sequence[str],
) -> Evaluation:
    trades, counts = book(orders, tape, costs, selected)
    return Evaluation(
        id=cid,
        orders=orders,
        trades=trades,
        counts=counts,
        groups=groups,
        summary=summarize(trades),
    )


def _holm(evaluations: Sequence[Evaluation]) -> dict[str, dict[str, float | None]]:
    raw = [
        float(norm.sf(t)) if (t := e.summary.net_nw_t) is not None else None for e in evaluations
    ]
    # Retain all four registered hypotheses, even if one has insufficient observations.
    _, adjusted, _, _ = multipletests([p if p is not None else 1.0 for p in raw], method="holm")
    return {
        e.id: {"p_one_sided": p, "p_holm": float(a)}
        for e, p, a in zip(evaluations, raw, adjusted, strict=True)
    }


def _variant_clocks(variant: Evaluation) -> list[PathClock]:
    if not variant.orders:
        return []
    order = variant.orders[0]
    return _path_clocks(
        order.entry_minute,
        order.exit_minute,
        overnight=variant.id == "AUCRV-1/Sb/overnight",
        context=variant.id in H1_IDS,
    )


def _variant_result(
    variant: Evaluation, path: Sequence[ImpulsePoint], *, release: bool
) -> dict[str, object]:
    trades = variant.trades
    years = {str(year): (year, year) for year in range(DEV_START.year, DEV_STOP.year)}
    return {
        "summary": asdict(variant.summary),
        "counts": dict(variant.counts),
        "by_year": {k: asdict(v) for k, v in _periods(trades, years).items()},
        "by_subperiod": {k: asdict(v) for k, v in _periods(trades, SUBPERIODS).items()},
        "by_regime": {k: asdict(v) for k, v in _periods(trades, PERIODS).items()},
        "by_release_type" if release else "by_auction_tenor": {
            group: asdict(summarize([t for t in trades if t.order.event.group == group]))
            for group in variant.groups
        },
        "concentration": concentration(trades),
        "validation_projection": asdict(project_power(variant.summary)),
        "impulse": path,
    }


class Trial(TypedDict):
    """One canonical candidate/development record with the associated gross-edge metrics."""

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
    metrics: dict[str, float | None]


def _trial(cid: str, summary: Summary, code: str, note: str, run_id: str = RUN_ID) -> Trial:
    trial = Trial(
        candidate_id=cid,
        run_id=run_id,
        sample="development",
        metric="gross_bp_per_trade",
        value=summary.gross_bp_per_trade,
        unit="bp",
        n_obs=summary.n_obs,
        cost_id=COST_ID,
        code=code,
        status="ok" if summary.n_obs else "failed",
        note=note,
        metrics={
            "gross_nw_t": summary.gross_nw_t,
            "gross_cost_ratio": summary.gross_cost_ratio,
            "net_bp_per_trade": summary.net_bp_per_trade,
            "net_nw_t": summary.net_nw_t,
            "stress_net_bp_per_trade": summary.stress_net_bp_per_trade,
        },
    )
    if problems := decisions.validate_trial(trial):
        raise ValueError(f"invalid trial record: {cid}, {problems}")
    return trial


def _card(
    variants: Sequence[Evaluation],
    tape: Tape,
    costs: Mapping[str, float],
    pca: Mapping[date, Floats],
    code: str,
    *,
    run_id: str = RUN_ID,
) -> tuple[dict[str, object], list[Trial], dict[str, list[ImpulsePoint]]]:
    primary, *secondary = variants
    release = primary.id in RELEASE_H1_IDS
    rules = gate(primary.summary, _periods(primary.trades, SUBPERIODS))
    holm = _holm(secondary)
    verdict = "pass" if all(rules.values()) else "fail"
    clocks = _variant_clocks(primary)
    pooled = impulse(tape, primary.trades, clocks)
    cards = {primary.id: _variant_result(primary, pooled, release=release)}
    cards.update(
        {
            variant.id: _variant_result(
                variant, impulse(tape, variant.trades, _variant_clocks(variant)), release=release
            )
            for variant in secondary
        }
    )
    regimes = {
        label: impulse(
            tape, [t for t in primary.trades if a <= t.order.event.day.year <= b], clocks
        )
        for label, (a, b) in PERIODS.items()
    }
    later = [replace(order, entry_minute=order.entry_minute + 1) for order in primary.orders]
    delayed, counts = book(later, tape, costs, Counter(events=primary.counts["events"]))
    common = {t.order.event for t in delayed} & {t.order.event for t in primary.trades}
    label = primary.id.split("/")[1]
    records = [_trial(primary.id, primary.summary, code, f"{label} L0 {verdict}", run_id)]
    records += [
        _trial(
            e.id,
            e.summary,
            code,
            f"Registered secondary, net one-sided Holm p={holm[e.id]['p_holm']}",
            run_id,
        )
        for e in secondary
    ]
    if not release:
        records += [
            _trial(
                f"AUCRV-1/H1/{root.lower()}",
                summarize([t for t in primary.trades if t.order.event.group == tenor]),
                code,
                f"H1 diagnostic, {tenor} auctions",
            )
            for tenor, (root, _) in AUCTION_PAIRS.items()
        ]
    return (
        {
            "h1": primary.id,
            "verdict": verdict,
            "gates": rules,
            "secondary_holm": holm,
            "variants": cards,
            "exposure": exposure(tape, primary.trades, pca),
            "h1_impulse_by_regime": regimes,
            "entry_one_bar_later": {
                "counts": counts,
                "full_sample": asdict(summarize(delayed)),
                "matched_h1": asdict(
                    summarize([t for t in primary.trades if t.order.event in common])
                ),
                "matched_later": asdict(summarize([t for t in delayed if t.order.event in common])),
            },
        },
        records,
        {"Pooled": pooled, **regimes},
    )


def _plot_path(
    paths: Mapping[str, list[ImpulsePoint]], title: str, exit_offset: int, path: Path
) -> None:
    fig, ax = plt.subplots(figsize=(8.8, 4.1), layout="constrained")
    palette = ("#172742", "#017775", "#ab4e25")
    for (name, values), color in zip(paths.items(), palette, strict=True):
        x = np.array([p["minutes"] for p in values], dtype=float)
        y = np.array([p["gross_bp"] for p in values], dtype=float)
        bands = np.array([p["ci95_bp"] or (math.nan, math.nan) for p in values], dtype=float)
        if len(x):
            ax.plot(x, y, color=color, lw=2.0, marker="o", ms=2.6, label=name)
            ax.fill_between(x, bands[:, 0], bands[:, 1], color=color, alpha=0.10, linewidth=0)
    ax.axhline(0, color="#687586", linewidth=0.8)
    ax.axvline(0, color="#687586", linewidth=0.8, linestyle="--")
    ax.axvline(exit_offset, color="#687586", linewidth=0.8, linestyle="--")
    ax.set(title=title, xlabel="Minutes from entry bar close", ylabel="Mean gross P&L (yield bp)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(handles, labels, frameon=False)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _release_variants(
    releases: Sequence[Event],
    signals: Mapping[Pair, pd.DataFrame],
    rules: Sequence[ReleaseRule],
    tape: Tape,
    costs: Mapping[str, float],
) -> list[Evaluation]:
    variants = []
    for rule in rules:
        orders, selected = release_orders(releases, signals[rule.pair], rule)
        groups = sorted({e.group for e in releases if not rule.tags or e.tags & rule.tags})
        variants.append(_evaluate(rule.id, orders, tape, costs, selected, groups=groups))
    return variants


def admitted_by_year(releases: Sequence[Event], signals: pd.DataFrame) -> dict[str, dict[str, int]]:
    """Count release dates, usable moves, defined thresholds and admitted fades per year."""
    frame = pd.DataFrame(
        {
            "year": [event.day.year for event in releases],
            "release_dates": 1,
            "nonzero_signal": (
                signals["curve_bp"].notna() & signals["unfiltered"].ne(0)
            ).to_numpy(),
            "threshold_defined": signals["threshold_bp"].notna().to_numpy(),
            "admitted": signals["filtered"].ne(0).to_numpy(),
        }
    )
    table = frame.groupby("year").sum().astype(int)
    return {str(year): {str(k): int(v) for k, v in row.items()} for year, row in table.iterrows()}


def amendment_1(
    releases: Sequence[Event],
    strict: Mapping[Pair, pd.DataFrame],
    *,
    tape: Tape,
    costs: Mapping[str, float],
    pca: Mapping[date, Floats],
    code: str,
    out: Path,
) -> tuple[dict[str, object], list[Trial]]:
    """Run J4's H1 and secondaries under the amended threshold (batch file, Amendment 1)."""
    signals = {pair: release_signals(tape, releases, pair, amended=True) for pair in RELEASE_PAIRS}
    variants = _release_variants(releases, signals, AMENDED_RULES, tape, costs)
    causality = audit_causality(tape, releases, signals, [], amended=True)
    analysis, rows, paths = _card(variants, tape, costs, pca, code, run_id=AMENDED_RUN_ID)
    _plot_path(paths, "EVCRV-1 H1a (Amendment 1) · P&L around entry and exit", 84,
               out / "evcrv-1_h1a_impulse.png")  # fmt: skip
    pair = AMENDED_RULES[0].pair
    return {
        "run_id": AMENDED_RUN_ID,
        "code": code,
        "rule": "threshold = median |c5| of the 40 previous release dates with a defined, "
        "non-zero c5 on the same pair (strictly before the event)",
        "strict_rows_code": STRICT_CODE,
        "causality": causality,
        "h1_admitted_by_year": admitted_by_year(releases, signals[pair]),
        "strict_h1_admitted_by_year": admitted_by_year(releases, strict[pair]),
        "cards": {"EVCRV-1": analysis},
    }, rows


def main() -> None:
    """Run both development screens and write only aggregate artifacts beside this script."""
    matplotlib.use("Agg")
    data = Path(os.environ["USTALPHA_DATA_DIR"])
    out = Path(__file__).resolve().parent
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    auctions, releases, calendar_counts = load_events(data)
    tape, sessions, quality = load_tape(data)
    models = desk_cost.load(data / "desk_cost.toml")
    costs = {root: models[root].round_trip_bp(desk_cost.DECISION_K) for root in ROOTS}
    next_session = dict(pairwise(sessions))
    signals = {pair: release_signals(tape, releases, pair) for pair in RELEASE_PAIRS}
    auction_variants = []
    for rule in AUCTION_RULES:
        orders = auction_orders(auctions, rule, next_session)
        auction_variants.append(
            _evaluate(
                rule.id, orders, tape, costs, Counter(events=len(orders)), groups=tuple(rule.pairs)
            )
        )
    release_variants = _release_variants(releases, signals, RELEASE_RULES, tape, costs)
    causality = audit_causality(
        tape, releases, signals, [o.decision_ns for e in auction_variants for o in e.orders]
    )
    pca = _pca_slope(tape, sessions)
    results = {}
    trials = []
    for cid, variants, exit_offset in (
        ("AUCRV-1", auction_variants, 119),
        ("EVCRV-1", release_variants, 84),
    ):
        analysis, rows, paths = _card(variants, tape, costs, pca, STRICT_CODE)
        results[cid] = analysis
        trials.extend(rows)
        _plot_path(
            paths,
            f"{cid} H1 · P&L around entry and exit",
            exit_offset,
            out / f"{cid.lower()}_impulse.png",
        )
    amended, amended_rows = amendment_1(
        releases, signals, tape=tape, costs=costs, pca=pca, code=code, out=out
    )
    trials.extend(amended_rows)
    report = {
        "run_id": RUN_ID,
        "code": STRICT_CODE,
        "sample": "development",
        "unit": UNIT,
        "cost_id": COST_ID,
        "development_sessions": [DEV_START.isoformat(), "2018-12-31"],
        "validation_projection_years": VALIDATION_YEARS,
        "calendar": calendar_counts,
        "bars": quality,
        "missing_release_signal_bars": _signal_bar_missing(tape, releases),
        "causality": causality,
        "cards": results,
        "amendment_1": amended,
    }
    (out / "results.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (out / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
