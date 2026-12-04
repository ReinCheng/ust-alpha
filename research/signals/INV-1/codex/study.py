"""Reproduce the registered INV-1 L1 study from its frozen CARRY-1 extract."""

import hashlib
import json
import math
import runpy
import tomllib
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from functools import cache
from itertools import groupby
from pathlib import Path
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import inv1

OUT = Path(__file__).resolve().parent
RUN_ID = "codex-r1-20261204"
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "ZB")
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 13.5), strict=True))
TENOR_DURATION = {
    "2-Year": 1.9,
    "3-Year": 2.8,
    "5-Year": 4.6,
    "7-Year": 6.3,
    "10-Year": 8.5,
    "20-Year": 14.5,
    "30-Year": 19.0,
}
TENOR_ROOT = dict(zip(TENOR_DURATION, ("ZT", "ZT", "ZF", "ZN", "ZN", "ZB", "ZB"), strict=True))
# CME Treasury contract face values imply USD 2,000/point for ZT and 1,000 for the others.
USD_PER_POINT = dict(zip(ROOTS, (2000.0, 1000.0, 1000.0, 1000.0), strict=True))
DV01_USD = DECISION_K * 1000
ZN_ONLY = (0.0, 0.0, 1.0, 0.0)
PRICE_COLUMNS = ["open", "high", "low", "close"]
ID_COLUMNS = ["session_date", "instrument_id", "symbol"]
AUCTION_COLUMNS = [
    "auction_date", "issue_date", "security_type", "cusip", "original_security_term",
    "inflation_index_security", "floating_rate", "closing_time_comp", "primary_dealer_accepted",
    "total_accepted",
]  # fmt: skip
KINDS = ("mid_month", "month_end", "other")
type FloatArray = npt.NDArray[np.float64]
type Kind = Literal["mid_month", "month_end", "other"]
type Disposition = Literal["traded", "warm_up", "overlap", "too_short", "data_drop", "excluded"]
type LegWeights = tuple[float, float, float, float]

DISPOSITIONS: tuple[Disposition, ...] = (
    "traded",
    "warm_up",
    "overlap",
    "too_short",
    "data_drop",
    "excluded",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive bounds on settlement or placebo anchor dates."""

    start: date
    end: date

    def contains(self, day: date) -> bool:
        """Return whether a calendar date is in the window."""
        return self.start <= day <= self.end

    def years(self) -> float:
        """Return the elapsed calendar years of the declared window."""
        return ((self.end - self.start).days + 1) / 365.2425


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """A registered decision rule or calendar comparator."""

    candidate_id: str
    name: str
    horizon: int = 5
    total_accepted: bool = False
    tenor_matched: bool = False
    restrict_kind: Kind | None = None


H1 = Variant(candidate_id="INV-1/H1/base", name="H1")
SECONDARIES = (
    Variant(candidate_id="INV-1/S1/totalaccepted", name="Total accepted", total_accepted=True),
    Variant(candidate_id="INV-1/S2/tenormatched", name="Tenor-matched", tenor_matched=True),
    Variant(candidate_id="INV-1/S3/hold3", name="Three sessions", horizon=3),
    Variant(candidate_id="INV-1/S4/midmonth", name="Mid-month only", restrict_kind="mid_month"),
    Variant(candidate_id="INV-1/S5/monthend", name="Month-end only", restrict_kind="month_end"),
    Variant(candidate_id="INV-1/S6/exfomc", name="Excluding FOMC"),
)
PLACEBO = Variant(candidate_id="INV-1/B/placebo", name="Calendar placebo")
N_TESTED = 1 + len(SECONDARIES)


@dataclass(frozen=True, slots=True, kw_only=True)
class EomWindow:
    """EOM-1 is active after the start mark and through the end mark."""

    start: date
    end: date


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Common marked CME sessions and the EOM-1 cutoff for each entry."""

    days: tuple[date, ...]
    eom: tuple[EomWindow, ...]
    eom_limit: tuple[int, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RootPath:
    """Yield-equivalent bp on each interval ending at a marked session."""

    returns_bp: FloatArray
    stress_bp_at_entry: FloatArray
    roll_indices: tuple[int, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Cluster:
    """Auction features and long weights known by the settlement decision."""

    day: date
    kind: Kind
    last_auction: pd.Timestamp
    dealer_w: float | None
    total_w: float | None
    dealer_share: LegWeights


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """Decision at the entry mark and its scheduled close on the marked-session clock."""

    anchor: date
    kind: Kind | None
    disposition: Disposition
    entry: int | None = None
    exit: int | None = None
    w: float | None = None
    legs: LegWeights = ZN_ONLY
    reason: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Hold:
    """A completed hold and its P&L in bp per USD 3k DV01."""

    plan: Plan
    gross_bp: float
    net_bp: float
    stress_bp: float


type Book = Literal["gross_bp", "net_bp", "stress_bp"]
BOOKS: tuple[Book, ...] = ("gross_bp", "net_bp", "stress_bp")


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """A book's eligible holds and synchronized daily accounting."""

    plans: tuple[Plan, ...]
    holds: tuple[Hold, ...]
    daily: dict[Book, FloatArray]


@dataclass(frozen=True, slots=True, kw_only=True)
class Statistics:
    """Typed entry points to the repository's tested research estimators."""

    nw_t: Callable[[FloatArray, int], float]
    lrv: Callable[[FloatArray, int], float]
    dsr: Callable[[FloatArray, int, float], dict[str, float]]
    holm: Callable[[Sequence[float], str], list[float]]


class HoldPoint(TypedDict):
    """A concentration observation with its decision and exit date."""

    anchor: str
    entry: str
    exit: str
    pnl_bp: float
    mean_without_bp: float | None


class YearStats(TypedDict):
    """Hold statistics grouped by settlement or placebo anchor year."""

    holds: int
    mean_bp: float | None
    nw_t: float | None
    total_usd: float


class MetricSummary(TypedDict):
    """Summary for one cost model in a single window."""

    n_holds: int
    mean_bp: float | None
    mean_usd: float | None
    usd_per_year: float
    sd_bp: float | None
    nw_lags: int
    nw_t: float | None
    nw_se_bp: float | None
    nw_ci95_bp: list[float] | None
    positive_hit_rate: float | None
    annualized_daily_sharpe: float | None
    daily_observations: int
    best_hold: HoldPoint | None
    worst_hold: HoldPoint | None
    leave_one_year_out_t_range: list[float] | None
    leave_one_year_out_t: dict[str, float | None]
    by_year: dict[str, YearStats]


class Trial(TypedDict):
    """One public candidate-window metric and its reproduction fingerprint."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: Literal["ok", "failed"]
    note: str


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _load_windows() -> dict[str, Window]:
    section = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["inv1"]
    windows = {
        label: Window(start=date.fromisoformat(start), end=date.fromisoformat(end))
        for label in ("development", "validation")
        for start, end in (section[label],)
    }
    holdout_start = date.fromisoformat(section["holdout"][0])
    _require(
        windows["development"].end + timedelta(days=1) == windows["validation"].start
        and windows["validation"].end + timedelta(days=1) == holdout_start,
        "INV-1 windows are not consecutive.",
    )
    return windows


@cache
def _mark_time(day: date) -> pd.Timestamp:
    return (pd.Timestamp(day) + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")


def _kind(day: date) -> Kind:
    if 10 <= day.day <= 20:
        return "mid_month"
    if day.day >= 25 or day.day <= 2:
        return "month_end"
    return "other"


def _make_clock(days: tuple[date, ...], sessions: pd.DataFrame) -> Clock:
    # EOM-1 defines its trading days by its ZN session coverage criterion.
    regular = sorted(sessions.loc[sessions["n_bars"].gt(300), "session_date"])
    windows: list[EomWindow] = []
    for _, group in groupby(regular, key=lambda day: (day.year, day.month)):
        month = tuple(group)
        _require(len(month) >= 4, f"Cannot locate the EOM-1 window for {month[-1]:%Y-%m}.")
        cutoff = bisect_left(days, month[-3]) - 1
        _require(cutoff >= 0, "EOM-1 start precedes the marked data.")
        windows.append(EomWindow(start=days[cutoff], end=month[-1]))
    starts = [window.start for window in windows]
    limits = []
    for ix, day in enumerate(days):
        following = bisect_right(starts, day)
        if following > 0 and day < windows[following - 1].end:
            limits.append(ix)
        elif following < len(windows):
            limits.append(bisect_left(days, starts[following]))
        else:
            limits.append(len(days))
    return Clock(days=days, eom=tuple(windows), eom_limit=tuple(limits))


def _read_auctions() -> pd.DataFrame:
    raw = pd.read_csv(
        CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv",
        usecols=AUCTION_COLUMNS,
        dtype=str,
    )
    return raw.assign(
        auction_date=pd.to_datetime(raw["auction_date"], format="%Y-%m-%d", utc=True).dt.date,
        issue_date=pd.to_datetime(raw["issue_date"], format="%Y-%m-%d", utc=True).dt.date,
    )


def _nominal_prior_rows(auctions: pd.DataFrame) -> pd.DataFrame:
    return auctions.loc[
        auctions["security_type"].isin(("Note", "Bond"))
        & auctions["inflation_index_security"].eq("No")
        & auctions["floating_rate"].eq("No")
        & auctions["auction_date"].lt(auctions["issue_date"])
    ]


def _inventory_weights(inventory: pd.DataFrame) -> pd.DataFrame:
    past_median = inventory.shift(1).expanding(min_periods=24).median()
    return inventory.div(past_median).clip(upper=1.5).div(1.5)


def _cluster_inputs(auctions: pd.DataFrame, window: Window) -> pd.DataFrame:
    prior = _nominal_prior_rows(auctions)
    rows = prior.loc[prior["issue_date"].between(window.start, window.end)]
    _require(not rows.empty, "No qualifying INV-1 auctions in the study dates.")
    _require(
        not rows.duplicated(["issue_date", "auction_date", "cusip"]).any(),
        "Duplicate auction in an INV-1 settlement cluster.",
    )
    duration = rows["original_security_term"].map(TENOR_DURATION).div(DURATION["ZN"])
    dealer_usd = pd.to_numeric(rows["primary_dealer_accepted"], errors="raise")
    total_usd = pd.to_numeric(rows["total_accepted"], errors="raise")
    _require(
        bool(duration.notna().all())
        and np.isfinite(dealer_usd).all()
        and np.isfinite(total_usd).all()
        and bool((total_usd.gt(0) & dealer_usd.ge(0) & dealer_usd.le(total_usd)).all()),
        "Unrecognized tenor or invalid auction allotment.",
    )
    auction_clock = (
        pd.to_datetime(
            rows["auction_date"].astype(str) + " " + rows["closing_time_comp"],
            format="%Y-%m-%d %I:%M %p",
        )
        .dt.tz_localize(NY)
        .dt.tz_convert("UTC")
    )
    _require(bool(auction_clock.notna().all()), "Missing competitive auction close clock.")
    rows = rows.assign(
        dealer_equiv_usd=dealer_usd * duration,
        total_equiv_usd=total_usd * duration,
        dealer_usd=dealer_usd,
        last_auction=auction_clock,
        root=rows["original_security_term"].map(TENOR_ROOT),
    )
    grouped = rows.groupby("issue_date", sort=True).agg(
        dealer_equiv_usd=("dealer_equiv_usd", "sum"),
        total_equiv_usd=("total_equiv_usd", "sum"),
        last_auction=("last_auction", "max"),
    )
    legs = (
        rows.pivot_table(index="issue_date", columns="root", values="dealer_usd", aggfunc="sum")
        .reindex(columns=ROOTS)
        .fillna(0)
    )
    totals = legs.sum(axis=1)
    _require(bool(totals.gt(0).all()), "A settlement cluster has no dealer allotment.")
    return grouped.join(legs.div(totals, axis=0))


def _clusters(inputs: pd.DataFrame) -> tuple[Cluster, ...]:
    weights = _inventory_weights(inputs[["dealer_equiv_usd", "total_equiv_usd"]])
    result = []
    for i, day in enumerate(inputs.index):
        dealer_w, total_w = weights.iloc[i]
        zt, zf, zn, zb = inputs.iloc[i][list(ROOTS)]
        result.append(
            Cluster(
                day=day,
                kind=_kind(day),
                last_auction=inputs["last_auction"].iloc[i],
                dealer_w=float(dealer_w) if pd.notna(dealer_w) else None,
                total_w=float(total_w) if pd.notna(total_w) else None,
                dealer_share=(float(zt), float(zf), float(zn), float(zb)),
            )
        )
    return tuple(result)


def _auction_replay_check(
    auctions: pd.DataFrame, inputs: pd.DataFrame, clock: Clock, window: Window, dev_end: date
) -> dict[str, int]:
    # The library checks both future corruption and truncation of the expanding median.
    timed = inputs[["dealer_equiv_usd", "total_equiv_usd"]].set_axis(
        pd.DatetimeIndex([_mark_time(day) for day in inputs.index])
    )
    assert_causal(_inventory_weights, timed, cut_points=24)
    baseline = _clusters(inputs)
    dev = tuple(cluster for cluster in baseline if cluster.day <= dev_end)
    h1_plans = _plan_clusters(baseline, clock, H1)
    other_rules = SECONDARIES[:-1]
    other_plans = [_plan_clusters(dev, clock, rule) for rule in other_rules]
    entry_marks: set[int] = set()
    rows_perturbed = 0
    for i, cluster in enumerate(baseline):
        altered = auctions.copy()
        future = altered["auction_date"].ge(cluster.day)
        rows_perturbed += int(future.sum())
        # Preserve auction-date availability. Rewrite the inputs and try to inject the future
        # rows into the current cluster by relabeling their issue date to that settlement.
        altered.loc[future, "issue_date"] = cluster.day
        altered.loc[future, "primary_dealer_accepted"] = "123456789"
        altered.loc[future, "total_accepted"] = "987654321"
        altered.loc[future, "original_security_term"] = "30-Year"
        altered.loc[future, "security_type"] = "Bond"
        altered.loc[future, "inflation_index_security"] = "No"
        altered.loc[future, "floating_rate"] = "No"
        altered.loc[future, "closing_time_comp"] = "01:00 PM"
        altered.loc[future, "cusip"] = "PERTURBED"
        rebuilt = _clusters(_cluster_inputs(altered, window))
        prefix = tuple(item for item in rebuilt if item.day <= cluster.day)
        _require(prefix == baseline[: i + 1], f"Future auction row changed {cluster.day}.")
        _require(
            _plan_clusters(rebuilt, clock, H1)[: i + 1] == h1_plans[: i + 1],
            f"Future auction row changed an H1 entry, position, or disposition at {cluster.day}.",
        )
        if cluster.day <= dev_end:
            rebuilt_dev = tuple(item for item in rebuilt if item.day <= dev_end)
            for rule, original in zip(other_rules, other_plans, strict=True):
                _require(
                    _plan_clusters(rebuilt_dev, clock, rule)[: i + 1] == original[: i + 1],
                    f"Future auction row changed {rule.candidate_id} at {cluster.day}.",
                )
        entry = h1_plans[i].entry
        if entry is not None:
            entry_marks.add(entry)
    return {
        "settlement_cutoffs": len(baseline),
        "auction_row_perturbations": rows_perturbed,
        "distinct_settlement_entry_marks": len(entry_marks),
        "position_rules_checked": 1 + len(other_rules),
    }


def _plan_clusters(clusters: Sequence[Cluster], clock: Clock, rule: Variant) -> tuple[Plan, ...]:
    decisions = []
    prior_exit = -1
    for cluster in clusters:
        ix = bisect_right(clock.days, cluster.day) - 1
        w = cluster.total_w if rule.total_accepted else cluster.dealer_w
        plan = Plan(
            anchor=cluster.day, kind=cluster.kind, entry=ix if ix >= 0 else None, w=w,
            legs=cluster.dealer_share if rule.tenor_matched else ZN_ONLY, disposition="traded",
        )  # fmt: skip
        if rule.restrict_kind is not None and cluster.kind != rule.restrict_kind:
            plan = replace(plan, disposition="excluded", reason="cluster type outside variant")
        elif w is None:
            plan = replace(plan, disposition="warm_up", reason="fewer than 24 prior clusters")
        elif ix < 0:
            plan = replace(plan, disposition="data_drop", reason="no mark by settlement")
        elif cluster.last_auction >= _mark_time(clock.days[ix]):
            plan = replace(plan, disposition="data_drop", reason="auction not known by entry mark")
        elif ix < prior_exit:
            plan = replace(plan, disposition="overlap", reason="open hold at entry")
        else:
            end = min(ix + rule.horizon, clock.eom_limit[ix])
            if end >= len(clock.days):
                plan = replace(plan, disposition="data_drop", reason="exit beyond frozen marks")
                prior_exit = len(clock.days)
            elif end - ix < 2:
                plan = replace(
                    plan, disposition="too_short", reason="EOM-1 leaves fewer than two sessions"
                )
            else:
                plan = replace(plan, exit=end)
                prior_exit = end
        decisions.append(plan)
    return tuple(decisions)


def _placebo_plans(auctions: pd.DataFrame, clock: Clock, window: Window) -> tuple[Plan, ...]:
    coupon_dates = set(_nominal_prior_rows(auctions)["issue_date"])
    plans = []
    for ts in pd.date_range(window.start, window.end, freq="W-WED", tz="UTC"):
        wed = ts.date()
        monday, sunday = wed - timedelta(days=2), wed + timedelta(days=4)
        if any(monday + timedelta(days=k) in coupon_dates for k in range(7)):
            continue
        if any(monday <= block.end and sunday >= block.start for block in clock.eom):
            continue
        ix = bisect_left(clock.days, wed)
        end = ix + 5
        plan = Plan(anchor=wed, kind=None, disposition="traded", entry=ix, exit=end, w=1.0)
        if end >= len(clock.days):
            plan = replace(
                plan, disposition="data_drop", entry=ix if ix < len(clock.days) else None,
                exit=None, reason="five-session exit beyond frozen marks",
            )  # fmt: skip
        plans.append(plan)
    return tuple(plans)


def _extract_marks(bars: pd.DataFrame, window: Window) -> pd.DataFrame:
    timestamps = pd.DatetimeIndex(bars["ts"])
    _require(
        str(timestamps.tz) == "UTC"
        and timestamps.is_monotonic_increasing
        and not timestamps.hasnans,
        "Expected ordered, timezone-aware UTC bar starts.",
    )
    _require(
        bool(bars["session_date"].between(window.start, window.end).all()),
        "A futures session is outside the sealed extract.",
    )
    mask = timestamps.tz_convert(NY).hour == 14
    marks = bars.loc[mask, [*ID_COLUMNS, "ts", "is_front", "close"]].assign(
        source_row=np.flatnonzero(mask)
    )
    local_day = marks["ts"].dt.tz_convert(NY).dt.date
    _require(
        bool(local_day.eq(marks["session_date"]).all())
        and not marks.duplicated([*ID_COLUMNS, "ts"]).any(),
        "Ambiguous timestamp or CME session in the mark window.",
    )
    quotes = marks.drop_duplicates(ID_COLUMNS, keep="last")
    _require(
        not quotes.empty
        and np.isfinite(quotes["close"]).all()
        and bool(quotes["close"].gt(0).all()),
        "Missing or invalid completed mark prices.",
    )
    return quotes


def _future_price_check(bars: pd.DataFrame, marks: pd.DataFrame, days: tuple[date, ...]) -> int:
    # At each cutoff all four prices after it are corrupt, including the 15:00-start bar.
    # Restore the newly completed prefix in place as the cutoff advances.
    original = bars[PRICE_COLUMNS].to_numpy(dtype=np.float64)
    altered = original * 2.0 + 1.0
    starts = pd.DatetimeIndex(bars["ts"])
    cuts = starts.searchsorted(pd.DatetimeIndex([_mark_time(day) for day in days]), side="left")
    mark_rows = marks["source_row"].to_numpy(dtype=np.intp)
    baseline = marks["close"].to_numpy(dtype=np.float64)
    prior_end = 0
    corrupted_values = 0
    for end in cuts:
        altered[prior_end:end] = original[prior_end:end]
        known = mark_rows < end
        new_close = altered[mark_rows, -1]
        _require(
            np.array_equal(new_close[known], baseline[known])
            and bool(np.all(new_close[~known] != baseline[~known])),
            "Future OHLC corruption changed a mark already available at the decision.",
        )
        prior_end = int(end)
        corrupted_values += (len(bars) - prior_end) * len(PRICE_COLUMNS)
    return corrupted_values


def _attach_ticks(marks: pd.DataFrame, definitions: pd.DataFrame) -> pd.DataFrame:
    candidates = marks.merge(definitions, on=["instrument_id", "symbol"], how="left")
    days = pd.to_datetime(candidates["session_date"], utc=True)
    live = days.between(candidates["first_seen"], candidates["last_seen"])
    matched = candidates.loc[live]
    _require(
        len(matched) == len(marks)
        and not matched.duplicated(ID_COLUMNS).any()
        and np.isfinite(matched["min_price_increment"]).all()
        and bool(matched["min_price_increment"].gt(0).all()),
        "A tick lookup did not uniquely match instrument ID, symbol, and session date.",
    )
    return matched


def _root_path(
    root: str, marks: pd.DataFrame
) -> tuple[tuple[date, ...], RootPath, dict[str, object]]:
    front = marks.loc[marks["is_front"]].sort_values("session_date").reset_index(drop=True)
    _require(not front["session_date"].duplicated().any(), f"{root} has multiple front marks.")
    days = tuple(front["session_date"])
    durations = DURATION[root]
    # For the interval ending on d, use the front on d on both sides of the return.
    left = marks[[*ID_COLUMNS, "close", "min_price_increment"]].rename(
        columns={
            "session_date": "prior_day",
            "close": "prior_price",
            "min_price_increment": "prior_tick",
        }
    )
    paired = front.assign(prior_day=front["session_date"].shift(1)).merge(
        left, on=["prior_day", "instrument_id", "symbol"], how="left", validate="many_to_one"
    )
    _require(
        bool(paired["prior_price"].iloc[1:].notna().all()),
        f"{root} lacks a same-contract 15:00 pair, including the incoming mark at a roll.",
    )
    values = paired["close"].div(paired["prior_price"]).sub(1).mul(1e4 / durations)
    returns_bp = values.fillna(0).to_numpy(dtype=np.float64)
    _require(bool(np.isfinite(returns_bp).all()), f"{root} has a nonfinite daily return.")
    ids, symbols = front["instrument_id"].to_numpy(), front["symbol"].to_numpy()
    switched = (ids[1:] != ids[:-1]) | (symbols[1:] != symbols[:-1])
    rolls = tuple(int(i) for i in np.flatnonzero(switched))
    # The outgoing position at a mark uses the contract that earns the following interval.
    entry_price = paired["prior_price"].shift(-1).fillna(paired["close"])
    entry_tick = paired["prior_tick"].shift(-1).fillna(paired["min_price_increment"])
    stress_bp_at_entry = (
        (entry_tick + 2.50 / USD_PER_POINT[root]).div(entry_price).mul(1e4 / durations)
    ).to_numpy(dtype=np.float64)
    fallback_dates = front.loc[front["ts"].dt.minute.ne(59), "session_date"]
    diagnostics: dict[str, object] = {
        "front_marks": len(days),
        "front_fallback_dates": [d.isoformat() for d in fallback_dates],
        "matched_contract_marks": len(marks),
        "rolls": len(rolls),
    }
    return (
        days,
        RootPath(returns_bp=returns_bp, stress_bp_at_entry=stress_bp_at_entry, roll_indices=rolls),
        diagnostics,
    )


def _roll_clock_audit(
    bars: pd.DataFrame, marks: pd.DataFrame, days: tuple[date, ...], rolls: tuple[int, ...]
) -> list[str]:
    # The extract chose the front using full-session volume. Check the available pair
    # at the prescribed roll mark, without changing the supplied roll schedule.
    dates = {days[i]: _mark_time(days[i]) for i in rolls}
    sub = bars.loc[bars["session_date"].isin(dates), [*ID_COLUMNS, "ts", "volume"]]
    available = sub.loc[sub["ts"].lt(sub["session_date"].map(dates))]
    volume = available.groupby(ID_COLUMNS)["volume"].sum().to_dict()
    by_day = marks.loc[marks["is_front"]].set_index("session_date")
    early = []
    for i in rolls:
        old, new = by_day.loc[days[i]], by_day.loc[days[i + 1]]
        old_key = (days[i], old["instrument_id"], old["symbol"])
        new_key = (days[i], new["instrument_id"], new["symbol"])
        if volume[new_key] <= volume[old_key]:
            early.append(days[i].isoformat())
    return early


def _load_market(
    window: Window,
) -> tuple[Clock, dict[str, RootPath], dict[str, object]]:
    manifest = inv1.manifest()
    stop = window.end + timedelta(days=1)
    _require(
        manifest["span"] == [window.start.isoformat(), stop.isoformat()],
        "Invalid analysis span in the CARRY-1 manifest.",
    )
    sessions = inv1.sessions()
    _require(
        bool(sessions["session_date"].between(window.start, window.end).all())
        and not sessions["session_date"].duplicated().any(),
        "Invalid session calendar in the sealed extract.",
    )
    definitions = pd.read_parquet(
        inv1.study_dir() / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "root",
            "first_seen",
            "last_seen",
            "min_price_increment",
        ],
        filters=[
            ("root", "in", ROOTS),
            ("first_seen", "<", pd.Timestamp(stop)),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    definitions = definitions.assign(
        first_seen=pd.to_datetime(definitions["first_seen"], utc=True).dt.normalize(),
        last_seen=pd.to_datetime(definitions["last_seen"], utc=True).dt.normalize(),
    )
    paths = {}
    diagnostics = {}
    common_days: tuple[date, ...] = ()
    for root in ROOTS:
        bars = inv1.bars_1m(root)
        _require(len(bars) == manifest["counts"][f"bars_1m/{root}"], f"{root} bar count changed.")
        marks = _extract_marks(bars, window)
        matched = _attach_ticks(marks, definitions.loc[definitions["root"].eq(root)])
        days, paths[root], info = _root_path(root, matched)
        _require(
            not common_days or days == common_days,
            "Leg mark calendars differ in the frozen extract.",
        )
        common_days = days
        info["ohlc_value_perturbations"] = _future_price_check(bars, marks, days)
        info["roll_dates_incoming_not_volume_leader_by_mark"] = _roll_clock_audit(
            bars, marks, days, paths[root].roll_indices
        )
        info["bars"] = len(bars)
        diagnostics[root] = info
        del bars
    omitted = sorted(set(sessions["session_date"]).difference(common_days))
    audit: dict[str, object] = {
        "market": diagnostics,
        "extract_sessions": len(sessions),
        "marked_sessions": len(common_days),
        "sessions_without_c1_mark": [d.isoformat() for d in omitted],
        "price_cutoffs_per_root": len(common_days),
    }
    return _make_clock(common_days, sessions), paths, audit


def _desk_order_bp() -> dict[str, float]:
    try:
        models = load(inv1.study_dir() / "desk_cost.toml")
        return {root: models[root].order_cost_bp(DECISION_K) for root in ROOTS}
    except ValueError, KeyError:
        message = "The extract has no usable desk-v1 decision-size fit for all roots."
        raise ValueError(message) from None


def _replay(
    plans: tuple[Plan, ...], clock: Clock, paths: dict[str, RootPath], order_bp: dict[str, float]
) -> Replay:
    daily = {book: np.zeros(len(clock.days)) for book in BOOKS}
    holds = []
    for plan in plans:
        if plan.disposition != "traded":
            continue
        a, b, w = plan.entry, plan.exit, plan.w
        if a is None or b is None or w is None or not 0 <= a < b < len(clock.days):
            raise ValueError(f"A traded entry on {plan.anchor} has invalid mark boundaries.")
        _require(math.isclose(sum(plan.legs), 1.0), "Allocated legs must sum to one.")
        marked = slice(a + 1, b + 1)
        gross = np.zeros(b - a)
        desk_half_bp = stress_half_bp = 0.0
        for root, share in zip(ROOTS, plan.legs, strict=True):
            if share == 0:
                continue
            weight = w * share
            gross += weight * paths[root].returns_bp[marked]
            desk_half_bp += weight * order_bp[root]
            stress_half_bp += weight * paths[root].stress_bp_at_entry[a] / 2.0
        gross_bp = float(gross.sum())
        holds.append(
            Hold(plan=plan, gross_bp=gross_bp, net_bp=gross_bp - 2 * desk_half_bp,
                 stress_bp=gross_bp - 2 * stress_half_bp)
        )  # fmt: skip
        for series in daily.values():
            series[marked] += gross
        costs: tuple[tuple[Book, float], ...] = (
            ("net_bp", desk_half_bp),
            ("stress_bp", stress_half_bp),
        )
        for book, half in costs:
            daily[book][a] -= half
            daily[book][b] -= half
    for book in BOOKS:
        _require(
            math.isclose(
                float(daily[book].sum()),
                math.fsum(getattr(hold, book) for hold in holds),
                abs_tol=1e-9,
            ),
            "Daily marks and hold P&L do not reconcile.",
        )
    return Replay(plans=plans, holds=tuple(holds), daily=daily)


def _in_window(plans: Sequence[Plan], window: Window) -> tuple[Plan, ...]:
    return tuple(plan for plan in plans if window.contains(plan.anchor))


def _exclude_fomc(plans: tuple[Plan, ...], clock: Clock) -> tuple[Plan, ...]:
    calendar = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv", dtype=str)
    statements = sorted(
        date.fromisoformat(d)
        for d in calendar.loc[calendar["kind"].isin(("statement", "unscheduled_statement")), "date"]
    )
    out = []
    for plan in plans:
        adjusted = plan
        if plan.disposition == "traded":
            assert plan.entry is not None
            assert plan.exit is not None
            start, end = clock.days[plan.entry], clock.days[plan.exit]
            if bisect_right(statements, end) > bisect_right(statements, start):
                adjusted = replace(
                    plan, disposition="excluded", exit=None, reason="FOMC statement during hold"
                )
        out.append(adjusted)
    return tuple(out)


def _statistics() -> Statistics:
    tools = runpy.run_path(
        str(REPO_ROOT / ".claude" / "skills" / "quant-alpha-research" / "scripts" / "qar.py")
    )
    return Statistics(
        nw_t=tools["nw_t_mean"], lrv=tools["long_run_var"], dsr=tools["dsr"],
        holm=tools["adjust_pvalues"],
    )  # fmt: skip


def _finite(x: float) -> float | None:
    return x if math.isfinite(x) else None


def _nw_lag(n: int) -> int:
    return max(int(4 * (n / 100) ** (2 / 9)), 2)


def _nw_t(samples: FloatArray, toolkit: Statistics) -> float | None:
    return _finite(toolkit.nw_t(samples, _nw_lag(len(samples))))


def _daily_slice(
    replay: Replay, clock: Clock, window: Window, common_end: int | None = None
) -> slice:
    active = [index for hold in replay.holds for index in (hold.plan.entry, hold.plan.exit)
              if index is not None]  # fmt: skip
    first = bisect_left(clock.days, window.start)
    last = bisect_right(clock.days, window.end) - 1
    start = min([first, *active])
    stop = max([last, *active, last if common_end is None else common_end]) + 1
    return slice(start, stop)


def _sharpe(daily: FloatArray) -> float:
    if len(daily) < 2 or daily.std(ddof=1) == 0:
        return math.nan
    return float(daily.mean() / daily.std(ddof=1))


def _concentration_point(i: int, x: FloatArray, holds: tuple[Hold, ...], clock: Clock) -> HoldPoint:
    p = holds[i].plan
    assert p.entry is not None
    assert p.exit is not None
    return {
        "anchor": p.anchor.isoformat(),
        "entry": clock.days[p.entry].isoformat(),
        "exit": clock.days[p.exit].isoformat(),
        "pnl_bp": float(x[i]),
        "mean_without_bp": float((x.sum() - x[i]) / (len(x) - 1)) if len(x) > 1 else None,
    }


def _summarize(
    replay: Replay, book: Book, clock: Clock, window: Window, toolkit: Statistics
) -> MetricSummary:
    x = np.asarray([getattr(hold, book) for hold in replay.holds], dtype=np.float64)
    years = np.asarray([hold.plan.anchor.year for hold in replay.holds], dtype=int)
    n = len(x)
    lag = _nw_lag(n)
    mean = float(x.mean()) if n else None
    lrv = toolkit.lrv(x, lag) if n >= 3 else math.nan
    se = math.sqrt(lrv / n) if lrv > 0 else None
    ci = None
    if mean is not None and se is not None:
        half_width = float(stats.t.ppf(0.975, n - 1)) * se
        ci = [mean - half_width, mean + half_width]
    groups = range(window.start.year, window.end.year + 1)
    yearly: dict[str, YearStats] = {}
    loo: dict[str, float | None] = {}
    for year in groups:
        annual = x[years == year]
        yearly[str(year)] = {
            "holds": len(annual),
            "mean_bp": float(annual.mean()) if len(annual) else None,
            "nw_t": _nw_t(annual, toolkit),
            "total_usd": float(annual.sum()) * DV01_USD,
        }
        loo[str(year)] = _nw_t(x[years != year], toolkit)
    kept = [t for t in loo.values() if t is not None]
    daily = replay.daily[book][_daily_slice(replay, clock, window)]
    return {
        "n_holds": n,
        "mean_bp": mean,
        "mean_usd": mean * DV01_USD if mean is not None else None,
        "usd_per_year": float(x.sum()) * DV01_USD / window.years(),
        "sd_bp": float(x.std(ddof=1)) if n > 1 else None,
        "nw_lags": lag,
        "nw_t": _nw_t(x, toolkit),
        "nw_se_bp": se,
        "nw_ci95_bp": ci,
        "positive_hit_rate": float((x > 0).mean()) if n else None,
        "annualized_daily_sharpe": _finite(_sharpe(daily) * math.sqrt(252)),
        "daily_observations": len(daily),
        "best_hold": _concentration_point(int(x.argmax()), x, replay.holds, clock) if n else None,
        "worst_hold": _concentration_point(int(x.argmin()), x, replay.holds, clock) if n else None,
        "leave_one_year_out_t_range": [min(kept), max(kept)] if kept else None,
        "leave_one_year_out_t": loo,
        "by_year": yearly,
    }


def _net_values(holds: Sequence[Hold]) -> FloatArray:
    return np.asarray([hold.net_bp for hold in holds], dtype=np.float64)


def _welch(h1: Sequence[Hold], placebo: Sequence[Hold]) -> dict[str, float | None]:
    left, right = _net_values(h1), _net_values(placebo)
    if len(left) < 2 or len(right) < 2:
        return {"mean_difference_bp": None, "welch_t": None, "p_two_sided": None, "df": None}
    test = stats.ttest_ind(left, right, equal_var=False)
    return {
        "mean_difference_bp": float(left.mean() - right.mean()),
        "welch_t": _finite(float(test.statistic)),
        "p_two_sided": _finite(float(test.pvalue)),
        "df": _finite(float(test.df)),
    }


def _comparison(h1: Replay, placebo: Replay, window: Window) -> dict[str, object]:
    yearly = {}
    loo = {}
    for year in range(window.start.year, window.end.year + 1):
        yearly[str(year)] = _welch(
            [h for h in h1.holds if h.plan.anchor.year == year],
            [h for h in placebo.holds if h.plan.anchor.year == year],
        )
        loo[str(year)] = _welch(
            [h for h in h1.holds if h.plan.anchor.year != year],
            [h for h in placebo.holds if h.plan.anchor.year != year],
        )["welch_t"]
    values = [v for v in loo.values() if v is not None]
    return {
        **_welch(h1.holds, placebo.holds),
        "by_year": yearly,
        "leave_one_year_out_welch_t": loo,
        "leave_one_year_out_welch_t_range": [min(values), max(values)] if values else None,
    }


def _counts(replay: Replay) -> dict[str, int]:
    counts = Counter(plan.disposition for plan in replay.plans)
    by_status: dict[str, int] = {status: counts[status] for status in DISPOSITIONS}
    _require(sum(by_status.values()) == len(replay.plans), "Unaccounted-for cluster.")
    _require(by_status["traded"] == len(replay.holds), "Traded clusters and holds differ.")
    return by_status


def _ledger(replay: Replay, clock: Clock, paths: dict[str, RootPath]) -> list[dict[str, object]]:
    holds = {hold.plan.anchor: hold for hold in replay.holds}
    rows = []
    for plan in replay.plans:
        a, b = plan.entry, plan.exit
        row: dict[str, object] = {
            "anchor": plan.anchor.isoformat(),
            "cluster_type": plan.kind,
            "entry": clock.days[a].isoformat() if a is not None else None,
            "exit": clock.days[b].isoformat() if b is not None else None,
            "disposition": plan.disposition,
        }
        if plan.disposition == "traded":
            assert a is not None
            assert b is not None
            assert plan.w is not None
            hold = holds[plan.anchor]
            row.update(
                w=plan.w, marked_sessions=b - a, gross_bp=hold.gross_bp, net_bp=hold.net_bp,
                stress_bp=hold.stress_bp,
                roll_dates=sorted({
                    clock.days[i].isoformat()
                    for root, share in zip(ROOTS, plan.legs, strict=True) if share > 0
                    for i in paths[root].roll_indices if a < i < b
                }),
            )  # fmt: skip
        else:
            row["reason"] = plan.reason
        rows.append(row)
    return rows


def _window_summary(
    replay: Replay, clock: Clock, window: Window, toolkit: Statistics
) -> dict[str, MetricSummary]:
    return {
        key: _summarize(replay, book, clock, window, toolkit)
        for key, book in zip(("gross", "desk_net", "stress"), BOOKS, strict=True)
    }


def _h1_accounting(replay: Replay, clock: Clock, window: Window) -> dict[str, object]:
    counts = _counts(replay)
    _require(
        counts["excluded"] == 0
        and len(replay.plans)
        == sum(counts[k] for k in ("traded", "warm_up", "overlap", "too_short", "data_drop")),
        "H1 needs an exhaustive settlement-cluster accounting.",
    )
    for hold in replay.holds:
        p = hold.plan
        assert p.entry is not None
        assert p.exit is not None
        _require(
            2 <= p.exit - p.entry <= 5 and p.exit <= clock.eom_limit[p.entry],
            f"An H1 trade violates its EOM-1 or hold-length rule: {p.anchor}.",
        )
    n_holds = len(replay.holds)
    eligible = n_holds + counts["overlap"] + counts["too_short"]
    return {
        "n_clusters": len(replay.plans),
        "counts": counts,
        "clusters_and_holds_by_type": {
            kind: {
                "clusters": sum(p.kind == kind for p in replay.plans),
                "holds": sum(p.kind == kind and p.disposition == "traded" for p in replay.plans),
            }
            for kind in KINDS
        },
        "counts_by_year": {
            str(year): dict(Counter(p.disposition for p in replay.plans if p.anchor.year == year))
            for year in range(window.start.year, window.end.year + 1)
        },
        "mean_w": math.fsum(h.plan.w or 0 for h in replay.holds) / n_holds if n_holds else None,
        "eligible_after_warm_up": eligible,
        "mean_bp_per_eligible_cluster": {
            book: math.fsum(getattr(hold, book) for hold in replay.holds) / eligible
            if eligible else None
            for book in BOOKS
        },
        "hold_lengths": dict(sorted(Counter(
            h.plan.exit - h.plan.entry
            for h in replay.holds if h.plan.entry is not None and h.plan.exit is not None
        ).items())),
        "entry_fallbacks": [
            {"settlement": p.anchor.isoformat(), "entry": clock.days[p.entry].isoformat()}
            for p in replay.plans if p.entry is not None and clock.days[p.entry] != p.anchor
        ],
        "exits_after_window": [
            {"settlement": h.plan.anchor.isoformat(), "exit": clock.days[h.plan.exit].isoformat()}
            for h in replay.holds
            if h.plan.exit is not None and clock.days[h.plan.exit] > window.end
        ],
    }  # fmt: skip


def _placebo_accounting(placebo: Replay, h1: Replay, clock: Clock) -> dict[str, int]:
    placebo_ranges = [(h.plan.entry, h.plan.exit) for h in placebo.holds]
    h1_ranges = [(h.plan.entry, h.plan.exit) for h in h1.holds]
    eom_ranges = [
        (bisect_left(clock.days, block.start), bisect_left(clock.days, block.end))
        for block in clock.eom
    ]
    overlap_h1 = overlap_eom = overlap_placebo = 0
    for i, (a, b) in enumerate(placebo_ranges):
        assert a is not None
        assert b is not None
        overlap_h1 += any(x is not None and y is not None and x < b and a < y for x, y in h1_ranges)
        overlap_eom += any(x < b and a < y for x, y in eom_ranges)
        overlap_placebo += any(
            x is not None and y is not None and x < b and a < y for x, y in placebo_ranges[:i]
        )
    return {
        "holds_overlapping_h1_in_same_window": overlap_h1,
        "holds_overlapping_eom": overlap_eom,
        "holds_overlapping_an_earlier_placebo_in_same_window": overlap_placebo,
    }


def _trial(rule: Variant, sample: str, metrics: MetricSummary, code: str, note: str) -> list[Trial]:
    return [
        {
            "candidate_id": rule.candidate_id,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": value,
            "unit": unit,
            "n_obs": metrics["n_holds"],
            "cost_id": "desk-v1",
            "code": code,
            "status": "ok" if value is not None else "failed",
            "note": note if value is not None else f"{note} Statistic undefined.",
        }
        for metric, value, unit in (
            ("net_bp_per_hold", metrics["mean_bp"], "bp"),
            ("nw_t", metrics["nw_t"], "t"),
        )
    ]


def _variant_summary(
    replay: Replay, clock: Clock, window: Window, toolkit: Statistics
) -> tuple[MetricSummary, float | None]:
    metrics = _summarize(replay, "net_bp", clock, window, toolkit)
    t = metrics["nw_t"]
    return metrics, float(stats.t.sf(t, df=metrics["n_holds"] - 1)) if t is not None else None


def _deflated_sharpes(
    development: Sequence[Replay], clock: Clock, window: Window, toolkit: Statistics
) -> list[dict[str, object]]:
    # Use the same daily clock, including the complete marks of every development cohort hold.
    end = max(
        h.plan.exit for replay in development for h in replay.holds if h.plan.exit is not None
    )
    day_slices = [_daily_slice(replay, clock, window, end) for replay in development]
    start = min(int(part.start) for part in day_slices)
    common = slice(start, max(int(part.stop) for part in day_slices))
    net = [replay.daily["net_bp"][common] for replay in development]
    trial_sd = float(np.std([_sharpe(x) for x in net], ddof=1))
    _require(len(net) == N_TESTED and math.isfinite(trial_sd), "Invalid DSR trial family.")
    return [
        {key: _finite(value) if isinstance(value, float) else value for key, value in
         toolkit.dsr(x, N_TESTED, trial_sd).items()}
        for x in net
    ]  # fmt: skip


def _gates(development: MetricSummary, validation: MetricSummary) -> dict[str, object]:
    dev_mean, dev_t = development["mean_bp"], development["nw_t"]
    val_mean = validation["mean_bp"]
    first = dev_mean is not None and dev_mean > 0 and dev_t is not None and dev_t >= 1.5
    second = val_mean is not None and val_mean > 0
    return {
        "development": {
            "required": "desk net mean > 0 and NW t >= 1.5",
            "status": "pass" if first else "fail",
        },
        "validation": {"required": "desk net mean > 0", "status": "pass" if second else "fail"},
        "l1_to_l2": {
            "status": "eligible for blind replication" if first and second else "not applicable",
            "holdout": "not run",
        },
        "verdict": "eligible for L2" if first and second else "reject",
    }  # fmt: skip


def _known_answers() -> None:
    # The new contract is five points higher at rollover. That gap earns zero.
    d0, d1, d2, d3 = (date(2018, 6, d) for d in (4, 5, 6, 7))
    rows = [
        (d0, 1, "OLD", 100.0, True, "14:58"),
        (d1, 1, "OLD", 101.0, True, "14:59"),
        (d1, 2, "NEW", 106.0, False, "14:59"),
        (d1, 2, "NEW", 999.0, False, "15:00"),
        (d2, 2, "NEW", 107.0, True, "14:59"),
        (d3, 2, "NEW", 107.5, True, "14:59"),
    ]
    bars = pd.DataFrame(rows, columns=[*ID_COLUMNS, "close", "is_front", "clock"])
    ts = pd.to_datetime(bars["session_date"].astype(str) + " " + bars["clock"])
    bars = bars.assign(ts=ts.dt.tz_localize(NY).dt.tz_convert("UTC"))
    marks = _extract_marks(bars, Window(start=d0, end=d3)).assign(min_price_increment=0.015625)
    days, path, _ = _root_path("ZN", marks)
    expected = np.array([0.0, 1.0 / 100.0, 1.0 / 106.0, 0.5 / 107.0]) * (1e4 / 6.3)
    np.testing.assert_allclose(path.returns_bp, expected, rtol=1e-13, atol=1e-13)
    _require(path.roll_indices == (1,), "Known-answer roll was not booked before the switch.")
    _require(
        math.isclose(path.stress_bp_at_entry[1], (0.015625 + 0.0025) / 106 * 1e4 / 6.3),
        "Known-answer stress used the wrong contract at a roll boundary.",
    )
    clock = Clock(days=days, eom=(), eom_limit=(4, 4, 4, 4))
    plan = Plan(anchor=d0, kind="other", disposition="traded", entry=0, exit=2, w=0.5)
    replay = _replay((plan,), clock, {"ZN": path}, {"ZN": 0.2})
    expected_net = float(expected[1:3].sum()) / 2 - 0.2
    _require(math.isclose(replay.holds[0].net_bp, expected_net), "Known-answer trade failed.")
    _require(
        math.isclose(replay.daily["net_bp"][0], -0.1)
        and math.isclose(replay.daily["net_bp"][2], expected[2] / 2 - 0.1),
        "Known-answer entry or exit cost was booked on the wrong date.",
    )
    full_days = tuple(date(2018, 6, 18) + timedelta(days=i) for i in range(12))
    sessions = pd.DataFrame({"session_date": full_days, "n_bars": [301] * 12})
    eom = _make_clock(full_days, sessions)
    _require(eom.eom_limit[7:12] == (8, 8, 9, 10, 12), "Known-answer EOM boundary failed.")
    signals = tuple(
        Cluster(day=full_days[i], kind="other", last_auction=_mark_time(full_days[i - 1]),
                dealer_w=0.5, total_w=0.6, dealer_share=ZN_ONLY)
        for i in (3, 4, 7, 8, 11)
    )  # fmt: skip
    cases = _plan_clusters(signals, eom, H1)
    _require(
        [(p.disposition, p.exit) for p in cases]
        == [
            ("traded", 8),
            ("overlap", None),
            ("overlap", None),
            ("too_short", None),
            ("data_drop", None),
        ],
        "Known-answer overlap, cutoff, or censoring failed.",
    )
    weights = _inventory_weights(pd.DataFrame({"I": [3.0] * 24 + [1.5, 6.0]}))
    _require(
        bool(weights.iloc[:24, 0].isna().all())
        and math.isclose(weights.to_numpy(dtype=float)[24, 0], 1 / 3)
        and math.isclose(weights.to_numpy(dtype=float)[25, 0], 1.0),
        "Known-answer warm-up or expanding size failed.",
    )


def main() -> None:
    """Run the conclusions, reconciliation and causality checks, then write public results."""
    _known_answers()
    windows = _load_windows()
    development, validation = windows["development"], windows["validation"]
    study = Window(start=development.start, end=validation.end)
    toolkit = _statistics()
    auctions = _read_auctions()
    inputs = _cluster_inputs(auctions, study)
    clusters = _clusters(inputs)
    clock, paths, data_audit = _load_market(study)
    data_audit.update(_auction_replay_check(auctions, inputs, clock, study, development.end))
    order_bp = _desk_order_bp()
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    h1_plans = _plan_clusters(clusters, clock, H1)
    placebo_plans = _placebo_plans(auctions, clock, study)
    all_windows: dict[str, object] = {}
    h1_replays: dict[str, Replay] = {}
    h1_net: dict[str, MetricSummary] = {}
    trials: list[Trial] = []

    for label, window in windows.items():
        h1 = _replay(_in_window(h1_plans, window), clock, paths, order_bp)
        placebo = _replay(_in_window(placebo_plans, window), clock, paths, order_bp)
        h1_replays[label] = h1
        h1_stats = _window_summary(h1, clock, window, toolkit)
        placebo_stats = _window_summary(placebo, clock, window, toolkit)
        h1_net[label] = h1_stats["desk_net"]
        all_windows[label] = {
            "window": asdict(window),
            "h1": {
                **_h1_accounting(h1, clock, window),
                **h1_stats,
                "cluster_ledger": _ledger(h1, clock, paths),
            },
            "placebo": {
                "counts": _counts(placebo),
                "overlap_diagnostics": _placebo_accounting(placebo, h1, clock),
                **placebo_stats,
                "hold_ledger": _ledger(placebo, clock, paths),
            },
            "h1_minus_placebo": _comparison(h1, placebo, window),
        }
        trials.extend(_trial(H1, label, h1_stats["desk_net"], code, "Registered primary H1."))
        trials.extend(
            _trial(
                PLACEBO,
                label,
                placebo_stats["desk_net"],
                code,
                "Descriptive calendar benchmark, outside the test family.",
            )
        )

    dev_plans = _in_window(h1_plans, development)
    dev_clusters = tuple(cluster for cluster in clusters if development.contains(cluster.day))
    secondaries = [
        _replay(_plan_clusters(dev_clusters, clock, rule), clock, paths, order_bp)
        for rule in SECONDARIES[:-1]
    ]
    secondaries.append(_replay(_exclude_fomc(dev_plans, clock), clock, paths, order_bp))
    dsr = _deflated_sharpes([h1_replays["development"], *secondaries], clock, development, toolkit)
    summaries = [_variant_summary(r, clock, development, toolkit) for r in secondaries]
    holm = toolkit.holm([p if p is not None else 1.0 for _, p in summaries], "holm")
    secondary_results: dict[str, dict[str, object]] = {}
    for rule, replay, (summary, raw_p), adjusted, deflated in zip(
        SECONDARIES, secondaries, summaries, holm, dsr[1:], strict=True
    ):
        secondary_results[rule.candidate_id] = {
            "name": rule.name,
            "counts": _counts(replay),
            "desk_net": summary,
            "one_sided_p": raw_p,
            "holm_one_sided_p": adjusted if raw_p is not None else None,
            "development_deflated_sharpe": deflated,
        }
        if rule == SECONDARIES[-1]:
            secondary_results[rule.candidate_id]["excluded_fomc_settlements"] = [
                plan.anchor.isoformat() for plan in replay.plans if plan.disposition == "excluded"
            ]
        trials.extend(_trial(rule, "development", summary, code, "Registered secondary."))

    result = {
        "study": "INV-1",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_dv01_usd": DV01_USD,
        "pnl_unit": "Yield-equivalent bp per USD 3,000 DV01 at the held weight",
        "n_variants_evaluated": N_TESTED,
        "n_benchmarks_evaluated": 1,
        "n_candidate_window_evaluations": len(trials) // 2,
        "data_audit": data_audit,
        "windows": all_windows,
        "development_h1_deflated_sharpe": dsr[0],
        "secondary_development": secondary_results,
        "kill_criteria": _gates(h1_net["development"], h1_net["validation"]),
    }
    result_text = json.dumps(result, indent=2, allow_nan=False, default=date.isoformat) + "\n"
    trials_text = "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    (OUT / "results.json").write_text(result_text, encoding="utf-8")
    (OUT / "trials.jsonl").write_text(trials_text, encoding="utf-8")


if __name__ == "__main__":
    main()
