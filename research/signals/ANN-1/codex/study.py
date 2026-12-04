#!/usr/bin/env python3
"""Reproduce the registered ANN-1 development and validation results in this directory."""

import hashlib
import json
import math
import runpy
import tomllib
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.combo.panel import cme_sessions
from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.studies import ann1
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ET_1500 = 15 * 60
ET_1400 = 14 * 60  # TSM-1's floor for a missing 14:59 bar.
ET_0830 = 8 * 60 + 30
TRADING_DAYS = 252
DV01_USD = 1000 * DECISION_K
TICK_FEE_USD = 2.50
RELEASES = ("empsit", "cpi", "ppi")
ALL_RELEASES = {*RELEASES, "eci", "ximpim"}
BLACKOUTS = ("fomc_hold", "fomc_statement", "month_end_last_three")
DURATION = {"ZN": 6.3, "ZF": 4.1, "ZB": 13.5}
OHLC = ["close", "open", "high", "low"]
FOMC_PATH = CONFIG_DIR / "calendars" / "fomc_dates.csv"
RUN_ID = "codex-r1-20261204"

type Contract = tuple[int, str]
type BarKey = tuple[date, Contract, int]
type Floats = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive exit-date bounds of a registered sample."""

    name: str
    first: date
    last: date

    def includes(self, day: date) -> bool:
        """Return whether a release or benchmark exit falls inside this window."""
        return self.first <= day <= self.last


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """One registered rule, before any outcomes are scored."""

    name: str
    root: str = "ZN"
    series: str | None = None
    ignore_exclusions: bool = False
    benchmark: bool = False
    exit_et: int = ET_1500

    @property
    def candidate_id(self) -> str:
        """Return the canonical candidate key in the trials ledger."""
        return f"ANN-1/{self.name}"


PRIMARY = Candidate(name="H1/base")
BENCHMARK = Candidate(name="B/nonrelease", benchmark=True)
SECONDARY = (
    Candidate(name="S1/nfp", series="empsit"),
    Candidate(name="S2/cpi", series="cpi"),
    Candidate(name="S3/zf", root="ZF"),
    Candidate(name="S4/zb", root="ZB"),
    Candidate(name="S5/noexcl", ignore_exclusions=True),
    Candidate(name="S6/prerelease", exit_et=ET_0830),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Opportunity:
    """One date with its previous scheduled CME session and calendar flags."""

    day: date
    previous: date | None
    releases: tuple[str, ...]
    exclusions: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """The study's exit dates, observed coverage, and separately flagged closures."""

    sessions: tuple[date, ...]
    observed: frozenset[date]
    opportunities: tuple[Opportunity, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Extract contract labels and index into private one-minute bar prices."""

    front: Mapping[date, Contract]
    marks: Mapping[BarKey, int]
    stamps: pd.DatetimeIndex
    prices: Floats


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """Calendar position in units of USD 3k DV01, before checking pricing coverage."""

    opportunity: Opportunity
    position: int
    contract: Contract | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """A dated candidate/window schedule before both orders are priced."""

    candidate: Candidate
    window: Window
    pool: tuple[Opportunity, ...]
    decisions: tuple[Decision, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """Same-contract long P&L in yield bp at the registered DV01."""

    decision: Decision
    gross_bp: float
    net_bp: float
    stress_net_bp: float
    entry_start: pd.Timestamp
    exit_start: pd.Timestamp
    uses_new_front: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Drop:
    """One intended hold missing one or more necessary prices or roles."""

    decision: Decision
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """Full opportunity reconciliation for one registered trial and window."""

    plan: Plan
    trades: tuple[Trade, ...]
    excluded: tuple[Decision, ...]
    drops: tuple[Drop, ...]
    sessions: tuple[date, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Toolkit:
    """Tested estimators from the repository's quant-alpha-research skill."""

    long_run_var: Callable[[Floats, int], float]
    adjust_pvalues: Callable[[Sequence[float], str], list[float]]
    dsr: Callable[[Floats, int, float], dict[str, float]]


class Metrics(TypedDict):
    """Yield-bp and dollar P&L, event inference, and zero-filled daily Sharpe."""

    n_obs: int
    n_daily_sessions: int
    mean_bp: float | None
    sd_bp: float | None
    nw_lag: int
    nw_t: float | None
    nw_se_bp: float | None
    ci95_bp: list[float] | None
    hit_rate: float | None
    daily_sharpe_annual: float | None
    usd_per_observation: float | None
    usd_per_year_252_sessions: float | None
    total_usd: float


class Trial(TypedDict):
    """One row per candidate and sample with a scalar primary metric."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    nw_t: float | None
    cost_id: str
    code: str
    status: str
    note: str


@cache
def toolkit() -> Toolkit:
    """Load the repo's tested Bartlett variance, Holm adjustment, and DSR functions."""
    source = REPO_ROOT / ".claude" / "skills" / "quant-alpha-research" / "scripts" / "qar.py"
    exports = runpy.run_path(str(source))
    return Toolkit(
        long_run_var=exports["long_run_var"],
        adjust_pvalues=exports["adjust_pvalues"],
        dsr=exports["dsr"],
    )


def read_windows(snapshot: Mapping[str, Any]) -> tuple[Window, Window]:
    """Read only development and validation bounds and verify the extract ends before holdout."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["ann1"]
    if any(
        snapshot["windows"][key] != cfg[key] for key in ("development", "validation", "holdout")
    ) or snapshot["span"] != [cfg["development"][0], cfg["holdout"][0]]:
        msg = "ANN-1 and the ATT-1 extract disagree on the sample boundaries"
        raise ValueError(msg)
    dev = Window(
        name="development",
        first=date.fromisoformat(cfg["development"][0]),
        last=date.fromisoformat(cfg["development"][1]),
    )
    val = Window(
        name="validation",
        first=date.fromisoformat(cfg["validation"][0]),
        last=date.fromisoformat(cfg["validation"][1]),
    )
    return dev, val


def group_releases(events: pd.DataFrame, span: Window) -> dict[date, tuple[str, ...]]:
    """Group the supplied 08:30 BLS calendar by release day, counting each day once."""
    if (
        events.duplicated(["date", "event"]).any()
        or not events["event"].isin(ALL_RELEASES).all()
        or not events["time_et"].eq("08:30").all()
        or events["date"].gt(span.last).any()
    ):
        msg = "Unexpected time, duplicate, series, or post-window row in the BLS calendar"
        raise ValueError(msg)
    rows = events.loc[events["date"].ge(span.first)]
    return {cast(date, day): tuple(sorted(group["event"])) for day, group in rows.groupby("date")}


def fomc_intervals(
    scheduled: Sequence[date],
    eligible: Sequence[date],
) -> tuple[tuple[date, date], ...]:
    """Build inclusive T-2 to T+1 spans on FOMC-1's eligible-session clock."""
    positions = tuple(bisect_left(eligible, meeting) for meeting in scheduled)
    if any(
        i < 2 or i + 1 >= len(eligible) or eligible[i] != meeting
        for i, meeting in zip(positions, scheduled, strict=True)
    ):
        msg = "A scheduled FOMC date lacks its eligible session or full T-2 to T+1 span"
        raise ValueError(msg)
    return tuple((eligible[i - 2], eligible[i + 1]) for i in positions)


def exclusion_flags(
    day: date,
    fomc_holds: Sequence[tuple[date, date]],
    statements: frozenset[date],
    month_end: frozenset[date],
) -> tuple[str, ...]:
    """Return all registered blackout reasons applying on the exit or release date."""
    flags = (
        any(first <= day <= last for first, last in fomc_holds),
        day in statements,
        day in month_end,
    )
    return tuple(label for label, applies in zip(BLACKOUTS, flags, strict=True) if applies)


def read_calendars(span: Window) -> Calendars:
    """Join supplied events and session coverage to the repo's CME holiday calendar."""
    sessions = ann1.sessions()
    observed = frozenset(sessions["session_date"])
    if len(observed) != len(sessions) or any(day > span.last for day in observed):
        msg = "Extract session coverage is duplicated or extends past validation"
        raise ValueError(msg)
    cme = tuple(cme_sessions())
    days = tuple(day for day in cme if span.includes(day))
    previous = {day: prior for prior, day in pairwise(cme) if span.includes(day)}
    month = pd.Series(days)
    month_end = frozenset(month.groupby(month.map(lambda day: (day.year, day.month))).tail(3))
    # FOMC-1 counts regular ZN sessions with a bar starting at/after 13:00 on their NY date.
    last = sessions["last_bar_ny"]
    regular = (
        sessions["n_bars"].gt(300)
        & last.dt.date.eq(sessions["session_date"])
        & last.dt.hour.ge(13)
        & sessions["session_date"].isin(days)
    )
    eligible = sorted(sessions.loc[regular, "session_date"])
    events = group_releases(ann1.events(), span)
    fomc = pd.read_csv(FOMC_PATH, usecols=["date", "kind"])
    fomc["date"] = pd.to_datetime(fomc["date"]).dt.date
    fomc = fomc.loc[fomc["date"].between(span.first, span.last)]
    scheduled = tuple(sorted(fomc.loc[fomc["kind"].eq("statement"), "date"]))
    statements = frozenset(
        fomc.loc[fomc["kind"].isin(["statement", "unscheduled_statement"]), "date"]
    )
    holds = fomc_intervals(scheduled, eligible)
    opportunities = tuple(
        Opportunity(
            day=day,
            previous=previous.get(day),
            releases=events.get(day, ()),
            exclusions=exclusion_flags(day, holds, statements, month_end),
        )
        for day in sorted(set(days) | events.keys())
    )
    return Calendars(sessions=days, observed=observed, opportunities=opportunities)


def pack_market(bars: pd.DataFrame, span: Window) -> Market:
    """Index the permitted close marks in each dated contract, with minute starts in UTC."""
    stamps = pd.DatetimeIndex(bars["ts"])
    keys = ["session_date", "instrument_id", "symbol"]
    if (
        bars.empty
        or str(stamps.tz) != "UTC"
        or not stamps.is_monotonic_increasing
        or stamps.hasnans
        or stamps[-1] >= pd.Timestamp(span.last, tz="UTC") + pd.Timedelta(days=1)
        or bars.duplicated(["ts", "instrument_id", "symbol"]).any()
        or not bars["session_date"].between(span.first, span.last).all()
    ):
        msg = "Expected sorted unique UTC bars and only in-sample session dates"
        raise ValueError(msg)
    front = bars.loc[bars["is_front"], keys].drop_duplicates()
    if front["session_date"].duplicated().any():
        msg = "More than one contract is labeled front for a session"
        raise ValueError(msg)
    local = stamps.tz_convert(NY)
    minute = local.hour * 60 + local.minute
    day_mark = (minute >= ET_1400) & (minute < ET_1500)
    pre_release = minute == ET_0830 - 1
    keep = day_mark | pre_release
    selected = bars.loc[keep, keys].assign(
        clock=np.where(day_mark[keep], ET_1500, ET_0830),
        row=np.flatnonzero(keep),
    )
    marks = selected.drop_duplicates([*keys, "clock"], keep="last")
    if not np.array_equal(local[marks["row"].to_numpy()].date, marks["session_date"].to_numpy()):
        msg = "A selected mark's New York date is outside its labeled session"
        raise ValueError(msg)
    prices = bars[OHLC].to_numpy(dtype=np.float64, copy=True)
    if not (np.isfinite(prices).all() and (prices > 0).all()):
        msg = "Extract contains nonfinite or nonpositive OHLC prices"
        raise ValueError(msg)
    return Market(
        front={day: (int(ident), symbol) for day, ident, symbol in front.itertuples(index=False)},
        marks={
            (day, (int(ident), symbol), int(clock)): int(row)
            for day, ident, symbol, clock, row in marks.itertuples(index=False)
        },
        stamps=stamps,
        prices=prices,
    )


def eligible_for_pool(row: Opportunity, candidate: Candidate) -> bool:
    """Match a calendar row to one registered universe before applying any blackouts."""
    if candidate.benchmark:
        return row.previous is not None and not row.releases
    if candidate.series is not None:
        return candidate.series in row.releases
    return any(series in RELEASES for series in row.releases)


def decide(
    pool: tuple[Opportunity, ...],
    candidate: Candidate,
    market: Market,
) -> tuple[Decision, ...]:
    """Set the sign from calendar flags and look up the release-session contract label."""
    return tuple(
        Decision(
            opportunity=row,
            position=int(candidate.ignore_exclusions or not row.exclusions),
            contract=market.front.get(row.day),
        )
        for row in pool
    )


def make_plan(
    candidate: Candidate,
    window: Window,
    calendars: Calendars,
    market: Market,
) -> Plan:
    """Build one full calendar and contract schedule before looking up any price."""
    pool = tuple(
        row
        for row in calendars.opportunities
        if window.includes(row.day) and eligible_for_pool(row, candidate)
    )
    return Plan(
        candidate=candidate, window=window, pool=pool, decisions=decide(pool, candidate, market)
    )


def make_plans(
    root: str,
    market: Market,
    calendars: Calendars,
    windows: tuple[Window, Window],
) -> list[Plan]:
    """Schedule H1 and benchmark in both windows and the six secondary rules in development."""
    return [
        make_plan(candidate, window, calendars, market)
        for candidate in (PRIMARY, BENCHMARK, *SECONDARY)
        if candidate.root == root
        for window in (windows if candidate in (PRIMARY, BENCHMARK) else windows[:1])
    ]


def mark_cut(day: date, minute_et: int) -> pd.Timestamp:
    """Return an explicit New York decision clock as a UTC timestamp."""
    hour, minute = divmod(minute_et, 60)
    return pd.Timestamp(datetime.combine(day, time(hour, minute), tzinfo=NY)).tz_convert("UTC")


def assert_price_causal(
    market: Market,
    plans: Sequence[Plan],
    calendars: Calendars,
) -> dict[str, int]:
    """Corrupt every future OHLC field at every distinct planned entry, holding labels fixed."""
    entry_days = {row.previous for plan in plans for row in plan.pool if row.previous is not None}
    cuts = pd.DatetimeIndex([mark_cut(day, ET_1500) for day in sorted(entry_days, reverse=True)])
    # A 15:00-start bar completes at 15:01, so its price is future data at the decision.
    starts = market.stamps.searchsorted(cuts, side="left")
    altered = replace(market, prices=market.prices.copy())
    stop = len(market.stamps)
    for start in starts:
        # The cuts run backwards. Every prior mutation stays in the future of the new cut.
        altered.prices[start:stop] += 1_000.0
        for plan in plans:
            assert make_plan(plan.candidate, plan.window, calendars, altered) == plan
        stop = int(start)
    assert np.all(altered.prices[stop:] != market.prices[stop:])
    assert np.array_equal(altered.prices[:stop], market.prices[:stop])
    return {
        "entry_cutoffs_checked": len(cuts),
        "unique_future_bars_corrupted": len(market.stamps) - stop,
        "future_bar_rows_across_all_cutoffs": sum(len(market.stamps) - int(i) for i in starts),
        "ohlc_fields_per_bar": len(OHLC),
    }


def price_trade(
    decision: Decision,
    candidate: Candidate,
    market: Market,
    calendar: Calendars,
    *,
    first_in_extract: date,
    desk_round_trip_bp: float,
) -> Trade | Drop:
    """Price two same-contract orders or account for a drop without substituting dates."""
    row = decision.opportunity
    contract = decision.contract
    if row.previous is None:
        return Drop(decision=decision, reasons=("release_day_has_no_scheduled_cme_session",))
    unavailable = tuple(
        reason
        for reason, applies in (
            ("entry_session_precedes_extract", row.previous < first_in_extract),
            ("exit_session_missing_from_extract", row.day not in calendar.observed),
            (
                "entry_session_missing_from_extract",
                row.previous >= first_in_extract and row.previous not in calendar.observed,
            ),
            ("exit_session_front_label_missing", row.day in calendar.observed and contract is None),
        )
        if applies
    )
    if unavailable:
        return Drop(decision=decision, reasons=unavailable)
    assert contract is not None
    entry = market.marks.get((row.previous, contract, ET_1500))
    exit_ = market.marks.get((row.day, contract, candidate.exit_et))
    if entry is None or exit_ is None:
        absent = tuple(
            reason
            for row_index, reason in (
                (entry, "entry_1500_mark_missing_in_exit_front"),
                (
                    exit_,
                    "exit_0829_bar_missing"
                    if candidate.exit_et == ET_0830
                    else "exit_1500_mark_missing_in_exit_front",
                ),
            )
            if row_index is None
        )
        return Drop(decision=decision, reasons=absent)
    entry_start, exit_start = market.stamps[entry], market.stamps[exit_]
    assert isinstance(entry_start, pd.Timestamp)
    assert isinstance(exit_start, pd.Timestamp)
    assert (
        entry_start
        < mark_cut(row.previous, ET_1500)
        <= exit_start
        < mark_cut(
            row.day,
            candidate.exit_et,
        )
    )
    price_entry = float(market.prices[entry, 0])
    price_exit = float(market.prices[exit_, 0])
    duration = DURATION[candidate.root]
    gross_bp = 10_000 * (price_exit / price_entry - 1.0) / duration
    terms = spec(candidate.root)
    contract_dv01_usd = price_entry * terms.point_usd * duration / 10_000
    stress_bp = (terms.tick_usd + TICK_FEE_USD) / contract_dv01_usd
    return Trade(
        decision=decision,
        gross_bp=gross_bp,
        net_bp=gross_bp - desk_round_trip_bp,
        stress_net_bp=gross_bp - stress_bp,
        entry_start=entry_start,
        exit_start=exit_start,
        uses_new_front=market.front.get(row.previous) not in (None, contract),
    )


def reconcile(
    plan: Plan,
    market: Market,
    calendar: Calendars,
    first: date,
    cost_bp: float,
) -> Replay:
    """Partition every candidate date into traded, excluded by rule, or explicitly unpriceable."""
    priced = tuple(
        price_trade(
            decision,
            plan.candidate,
            market,
            calendar,
            first_in_extract=first,
            desk_round_trip_bp=cost_bp,
        )
        for decision in plan.decisions
        if decision.position
    )
    trades = tuple(row for row in priced if isinstance(row, Trade))
    drops = tuple(row for row in priced if isinstance(row, Drop))
    excluded = tuple(decision for decision in plan.decisions if not decision.position)
    accounted = [decision.opportunity.day for decision in excluded]
    accounted += [row.decision.opportunity.day for row in priced]
    assert sorted(accounted) == [row.day for row in plan.pool]
    assert len(accounted) == len(set(accounted)) == len(trades) + len(drops) + len(excluded)
    return Replay(
        plan=plan,
        trades=trades,
        excluded=excluded,
        drops=drops,
        sessions=tuple(day for day in calendar.sessions if plan.window.includes(day)),
    )


def nw(values: Floats) -> tuple[int, float | None, float | None]:
    """Bartlett Newey-West lag, standard error in yield bp, and t on date-ordered observations."""
    lag = max(math.floor(4 * (len(values) / 100) ** (2 / 9)), 2)
    if not np.isfinite(values).all():
        msg = "Return vector contains nonfinite values"
        raise ValueError(msg)
    if len(values) < 3 or (variance := toolkit().long_run_var(values, lag)) <= 0:
        return lag, None, None
    se = math.sqrt(variance / len(values))
    return lag, se, float(values.mean()) / se


def daily_returns(dates: Sequence[date], values: Floats, sessions: Sequence[date]) -> Floats:
    """Book completed P&L on the exit session, with zero on dates without a replay trade."""
    assert all(left < right for left, right in pairwise(dates))
    positions = pd.Index(list(sessions)).get_indexer(pd.Index(list(dates)))
    assert (positions >= 0).all()
    daily = np.zeros(len(sessions), dtype=np.float64)
    daily[positions] = values
    return daily


def metrics(values: Floats, daily: Floats) -> Metrics:
    """Summarize per-observation P&L plus the zero-filled daily series in yield bp and USD."""
    n = len(values)
    average = float(values.mean()) if n else None
    lag, se, t = nw(values)
    daily_sd = float(daily.std(ddof=1)) if len(daily) > 1 else 0.0
    total_usd = float(values.sum()) * DV01_USD
    assert math.isclose(float(daily.sum()), float(values.sum()), abs_tol=1e-9)
    interval = None if average is None or se is None else [average - 1.96 * se, average + 1.96 * se]
    return Metrics(
        n_obs=n,
        n_daily_sessions=len(daily),
        mean_bp=average,
        sd_bp=float(values.std(ddof=1)) if n > 1 else None,
        nw_lag=lag,
        nw_t=t,
        nw_se_bp=se,
        ci95_bp=interval,
        hit_rate=float((values > 0).mean()) if n else None,
        daily_sharpe_annual=float(daily.mean()) / daily_sd * math.sqrt(TRADING_DAYS)
        if daily_sd > 0
        else None,
        usd_per_observation=average * DV01_USD if average is not None else None,
        usd_per_year_252_sessions=total_usd * TRADING_DAYS / len(daily) if len(daily) else None,
        total_usd=total_usd,
    )


def trade_arrays(trades: Sequence[Trade]) -> tuple[tuple[date, ...], dict[str, Floats]]:
    """Return exit dates and three aligned yield-bp vectors in calendar order."""
    return (
        tuple(trade.decision.opportunity.day for trade in trades),
        {
            "gross": np.array([trade.gross_bp for trade in trades], dtype=float),
            "desk_net": np.array([trade.net_bp for trade in trades], dtype=float),
            "stress": np.array([trade.stress_net_bp for trade in trades], dtype=float),
        },
    )


def concentration(dates: Sequence[date], values: Floats) -> dict[str, Any]:
    """Give extreme dates and deletion means, and the range of leave-one-year-out NW t."""
    if not len(dates):
        return {"best": None, "worst": None, "leave_one_year_out_nw_t_range": None}
    best, worst = int(values.argmax()), int(values.argmin())
    years = np.array([day.year for day in dates], dtype=int)
    by_omission = {str(year): nw(values[years != year])[2] for year in np.unique(years)}
    valid = [t for t in by_omission.values() if t is not None]
    return {
        **{
            label: {
                "date": dates[index].isoformat(),
                "pnl_bp": float(values[index]),
                "mean_without_event_bp": float(np.delete(values, index).mean())
                if len(values) > 1
                else None,
            }
            for label, index in (("best", best), ("worst", worst))
        },
        "leave_one_year_out_nw_t_range": [min(valid), max(valid)] if valid else None,
        "leave_one_year_out_nw_t": by_omission,
    }


def trade_summary(
    trades: Sequence[Trade],
    sessions: Sequence[date],
    *,
    extremes: bool = False,
) -> dict[str, Any]:
    """Summarize all cost views on the same date-ordered holds and daily calendar."""
    dates, pnl = trade_arrays(trades)
    return {
        label: {
            **metrics(values, daily_returns(dates, values, sessions)),
            **({"concentration": concentration(dates, values)} if extremes else {}),
        }
        for label, values in pnl.items()
    }


def opportunities_record(decision: Decision) -> dict[str, Any]:
    """Expose release membership and calendar position without vendor data."""
    row = decision.opportunity
    return {
        "date": row.day.isoformat(),
        "entry_date": row.previous.isoformat() if row.previous is not None else None,
        "series": list(row.releases),
        "position_sign": decision.position,
    }


def replay_summary(replay: Replay, *, event_rows: bool) -> dict[str, Any]:
    """Record performance, annual detail, fallbacks, and every exclusion or data drop."""
    plan = replay.plan
    years = sorted({day.year for day in replay.sessions})
    observed_counts = Counter(reason for row in plan.pool for reason in row.exclusions)
    applied_counts = Counter(
        reason for decision in replay.excluded for reason in decision.opportunity.exclusions
    )
    return {
        "candidate_id": plan.candidate.candidate_id,
        "root": plan.candidate.root,
        "date_range": [plan.window.first.isoformat(), plan.window.last.isoformat()],
        "n_calendar_candidates": len(plan.pool),
        "n_traded": len(replay.trades),
        "n_orders": 2 * len(replay.trades),
        "n_rule_excluded": len(replay.excluded),
        "n_data_drops": len(replay.drops),
        "calendar_reason_counts_nonexclusive": {rule: observed_counts[rule] for rule in BLACKOUTS},
        "excluded_by_rule_nonexclusive": {rule: applied_counts[rule] for rule in BLACKOUTS},
        "excluded_by_combination": dict(
            sorted(
                Counter(
                    "+".join(decision.opportunity.exclusions) for decision in replay.excluded
                ).items()
            )
        ),
        "excluded_dates": [
            {**opportunities_record(decision), "reasons": list(decision.opportunity.exclusions)}
            for decision in replay.excluded
        ],
        "data_drops": [
            {**opportunities_record(row.decision), "reasons": list(row.reasons)}
            for row in replay.drops
        ],
        "roll_switch_trade_dates": [
            trade.decision.opportunity.day.isoformat()
            for trade in replay.trades
            if trade.uses_new_front
        ],
        "entry_1500_fallback_dates": [
            trade.decision.opportunity.day.isoformat()
            for trade in replay.trades
            if trade.entry_start.tz_convert(NY).minute != 59
        ],
        "exit_1500_fallback_dates": [
            trade.decision.opportunity.day.isoformat()
            for trade in replay.trades
            if plan.candidate.exit_et == ET_1500 and trade.exit_start.tz_convert(NY).minute != 59
        ],
        **trade_summary(replay.trades, replay.sessions, extremes=True),
        "by_year": {
            str(year): trade_summary(
                [trade for trade in replay.trades if trade.decision.opportunity.day.year == year],
                [day for day in replay.sessions if day.year == year],
            )
            for year in years
        },
        **(
            {
                "events": [
                    {
                        **opportunities_record(trade.decision),
                        "gross_bp": trade.gross_bp,
                        "net_bp": trade.net_bp,
                        "stress_net_bp": trade.stress_net_bp,
                    }
                    for trade in replay.trades
                ]
            }
            if event_rows
            else {}
        ),
    }


def welch(release: Floats, other: Floats) -> dict[str, Any]:
    """Give release-minus-benchmark mean in yield bp and a descriptive Welch comparison."""
    if len(release) < 2 or len(other) < 2:
        msg = "Welch comparison requires two observations per group"
        raise ValueError(msg)
    diff = float(release.mean() - other.mean())
    res = stats.ttest_ind(release, other, equal_var=False)
    ci = res.confidence_interval()
    return {
        "mean_difference_bp": diff,
        "welch_t": float(res.statistic),
        "welch_df": float(res.df),
        "welch_p_two_sided": float(res.pvalue),
        "welch_ci95_bp": [float(ci.low), float(ci.high)],
    }


def contrast(primary: Replay, benchmark: Replay) -> dict[str, Any]:
    """Compare release and non-release trades in one window under matching cost conventions."""
    release_dates, release = trade_arrays(primary.trades)
    other_dates, other = trade_arrays(benchmark.trades)
    assert set(release_dates).isdisjoint(other_dates)
    net, comparison = release["desk_net"], other["desk_net"]
    release_year = np.array([day.year for day in release_dates])
    other_year = np.array([day.year for day in other_dates])
    years = sorted(set(release_year) | set(other_year))
    leave_year_out = {
        str(year): welch(net[release_year != year], comparison[other_year != year])["welch_t"]
        for year in years
    }
    return {
        "n_release": len(net),
        "n_non_release": len(comparison),
        "gross": welch(release["gross"], other["gross"]),
        "desk_net": welch(net, comparison),
        "leave_one_year_out_welch_t": leave_year_out,
        "leave_one_year_out_welch_t_range": [
            min(leave_year_out.values()),
            max(leave_year_out.values()),
        ],
        "by_year": {
            str(year): welch(net[release_year == year], comparison[other_year == year])
            for year in years
        },
    }


def deflated_sharpe(eligible: Sequence[Replay]) -> dict[str, Any]:
    """Deflate development daily Sharpe using all seven registered signal candidates."""
    common_days = eligible[0].sessions
    assert all(replay.sessions == common_days for replay in eligible)
    tapes = {}
    for replay in eligible:
        dates, pnl = trade_arrays(replay.trades)
        tapes[replay.plan.candidate.candidate_id] = daily_returns(
            dates, pnl["desk_net"], common_days
        )
    daily_sharpes = [float(values.mean() / values.std(ddof=1)) for values in tapes.values()]
    std = float(np.std(daily_sharpes, ddof=1))
    return {
        "n_candidates": len(tapes),
        "sample": "development",
        "frequency": "daily sessions, P&L on exit, zero on sessions without a replay trade",
        "cross_candidate_sd_daily_sharpe": std,
        "by_candidate": {
            candidate: toolkit().dsr(values, len(tapes), std) for candidate, values in tapes.items()
        },
    }


def gates(development: Metrics, validation: Metrics) -> dict[str, Any]:
    """Apply ANN-1's two frozen P&L gates and its conditional promotion rule."""
    dev_mean, dev_t = development["mean_bp"], development["nw_t"]
    val_mean = validation["mean_bp"]
    dev_pass = dev_mean is not None and dev_mean > 0 and dev_t is not None and dev_t >= 1.5
    val_pass = val_mean is not None and val_mean > 0
    return {
        "1_development": {
            "status": "pass" if dev_pass else "fail",
            "requirement": "net mean > 0 bp and Newey-West t >= 1.5",
            "observed_mean_bp": dev_mean,
            "observed_nw_t": dev_t,
        },
        "2_validation": {
            "status": "pass" if val_pass else "fail",
            "requirement": "net mean > 0 bp",
            "observed_mean_bp": val_mean,
        },
        "3_l1_to_l2": {
            "status": "eligible" if dev_pass and val_pass else "not_applicable",
            "requirement": "both P&L gates pass before blind replication and holdout choice",
        },
        "verdict": "eligible_for_l2_review" if dev_pass and val_pass else "reject",
    }


def trial_record(replay: Replay, net: Metrics, code: str) -> Trial:
    """Record the net mean and companion NW t in one row per evaluated rule/window."""
    plan = replay.plan
    benchmark = plan.candidate.benchmark
    unit_name = "session" if benchmark else "event"
    return Trial(
        candidate_id=plan.candidate.candidate_id,
        run_id=RUN_ID,
        sample=plan.window.name,
        metric=f"net_bp_per_{unit_name}",
        value=net["mean_bp"],
        unit="bp",
        n_obs=net["n_obs"],
        nw_t=net["nw_t"],
        cost_id="desk-v1",
        code=code,
        status="ok" if net["nw_t"] is not None else "failed",
        note=(
            f"{len(replay.excluded)} rule exclusions and {len(replay.drops)} listed data drops."
            + (" Descriptive comparator." if benchmark else "")
        ),
    )


def assemble_results(
    replays: Sequence[Replay],
    causal: Mapping[str, Any],
    calendars: Calendars,
    code: str,
) -> tuple[dict[str, Any], list[Trial]]:
    """Build the independent report payload and trials ledger from the registered replays."""
    by_key = {(row.plan.candidate, row.plan.window.name): row for row in replays}
    samples = ("development", "validation")
    summaries = {
        key: replay_summary(row, event_rows=key[0] == PRIMARY) for key, row in by_key.items()
    }
    primary = {sample: summaries[PRIMARY, sample] for sample in samples}
    for sample, summary in primary.items():
        replay = by_key[PRIMARY, sample]
        summary["by_series"] = {
            series: trade_summary(
                [trade for trade in replay.trades if series in trade.decision.opportunity.releases],
                replay.sessions,
            )
            for series in RELEASES
        }
    secondaries = [summaries[candidate, "development"] for candidate in SECONDARY]
    one_sided = [
        float(stats.norm.sf(t)) if (t := row["desk_net"]["nw_t"]) is not None else 1.0
        for row in secondaries
    ]
    adjusted = toolkit().adjust_pvalues(one_sided, "holm")
    tests = [
        {**row, "p_one_sided": p, "p_holm_one_sided": holm}
        for row, p, holm in zip(secondaries, one_sided, adjusted, strict=True)
    ]
    ordered = [
        (candidate, sample)
        for candidate in (PRIMARY, *SECONDARY, BENCHMARK)
        for sample in samples
        if (candidate, sample) in by_key
    ]
    trials = [trial_record(by_key[key], summaries[key]["desk_net"], code) for key in ordered]
    return {
        "id": "ANN-1",
        "run_id": RUN_ID,
        "study_sha256": code,
        "registration_sha256": hashlib.sha256((HERE.parent / "README.md").read_bytes()).hexdigest(),
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "dv01_usd_per_order": DV01_USD,
        "n_variants_evaluated": 1 + len(tests),
        "n_secondary_tests": len(tests),
        "n_logged_candidates_including_benchmark": 2 + len(tests),
        "n_trial_window_records": len(trials),
        "holdout_status": "unspent",
        "calendar_coverage": {
            "scheduled_sessions_absent_from_extract": [
                day.isoformat() for day in calendars.sessions if day not in calendars.observed
            ],
            "extract_dates_outside_cme_schedule": [
                day.isoformat() for day in sorted(calendars.observed - set(calendars.sessions))
            ],
        },
        "causality": causal,
        "H1": primary,
        "benchmark": {
            sample: {
                **summaries[BENCHMARK, sample],
                "release_minus_nonrelease": contrast(
                    by_key[PRIMARY, sample], by_key[BENCHMARK, sample]
                ),
            }
            for sample in samples
        },
        "secondary_development": tests,
        "deflated_sharpe": deflated_sharpe(
            [by_key[candidate, "development"] for candidate in (PRIMARY, *SECONDARY)]
        ),
        "kill_criteria": gates(
            primary["development"]["desk_net"], primary["validation"]["desk_net"]
        ),
    }, trials


def synthetic_checks() -> None:
    """Verify same-contract switch marks, clock boundaries, drop accounting, and inference."""
    prior, day, after = (date(2023, 3, d) for d in (9, 10, 13))
    old, new = (1, "ZNH3"), (2, "ZNM3")
    rows = [
        (prior, 13 * 60 + 59, new, 87.0),
        (prior, 14 * 60, new, 100.0),
        (prior, ET_1500 - 1, old, 80.0),
        (prior, ET_1500, new, 500.0),
        (day, ET_0830 - 1, new, 101.0),
        (day, ET_0830, new, 500.0),
        (day, ET_1500 - 1, new, 102.0),
        (day, ET_1500, new, 500.0),
        (after, 13 * 60 + 59, new, 103.0),
    ]
    bars = pd.DataFrame(
        {
            "ts": [mark_cut(session, minute) for session, minute, _, _ in rows],
            "session_date": [session for session, _, _, _ in rows],
            "instrument_id": [contract[0] for _, _, contract, _ in rows],
            "symbol": [contract[1] for _, _, contract, _ in rows],
            "is_front": [
                contract == (old if session == prior else new) for session, _, contract, _ in rows
            ],
            **{column: [price for _, _, _, price in rows] for column in OHLC},
        }
    )
    window = Window(name="development", first=prior, last=after)
    market = pack_market(bars, window)
    test_events = pd.DataFrame({"date": [day, day], "event": ["cpi", "empsit"], "time_et": "08:30"})
    assert group_releases(test_events, window) == {day: ("cpi", "empsit")}
    pool = (
        Opportunity(day=day, previous=prior, releases=("cpi", "empsit"), exclusions=()),
        Opportunity(day=after, previous=day, releases=("cpi",), exclusions=()),
    )
    calendar = Calendars(
        sessions=(prior, day, after), observed=frozenset((prior, day, after)), opportunities=pool
    )
    plan = Plan(
        candidate=PRIMARY, window=window, pool=pool, decisions=decide(pool, PRIMARY, market)
    )
    replay = reconcile(plan, market, calendar, prior, 0.25)
    assert len(replay.trades) == len(replay.drops) == 1
    trade = replay.trades[0]
    assert trade.uses_new_front
    assert trade.entry_start == mark_cut(prior, ET_1400)
    assert trade.exit_start == mark_cut(day, ET_1500 - 1)
    assert math.isclose(trade.gross_bp, 200.0 / DURATION["ZN"])
    assert math.isclose(trade.net_bp, trade.gross_bp - 0.25)
    assert math.isclose(trade.stress_net_bp, trade.gross_bp - 18.125 / 63.0)
    pre = price_trade(
        plan.decisions[0],
        SECONDARY[-1],
        market,
        calendar,
        first_in_extract=prior,
        desk_round_trip_bp=0.25,
    )
    assert isinstance(pre, Trade)
    assert math.isclose(pre.gross_bp, 100.0 / DURATION["ZN"])
    assert replay.drops[0].reasons == ("exit_1500_mark_missing_in_exit_front",)
    assert assert_price_causal(market, [plan], calendar)["entry_cutoffs_checked"] == 2
    assert fomc_intervals([after], [prior, day, after, date(2023, 3, 14)]) == (
        (prior, date(2023, 3, 14)),
    )
    assert exclusion_flags(day, ((prior, after),), frozenset({day}), frozenset({day})) == (
        "fomc_hold",
        "fomc_statement",
        "month_end_last_three",
    )
    lag, se, t = nw(np.array([0.0, 1.0, 2.0]))
    assert lag == 2
    assert se is not None
    assert t is not None
    assert math.isclose(se, math.sqrt(4 / 27))
    assert math.isclose(t, 1 / se)
    assert np.allclose(toolkit().adjust_pvalues([0.03, 0.01, 0.05], "holm"), [0.06, 0.03, 0.06])


def run_market(
    root: str,
    snapshot: Mapping[str, Any],
    span: Window,
    calendars: Calendars,
    windows: tuple[Window, Window],
    *,
    desk_round_trip_bp: float,
) -> tuple[list[Replay], dict[str, int]]:
    """Load one root, audit the plans against price corruption, and score them."""
    bars = ann1.bars_1m(root)
    if len(bars) != snapshot["counts"][f"bars_1m/{root}"]:
        msg = f"Unexpected extract bar count for {root}"
        raise ValueError(msg)
    market = pack_market(bars, span)
    del bars
    plans = make_plans(root, market, calendars, windows)
    causal = assert_price_causal(market, plans, calendars)
    return [
        reconcile(plan, market, calendars, span.first, desk_round_trip_bp) for plan in plans
    ], causal


def main() -> None:
    """Run synthetic fixtures and reproduce results.json and trials.jsonl in the worker folder."""
    synthetic_checks()
    snapshot = ann1.manifest()
    windows = read_windows(snapshot)
    span = Window(name="extract", first=windows[0].first, last=windows[1].last)
    calendars = read_calendars(span)
    estimated = load(ann1.study_dir() / "desk_cost.toml")
    terms = pd.read_parquet(
        ann1.study_dir() / "instruments.parquet",
        columns=["root", "min_price_increment"],
        filters=[
            ("root", "in", list(DURATION)),
            ("instrument_class", "==", "F"),
            ("first_seen", "<", pd.Timestamp(span.last) + pd.Timedelta(days=1)),
        ],
    )
    replays, causal = [], {}
    for root in DURATION:
        if set(terms.loc[terms["root"].eq(root), "min_price_increment"]) != {spec(root).tick}:
            msg = f"Extract tick definitions disagree with the library for {root}"
            raise ValueError(msg)
        runs, checks = run_market(
            root,
            snapshot,
            span,
            calendars,
            windows,
            desk_round_trip_bp=estimated[root].round_trip_bp(DECISION_K),
        )
        replays.extend(runs)
        causal[root] = checks
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    results, trials = assemble_results(replays, causal, calendars, code)
    (HERE / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    )


if __name__ == "__main__":
    main()
