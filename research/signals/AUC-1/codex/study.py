#!/usr/bin/env python3
"""Recompute AUC-1 with the Round 2 conventions and select AUC-1b on development.

Run from the worktree root with `.venv/bin/python -B research/signals/AUC-1/codex/study.py`.
`--self-check-only` runs the synthetic timing, cost and inference checks without the extract.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import tempfile
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import product
from pathlib import Path
from typing import Any, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import auc1

type Json = dict[str, Any]
type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type SessionKey = tuple[str, date]
type Requests = dict[SessionKey, set[Leg]]

# Source: AUC-1 v1 pre-registration and contribution brief, 2026-11-30.
NY = "America/New_York"
OUT = Path(__file__).resolve().parent
DEVELOPMENT = "development"
VALIDATION = "validation"
WINDOW_NAMES = (DEVELOPMENT, VALIDATION)
TN_START = date(2016, 1, 12)
DURATIONS = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE_USD = {root: 200_000 if root == "ZT" else 100_000 for root in DURATIONS}
FEE_USD = 2.50
PRIMARY_MAP = {5: "ZF", 7: "ZN", 10: "ZN", 20: "ZB", 30: "UB"}
GRID_MAPS = (
    (2, "ZT"),
    (3, "ZT"),
    (5, "ZF"),
    (7, "ZN"),
    (10, "ZN"),
    (10, "TN"),
    (30, "UB"),
    (30, "ZB"),
)
SPILLOVER_ROOTS = ("ZF", "ZB", "UB")
SMALL_VALUE_TEST = "2021-12-02/13:00/912810TC2"
MIN_NS = 60_000_000_000
SECOND_NS = 1_000_000_000
PATH_MINUTES = np.arange(-180, 186, dtype=np.int64)
RESULT_COLUMNS = (
    "total_tendered",
    "total_accepted",
    "bid_to_cover_ratio",
    "high_yield",
    "avg_med_yield",
    "low_yield",
    "int_rate",
    "primary_dealer_accepted",
    "direct_bidder_accepted",
    "indirect_bidder_accepted",
    "soma_accepted",
)
PNL_COLUMNS = (
    "pre_leg_bp",
    "post_leg_bp",
    "pre_cost_bp",
    "post_cost_bp",
    "gross_bp",
    "net_bp",
    "cost_bp",
    "pre_leg_pbps",
    "post_leg_pbps",
    "gross_pbps",
    "net_pbps",
    "cost_pbps",
    "gross_usd",
    "net_usd",
    "cost_usd",
)


@dataclass(frozen=True)
class Window:
    """Inclusive auction date bounds."""

    start: date
    end: date

    def contains(self, day: date) -> bool:
        """Return whether a New York session date is inside the window."""
        return self.start <= day <= self.end

    @property
    def years(self) -> float:
        """Return elapsed calendar years, including both boundary days."""
        return ((self.end - self.start).days + 1) / 365.25


@dataclass(frozen=True)
class Auction:
    """Auction calendar fields available before the competitive close."""

    day: date
    close_et: str
    close_utc: pd.Timestamp
    kind: str
    tenor_years: int
    reopening: bool
    cusip: str

    @property
    def key(self) -> str:
        """Return a stable identifier, including the scheduled time and CUSIP."""
        return f"{self.day}/{self.close_et}/{self.cusip}"

    def label(self) -> Json:
        """Return calendar fields for the audit tables."""
        return {
            "auction_key": self.key,
            "date": str(self.day),
            "close_et": self.close_et,
            "kind": self.kind,
            "tenor_years": self.tenor_years,
            "reopening": self.reopening,
        }


@dataclass(frozen=True)
class QualityRule:
    """A dated extract quality exclusion, inclusive in New York session dates."""

    window: Window
    root: str
    reason: str


@dataclass(frozen=True)
class Calendar:
    """Session and quality screens used to define the retrospective samples."""

    sessions: frozenset[date]
    full_sessions: frozenset[date]
    statements: frozenset[date]
    minutes: frozenset[date]
    month_ends: frozenset[date]
    degraded: frozenset[date]
    quality: tuple[QualityRule, ...]

    def exclusions(self, day: date, root: str) -> list[str]:
        """Return all day-level exclusions for a specific root and session."""
        reasons = []
        if day in self.statements:
            reasons.append("fomc_statement")
        if day not in self.sessions:
            reasons.append("no_zn_session")
        elif day not in self.full_sessions:
            reasons.append("early_close_zn_no_trade_after_14_et")
        if day in self.degraded:
            reasons.append("databento_degraded")
        if any(rule.window.contains(day) and rule.root in ("*", root) for rule in self.quality):
            reasons.append("quality_csv_exclude")
        return reasons


@dataclass(frozen=True)
class Contract:
    """The front contract for an entire root-session, with dated tick in price points."""

    instrument_id: int
    symbol: str
    tick_px: float


@dataclass(frozen=True)
class Leg:
    """Start and exclusive deadline in minutes relative to the close, and signed position."""

    start_min: int
    end_min: int
    position: int


@dataclass(frozen=True)
class Spec:
    """One grid cell or the primary specification."""

    leg: str
    length_min: int
    post_start_min: int

    @property
    def both_legs(self) -> tuple[Leg, Leg]:
        """Return the pre and post windows used for the four-price eligibility screen."""
        return (
            Leg(-self.length_min, -1, -1),
            Leg(self.post_start_min, self.post_start_min + self.length_min, 1),
        )

    def params(self, tenor_years: int, root: str) -> Json:
        """Return the clock parameters and any inactive window used for coverage."""
        pre, post = self.both_legs
        return {
            "leg": self.leg,
            "tenor_years": tenor_years,
            "root": root,
            "length_min": self.length_min,
            "pre_entry_min": pre.start_min,
            "pre_exit_min": pre.end_min,
            "post_start_min": post.start_min if self.leg != "pre" else None,
            "post_exit_min": post.end_min if self.leg != "pre" else None,
            "inactive_coverage_window_min": {
                "pre": [post.start_min, post.end_min],
                "post": [pre.start_min, pre.end_min],
            }.get(self.leg),
        }


PRIMARY = Spec("both", 180, 5)
PRE, POST = PRIMARY.both_legs
DELAYED_POST = Leg(15, POST.end_min, 1)
GRID_LENGTHS_MIN = (30, 60, 120, 180)
GRID = (
    *(Spec("pre", length_min, POST.start_min) for length_min in GRID_LENGTHS_MIN),
    *(Spec(*item) for item in product(("post", "both"), GRID_LENGTHS_MIN, (2, 5, 10))),
)


@dataclass(frozen=True)
class Proposal:
    """One calendar-only, single-round-trip AUC-1b candidate."""

    tenor_roots: tuple[tuple[int, str], ...]
    reopenings_only: bool
    leg: Leg

    def params(self) -> Json:
        """Return the event universe and the signed clock, in minutes from the close."""
        return {
            "tenor_to_root": {str(tenor): root for tenor, root in self.tenor_roots},
            "event_type": "reopening" if self.reopenings_only else "new_issue_or_reopening",
            "fomc_minutes_excluded": True,
            "position": "short" if self.leg.position < 0 else "long",
            "entry_min_from_close": self.leg.start_min,
            "exit_min_from_close": self.leg.end_min,
        }


# Fixed before recomputing Round 2 returns. The order also breaks exact ties in development NW t.
PROPOSALS = tuple(
    Proposal(*item)
    for item in product(
        (((10, "TN"),), ((10, "UB"),), ((30, "UB"),), ((10, "UB"), (30, "UB"))),
        (False, True),
        (PRE, Leg(-120, -1, -1), Leg(-60, -1, -1), Leg(-30, -1, -1), Leg(5, 15, 1), Leg(5, 30, 1)),
    )
)


@dataclass(frozen=True)
class Tape:
    """One session's ordered trade seconds, in UTC ns, and open and close in price points."""

    ts_ns: IntArray
    open_px: FloatArray
    close_px: FloatArray


@dataclass(frozen=True)
class Entry:
    """A fill at the first trade's open and the signed calendar position."""

    ts_ns: int
    px: float
    position: int


@dataclass(frozen=True)
class Fill:
    """A round trip, with entry at the open and exit at the close of a trade second."""

    entry: Entry
    exit_ns: int
    exit_px: float

    @property
    def gross_pbps(self) -> float:
        """Return signed gross P&L as price bps of the entry price."""
        return self.entry.position * 10_000 * (self.exit_px - self.entry.px) / self.entry.px


@dataclass(frozen=True)
class SessionPrices:
    """Validated price windows and optional yield-equivalent path for one root-session."""

    contract: Contract | None
    fills: dict[Leg, Fill | None]
    path_bp: FloatArray | None = None
    problem: str | None = None

    def exclusions(self, legs: tuple[Leg, ...]) -> list[str]:
        """Return the data issues that invalidate the requested round trips."""
        if self.problem is not None:
            return [self.problem]
        return [
            "pre_window_no_trade" if leg.position < 0 else "post_window_no_trade"
            for leg in legs
            if self.fills[leg] is None
        ]


@dataclass(frozen=True)
class Estimate:
    """A mean or contrast and its Bartlett-HAC standard error, in input units."""

    mean: float
    se: float
    lag: int

    @property
    def t(self) -> float:
        """Return the signed t-statistic, undefined for zero or unavailable variance."""
        return self.mean / self.se if self.se > 0 else np.nan

    @property
    def p_positive(self) -> float:
        """Return the one-sided normal HAC p-value for a positive effect."""
        return float(stats.norm.sf(self.t))

    @property
    def ci95(self) -> list[float]:
        """Return the two-sided 95% normal HAC interval in input units."""
        return [self.mean - 1.96 * self.se, self.mean + 1.96 * self.se]


def read_windows(manifest: Json) -> dict[str, Window]:
    """Validate the frozen dates before reading trade or result data."""
    declared = {
        DEVELOPMENT: Window(date(2010, 6, 7), date(2018, 12, 31)),
        VALIDATION: Window(date(2019, 1, 1), date(2024, 7, 31)),
    }
    found = {
        name: Window(*(date.fromisoformat(value) for value in manifest["windows"][name]))
        for name in WINDOW_NAMES
    }
    if found != declared or manifest["study"] != "AUC-1":
        msg = "unexpected AUC-1 development/validation manifest"
        raise ValueError(msg)
    return found


def auction_calendar(table: pd.DataFrame) -> list[Auction]:
    """Project release-independent calendar fields and validate UTC against the New York clock."""
    columns = ("auction_date", "close_et", "close_utc", "kind", "tenor_years", "reopening", "cusip")
    ordered = table.loc[:, list(columns)].sort_values(["close_utc", "cusip"])
    events = [Auction(*row) for row in ordered.itertuples(index=False, name=None)]
    if len({event.key for event in events}) != len(events):
        msg = "duplicate auction calendar keys"
        raise ValueError(msg)
    for event in events:
        local = event.close_utc.tz_convert(NY)
        if local.date() != event.day or local.strftime("%H:%M") != event.close_et:
            msg = f"auction close mismatch for {event.key}"
            raise ValueError(msg)
    return events


def close_time(day: date) -> pd.Timestamp:
    """Return a regular 13:00 New York auction or placebo anchor as UTC."""
    return (pd.Timestamp(day) + pd.Timedelta(hours=13)).tz_localize(NY).tz_convert("UTC")


def read_calendar(extract: Path, span: Window) -> tuple[Calendar, Json]:
    """Read the observable ZN session calendar and study-date-only quality flags."""
    zn = auc1.bars_1m("ZN")
    unsorted = not zn["ts"].is_monotonic_increasing
    zn = zn.sort_values("ts", kind="stable")
    local = zn["ts"].dt.tz_convert(NY)
    if zn.empty or zn["ts"].duplicated().any() or not local.dt.date.map(span.contains).all():
        msg = "empty, duplicate, or out-of-range ZN minute times"
        raise ValueError(msg)
    traded = zn["volume"].gt(0) & local.dt.day_of_week.lt(5)
    sessions = frozenset(local[traded].dt.date)
    after_14 = (local.dt.hour * 60 + local.dt.minute).gt(14 * 60)
    full = frozenset(local[traded & after_14].dt.date)
    month_ends = {(day.year, day.month): day for day in sorted(sessions)}
    fomc = auc1.fomc()
    statements = frozenset(
        fomc.loc[fomc["kind"].isin(("statement", "unscheduled_statement")), "date"]
    )
    minutes = frozenset(fomc.loc[fomc["kind"].eq("minutes"), "date"])
    if fomc["date"].max() > span.end:
        msg = "FOMC calendar extends beyond the validation end"
        raise ValueError(msg)
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet",
        columns=["date", "condition"],
        filters=[("date", ">=", str(span.start)), ("date", "<=", str(span.end))],
    )
    metadata_degraded = frozenset(
        date.fromisoformat(day)
        for day in condition.loc[condition["condition"].eq("degraded"), "date"]
    )
    panel_degraded = frozenset(local[zn["degraded"]].dt.date)
    with (extract / "quality.csv").open(newline="") as handle:
        rules = tuple(
            QualityRule(
                Window(
                    date.fromisoformat(row["date_from"]),
                    min(span.end, date.fromisoformat(row["date_to"])),
                ),
                row["root"],
                row["reason"],
            )
            for row in csv.DictReader(handle)
            if row["date_from"] <= str(span.end)
            and row["date_to"] >= str(span.start)
            and row["action"] == "exclude"
            and row["schema"] in ("*", "ohlcv-1s", "ohlcv-1m")
        )
    calendar = Calendar(
        sessions,
        full,
        statements,
        minutes,
        frozenset(month_ends.values()),
        metadata_degraded | panel_degraded,
        rules,
    )
    return calendar, {
        "zn_minute_input_required_sort": unsorted,
        "zn_minute_n_rows": len(zn),
        "zn_n_sessions": len(sessions),
        "zn_n_short_sessions": len(sessions - full),
        "first_zn_session": str(min(sessions)),
        "fomc_minutes_dates": sorted(map(str, minutes)),
        "degraded_metadata_dates": sorted(map(str, metadata_degraded)),
        "degraded_zn_panel_dates": sorted(map(str, panel_degraded)),
        "quality_rules": [
            {
                "first": str(rule.window.start),
                "last": str(rule.window.end),
                "root": rule.root,
                "reason": rule.reason,
            }
            for rule in rules
        ],
    }


def read_contracts(extract: Path, span: Window) -> tuple[dict[SessionKey, Contract], Json]:
    """Match front contracts to dated instrument definitions without using future price data."""
    rolls = pd.read_parquet(
        extract / "rolls.parquet",
        columns=["root", "session_date", "front_id", "front_symbol", "rolled"],
        filters=[
            ("session_date", ">=", pd.Timestamp(span.start)),
            ("session_date", "<=", pd.Timestamp(span.end)),
        ],
    )
    definitions = pd.read_parquet(
        extract / "instruments.parquet",
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "min_price_increment",
        ],
        filters=[
            ("root", "in", list(DURATIONS)),
            ("first_seen", "<", pd.Timestamp(span.end) + pd.Timedelta(days=1)),
            ("last_seen", ">=", pd.Timestamp(span.start)),
        ],
    )
    rolls["session_date"] = rolls["session_date"].dt.normalize()
    if rolls.empty or rolls.duplicated(["root", "session_date"]).any():
        msg = "empty or non-unique front contract roll table"
        raise ValueError(msg)
    if definitions.empty:
        msg = "no applicable instrument definitions"
        raise ValueError(msg)
    joined = rolls.merge(
        definitions,
        how="left",
        left_on=["root", "front_id", "front_symbol"],
        right_on=["root", "instrument_id", "raw_symbol"],
    )
    joined = joined.loc[
        joined["session_date"].ge(joined["first_seen"].dt.normalize())
        & joined["session_date"].le(
            joined["last_seen"].dt.normalize().clip(upper=pd.Timestamp(span.end))
        )
        & joined["min_price_increment"].gt(0)
        & np.isfinite(joined["min_price_increment"])
    ].drop_duplicates(["root", "session_date", "min_price_increment"])
    ambiguous = joined.duplicated(["root", "session_date"], keep=False)
    clean = joined.loc[~ambiguous]
    contracts = {
        (row.root, row.session_date.date()): Contract(
            int(row.front_id), row.front_symbol, float(row.min_price_increment)
        )
        for row in clean.itertuples(index=False)
    }
    tick_regimes = (
        clean.groupby(["root", "min_price_increment"], sort=True)["session_date"]
        .agg(n_sessions="size", first="min", last="max")
        .reset_index()
    )
    return contracts, {
        "instrument_definitions_in_scope": len(definitions),
        "definition_rows_after_first_use_of_id": int(definitions.duplicated("instrument_id").sum()),
        "roll_sessions": len(rolls),
        "roll_switch_sessions": int(rolls["rolled"].sum()),
        "front_sessions_without_unique_tick": len(rolls) - len(contracts),
        "tick_regimes": tick_regimes.assign(
            first=tick_regimes["first"].dt.date, last=tick_regimes["last"].dt.date
        ).to_dict("records"),
    }


def choose_entry(tape: Tape, anchor_ns: int, leg: Leg) -> Entry | None:
    """Fill at the first available open inside the leg, without reading later prices."""
    start_ns = anchor_ns + leg.start_min * MIN_NS
    end_ns = anchor_ns + leg.end_min * MIN_NS
    index = int(tape.ts_ns.searchsorted(start_ns, side="left"))
    if index == len(tape.ts_ns) or int(tape.ts_ns[index]) >= end_ns:
        return None
    return Entry(int(tape.ts_ns[index]), float(tape.open_px[index]), leg.position)


def measure_leg(tape: Tape, anchor_ns: int, leg: Leg, entry: Entry | None) -> Fill | None:
    """Use the close of the last second strictly before the deadline, within the leg."""
    if entry is None:
        return None
    deadline_ns = anchor_ns + leg.end_min * MIN_NS
    index = int(tape.ts_ns.searchsorted(deadline_ns, side="left")) - 1
    return Fill(entry, int(tape.ts_ns[index]), float(tape.close_px[index]))


def check_entry(tape: Tape, anchor_ns: int, leg: Leg, expected: Entry) -> None:
    """Poison all later bar prices and the entry bar's close, then truncate at the fill."""
    later = tape.ts_ns > expected.ts_ns
    corrupted = Tape(
        np.where(later, tape.ts_ns + SECOND_NS, tape.ts_ns),
        np.where(later, -999.0, tape.open_px),
        np.where(tape.ts_ns >= expected.ts_ns, -888.0, tape.close_px),
    )
    keep = ~later
    truncated = Tape(tape.ts_ns[keep], tape.open_px[keep], tape.close_px[keep])
    assert choose_entry(corrupted, anchor_ns, leg) == expected
    assert choose_entry(truncated, anchor_ns, leg) == expected


def yield_path(tape: Tape, anchor_ns: int, entry: Entry, root: str) -> FloatArray:
    """Return yield-equivalent bp since A, marking each later minute at its prior close."""
    indices = tape.ts_ns.searchsorted(anchor_ns + PATH_MINUTES * MIN_NS, side="left") - 1
    known = (indices >= 0) & (tape.ts_ns[indices] >= entry.ts_ns)
    result = np.full(len(indices), np.nan)
    result[known] = (
        -10_000 * (tape.close_px[indices[known]] - entry.px) / entry.px / DURATIONS[root]
    )
    result[0] = 0.0
    return result


def price_session(
    bars: pd.DataFrame,
    key: SessionKey,
    legs: set[Leg],
    contract: Contract | None,
) -> tuple[SessionPrices, Json]:
    """Verify front contract identity, price one session, and check every observed entry."""
    root, day = key
    if contract is None:
        return SessionPrices(None, {}, problem="no_unique_dated_front_tick"), {}
    if (
        not bars["session_date"].eq(day).all()
        or not bars["instrument_id"].eq(contract.instrument_id).all()
        or not bars["symbol"].eq(contract.symbol).all()
    ):
        return SessionPrices(contract, {}, problem="session_or_front_contract_mismatch"), {}
    tape = Tape(
        bars["ts"].dt.as_unit("ns").astype("int64").to_numpy(dtype=np.int64),
        bars["open"].to_numpy(dtype=np.float64),
        bars["close"].to_numpy(dtype=np.float64),
    )
    if np.any(np.diff(tape.ts_ns) <= 0):
        return SessionPrices(contract, {}, problem="duplicate_or_backward_trade_second"), {}
    if (
        not np.isfinite(tape.open_px).all()
        or not np.isfinite(tape.close_px).all()
        or min(tape.open_px.min(), tape.close_px.min()) <= 0
    ):
        return SessionPrices(contract, {}, problem="invalid_trade_price"), {}
    anchor_ns = close_time(day).value
    fills = {}
    checked = bars_poisoned = 0
    for leg in sorted(legs, key=lambda item: (item.start_min, item.end_min)):
        entry = choose_entry(tape, anchor_ns, leg)
        if entry is not None:
            check_entry(tape, anchor_ns, leg, entry)
            checked += 1
            bars_poisoned += int(np.sum(tape.ts_ns > entry.ts_ns))
        fills[leg] = measure_leg(tape, anchor_ns, leg, entry)
    pre = fills.get(PRE)
    path = (
        yield_path(tape, anchor_ns, pre.entry, root) if pre is not None and POST in legs else None
    )
    return SessionPrices(contract, fills, path), {
        "entry_checks": checked,
        "later_bars_poisoned": bars_poisoned,
    }


def fetch_prices(
    requests: Requests,
    contracts: dict[SessionKey, Contract],
) -> tuple[dict[SessionKey, SessionPrices], Counter[str]]:
    """Read a batched one-second range join per root over unique requested sessions."""
    prices: dict[SessionKey, SessionPrices] = {}
    counts: Counter[str] = Counter()
    for root in DURATIONS:
        keys = sorted(key for key in requests if key[0] == root)
        if not keys:
            continue
        windows = []
        for index, key in enumerate(keys):
            anchor = close_time(key[1])
            legs = requests[key]
            start = anchor + pd.Timedelta(minutes=min(leg.start_min for leg in legs))
            stop = anchor + pd.Timedelta(minutes=max(leg.end_min for leg in legs))
            windows.append((index, start, stop))
        frame = auc1.bars_1s_windows(root, pd.DataFrame(windows, columns=["key", "start", "end"]))
        counts[f"range_joins_{root}"] += 1
        counts[f"trade_bars_read_{root}"] += len(frame)
        for group_key, bars in frame.groupby("key", sort=False):
            key = keys[cast(int, group_key)]
            price, checked = price_session(bars, key, requests[key], contracts.get(key))
            prices[key] = price
            counts.update(checked)
        for key in keys:
            if key not in prices:
                prices[key] = SessionPrices(contracts.get(key), {}, problem="no_1s_trade_bars")
            problem = prices[key].problem
            if problem is not None:
                counts[problem] += 1
        del frame
    return prices, counts


def window_name(day: date, windows: dict[str, Window]) -> str:
    """Return the unique study window covering a scored session."""
    return next(name for name, window in windows.items() if window.contains(day))


def screen_auctions(
    auctions: list[Auction],
    root_by_tenor: dict[int, str],
    calendar: Calendar,
) -> tuple[list[Auction], list[Json]]:
    """Apply the calendar and sample quality screens before requesting any price windows."""
    candidates, excluded = [], []
    for event in auctions:
        root = root_by_tenor.get(event.tenor_years)
        if event.kind != "nominal":
            reasons = [f"non_nominal_{event.kind}"]
        elif root is None:
            reasons = ["tenor_outside_set"]
        else:
            reasons = calendar.exclusions(event.day, root)
            if event.key == SMALL_VALUE_TEST:
                reasons.insert(0, "2021_12_02_small_value_contingency_test")
            if event.close_et != "13:00":
                reasons.insert(0, "close_other_than_13_et")
            if root == "TN" and event.day < TN_START:
                reasons.insert(0, "before_current_tn_launch")
        if reasons:
            excluded.append({**event.label(), "root": root, "reasons": reasons})
        else:
            candidates.append(event)
    return candidates, excluded


@dataclass(frozen=True)
class ControlSearch:
    """One auction-side placebo slot, with candidate sessions ordered outward from its target."""

    auction_key: str
    root: str
    side: str
    target: date
    candidates: tuple[date, ...]


def plan_controls(
    events: list[Auction],
    auction_days: set[date],
    calendar: Calendar,
    windows: dict[str, Window],
) -> dict[str, tuple[ControlSearch, ControlSearch]]:
    """Plan controls one week away, replacing failures directionally within each study window."""
    dates_by_root_window = {
        (root, name): sorted(
            day
            for day in calendar.full_sessions - auction_days
            if window.contains(day) and not calendar.exclusions(day, root)
        )
        for root in sorted(set(PRIMARY_MAP.values()))
        for name, window in windows.items()
    }
    searches = {}
    for event in events:
        root = PRIMARY_MAP[event.tenor_years]
        days = dates_by_root_window[root, window_name(event.day, windows)]
        earlier, later = event.day - timedelta(days=7), event.day + timedelta(days=7)
        searches[event.key] = (
            ControlSearch(
                event.key,
                root,
                "before",
                earlier,
                tuple(reversed(days[: bisect_right(days, earlier)])),
            ),
            ControlSearch(event.key, root, "after", later, tuple(days[bisect_left(days, later) :])),
        )
    return searches


def plan_prices(
    primary: list[Auction],
    secondary: dict[tuple[int, str], list[Auction]],
    *control_plans: dict[str, tuple[ControlSearch, ControlSearch]],
) -> Requests:
    """Batch all registered price requests and nearest controls into unique root-sessions."""
    requests: Requests = defaultdict(set)
    for event in primary:
        root = PRIMARY_MAP[event.tenor_years]
        requests[root, event.day].update((PRE, POST, DELAYED_POST))
        if event.tenor_years == 10:
            for spillover in SPILLOVER_ROOTS:
                requests[spillover, event.day].update(PRIMARY.both_legs)
    all_grid_legs = {leg for spec in GRID for leg in spec.both_legs}
    for (_, root), events in secondary.items():
        for event in events:
            requests[root, event.day].update(all_grid_legs)
    for plans in control_plans:
        for searches in plans.values():
            for search in searches:
                for day in search.candidates[:1]:
                    requests[search.root, day].update(PRIMARY.both_legs)
    return requests


def plan_history_concessions(
    events: list[Auction], span: Window, calendar: Calendar
) -> dict[str, tuple[SessionKey, Leg]]:
    """Measure a prior concession where the full pre-window is inside the reliable extract."""
    lookups = {}
    for event in events:
        root = PRIMARY_MAP.get(event.tenor_years)
        if root is None or not span.contains(event.day) or event.key == SMALL_VALUE_TEST:
            continue
        local = event.close_utc.tz_convert(NY)
        close_min = local.hour * 60 + local.minute
        if close_min + PRE.start_min < 9 * 60 + 45 or close_min + PRE.end_min > 16 * 60 + 30:
            continue
        if {"databento_degraded", "quality_csv_exclude"}.intersection(
            calendar.exclusions(event.day, root)
        ):
            continue
        relative_min = close_min - 13 * 60
        leg = Leg(PRE.start_min + relative_min, PRE.end_min + relative_min, PRE.position)
        lookups[event.key] = ((root, event.day), leg)
    return lookups


def resolve_controls(
    primary: pd.DataFrame,
    plans: dict[str, tuple[ControlSearch, ControlSearch]],
    prices: dict[SessionKey, SessionPrices],
    contracts: dict[SessionKey, Contract],
) -> tuple[dict[tuple[str, str], date | None], Counter[str]]:
    """Fill placebo slots and batch any necessary one-second candidate retries across auctions."""
    pending = {
        (key, search.side): search for key in primary["auction_key"] for search in plans[key]
    }
    matches: dict[tuple[str, str], date | None] = {}
    counts: Counter[str] = Counter()
    while pending:
        retry: Requests = {}
        unresolved = {}
        for slot, search in pending.items():
            for day in search.candidates:
                price = prices.get((search.root, day))
                if price is None:
                    retry[search.root, day] = set(PRIMARY.both_legs)
                    unresolved[slot] = search
                    break
                if not price.exclusions(PRIMARY.both_legs):
                    matches[slot] = day
                    break
            else:
                matches[slot] = None
        more, diagnostics = fetch_prices(retry, contracts)
        prices.update(more)
        counts.update(diagnostics)
        pending = unresolved
    return matches, counts


def trade_pnl(
    prices: SessionPrices,
    root: str,
    legs: tuple[Leg, ...],
    which: str = "both",
    ticks: float = 1.0,
) -> Json:
    """Score a verified trade in yield-equivalent bp, price bps and USD per contract."""
    contract = prices.contract
    assert contract is not None
    dollars_per_point = FACE_USD[root] / 100
    one_leg_cost_usd = ticks * contract.tick_px * dollars_per_point + FEE_USD
    duration = DURATIONS[root]
    out: Json = {name: 0.0 for name in PNL_COLUMNS}
    out["legs_traded"] = 0
    for leg in legs:
        side = "pre" if leg.position < 0 else "post"
        if which not in ("both", side):
            continue
        fill = prices.fills[leg]
        assert fill is not None
        cost_pbps = 10_000 * one_leg_cost_usd / dollars_per_point / fill.entry.px
        out[f"{side}_leg_pbps"] = fill.gross_pbps
        out[f"{side}_leg_bp"] = fill.gross_pbps / duration
        out[f"{side}_cost_bp"] = cost_pbps / duration
        out["cost_pbps"] += cost_pbps
        out["gross_usd"] += fill.entry.position * (fill.exit_px - fill.entry.px) * dollars_per_point
        out["cost_usd"] += one_leg_cost_usd
        out["legs_traded"] += 1
    for unit in ("bp", "pbps"):
        out[f"gross_{unit}"] = out[f"pre_leg_{unit}"] + out[f"post_leg_{unit}"]
    out["cost_bp"] = out["cost_pbps"] / duration
    for unit in ("bp", "pbps", "usd"):
        out[f"net_{unit}"] = out[f"gross_{unit}"] - out[f"cost_{unit}"]
    return out


def score_auctions(
    events: list[Auction],
    mapping: dict[int, str],
    prices: dict[SessionKey, SessionPrices],
    *,
    spec: Spec = PRIMARY,
    ticks: float = 1.0,
    legs: tuple[Leg, ...] | None = None,
) -> tuple[pd.DataFrame, list[Json]]:
    """Apply the requested price-window eligibility screen and score the active leg(s)."""
    legs = spec.both_legs if legs is None else legs
    rows, excluded = [], []
    for event in events:
        root = mapping[event.tenor_years]
        label = {**event.label(), "date": event.day, "root": root}
        session = prices[root, event.day]
        reasons = session.exclusions(legs)
        if reasons:
            excluded.append({**label, "reasons": reasons})
        else:
            rows.append({**label, **trade_pnl(session, root, legs, spec.leg, ticks)})
    columns = (
        "auction_key",
        "date",
        "close_et",
        "kind",
        "tenor_years",
        "reopening",
        "root",
        *PNL_COLUMNS,
        "legs_traded",
    )
    return pd.DataFrame(rows, columns=columns), excluded


def in_window(frame: pd.DataFrame, window: Window) -> pd.DataFrame:
    """Select inclusive session dates without reordering the observations."""
    return frame.loc[frame["date"].map(window.contains).astype(bool)]


def newey_west_lag(n: int) -> int:
    """Return the frozen Newey-West lag, capped by the number of observed lags."""
    return min(int(np.floor(4 * (n / 100) ** (2 / 9))), max(0, n - 1))


def hac_se(scores: FloatArray, lag: int) -> float:
    """Return the Bartlett-HAC standard error of summed influence scores."""
    variance = float(scores @ scores)
    for offset in range(1, lag + 1):
        weight = 1 - offset / (lag + 1)
        variance += 2 * weight * float(scores[offset:] @ scores[:-offset])
    return float(np.sqrt(max(0.0, variance)))


def nw_mean(values: FloatArray) -> Estimate:
    """Estimate the mean and HAC uncertainty in the supplied chronological event order."""
    n = len(values)
    mean = float(np.mean(values)) if n else np.nan
    if n < 2:
        return Estimate(mean, np.nan, 0)
    scores = (values - mean) / n
    lag = newey_west_lag(len(scores))
    return Estimate(mean, hac_se(scores, lag), lag)


def nw_contrast(values: FloatArray, high: npt.NDArray[np.bool_]) -> Estimate:
    """Estimate high-minus-other with HAC inference for an intercept/dummy regression."""
    n_high, n_other = int(np.sum(high)), int(np.sum(~high))
    if min(n_high, n_other) == 0:
        return Estimate(np.nan, np.nan, 0)
    mean_high, mean_other = float(values[high].mean()), float(values[~high].mean())
    scores = np.where(high, (values - mean_high) / n_high, -(values - mean_other) / n_other)
    lag = newey_west_lag(len(scores))
    return Estimate(
        mean_high - mean_other, hac_se(scores, lag) if min(n_high, n_other) > 1 else np.nan, lag
    )


def sharpe_per_auction(values: FloatArray) -> float:
    """Return mean over sample standard deviation, in per-auction units."""
    if len(values) < 2 or values.max() == values.min():
        return np.nan
    return float(values.mean() / values.std(ddof=1))


def summarize(
    frame: pd.DataFrame,
    years: float,
    *,
    per_contract: bool = False,
    minutes: frozenset[date] | None = None,
) -> Json:
    """Summarize ordered eligible auctions, optionally repeating without FOMC minutes."""
    n = len(frame)
    net_bp = frame["net_bp"].to_numpy(dtype=np.float64)
    net = nw_mean(net_bp)
    gross = nw_mean(frame["gross_bp"].to_numpy(dtype=np.float64))
    pre = nw_mean(frame["pre_leg_bp"].to_numpy(dtype=np.float64))
    post = nw_mean(frame["post_leg_bp"].to_numpy(dtype=np.float64))
    active = frame.loc[frame["legs_traded"].gt(0)]
    summary: Json = {
        "n_auctions": n,
        "n_trades": len(active),
        "mean_net_bp": net.mean,
        "nw_t": net.t,
        "median_net_bp": float(np.median(net_bp)) if n else np.nan,
        "hit_rate": float(np.mean(net_bp > 0)) if n else np.nan,
        "sharpe_ann": sharpe_per_auction(net_bp) * np.sqrt(n / years),
        "mean_gross_bp": gross.mean,
        "gross_nw_t": gross.t,
        "mean_pre_leg_bp": pre.mean,
        "pre_leg_nw_t": pre.t,
        "mean_post_leg_bp": post.mean,
        "post_leg_nw_t": post.t,
        "mean_cost_bp": frame["cost_bp"].mean(),
        "nw_lag": net.lag,
        "net_ci95_bp": net.ci95,
        "gross_ci95_bp": gross.ci95,
        "mean_net_bp_per_trade": active["net_bp"].mean(),
    }
    if per_contract:
        summary.update(
            {
                f"mean_{field}": frame[field].mean()
                for field in PNL_COLUMNS
                if field.endswith(("_pbps", "_usd"))
            }
        )
        summary["median_net_pbps"] = frame["net_pbps"].median()
    if minutes is not None:
        summary["without_fomc_minutes"] = summarize(
            frame.loc[~frame["date"].isin(minutes)], years, per_contract=per_contract
        )
    return summary


def placebo_window(
    auctions: pd.DataFrame,
    plans: dict[str, tuple[ControlSearch, ControlSearch]],
    matches: dict[tuple[str, str], date | None],
    prices: dict[SessionKey, SessionPrices],
    years: float,
) -> Json:
    """Compare each auction to its available controls, with HAC in auction time order."""
    controls, matched_indices, missing_pairs = [], [], []
    paths, control_paths = [], []
    for index, event in enumerate(auctions.itertuples(index=False)):
        key, root, event_day = str(event.auction_key), str(event.root), cast(date, event.date)
        before, after = (matches[key, side] for side in ("before", "after"))
        if before is None or after is None:
            missing_pairs.append({"auction_key": key, "before": before, "after": after})
        if before is None and after is None:
            continue
        matched_indices.append(index)
        auction_path = prices[root, event_day].path_bp
        assert auction_path is not None
        pair_paths = []
        for day, search in zip((before, after), plans[key], strict=True):
            if day is None:
                continue
            session = prices[root, day]
            control_path = session.path_bp
            assert control_path is not None
            pair_paths.append(control_path)
            controls.append(
                {
                    "auction_key": key,
                    "root": root,
                    "date": day,
                    "side": search.side,
                    "target_date": search.target,
                    "extra_calendar_days": abs((day - search.target).days),
                    **trade_pnl(session, root, PRIMARY.both_legs),
                }
            )
        paths.append(auction_path)
        control_paths.append(np.mean(np.stack(pair_paths), axis=0))
    cols = (
        "auction_key",
        "root",
        "date",
        "side",
        "target_date",
        "extra_calendar_days",
        *PNL_COLUMNS,
        "legs_traded",
    )
    slots = pd.DataFrame(controls, columns=cols)
    paired = auctions.iloc[matched_indices].copy()
    control_means = paired[["auction_key", "date", "legs_traded"]].join(
        slots.groupby("auction_key")[list(PNL_COLUMNS)].mean(), on="auction_key"
    )
    difference = paired.copy()
    difference[list(PNL_COLUMNS)] = paired[list(PNL_COLUMNS)] - control_means[list(PNL_COLUMNS)]
    audit_columns = [
        "auction_key",
        "root",
        "date",
        "side",
        "target_date",
        "extra_calendar_days",
        "gross_bp",
        "net_bp",
    ]
    return {
        "matched_auctions": summarize(paired, years),
        "controls": summarize(control_means, years),
        "auction_minus_control": summarize(difference, years),
        "n_auctions_with_one_control": 2 * len(paired) - len(slots),
        "n_auctions_without_any_control": len(auctions) - len(matched_indices),
        "n_control_slots": len(slots),
        "n_distinct_control_days": slots["date"].nunique(),
        "n_distinct_control_root_days": len(slots[["date", "root"]].drop_duplicates()),
        "n_replaced_slots": int(slots["extra_calendar_days"].gt(0).sum()),
        "extra_calendar_days_p50": slots["extra_calendar_days"].median(),
        "extra_calendar_days_max": slots["extra_calendar_days"].max(),
        "control_days": slots[audit_columns].to_dict("records"),
        "auctions_without_two_controls": missing_pairs,
        "path": {
            "minute_from_close": PATH_MINUTES.tolist(),
            "auction_yield_bp": np.nanmean(np.stack(paths), axis=0).tolist() if paths else [],
            "control_yield_bp": np.nanmean(np.stack(control_paths), axis=0).tolist()
            if paths
            else [],
        },
    }


def secondary_grid(
    candidates: dict[tuple[int, str], list[Auction]],
    prices: dict[SessionKey, SessionPrices],
    dev: Window,
) -> list[Json]:
    """Report each distinct development cell and test for net P&L of either sign."""
    rows = []
    for (tenor, root), spec in product(GRID_MAPS, GRID):
        scored, excluded = score_auctions(candidates[tenor, root], {tenor: root}, prices, spec=spec)
        years = Window(TN_START, dev.end).years if root == "TN" else dev.years
        summary = summarize(scored, years, per_contract=True)
        cell_id = f"{tenor}y-{root}-{spec.leg}-{spec.length_min}m"
        rows.append(
            {
                "id": cell_id if spec.leg == "pre" else f"{cell_id}-plus{spec.post_start_min}m",
                **spec.params(tenor, root),
                **summary,
                "price_exclusions": [
                    {"auction_key": row["auction_key"], "reasons": row["reasons"]}
                    for row in excluded
                ],
                "alternative": "two_sided",
                "p_value": float(2 * stats.norm.sf(abs(summary["nw_t"]))),
                **sharpe_inputs(scored),
            }
        )
    return rows


def prior_window(values: pd.Series, count: int, *, median: bool = False) -> pd.Series:
    """Aggregate the last `count` nonmissing observations strictly before each row."""
    rolling = values.dropna().rolling(count, min_periods=count)
    derived = rolling.median() if median else rolling.mean()
    return derived.reindex(values.index).ffill().shift(1)


def condition_indicators(history: pd.DataFrame) -> pd.DataFrame:
    """Compute one tenor's features with inputs ordered by results availability at close +5m."""
    if not history.index.is_monotonic_increasing or history.index.has_duplicates:
        msg = "non-increasing same-tenor results availability times"
        raise ValueError(msg)
    denom = history["total_accepted"] - history["soma_accepted"]
    share = history["primary_dealer_accepted"].div(denom).where(denom.gt(0))
    share = share.where(share.between(0, 1))
    trailing_share = prior_window(share, 6)
    concession_pbps = history["concession_pbps"]
    offering_usd = history["offering_usd"].where(history["offering_usd"].gt(0))
    return pd.DataFrame(
        {
            "H-C1_value": trailing_share,
            "H-C1_cut": trailing_share.expanding().median().shift(1),
            "H-C2_value": concession_pbps,
            "H-C2_cut": prior_window(concession_pbps, 12, median=True),
            "H-C3_value": share,
            "H-C3_cut": prior_window(share, 6, median=True),
            "H-C4_value": offering_usd,
            "H-C4_cut": prior_window(offering_usd, 6),
        },
        index=history.index,
    )


def condition_history(
    table: pd.DataFrame,
    concession_requests: dict[str, tuple[SessionKey, Leg]],
    prices: dict[SessionKey, SessionPrices],
    dev_end: date,
) -> tuple[pd.DataFrame, Json]:
    """Build development-only same-tenor histories, including earlier public auction results."""
    concession_pbps = {}
    for key, (session, leg) in concession_requests.items():
        fill = prices[session].fills.get(leg)
        if fill is not None:
            concession_pbps[key] = fill.gross_pbps
    history = table.loc[
        table["tenor_years"].isin(PRIMARY_MAP) & table["auction_date"].le(dev_end),
        [
            "auction_date",
            "close_et",
            "close_utc",
            "cusip",
            "tenor_years",
            "kind",
            "total_accepted",
            "soma_accepted",
            "primary_dealer_accepted",
            "offering_amt",
        ],
    ].rename(columns={"offering_amt": "offering_usd"})
    history["auction_key"] = (
        history["auction_date"].astype(str) + "/" + history["close_et"] + "/" + history["cusip"]
    )
    history = history.loc[history["auction_key"].ne(SMALL_VALUE_TEST)].copy()
    history["concession_pbps"] = history["auction_key"].map(concession_pbps)
    history["available_utc"] = history["close_utc"] + pd.Timedelta(minutes=5)
    by_tenor, tested = [], []
    for tenor, group in history.sort_values("available_utc").groupby("tenor_years", sort=True):
        decision_utc = group["close_utc"] - pd.Timedelta(minutes=180)
        assert group["available_utc"].iloc[:-1].lt(decision_utc.iloc[1:].to_numpy()).all()
        aligned = group.set_index("available_utc")
        features = aligned[
            [
                "total_accepted",
                "soma_accepted",
                "primary_dealer_accepted",
                "offering_usd",
                "concession_pbps",
            ]
        ]
        if len(features) >= 10:
            assert_causal(condition_indicators, features)
            tested.append(cast(int, tenor))
        by_tenor.append(condition_indicators(features).set_axis(aligned["auction_key"]))
    return pd.concat(by_tenor), {
        "n_development_history_auctions_including_preperiod": len(history),
        "history_auctions_by_kind": dict(Counter(history["kind"])),
        "n_history_auctions_before_development": int(
            history["auction_date"].lt(date(2010, 6, 7)).sum()
        ),
        "n_measurable_concession_records": len(concession_pbps),
        "conditioner_tenors_assert_causal_checked": tested,
    }


def conditioner_results(
    primary: pd.DataFrame,
    primary_post: pd.DataFrame,
    indicators: pd.DataFrame,
    years: float,
    minutes: frozenset[date],
) -> dict[str, Json]:
    """Run the four registered conditioner tests and report their eligible-group summaries."""
    outputs = {}
    for name, sample, outcome in (
        ("H-C1", primary, "gross_bp"),
        ("H-C2", primary_post, "net_bp"),
        ("H-C3", primary_post, "post_leg_bp"),
        ("H-C4", primary, "gross_bp"),
    ):
        joined = sample.join(indicators[[f"{name}_value", f"{name}_cut"]], on="auction_key")
        outputs[name] = {
            "id": name,
            "alternative": "greater",
            **conditioner_summary(name, outcome, joined, years),
            "without_fomc_minutes": conditioner_summary(
                name, outcome, joined.loc[~joined["date"].isin(minutes)], years
            ),
        }
    return outputs


def conditioner_summary(name: str, outcome: str, joined: pd.DataFrame, years: float) -> Json:
    """Report the registered test and the associated net stream with flats for deflation."""
    ready = joined[[f"{name}_value", f"{name}_cut"]].notna().all(axis=1)
    high = joined[f"{name}_value"].gt(joined[f"{name}_cut"]) & ready
    gated = joined.copy()
    gated.loc[~high, [*PNL_COLUMNS, "legs_traded"]] = 0
    result: Json = {
        "n_eligible": len(joined),
        "n_ready": int(ready.sum()),
        "n_above": int(high.sum()),
        "n_unclassified": int((~ready).sum()),
        **sharpe_inputs(gated),
    }
    if name == "H-C2":
        test = nw_mean(gated[outcome].to_numpy(dtype=np.float64))
        result.update(
            {
                "test": "gated post-leg mean net bp per eligible auction, zero when flat",
                "all": summarize(gated, years),
                "new_issue": summarize(gated.loc[~gated["reopening"]], years),
                "reopening": summarize(gated.loc[gated["reopening"]], years),
            }
        )
    else:
        test = nw_contrast(
            joined.loc[ready, outcome].to_numpy(dtype=np.float64),
            high.loc[ready].to_numpy(dtype=np.bool_),
        )
        result.update(
            {
                "test": f"above minus at-or-below threshold in {outcome}",
                "above": summarize(joined.loc[high], years),
                "at_or_below": summarize(joined.loc[ready & ~high], years),
                "gated_net": summarize(gated, years),
            }
        )
    return {
        **result,
        "estimate_bp": test.mean,
        "ci95_bp": test.ci95,
        "nw_t": test.t,
        "nw_lag": test.lag,
        "p_value": test.p_positive,
    }


def holm(p_values: FloatArray) -> FloatArray:
    """Return Holm familywise p-values, keeping untestable cells as p=1."""
    p = np.where(np.isfinite(p_values), p_values, 1.0)
    order = np.argsort(p, kind="stable")
    out = np.empty_like(p)
    out[order] = np.minimum(1, np.maximum.accumulate(p[order] * np.arange(len(p), 0, -1)))
    return out


def sharpe_inputs(frame: pd.DataFrame) -> Json:
    """Return the per-auction Sharpe and its net stream's bias-corrected moments."""
    net_bp = frame["net_bp"].to_numpy(dtype=np.float64)
    sr = sharpe_per_auction(net_bp)
    return {
        "sharpe_per_auction": sr,
        "net_skew": float(stats.skew(net_bp, bias=False))
        if len(net_bp) > 2 and np.isfinite(sr)
        else np.nan,
        "net_pearson_kurtosis": float(stats.kurtosis(net_bp, fisher=False, bias=False))
        if len(net_bp) > 3 and np.isfinite(sr)
        else np.nan,
    }


def trial_net_summary(trial: Json) -> Json:
    """Get the net trading summary for a grid cell or a conditioner."""
    return cast(Json, trial.get("all", trial.get("gated_net", trial)))


def deflated_sharpe(members: list[Json]) -> Json:
    """Deflate the top annualized net Sharpe with the dispersion of all distinct trials."""
    family_n = len(members)
    sharpes = [row["sharpe_per_auction"] for row in members]
    if family_n < 2 or not np.isfinite(sharpes).all():
        return {"probability": None, "family_n": family_n, "n_sharpes": sum(np.isfinite(sharpes))}
    best = max(members, key=lambda row: trial_net_summary(row)["sharpe_ann"])
    net = trial_net_summary(best)
    sr = best["sharpe_per_auction"]
    variance = float(np.var(sharpes, ddof=1))
    sigma = np.sqrt(variance)
    expected_max = sigma * (
        (1 - np.euler_gamma) * stats.norm.ppf(1 - 1 / family_n)
        + np.euler_gamma * stats.norm.ppf(1 - 1 / (family_n * np.e))
    )
    skew, kurt = best["net_skew"], best["net_pearson_kurtosis"]
    denominator = np.sqrt(1 - skew * sr + (kurt - 1) * sr**2 / 4)
    z = (sr - expected_max) * np.sqrt(net["n_auctions"] - 1) / denominator
    return {
        "id": best["id"],
        "n_auctions": net["n_auctions"],
        "sharpe_ann": net["sharpe_ann"],
        "mean_net_bp": net["mean_net_bp"],
        "nw_t": net["nw_t"],
        "holm_p": best["holm_p"],
        "probability": float(stats.norm.cdf(z)),
        "family_n": family_n,
        "n_sharpes": len(sharpes),
        "sharpe_per_auction": sr,
        "sharpe_variance_per_auction": variance,
        "sharpe_std_per_auction": float(sigma),
        "expected_null_max_sharpe_per_auction": float(expected_max),
        "skew": skew,
        "pearson_kurtosis": kurt,
    }


def robustness_results(
    events: list[Auction],
    primary: pd.DataFrame,
    prices: dict[SessionKey, SessionPrices],
    calendar: Calendar,
    windows: dict[str, Window],
) -> Json:
    """Report only the registered robustness slices and cross-curve mappings."""
    stressed, _ = score_auctions(events, PRIMARY_MAP, prices, ticks=1.5)
    eras = {
        "2010-2014": Window(windows[DEVELOPMENT].start, date(2014, 12, 31)),
        "2015-2018": Window(date(2015, 1, 1), windows[DEVELOPMENT].end),
    }
    ten_year = [event for event in events if event.tenor_years == 10]
    spillovers = {}
    for root in SPILLOVER_ROOTS:
        candidates, exclusion = screen_auctions(ten_year, {10: root}, calendar)
        trades, price_exclusion = score_auctions(candidates, {10: root}, prices)
        spillovers[root] = (trades, exclusion + price_exclusion)
    output: Json = {
        "development_eras": {
            name: summarize(in_window(primary, era), era.years, minutes=calendar.minutes)
            for name, era in eras.items()
        }
    }
    for name, window in windows.items():
        sample = in_window(primary, window)
        years = window.years
        minutes = calendar.minutes
        output[name] = {
            "new_issue": summarize(sample.loc[~sample["reopening"]], years, minutes=minutes),
            "reopening": summarize(sample.loc[sample["reopening"]], years, minutes=minutes),
            "without_fomc_minutes": summarize(sample.loc[~sample["date"].isin(minutes)], years),
            "fomc_minutes_only": summarize(sample.loc[sample["date"].isin(minutes)], years),
            "without_month_end": summarize(
                sample.loc[~sample["date"].isin(calendar.month_ends)], years, minutes=minutes
            ),
            "cost_1_5_ticks": summarize(in_window(stressed, window), years, minutes=minutes),
            "cross_curve_10y": {
                root: {
                    **summarize(
                        in_window(trades, window), years, per_contract=True, minutes=minutes
                    ),
                    "excluded_auctions": [
                        row for row in excluded if window.contains(pd.Timestamp(row["date"]).date())
                    ],
                }
                for root, (trades, excluded) in spillovers.items()
            },
        }
    return output


def timing_stats(
    sample: pd.DataFrame,
    prices: dict[SessionKey, SessionPrices],
    legs: tuple[Leg, ...] = PRIMARY.both_legs,
) -> Json:
    """Summarize lag to the opening bar and from the closing bar's end, in seconds."""
    out = {}
    for leg in legs:
        side = "pre" if leg.position < 0 else "post"
        entry_wait_s, exit_age_s = [], []
        for row in sample.itertuples(index=False):
            day = cast(date, row.date)
            anchor_ns = close_time(day).value
            fill = prices[str(row.root), day].fills[leg]
            assert fill is not None
            entry_wait_s.append((fill.entry.ts_ns - anchor_ns - leg.start_min * MIN_NS) / SECOND_NS)
            exit_age_s.append((anchor_ns + leg.end_min * MIN_NS - fill.exit_ns) / SECOND_NS - 1)
        out[side] = {
            clock: dict(
                zip(
                    ("median", "p95", "max"),
                    np.quantile(values, [0.5, 0.95, 1.0]).tolist() if values else [None] * 3,
                    strict=True,
                )
            )
            for clock, values in (("entry_wait_s", entry_wait_s), ("exit_age_s", exit_age_s))
        }
    return out


def primary_results(
    primary: pd.DataFrame,
    prices: dict[SessionKey, SessionPrices],
    windows: dict[str, Window],
    minutes: frozenset[date],
) -> Json:
    """Summarize the primary strategy by study window, tenor and year, without pooling windows."""
    results: dict[str, Json] = {
        name: {} for name in ("primary", "by_tenor", "by_root", "by_year", "fill_timing")
    }
    for name, window in windows.items():
        sample = in_window(primary, window)
        if sample.empty:
            msg = f"no eligible primary auctions in {name}"
            raise ValueError(msg)
        results["primary"][name] = summarize(sample, window.years, minutes=minutes)
        results["by_tenor"][name] = {
            f"{tenor}y": {
                "root": root,
                **summarize(
                    sample.loc[sample["tenor_years"].eq(tenor)],
                    window.years,
                    per_contract=True,
                    minutes=minutes,
                ),
            }
            for tenor, root in PRIMARY_MAP.items()
        }
        results["by_root"][name] = {
            root: summarize(
                sample.loc[sample["root"].eq(root)],
                window.years,
                per_contract=True,
                minutes=minutes,
            )
            for root in sorted(set(PRIMARY_MAP.values()))
        }
        for tenor in results["by_tenor"][name].values():
            duration = DURATIONS[tenor["root"]]
            for summary in (tenor, tenor["without_fomc_minutes"]):
                for field in ("net_ci95", "gross_ci95"):
                    summary[f"{field}_pbps"] = [
                        value * duration for value in summary[f"{field}_bp"]
                    ]
        results["by_year"][name] = {}
        for year in range(window.start.year, window.end.year + 1):
            year_span = Window(
                max(window.start, date(year, 1, 1)), min(window.end, date(year, 12, 31))
            )
            results["by_year"][name][str(year)] = summarize(
                in_window(sample, year_span), year_span.years, minutes=minutes
            )
        results["fill_timing"][name] = timing_stats(sample, prices)
    return results


def execution_decay(
    events: list[Auction],
    primary: pd.DataFrame,
    prices: dict[SessionKey, SessionPrices],
    windows: dict[str, Window],
    minutes: frozenset[date],
) -> Json:
    """Compare post legs at +5m and +15m on the same auctions and the same +185m exit."""
    delayed, excluded = score_auctions(events, PRIMARY_MAP, prices, legs=(PRE, DELAYED_POST))
    output = {}
    for name, window in windows.items():
        later = in_window(delayed, window)
        earlier = primary.loc[primary["auction_key"].isin(later["auction_key"])]
        kept = ~later["date"].isin(minutes).to_numpy()
        output[name] = {
            **decay_summary(earlier, later),
            "without_fomc_minutes": decay_summary(earlier.iloc[kept], later.iloc[kept]),
            "excluded_auctions": [row for row in excluded if window.contains(row["date"])],
        }
    return output


def decay_summary(earlier: pd.DataFrame, later: pd.DataFrame) -> Json:
    """Measure the matched post-leg loss relative to a strictly positive baseline."""
    assert later["auction_key"].tolist() == earlier["auction_key"].tolist()
    baseline_bp = float(earlier["post_leg_bp"].mean())
    delayed_bp = float(later["post_leg_bp"].mean())
    loss = (baseline_bp - delayed_bp) / baseline_bp if baseline_bp > 0 else np.nan
    difference_bp = later["post_leg_bp"].to_numpy(dtype=np.float64) - earlier[
        "post_leg_bp"
    ].to_numpy(dtype=np.float64)
    estimate = nw_mean(difference_bp)
    if earlier.empty:
        verdict = "unavailable"
    elif baseline_bp <= 0:
        verdict = "not_applicable"
    else:
        verdict = "flagged" if loss > 0.75 else "not_flagged"
    return {
        "verdict": verdict,
        "n_auctions": len(later),
        "baseline_post_bp": baseline_bp,
        "delayed_post_bp": delayed_bp,
        "fraction_lost": loss,
        "paired_difference_bp": estimate.mean,
        "paired_difference_nw_t": estimate.t,
    }


def kill_criteria(primary: Json, placebo: Json, decay: Json) -> tuple[Json, str]:
    """Apply all frozen decision thresholds and leave the owner's holdout unrun."""
    dev, val = primary[DEVELOPMENT], primary[VALIDATION]
    kill1 = dev["mean_net_bp"] <= 0 or not np.isfinite(dev["nw_t"]) or dev["nw_t"] < 2
    kill2 = val["mean_net_bp"] <= 0
    control_tests = {}
    for name, result in placebo.items():
        control, matched = result["controls"], result["matched_auctions"]
        threshold_bp = 0.5 * matched["mean_gross_bp"]
        statistic = control["gross_nw_t"]
        if np.isfinite(threshold_bp) and np.isfinite(statistic):
            hit = control["mean_gross_bp"] >= threshold_bp and statistic >= 2
            verdict = "triggered" if hit else "not_triggered"
        else:
            verdict = "unavailable"
        control_tests[name] = {
            "verdict": verdict,
            "control_mean_gross_bp": control["mean_gross_bp"],
            "control_gross_nw_t": statistic,
            "threshold_bp": threshold_bp,
        }
    placebo_verdicts = {row["verdict"] for row in control_tests.values()}
    kill3 = "triggered" in placebo_verdicts
    kill3_verdict = (
        "triggered"
        if kill3
        else ("unavailable" if "unavailable" in placebo_verdicts else "not_triggered")
    )
    delay_verdicts = {row["verdict"] for row in decay.values()}
    delay_verdict = next(
        label
        for label in ("flagged", "not_flagged", "unavailable", "not_applicable")
        if label in delay_verdicts
    )
    watch = (
        kill1
        and dev["mean_gross_bp"] > 0
        and dev["gross_nw_t"] >= 2
        and kill3_verdict == "not_triggered"
    )
    if watch:
        status = "watch"
    elif kill1 or kill2 or kill3:
        status = "reject"
    else:
        status = "await_holdout" if kill3_verdict == "not_triggered" else "inconclusive"
    return {
        "1_development_net": {
            "verdict": "triggered" if kill1 else "not_triggered",
            "mean_net_bp": dev["mean_net_bp"],
            "nw_t": dev["nw_t"],
            "minimum_nw_t": 2.0,
        },
        "2_validation_net": {
            "verdict": "triggered" if kill2 else "not_triggered",
            "mean_net_bp": val["mean_net_bp"],
        },
        "3_placebo": {"verdict": kill3_verdict, **control_tests},
        "4_execution_decay": {
            "verdict": delay_verdict,
            "flag_if_fraction_lost_above": 0.75,
            **decay,
        },
        "5_holdout": {
            "verdict": "not_run",
            "evidence": "Only the owner may run the holdout and the extract has no holdout prices.",
        },
    }, status


def proposal_events(events: list[Auction], design: Proposal, calendar: Calendar) -> list[Auction]:
    """Select announced calendar events for one design, including the minutes-day screen."""
    mapping = dict(design.tenor_roots)
    subset = [
        event
        for event in events
        if event.tenor_years in mapping
        and event.day not in calendar.minutes
        and (event.reopening or not design.reopenings_only)
    ]
    return screen_auctions(subset, mapping, calendar)[0]


def proposal_price_requests(candidates: list[tuple[Proposal, list[Auction]]]) -> Requests:
    """Batch only the active time window of each candidate's single round trip."""
    requests: Requests = defaultdict(set)
    for design, events in candidates:
        mapping = dict(design.tenor_roots)
        for event in events:
            requests[mapping[event.tenor_years], event.day].add(design.leg)
    return requests


def proposal_years(design: Proposal, window: Window) -> float:
    """Use elapsed window years after the stated TN launch where it limits eligibility."""
    return (
        Window(TN_START, window.end).years
        if design.tenor_roots == ((10, "TN"),) and window.start < TN_START
        else window.years
    )


def proposal_cost_diagnostics(sample: pd.DataFrame) -> Json:
    """Derive break-even cost and a 1.5-tick sensitivity for the selected one-leg rule."""
    tick_cost_bp = sample["cost_bp"] * (1 - FEE_USD / sample["cost_usd"])
    fee_bp = sample["cost_bp"] - tick_cost_bp
    net_bp = sample["net_bp"] - 0.5 * tick_cost_bp
    stress = nw_mean(net_bp.to_numpy(dtype=np.float64))
    return {
        "mean_tick_cost_bp": tick_cost_bp.mean(),
        "mean_fee_bp": fee_bp.mean(),
        "break_even_tick_multiple_plus_fee": (
            (sample["gross_bp"].mean() - fee_bp.mean()) / tick_cost_bp.mean()
            if not sample.empty
            else np.nan
        ),
        "mean_net_at_1_5_ticks_bp": stress.mean,
        "net_at_1_5_ticks_nw_t": stress.t,
        "net_at_1_5_ticks_ci95_bp": stress.ci95,
    }


def proposal_spec(design: Proposal, variant_id: str) -> Json:
    """Specify the selected rule, accounting, and data conditions for reproduction."""
    return {
        "name": "AUC-1b",
        "variant_id": variant_id,
        **design.params(),
        "auction_kind": "nominal_fixed_coupon",
        "tenor_definition": "original term",
        "close_et": "13:00",
        "timezone": NY,
        "contract": "dated front contract throughout the root-session from the roll table",
        "signal": "announced calendar only, with no auction results or market threshold",
        "sizing": "one signed DV01 unit per auction, summed on coincident events",
        "gross_bp_formula": "position * 10000 * (exit_px - entry_px) / entry_px / duration",
        "duration": {root: DURATIONS[root] for _, root in design.tenor_roots},
        "face_usd": {root: FACE_USD[root] for _, root in design.tenor_roots},
        "entry_price_rule": "open of the first trade second at or after entry and before exit",
        "exit_price_rule": "close of the last trade second starting strictly before exit",
        "round_trip_cost": {
            "ticks": 1.0,
            "fee_usd": FEE_USD,
            "tick_definition": "dated min_price_increment matched on root, ID, symbol and date",
            "conversion": "convert cost to price bps at own entry, then divide by duration",
        },
        "exclusions": [
            "non-nominal auctions, other tenors, other issue types if reopening-only, "
            "and non-13:00 closes",
            "scheduled or unscheduled FOMC statements and published minutes dates",
            "no ZN session or no ZN minute trade after 14:00 New York",
            "Databento degradation and global or root-specific data quality exclusions",
            "the 2021-12-02 small-value contingency test",
            "pre-2016-01-12 TN where applicable",
            "no trade in the active leg, missing or ambiguous tick, contract/session mismatch, "
            "unordered timestamps or invalid trade prices",
        ],
    }


def proposal_kill_list() -> list[Json]:
    """Return the proposed falsification thresholds, with the study's unchanged admission gate."""
    return [
        {
            "stage": "before_holdout",
            "reject_if": "development net NW t < 2.5 or validation mean net bp <= 0",
            "minimum_development_net_nw_t": 2.5,
            "validation_net_bp_must_exceed": 0.0,
        },
        {
            "stage": "holdout_economics",
            "reject_if": "mean net bp <= 0 or net NW t < 2 at baseline cost",
            "minimum_net_nw_t": 2.0,
            "net_bp_must_exceed": 0.0,
        },
        {
            "stage": "holdout_cost_stress",
            "reject_if": "mean net bp <= 0 at 1.5 dated ticks plus USD 2.50 per round trip",
            "cost_ticks": 1.5,
            "net_bp_must_exceed": 0.0,
        },
        {
            "stage": "holdout_placebo",
            "reject_if": "control gross >= half the paired auction gross and control NW t >= 2",
            "control_rule": "same root and clock, directional seven-day matching, skip minutes",
            "gross_fraction": 0.5,
            "minimum_control_nw_t": 2.0,
        },
        {
            "stage": "execution_replay",
            "reject_if": "one-contract executable bid/ask replay yields mean net bp <= 0 "
            "after USD 2.50 fees and a one-second delay at both scheduled clocks",
            "delay_s": 1,
            "price_rule": "take the ask for buys and bid for sells at the delayed clocks, "
            "with at least one contract displayed on the required side",
            "net_bp_must_exceed": 0.0,
            "missing_quotes": "leave executable economics unverified",
        },
    ]


def cost_survival_hypothesis(design: Proposal, diagnostics: Json) -> str:
    """Explain why announced supply might clear a single round trip and quantify the buffer."""
    mechanism = (
        "Anticipated duration supply can still prompt dealers to hedge in futures into the "
        "scheduled close. This short leg earns the concession and is flat before results."
        if design.leg.position < 0
        else "Dealers may unwind portfolio duration hedges just after results. A long-end future "
        "can express that repricing even when the auctioned bond is shorter. The short window "
        "limits exposure to later flows."
    )
    reopening = (
        " Reopenings add supply to a bond with an established secondary market."
        if design.reopenings_only
        else ""
    )
    dev_multiple = diagnostics[DEVELOPMENT]["break_even_tick_multiple_plus_fee"]
    val_multiple = diagnostics[VALIDATION]["break_even_tick_multiple_plus_fee"]
    stressed_bp = diagnostics[VALIDATION]["mean_net_at_1_5_ticks_bp"]
    return (
        f"{mechanism}{reopening} One round trip in a longer-duration future lowers the cost "
        "in yield-equivalent bp. Skipping minutes days removes that scheduled competing flow. "
        f"Break-even round-trip costs were {dev_multiple:.2f} ticks in development and "
        f"{val_multiple:.2f} in previously seen validation, each plus USD 2.50. Validation "
        f"net at 1.5 ticks was {stressed_bp:+.3f} bp. Crowding, changed hedging and actual "
        "fills could erase that thin buffer."
    )


def research_proposal(
    auctions: list[Auction],
    calendar: Calendar,
    windows: dict[str, Window],
    contracts: dict[SessionKey, Contract],
) -> tuple[Json, Counter[str]]:
    """Rank the fixed search on development, then price only the frozen winner in validation."""
    assert len(PROPOSALS) == len(set(PROPOSALS)) == 48
    dev, val = (windows[name] for name in WINDOW_NAMES)
    dev_events = [event for event in auctions if dev.contains(event.day)]
    candidates = [(design, proposal_events(dev_events, design, calendar)) for design in PROPOSALS]
    dev_prices, counts = fetch_prices(proposal_price_requests(candidates), contracts)
    trials: list[Json] = []
    dev_samples: list[pd.DataFrame] = []
    for index, (design, events) in enumerate(candidates, start=1):
        trades, excluded = score_auctions(
            events, dict(design.tenor_roots), dev_prices, legs=(design.leg,)
        )
        dev_samples.append(trades)
        summary = summarize(trades, proposal_years(design, dev))
        trials.append(
            {
                "id": f"AUC-1b-{index:02d}",
                "params": design.params(),
                "development": summary,
                "n_price_exclusions": len(excluded),
                "p_value_positive": float(stats.norm.sf(summary["nw_t"])),
            }
        )
    p_values = np.array([trial["p_value_positive"] for trial in trials], dtype=np.float64)
    for trial, adjusted in zip(trials, holm(p_values), strict=True):
        trial["holm_p_positive"] = float(adjusted)
    testable = [i for i, trial in enumerate(trials) if np.isfinite(trial["development"]["nw_t"])]
    if not testable:
        msg = "no AUC-1b development trials have testable NW t-statistics"
        raise ValueError(msg)
    winner = max(testable, key=lambda i: cast(float, trials[i]["development"]["nw_t"]))
    selected, trial, dev_sample = PROPOSALS[winner], trials[winner], dev_samples[winner]

    val_events = proposal_events(
        [event for event in auctions if val.contains(event.day)], selected, calendar
    )
    val_prices, val_counts = fetch_prices(
        proposal_price_requests([(selected, val_events)]), contracts
    )
    counts.update(val_counts)
    val_sample, excluded = score_auctions(
        val_events, dict(selected.tenor_roots), val_prices, legs=(selected.leg,)
    )
    development = trial["development"]
    validation = summarize(val_sample, proposal_years(selected, val))
    dev_pass = bool(development["nw_t"] >= 2.5)
    val_pass = bool(validation["mean_net_bp"] > 0)
    diagnostics = {
        DEVELOPMENT: {
            **proposal_cost_diagnostics(dev_sample),
            "fill_timing": timing_stats(dev_sample, dev_prices, (selected.leg,)),
        },
        VALIDATION: {
            **proposal_cost_diagnostics(val_sample),
            "fill_timing": timing_stats(val_sample, val_prices, (selected.leg,)),
        },
    }
    return {
        "spec": proposal_spec(selected, trial["id"]),
        "variants_searched": trials,
        "n_variants_searched": len(trials),
        "selection_rule": "highest development net Newey-West t, with ties in fixed search order",
        "development": development,
        "validation": validation,
        "validation_previously_seen": True,
        "validation_price_exclusions": excluded,
        "advancement_gate": {
            "development_nw_t_at_least_2_5": dev_pass,
            "validation_net_positive": val_pass,
            "eligible_for_owner_holdout": dev_pass and val_pass,
            "holdout_run": False,
        },
        "selected_cost_and_fill_diagnostics": diagnostics,
        "kill_list": proposal_kill_list(),
        "why_it_should_survive_after_2024": cost_survival_hypothesis(selected, diagnostics),
    }, counts


def check_result_blindness(
    table: pd.DataFrame,
    span: Window,
    calendar: Calendar,
    primary: pd.DataFrame,
    *,
    exclusions: list[Json],
    prices: dict[SessionKey, SessionPrices],
) -> Json:
    """Poison every auction results column and verify the complete primary scoring pipeline."""
    columns = (*RESULT_COLUMNS, "offering_amt")
    poisoned = table.assign(
        **{field: -1_000_000 - idx - np.arange(len(table)) for idx, field in enumerate(columns)}
    )
    assert all(not table[field].equals(poisoned[field]) for field in columns)
    blind_calendar = auction_calendar(poisoned)
    assert blind_calendar == auction_calendar(table)
    blinded = [event for event in blind_calendar if span.contains(event.day)]
    candidates, calendar_exclusions = screen_auctions(blinded, PRIMARY_MAP, calendar)
    rescored, price_exclusions = score_auctions(candidates, PRIMARY_MAP, prices)
    pd.testing.assert_frame_equal(primary, rescored, check_exact=True)
    assert exclusions == calendar_exclusions + price_exclusions
    return {
        "auction_rows_poisoned": len(table),
        "fields_poisoned": list(columns),
        "primary_rows_identical": len(primary),
        "pre_leg_and_primary_unchanged": True,
        "shared_auction_calendar_unchanged": True,
    }


def self_check() -> None:
    """Check strict exits, delayed opens, signs, tick conversions and Holm on known inputs."""
    anchor = close_time(date(2024, 1, 8))
    offsets_s = np.array([-180 * 60, -61, -60, 301, 185 * 60 - 1, 185 * 60])
    tape = Tape(
        anchor.value + offsets_s * SECOND_NS,
        np.array([100.0, 101.0, 1000.0, 99.0, 101.0, 1000.0]),
        np.array([101.0, 99.0, 1000.0, 100.0, 102.0, 1000.0]),
    )
    pre = measure_leg(tape, anchor.value, PRE, choose_entry(tape, anchor.value, PRE))
    post = measure_leg(tape, anchor.value, POST, choose_entry(tape, anchor.value, POST))
    assert pre is not None
    assert post is not None
    assert pre.entry.ts_ns == tape.ts_ns[0]
    assert pre.exit_ns == tape.ts_ns[1]
    assert post.entry.ts_ns == tape.ts_ns[3]
    assert post.exit_ns == tape.ts_ns[4]
    assert choose_entry(tape, anchor.value, Leg(-2, -1, -1)) == Entry(int(tape.ts_ns[1]), 101.0, -1)
    assert choose_entry(tape, anchor.value, Leg(183, 184, 1)) is None
    only_deadline = Tape(tape.ts_ns[-1:], tape.open_px[-1:], tape.close_px[-1:])
    assert choose_entry(only_deadline, anchor.value, POST) is None
    assert pre.gross_pbps == 100
    assert np.isclose(post.gross_pbps, 30_000 / 99)
    for leg, fill in ((PRE, pre), (POST, post)):
        check_entry(tape, anchor.value, leg, fill.entry)
    session = SessionPrices(Contract(42, "ZTH4", 0.0078125), {PRE: pre, POST: post})
    scored = trade_pnl(session, "ZT", PRIMARY.both_legs)
    cost_usd = 2 * (2_000 * 0.0078125 + 2.50)
    assert scored["cost_usd"] == cost_usd
    assert scored["gross_usd"] == 8_000
    assert np.isclose(scored["cost_bp"], 10_000 * cost_usd / 4_000 * (1 / 100 + 1 / 99) / 1.9)
    assert np.isclose(scored["net_bp"], scored["gross_bp"] - scored["cost_bp"])
    np.testing.assert_allclose(holm(np.array([0.01, 0.04, 0.03, np.nan])), [0.04, 0.09, 0.09, 1.0])
    history = pd.Series([np.nan, 3.0, 5.0, np.nan, 1.0, np.nan, 7.0])
    np.testing.assert_allclose(
        prior_window(history, 2, median=True), [np.nan, np.nan, np.nan, 4, 4, 3, 3]
    )
    assert len(GRID) * len(GRID_MAPS) == 224
    assert len(PROPOSALS) == len(set(PROPOSALS)) == 48
    assert close_time(date(2024, 1, 8)).hour == 18
    assert close_time(date(2024, 7, 8)).hour == 17


def clean_json(obj: Any) -> Any:
    """Make missing numerical quantities JSON null, and serialize session dates as ISO strings."""
    if isinstance(obj, dict):
        return {key: clean_json(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [clean_json(value) for value in obj]
    if isinstance(obj, (date, pd.Timestamp)):
        return obj.isoformat()
    if isinstance(obj, np.generic):
        return clean_json(obj.item())
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def write_trials(output: Path, results: Json) -> None:
    """Log all family cells and registered diagnostics in the authorized local trial ledger."""
    cols = (
        "date",
        "signal",
        "version",
        "params",
        "target",
        "h",
        "ic",
        "ic_t",
        "net_bp_per_trade",
        "sharpe",
        "n_obs",
        "gate_reached",
        "decision",
        "notes",
    )
    trials: list[tuple[str, Json, str, str]] = []
    for name, summary in results["primary"].items():
        trials.append((f"primary/{name}", summary, "primary", results["status"]))
        matched = results["placebo"][name]
        for test in ("matched_auctions", "controls", "auction_minus_control"):
            trials.append((f"placebo/{name}/{test}", matched[test], "diagnostic", "reported"))
            trials.append(
                (
                    f"placebo/{name}/{test}/without_fomc_minutes",
                    matched["without_fomc_minutes"][test],
                    "diagnostic",
                    "reported",
                )
            )
        for test, row in results["robustness"][name].items():
            if isinstance(row, dict) and "n_auctions" in row:
                trials.append((f"robustness/{name}/{test}", row, "diagnostic", "reported"))
        for root, row in results["robustness"][name]["cross_curve_10y"].items():
            trials.append((f"robustness/{name}/10y_{root}", row, "diagnostic", "reported"))
        trials.append(
            (
                f"execution_decay/{name}",
                results["kill_criteria"]["4_execution_decay"][name],
                "diagnostic",
                results["kill_criteria"]["4_execution_decay"][name]["verdict"],
            )
        )
    for label, summary in results["robustness"]["development_eras"].items():
        trials.append((f"robustness/development/{label}", summary, "diagnostic", "reported"))
    members = [*results["secondary"], *results["conditioners"].values()]
    for row in members:
        decision = (
            "untestable"
            if row["p_value"] is None
            else "passes_holm"
            if row["holm_p"] < 0.05
            else "fails_holm"
        )
        trials.append((row["id"], row, "family", decision))
    proposal = results["round2_proposal"]
    selected_id = proposal["spec"]["variant_id"]
    for trial in proposal["variants_searched"]:
        trials.append(
            (
                trial["id"],
                {**trial["development"], **trial},
                "proposal_search",
                "selected" if trial["id"] == selected_id else "evaluated",
            )
        )
    trials.append(
        (
            f"{selected_id}/validation",
            {**proposal["validation"], "params": proposal["spec"]},
            "proposal_validation",
            "reported",
        )
    )
    with output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=cols, lineterminator="\n")
        writer.writeheader()
        for label, row, gate, decision in trials:
            metrics = trial_net_summary(row)
            params: Json = {
                key: row[key]
                for key in ("tenor_years", "root", "leg", "length_min", "post_start_min")
                if key in row
            }
            is_proposal = gate.startswith("proposal_")
            if is_proposal:
                params = row["params"]
            writer.writerow(
                {
                    "date": "2026-11-30",
                    "signal": "AUC-1b" if is_proposal else "AUC-1",
                    "version": "proposal" if is_proposal else "v1-r2",
                    "params": json.dumps({"id": label, **params}),
                    "target": row.get("test", "net yield-equivalent bp"),
                    "h": params["exit_min_from_close"] - params["entry_min_from_close"]
                    if is_proposal
                    else row.get("length_min", ""),
                    "net_bp_per_trade": metrics.get("mean_net_bp_per_trade"),
                    "sharpe": metrics.get("sharpe_ann"),
                    "n_obs": metrics.get("n_auctions", row.get("n_eligible")),
                    "gate_reached": gate,
                    "decision": decision,
                    "notes": json.dumps(
                        {
                            key: row[key]
                            for key in (
                                "p_value",
                                "holm_p",
                                "nw_t",
                                "p_value_positive",
                                "holm_p_positive",
                            )
                            if key in row
                        }
                    ),
                }
            )


def plot_figures(
    output: Path, results: Json, primary: pd.DataFrame, windows: dict[str, Window]
) -> None:
    """Render the matched yield paths and window-specific cumulative net P&L as PNGs."""
    # Keep font and plotting caches inside the writable study folder for an offline run.
    from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: PLC0415
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter  # noqa: PLC0415
    from matplotlib.figure import Figure  # noqa: PLC0415

    path_fig = Figure(figsize=(10, 4.8), layout="constrained")
    pnl_fig = Figure(figsize=(10, 4.4), layout="constrained")
    FigureCanvasAgg(path_fig)
    FigureCanvasAgg(pnl_fig)
    path_fig.suptitle("Treasury futures around the 13:00 ET auction close", fontweight="bold")
    pnl_fig.suptitle("AUC-1 cumulative net P&L", fontweight="bold")
    path_axes = path_fig.subplots(1, 2, sharey=True)
    pnl_axes = pnl_fig.subplots(1, 2, sharey=True)
    minutes = frozenset(
        map(date.fromisoformat, results["diagnostics"]["calendar"]["fomc_minutes_dates"])
    )
    for index, (name, window) in enumerate(windows.items()):
        path = results["placebo"][name]["path"]
        path_ax = path_axes[index]
        paired_n = results["placebo"][name]["matched_auctions"]["n_auctions"]
        path_ax.set_title(f"{name.title()} · {paired_n} matched auctions", fontsize=10)
        path_ax.plot(
            path["minute_from_close"], path["auction_yield_bp"], color="#174c75", label="Auction"
        )
        path_ax.plot(
            path["minute_from_close"],
            path["control_yield_bp"],
            color="#a3531c",
            label="Matched controls",
        )
        path_ax.axvline(0, color="#525a65", linewidth=0.8, linestyle="--")
        path_ax.axhline(0, color="#a9b0b7", linewidth=0.8, zorder=0)
        path_ax.set(
            xlim=(-180, 185), xticks=(-180, -120, -60, 0, 60, 120, 185), xlabel="Minutes from close"
        )
        path_ax.legend(loc="best", frameon=False, fontsize=9)
        auctions = in_window(primary, window)
        ax = pnl_axes[index]
        ax.set_title(f"{name.title()} · {len(auctions)} auctions", fontsize=10)
        locator = AutoDateLocator(minticks=3, maxticks=6)  # type: ignore[no-untyped-call]  # mpl
        ax.xaxis.set_major_locator(locator)
        formatter = ConciseDateFormatter(locator)  # type: ignore[no-untyped-call]  # mpl
        ax.xaxis.set_major_formatter(formatter)
        ax.plot(
            [window.start, *auctions["date"]],
            [0, *auctions["net_bp"].cumsum()],
            color="#174c75",
            label="All eligible auctions",
        )
        without_minutes = auctions.loc[~auctions["date"].isin(minutes)]
        ax.plot(
            [window.start, *without_minutes["date"]],
            [0, *without_minutes["net_bp"].cumsum()],
            color="#a3531c",
            label="Without FOMC minutes",
        )
        ax.legend(loc="best", frameon=False, fontsize=9)
        ax.axhline(0, color="#a9b0b7", linewidth=0.8, zorder=0)
        ax.set_xlabel("Auction date")
        for plot in (ax, path_ax):
            plot.spines[["top", "right"]].set_visible(False)
            plot.grid(axis="y", color="#e4e8ed", linewidth=0.6)
            plot.set_axisbelow(True)
    path_axes[0].set_ylabel("Yield-equivalent change from 10:00 ET (bp)")
    pnl_axes[0].set_ylabel("Cumulative net P&L (yield-equivalent bp)")
    path_fig.savefig(output / "auction_yield_path.png", dpi=160)
    pnl_fig.savefig(output / "cumulative_net_pnl.png", dpi=160)


def evaluate_family(
    table: pd.DataFrame,
    primary_candidates: list[Auction],
    primary: pd.DataFrame,
    grid_candidates: dict[tuple[int, str], list[Auction]],
    prices: dict[SessionKey, SessionPrices],
    *,
    development: Window,
    minutes: frozenset[date],
    concession_requests: dict[str, tuple[SessionKey, Leg]],
) -> Json:
    """Evaluate the entire development family with one shared Holm correction."""
    grid = secondary_grid(grid_candidates, prices, development)
    assert len(grid) == len({cell["id"] for cell in grid}) == 224
    indicators, diagnostics = condition_history(table, concession_requests, prices, development.end)
    dev_candidates = [event for event in primary_candidates if development.contains(event.day)]
    post, _ = score_auctions(dev_candidates, PRIMARY_MAP, prices, spec=Spec("post", 180, 5))
    dev_primary = in_window(primary, development)
    assert dev_primary["auction_key"].tolist() == post["auction_key"].tolist()
    conditioners = conditioner_results(dev_primary, post, indicators, development.years, minutes)
    members = [*grid, *conditioners.values()]
    assert len(members) == 228
    p_values = np.array([member["p_value"] for member in members], dtype=np.float64)
    for member, adjusted in zip(members, holm(p_values), strict=True):
        member["holm_p"] = float(adjusted)
    return {
        "secondary": grid,
        "conditioners": conditioners,
        "n_variants_evaluated": len(members),
        "n_tests_available": int(np.isfinite(p_values).sum()),
        "n_holm_p_below_0_05": sum(member["holm_p"] < 0.05 for member in members),
        "n_positive_tests_with_holm_p_below_0_05": sum(
            member["holm_p"] < 0.05 and member["nw_t"] > 0 for member in members
        ),
        "deflated_sharpe_best": deflated_sharpe(members),
        "conditioner_history_audit": diagnostics,
    }


def run_study(
    windows: dict[str, Window], manifest: Json, extract: Path
) -> tuple[Json, pd.DataFrame]:
    """Run the frozen study and return all serializable outputs and the dated primary trades."""
    span = Window(windows[DEVELOPMENT].start, windows[VALIDATION].end)
    table = auc1.auctions()
    all_auctions = auction_calendar(table)
    if not all_auctions or max(event.day for event in all_auctions) > span.end:
        msg = "empty auction table or data beyond validation"
        raise ValueError(msg)
    auctions = [event for event in all_auctions if span.contains(event.day)]
    if not any(event.kind == "frn" for event in auctions):
        msg = "the Round 2 extract must contain FRN auction dates for the placebo"
        raise ValueError(msg)
    calendar, calendar_audit = read_calendar(extract, span)
    contracts, contract_audit = read_contracts(extract, span)
    logging.info("Selecting AUC-1b on development and scoring only the selected rule in validation")
    round2_proposal, proposal_audit = research_proposal(auctions, calendar, windows, contracts)
    candidates, calendar_exclusions = screen_auctions(auctions, PRIMARY_MAP, calendar)
    assert any(row["auction_key"] == SMALL_VALUE_TEST for row in calendar_exclusions)
    auction_days = {event.day for event in auctions}
    controls = plan_controls(candidates, auction_days, calendar, windows)
    controls_without_minutes = plan_controls(
        [event for event in candidates if event.day not in calendar.minutes],
        auction_days | calendar.minutes,
        calendar,
        windows,
    )
    grid_candidates, grid_calendar_exclusions = {}, {}
    for tenor, root in GRID_MAPS:
        subset = [
            event
            for event in auctions
            if event.kind == "nominal"
            and event.tenor_years == tenor
            and windows[DEVELOPMENT].contains(event.day)
        ]
        eligible, excluded = screen_auctions(subset, {tenor: root}, calendar)
        grid_candidates[tenor, root] = eligible
        grid_calendar_exclusions[f"{tenor}y-{root}"] = excluded
    logging.info("Pricing calendar-screened auctions and controls with batched range joins")
    requests = plan_prices(candidates, grid_candidates, controls, controls_without_minutes)
    concession_requests = plan_history_concessions(auctions, windows[DEVELOPMENT], calendar)
    for session, leg in concession_requests.values():
        requests[session].add(leg)
    prices, entry_audit = fetch_prices(requests, contracts)
    primary, price_exclusions = score_auctions(candidates, PRIMARY_MAP, prices)
    exclusions = calendar_exclusions + price_exclusions
    blindness = check_result_blindness(
        table, span, calendar, primary, exclusions=exclusions, prices=prices
    )
    matches, retry_audit = resolve_controls(primary, controls, prices, contracts)
    entry_audit.update(retry_audit)
    primary_without_minutes = primary.loc[~primary["date"].isin(calendar.minutes)]
    matches_without_minutes, retry_audit = resolve_controls(
        primary_without_minutes, controls_without_minutes, prices, contracts
    )
    entry_audit.update(retry_audit)
    uncensored = set(primary["auction_key"])
    eligible_events = [event for event in candidates if event.key in uncensored]
    headline = primary_results(primary, prices, windows, calendar.minutes)
    placebo = {
        name: {
            **placebo_window(in_window(primary, window), controls, matches, prices, window.years),
            "without_fomc_minutes": placebo_window(
                in_window(primary_without_minutes, window),
                controls_without_minutes,
                matches_without_minutes,
                prices,
                window.years,
            ),
        }
        for name, window in windows.items()
    }
    family = evaluate_family(
        table,
        candidates,
        primary,
        grid_candidates,
        prices,
        development=windows[DEVELOPMENT],
        minutes=calendar.minutes,
        concession_requests=concession_requests,
    )
    robustness = robustness_results(eligible_events, primary, prices, calendar, windows)
    decay = execution_decay(eligible_events, primary, prices, windows, calendar.minutes)
    criteria, status = kill_criteria(headline["primary"], placebo, decay)
    assert len(primary) + len(exclusions) == len(auctions)
    return {
        "signal": "AUC-1",
        "version": "v1",
        "status": status,
        "windows": {
            name: {"start": window.start, "end": window.end} for name, window in windows.items()
        },
        "durations": DURATIONS,
        "contract_face_usd": FACE_USD,
        "fee_per_leg_usd": FEE_USD,
        **headline,
        "placebo": placebo,
        **family,
        "round2_proposal": round2_proposal,
        "n_exploratory_variants": round2_proposal["n_variants_searched"],
        "robustness": robustness,
        "kill_criteria": criteria,
        "excluded_auctions": sorted(exclusions, key=lambda row: row["auction_key"]),
        "secondary_calendar_exclusions": grid_calendar_exclusions,
        "diagnostics": {
            "calendar": calendar_audit,
            "contracts": contract_audit,
            "extract_counts": manifest["counts"],
            "auction_kinds_in_analysis_span": dict(Counter(event.kind for event in auctions)),
            "auction_kinds_in_extract": dict(Counter(event.kind for event in all_auctions)),
            "trade_second_audit": dict(entry_audit),
            "round2_proposal_trade_second_audit": dict(proposal_audit),
            "result_corruption": blindness,
            "synthetic_checks_passed": True,
        },
    }, primary


def main() -> None:
    """Run the audit fixtures and regenerate the deterministic JSON, ledger and two PNGs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-check-only", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("matplotlib.font_manager").setLevel(logging.CRITICAL)
    self_check()
    if args.self_check_only:
        logging.info("Synthetic checks passed")
        return
    manifest = auc1.manifest()
    windows = read_windows(manifest)
    raw, primary = run_study(windows, manifest, auc1.study_dir())
    results = clean_json(raw)
    (OUT / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_trials(OUT / "trials.csv", results)
    with tempfile.TemporaryDirectory(dir=OUT, prefix=".mpl-") as cache:
        os.environ["MPLCONFIGDIR"] = cache
        plot_figures(OUT, results, primary, windows)
    for name, summary in results["primary"].items():
        logging.info(
            "%s · %d auctions · %+.4f bp net · NW t %.3f",
            name.title(),
            summary["n_auctions"],
            summary["mean_net_bp"],
            summary["nw_t"],
        )
    logging.info(
        "AUC-1 status %s · %d development family entries",
        results["status"],
        results["n_variants_evaluated"],
    )


if __name__ == "__main__":
    main()
