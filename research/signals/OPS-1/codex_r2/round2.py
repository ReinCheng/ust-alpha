"""Score the registered OPS-1 round-two rules on the sealed development and validation extract."""

import hashlib
import json
import math
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import TypedDict

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import ops1
from ustalpha.studies.roll2 import is_business_day
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
# The original Codex implementation is a sibling script, with no package entry point.
sys.path.insert(0, str(HERE.parent / "codex"))
import study as r1  # noqa: E402

RUN_ID = "codex-r2-20261207"
SPLIT_LOOKBACK_MIN = 15
RISK_SESSIONS = 60
BASKET_MAX_MONTHS = dict(zip(ops1.ROOTS, (24, 63, 120, 120, 300, 360), strict=True))
PAR_YIELD_COLUMNS = tuple(f"SVENPY{year:02d}" for year in range(1, 31))
CANDIDATES = {"H1": r1.H1_ID, **{f"R{i}": f"OPS-1/R{i}/r2" for i in range(1, 9)}}
VALIDATION_SEEN = {"R1", "R8"}
R8_NOTE = "Deliverable maturity-span proxy for par overlap. Validation-seen."

type Marks = tuple[r1.Mark, ...]
type DateRange = tuple[date, date]
type TrialMetric = tuple[str, int | float | None, str, int, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """Pair with both dated legs marked by 15:00 New York on one entry session."""

    plan: r1.Plan
    session: date
    marks: Marks


@dataclass(frozen=True, slots=True, kw_only=True)
class Slices:
    """Gross yield-bp contributions during the holding period at the rule's size."""

    overnight_bp: float
    intraday_bp: float
    after_1500_bp: float = 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Score:
    """One completed pair-cycle, with P&L in bp per base unit of USD 3k DV01."""

    day: date
    future: str
    hedge: str
    direction: int
    pnl: r1.Pnl
    split: Slices | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Performance:
    """Pair means, operation-day inference and the unannualized desk-net Sharpe."""

    pairs: int
    operation_days: int
    gross_bp_per_pair: float | None
    gross_nw_t: float | None
    net_bp_per_pair: float | None
    net_bp_per_day: float | None
    nw_t: float | None
    tick_net_bp_per_pair: float | None
    tick_nw_t: float | None
    daily_sharpe: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Frozen extract inputs used to build and price a window's pairs."""

    fronts: r1.Fronts
    tape: r1.Tape
    previous: Mapping[date, date]
    trailing_returns_bp: pd.DataFrame
    curves: pd.DataFrame
    order_bp: Mapping[str, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowScores:
    """A window's eligible operation dates and completed cycles, retained in memory."""

    days: tuple[date, ...]
    entries: tuple[Entry, ...]
    variants: dict[str, list[Score]]
    r8_replacements: int


class PriorPosition(TypedDict):
    """Original Codex position identity as published in round one."""

    purchased_future: str
    hedge_future: str
    direction: int


class PriorDay(TypedDict):
    """Day-level round-one reconciliation inputs."""

    date: str
    gross_bp: float
    positions: list[PriorPosition]


class PriorH1(TypedDict):
    """Round-one H1 fields used to verify the independent replay."""

    daily: list[PriorDay]
    pairs: int
    operation_days: int
    desk_net: dict[str, float]
    stress_net: dict[str, float]


class PriorDeflation(TypedDict):
    """Sharpe estimates of the original candidates."""

    development: dict[str, dict[str, float]]


class PriorResults(TypedDict):
    """Used fields from the original Codex aggregate and positions record."""

    h1: dict[str, PriorH1]
    deflated_sharpe: PriorDeflation


class Deflation(TypedDict):
    """Development-only Sharpe deflation, with the family size and dispersion reported."""

    distinct_trials: int
    trials_with_sharpe: int
    cross_trial_daily_sharpe_sd: float
    development_probability: dict[str, float | None]


def prior_sessions(observed: Sequence[date]) -> dict[date, date]:
    """Map exchange sessions to their predecessor, including sessions missing from the tape.

    The CBOT rules supply weekdays expected to settle. Observed holiday sessions also count.
    """
    first, last = observed[0], observed[-1]
    observed_days = set(observed)
    days = (first + timedelta(days=i) for i in range((last - first).days + 1))
    return {
        day: prev
        for prev, day in pairwise(d for d in days if d in observed_days or is_business_day(d))
    }


def get_entry(plan: r1.Plan, tape: r1.Tape, session: date | None = None) -> Entry | None:
    """Mark a pair at C1 on a required session or on the last common marked session."""
    marks = (
        tape.prior_settle(plan)
        if session is None
        else tape.marks(plan.legs, session, r1.SETTLE, 60)
    )
    return (
        Entry(plan=plan, session=r1.local_day(marks[0].end_utc_s), marks=marks) if marks else None
    )


def repaired_entries(
    operations: Iterable[r1.Operation],
    fronts: r1.Fronts,
    tape: r1.Tape,
    previous: Mapping[date, date],
) -> list[Entry]:
    """Choose all R7 sectors from the preceding session's fronts and require its C1 marks."""
    operations = tuple(operations)
    entry_fronts = {
        day: fronts.get(previous[day], {})
        for day in r1.group_operations(operations)
        if day in previous
    }
    plans = r1.treasury_plans(operations, entry_fronts).pair
    return [entry for plan in plans if (entry := get_entry(plan, tape, previous[plan.day]))]


def par_duration(maturity_years: float, yield_decimal: float) -> float:
    """Return the semiannual par-bond modified duration for a fractional maturity in years."""
    if yield_decimal == 0:
        return maturity_years
    return -math.expm1(-2 * maturity_years * math.log1p(yield_decimal / 2)) / yield_decimal


def available_par_curves(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep complete par curves indexed by their modeled UTC publication timestamps."""
    if frame["date"].max() >= pd.Timestamp(r1.EXTRACT_CUT, tz="UTC"):
        msg = "GSW observation outside the OPS-1 extract"
        raise ValueError(msg)
    return (
        frame.set_index("available_at")[list(PAR_YIELD_COLUMNS)].dropna().sort_index(kind="stable")
    )


def entry_durations(entry: Entry, curves: pd.DataFrame) -> tuple[float, ...]:
    """Read only curves available by entry and measure maturity from entry to the sector date."""
    timestamp = pd.Timestamp(r1.epoch(entry.session, r1.SETTLE), unit="s", tz="UTC")
    index = int(curves.index.searchsorted(timestamp, side="right")) - 1
    if index < 0:
        msg = "R2 needs a GSW par curve available by its C1 entry"
        raise ValueError(msg)
    yields_pct = curves.iloc[index].to_numpy(dtype=float)
    terms_years = [(leg.sector_maturity - entry.session).days / 365.25 for leg in entry.plan.legs]
    yields_decimal = np.interp(terms_years, np.arange(1, 31), yields_pct) / 100
    return tuple(par_duration(t, y) for t, y in zip(terms_years, yields_decimal, strict=True))


def leg_return_bp(first: r1.Mark, last: r1.Mark, base: r1.Mark, duration: float) -> float:
    """Return yield-bp P&L on a long leg, using the entry mark as the price-bp base."""
    return 10_000 * (last.close_points - first.close_points) / (base.close_points * duration)


def session_returns(
    tape: r1.Tape, fronts: r1.Fronts, previous: Mapping[date, date]
) -> pd.DataFrame:
    """Return C1-to-C1 leg P&L in yield bp, ending at UTC 15:00 New York timestamps.

    Use the first mark's front contract at both ends. Missing marks leave the return missing.
    """
    rows: list[dict[str, float]] = []
    for day, prev in previous.items():
        row: dict[str, float] = {}
        for root, leg in fronts.get(prev, {}).items():
            first = tape.marks((leg,), prev, r1.SETTLE, 60)
            last = tape.marks((leg,), day, r1.SETTLE, 60)
            if first and last:
                row[root] = leg_return_bp(first[0], last[0], first[0], r1.DURATION[root])
        rows.append(row)
    index = pd.to_datetime([r1.epoch(day, r1.SETTLE) for day in previous], unit="s", utc=True)
    return pd.DataFrame(rows, index=index, columns=list(ops1.ROOTS), dtype=float)


def trailing_volatility(pair_returns_bp: pd.Series) -> pd.Series:
    """Estimate pair SD from the 60 exchange sessions strictly before each entry mark."""
    trailing = pair_returns_bp.rolling(RISK_SESSIONS, min_periods=2).std().shift(1)
    return trailing.where(np.arange(len(trailing)) >= RISK_SESSIONS)


def normalize_risk(inverse_vol: pd.Series) -> pd.Series:
    """Scale inverse vol by the median of earlier entries, grouping simultaneous entries."""
    valid = inverse_vol.where(inverse_vol.gt(0) & np.isfinite(inverse_vol))
    prior = valid.expanding().median().shift(1)
    prior = prior.loc[~prior.index.duplicated()].reindex(valid.index)
    return (valid / prior).where(prior.notna(), 1.0).where(valid.notna()).clip(0.25, 2.0)


def entry_weights(
    entries: Sequence[Entry], returns_bp: pd.DataFrame
) -> dict[tuple[date, str], float]:
    """Get R4/R5 weights from scheduled entries independent of whether later exits are marked."""
    ordered = sorted(entries, key=lambda entry: entry.session)
    pairs = [(entry.plan.legs[0].root, entry.plan.legs[1].root) for entry in ordered]
    vol = {
        (future, hedge): trailing_volatility(returns_bp[future] - returns_bp[hedge])
        for future, hedge in set(pairs)
    }
    clocks = pd.to_datetime(
        [r1.epoch(entry.session, r1.SETTLE) for entry in ordered], unit="s", utc=True
    )
    values = [vol[pair].get(clock, np.nan) for pair, clock in zip(pairs, clocks, strict=True)]
    sd_bp = pd.Series(values, index=clocks, dtype=float)
    weights = normalize_risk(1 / sd_bp.where(sd_bp.gt(0)))
    return {
        (entry.plan.day, entry.plan.legs[0].root): weight
        for entry, weight in zip(ordered, weights, strict=True)
        if math.isfinite(weight)
    }


def basket_overlap(contract: r1.Contract, purchase_ranges: Sequence[DateRange]) -> float:
    """Return the red-team proxy, the fraction of eligible maturity dates in buy ranges.

    The extract has no point-in-time CUSIP/par baskets. This function weights maturity dates
    equally, using the dated contract's grade and a 30-year endpoint for UB.
    """
    start = contract.sector_maturity
    delivery_month = contract.expiration.year * 12 + contract.expiration.month - 1
    year, month = divmod(delivery_month + BASKET_MAX_MONTHS[contract.root], 12)
    end = date(year, month + 1, 1)
    first_uncovered, covered = start, 0
    for lower, upper in sorted(purchase_ranges):
        left, right = max(first_uncovered, lower), min(end, upper)
        if left <= right:
            covered += (right - left).days + 1
            first_uncovered = right + timedelta(days=1)
    return covered / ((end - start).days + 1)


def clean_hedge(
    entry: Entry,
    available: Mapping[str, r1.Contract],
    purchase_ranges: Sequence[DateRange],
    tape: r1.Tape,
) -> Entry:
    """Apply the R8 proxy at the original entry without looking at the replacement's exit."""
    future, hedge = entry.plan.legs
    if basket_overlap(hedge, purchase_ranges) < 0.25:
        return entry
    term = r1.MIN_TERM_MONTHS[future.root]
    nearest = sorted(
        (
            other
            for other in available.values()
            if other.root != future.root and basket_overlap(other, purchase_ranges) < 0.10
        ),
        key=lambda other: (
            abs(r1.MIN_TERM_MONTHS[other.root] - term),
            r1.MIN_TERM_MONTHS[other.root],
        ),
    )
    for other in nearest:
        plan = replace(entry.plan, legs=(future, other))
        if replacement := get_entry(plan, tape, entry.session):
            return replacement
    return entry


def pair_return_bp(
    first: Marks, last: Marks, base: Marks, durations: tuple[float, ...], direction: int
) -> float:
    """Return signed long-purchased-future minus hedge P&L in yield bp."""
    future, hedge = [
        leg_return_bp(a, b, anchor, duration)
        for a, b, anchor, duration in zip(first, last, base, durations, strict=True)
    ]
    return direction * (future - hedge)


def round_trip(
    entry: Marks,
    exit_marks: Marks,
    plan: r1.Plan,
    durations: tuple[float, ...],
    order_bp: Mapping[str, float],
    *,
    direction: int,
) -> r1.Pnl:
    """Price both legs on the registered desk and dated one-tick cost bases, in yield bp."""
    gross_bp = pair_return_bp(entry, exit_marks, entry, durations, direction)
    desk_bp = 2 * sum(order_bp[leg.root] for leg in plan.legs)
    tick_bp = 0.0
    for leg, mark, duration in zip(plan.legs, entry, durations, strict=True):
        point_usd = spec(leg.root).point_usd
        contract_dv01_usd = mark.close_points * point_usd * duration / 10_000
        tick_bp += (leg.tick_points * point_usd + 2.50) / contract_dv01_usd
    return r1.Pnl(gross_bp=gross_bp, net_bp=gross_bp - desk_bp, stress_bp=gross_bp - tick_bp)


def strictly_after(first: Marks, last: Marks) -> bool:
    """Return whether both dated marks advance in time."""
    return all(a.end_utc_s < b.end_utc_s for a, b in zip(first, last, strict=True))


def split_return(
    entry: Entry,
    exit_marks: Marks,
    tape: r1.Tape,
    durations: tuple[float, ...],
    *,
    give_back_bp: float,
    weight: float,
) -> Slices | None:
    """Split traded gross at the 08:59 close and at 15:00, with no exposure after exit."""
    plan = entry.plan
    middle = tape.marks(plan.legs, plan.day, r1.SPLIT, SPLIT_LOOKBACK_MIN)
    if middle is None or not strictly_after(entry.marks, middle):
        return None
    last = tape.marks(plan.legs, plan.day, r1.SETTLE, 60) if plan.close > r1.SETTLE else exit_marks
    if last is None or any(a.end_utc_s > b.end_utc_s for a, b in zip(middle, last, strict=True)):
        return None
    return Slices(
        overnight_bp=weight
        * pair_return_bp(entry.marks, middle, entry.marks, durations, plan.direction),
        intraday_bp=weight
        * (pair_return_bp(middle, last, entry.marks, durations, plan.direction) + give_back_bp),
        after_1500_bp=weight
        * pair_return_bp(last, exit_marks, entry.marks, durations, plan.direction),
    )


def score_pair(
    entry: Entry,
    tape: r1.Tape,
    order_bp: Mapping[str, float],
    *,
    durations: tuple[float, ...] | None = None,
    give_back: bool = False,
    weight: float = 1.0,
) -> Score | None:
    """Price a completed cycle and optionally a second, oppositely signed round trip."""
    plan = entry.plan
    exit_marks = tape.marks(plan.legs, plan.day, plan.close, 15)
    if exit_marks is None or not strictly_after(entry.marks, exit_marks):
        return None
    if durations is None:
        durations = tuple(r1.DURATION[leg.root] for leg in plan.legs)
    first = round_trip(entry.marks, exit_marks, plan, durations, order_bp, direction=plan.direction)
    second = r1.Pnl(gross_bp=0.0, net_bp=0.0, stress_bp=0.0)
    if give_back:
        settle = tape.marks(plan.legs, plan.day, r1.SETTLE, 60)
        if plan.close >= r1.SETTLE or settle is None or not strictly_after(exit_marks, settle):
            return None
        second = round_trip(
            exit_marks, settle, plan, durations, order_bp, direction=-plan.direction
        )
    future, hedge = plan.legs
    return Score(
        day=plan.day,
        future=future.root,
        hedge=hedge.root,
        direction=plan.direction,
        pnl=r1.Pnl(
            gross_bp=weight * (first.gross_bp + second.gross_bp),
            net_bp=weight * (first.net_bp + second.net_bp),
            stress_bp=weight * (first.stress_bp + second.stress_bp),
        ),
        split=split_return(
            entry, exit_marks, tape, durations, give_back_bp=second.gross_bp, weight=weight
        ),
    )


def price_entries(
    entries: Iterable[Entry],
    market: Market,
    *,
    dynamic_duration: bool = False,
    give_back: bool = False,
    weights: Mapping[tuple[date, str], float] | None = None,
) -> list[Score]:
    """Apply the variant's durations, reversals and sizes to entries with usable marks."""
    scores: list[Score] = []
    for entry in entries:
        key = (entry.plan.day, entry.plan.legs[0].root)
        weight = 1.0 if weights is None else weights.get(key)
        if weight is None:
            continue
        durations = entry_durations(entry, market.curves) if dynamic_duration else None
        score = score_pair(
            entry,
            market.tape,
            market.order_bp,
            durations=durations,
            give_back=give_back,
            weight=weight,
        )
        if score is not None:
            scores.append(score)
    return scores


def score_window(
    operations: tuple[r1.Operation, ...], market: Market, history: Sequence[Entry] = ()
) -> WindowScores:
    """Score only the supplied operation dates, using earlier entries for risk normalization."""
    planning = r1.treasury_plans(operations, market.fronts)
    entries = tuple(e for plan in planning.pair if (e := get_entry(plan, market.tape)))
    weights = entry_weights((*history, *entries), market.trailing_returns_bp)
    base = price_entries(entries, market)
    long_end = [entry for entry in entries if entry.plan.legs[0].root == "UB"]
    purchase_ranges = {
        day: [(op.start_maturity, op.end_maturity) for op in rows if op.direction == 1]
        for day, rows in r1.group_operations(operations).items()
    }
    clean = [
        clean_hedge(
            entry, market.fronts[entry.plan.day], purchase_ranges[entry.plan.day], market.tape
        )
        for entry in entries
    ]
    repaired = repaired_entries(operations, market.fronts, market.tape, market.previous)
    return WindowScores(
        days=tuple(planning.coverage),
        entries=entries,
        variants={
            "H1": base,
            "R1": [row for row in base if row.future == "UB"],
            "R2": price_entries(long_end, market, dynamic_duration=True),
            "R3": price_entries(long_end, market, give_back=True),
            "R4": price_entries(entries, market, weights=weights),
            "R5": price_entries(entries, market, give_back=True, weights=weights),
            "R6": [row for row in base if "ZT" not in (row.future, row.hedge)],
            "R7": price_entries(repaired, market),
            "R8": price_entries(clean, market),
        },
        r8_replacements=sum(a is not b for a, b in zip(entries, clean, strict=True)),
    )


def daily_pnl(rows: Sequence[Score], days: Sequence[date]) -> r1.FloatArray:
    """Sum gross, desk net and tick net by eligible date, including zero-trade days."""
    if any(a >= b for a, b in pairwise(days)):
        msg = "Eligible operation dates must be unique and in chronological order"
        raise ValueError(msg)
    index = {day: i for i, day in enumerate(days)}
    daily = np.zeros((len(days), 3), dtype=np.float64)
    for row in rows:
        daily[index[row.day]] += (row.pnl.gross_bp, row.pnl.net_bp, row.pnl.stress_bp)
    return daily


def nw_t(values_bp: r1.FloatArray, inference: r1.Inference) -> float | None:
    """Return the registered Bartlett Newey-West t for the mean operation-day result."""
    _, se_bp = r1.nw_se(values_bp, inference)
    return None if se_bp is None else float(values_bp.mean()) / se_bp


def performance(
    rows: Sequence[Score], days: Sequence[date], inference: r1.Inference
) -> Performance:
    """Return mean pair P&L and Newey-West statistics on the eligible operation-day axis."""
    gross, net, tick = daily_pnl(rows, days).T
    n = len(rows)
    net_day_bp = float(net.mean()) if len(days) else None
    sd_bp = float(net.std(ddof=1)) if len(days) > 1 else 0.0
    return Performance(
        pairs=n,
        operation_days=len(days),
        gross_bp_per_pair=float(gross.sum()) / n if n else None,
        gross_nw_t=nw_t(gross, inference),
        net_bp_per_pair=float(net.sum()) / n if n else None,
        net_bp_per_day=net_day_bp,
        nw_t=nw_t(net, inference),
        tick_net_bp_per_pair=float(tick.sum()) / n if n else None,
        tick_nw_t=nw_t(tick, inference),
        daily_sharpe=net_day_bp / sd_bp if sd_bp > 0 and net_day_bp is not None else None,
    )


def without_dates(
    rows: Sequence[Score], days: Sequence[date], exclude: set[date], inference: r1.Inference
) -> Performance:
    """Delete selected operation dates and their pairs, preserving time order for inference."""
    return performance(
        [row for row in rows if row.day not in exclude],
        [day for day in days if day not in exclude],
        inference,
    )


def without_best_five(
    rows: Sequence[Score], days: Sequence[date], inference: r1.Inference
) -> Performance:
    """Drop five highest desk-net daily totals, breaking ties by chronological order."""
    net_bp = daily_pnl(rows, days)[:, 1]
    indices = np.argsort(-net_bp, kind="stable")[:5]
    return without_dates(rows, days, {days[i] for i in indices}, inference)


def split_summary(rows: Sequence[Score]) -> dict[str, int | float | None]:
    """Aggregate gross time slices on the common sample with all required marks."""
    splits = [row.split for row in rows if row.split is not None]
    return {
        "pairs_with_split": len(splits),
        "pairs_missing_split": len(rows) - len(splits),
        **{
            f"{part.removesuffix('_bp')}_gross_bp_per_pair": (
                sum(getattr(split, part) for split in splits) / len(splits) if splits else None
            )
            for part in ("overnight_bp", "intraday_bp", "after_1500_bp")
        },
    }


def development_order(metrics: Mapping[str, Performance]) -> tuple[list[str], str]:
    """Freeze the candidate ranking from development results before scoring validation."""
    scored = [
        (rule, result.nw_t)
        for rule, result in metrics.items()
        if rule != "H1" and result.nw_t is not None
    ]
    ranked = [rule for rule, _ in sorted(scored, key=lambda item: (-item[1], item[0]))]
    stress_pass = [rule for rule in ranked if (metrics[rule].tick_net_bp_per_pair or 0) > 0]
    return (stress_pass, "tick-v1-pass") if stress_pass else (ranked, "desk-cost-only")


def first_survivor(ranked: Sequence[str], validation: Mapping[str, Performance]) -> str | None:
    """Remove candidates whose validation net per pair is nonpositive or unmeasurable."""
    return next((rule for rule in ranked if (validation[rule].net_bp_per_pair or 0) > 0), None)


def reconcile_h1(
    rows: Sequence[Score], days: Sequence[date], stats: Performance, original: PriorH1
) -> None:
    """Check the original Codex pair identities and daily gross plus full-window net and t."""
    identities: dict[date, list[tuple[str, str, int]]] = {day: [] for day in days}
    for score in rows:
        identities[score.day].append((score.future, score.hedge, score.direction))
    for day, bp, old in zip(days, daily_pnl(rows, days)[:, 0], original["daily"], strict=True):
        assert day.isoformat() == old["date"]
        assert math.isclose(float(bp), old["gross_bp"], abs_tol=1e-12)
        assert identities[day] == [
            (p["purchased_future"], p["hedge_future"], p["direction"]) for p in old["positions"]
        ]
    assert stats.pairs == original["pairs"]
    assert stats.operation_days == original["operation_days"]
    for current, expected in (
        (stats.net_bp_per_pair, original["desk_net"]["mean_bp_per_pair"]),
        (stats.nw_t, original["desk_net"]["nw_t"]),
        (stats.tick_net_bp_per_pair, original["stress_net"]["mean_bp_per_pair"]),
    ):
        assert current is not None
        assert math.isclose(current, expected, abs_tol=1e-12)


def deflate_sharpe(
    development: WindowScores,
    metrics: Mapping[str, Performance],
    original_secondary_sharpes: Sequence[float],
    inference: r1.Inference,
) -> Deflation:
    """Deflate development Sharpe against all 15 distinct rules, counting H1 only once."""
    n_trials = len(metrics) + len(original_secondary_sharpes)
    sharpes = [v.daily_sharpe for v in metrics.values() if v.daily_sharpe is not None]
    dispersion = float(np.std([*sharpes, *original_secondary_sharpes], ddof=1))
    by_rule: dict[str, float | None] = {}
    for rule, rows in development.variants.items():
        dsr = inference.dsr(daily_pnl(rows, development.days)[:, 1], n_trials, dispersion)["dsr"]
        by_rule[rule] = dsr if math.isfinite(dsr) else None
    return {
        "distinct_trials": n_trials,
        "trials_with_sharpe": len(sharpes) + len(original_secondary_sharpes),
        "cross_trial_daily_sharpe_sd": dispersion,
        "development_probability": by_rule,
    }


def headline_trials(metrics: Performance, *, development: bool) -> list[TrialMetric]:
    """Return pair-count, gross, decision and stress metrics in the study ledger's units."""
    pairs, days = metrics.pairs, metrics.operation_days
    records: list[TrialMetric] = [
        ("pairs", pairs, "pairs", pairs, "desk-v1"),
        ("net_bp_per_pair", metrics.net_bp_per_pair, "bp", pairs, "desk-v1"),
        ("net_bp_per_day", metrics.net_bp_per_day, "bp", days, "desk-v1"),
        ("nw_t", metrics.nw_t, "t", days, "desk-v1"),
    ]
    if development:
        records.extend(
            (
                ("gross_bp_per_pair", metrics.gross_bp_per_pair, "bp", pairs, "desk-v1"),
                ("gross_nw_t", metrics.gross_nw_t, "t", days, "desk-v1"),
                ("net_bp_per_pair", metrics.tick_net_bp_per_pair, "bp", pairs, "tick-v1"),
                ("nw_t", metrics.tick_nw_t, "t", days, "tick-v1"),
            )
        )
    return records


def diagnostic_trials(label: str, metrics: Performance) -> list[TrialMetric]:
    """Return a deletion diagnostic's net by pair, net by day and daily t."""
    return [
        (f"{label}_{metric}", value, unit, n, model)
        for metric, value, unit, n, model in headline_trials(metrics, development=False)[1:]
    ]


def dev_diagnostics(
    rows: Sequence[Score], days: Sequence[date], window: r1.Window, inference: r1.Inference
) -> tuple[dict[str, object], list[TrialMetric]]:
    """Produce the registered five-day, annual-deletion and gross time-of-day diagnostics."""
    truncated = without_best_five(rows, days, inference)
    yearly = {
        str(year): without_dates(rows, days, {d for d in days if d.year == year}, inference)
        for year in range(window.start.year, window.end.year + 1)
    }
    by_future = {
        root: asdict(performance([row for row in rows if row.future == root], days, inference))
        for root in ops1.ROOTS
    }
    split = split_summary(rows)
    n_split = len(rows) - sum(row.split is None for row in rows)
    trials = [
        *diagnostic_trials("without_best_five_days", truncated),
        *(
            trial
            for year, metrics in yearly.items()
            for trial in diagnostic_trials(f"without_{year}", metrics)
        ),
        *(
            (
                f"{part}_gross_bp_per_pair",
                split[f"{part}_gross_bp_per_pair"],
                "bp",
                n_split,
                "desk-v1",
            )
            for part in ("overnight", "intraday", "after_1500")
        ),
    ]
    return {
        "without_best_five_days": asdict(truncated),
        "leave_one_year_out": {year: asdict(metrics) for year, metrics in yearly.items()},
        "gross_time_slices": split,
        "by_purchased_future": by_future,
        "pairs_by_roots": dict(
            sorted(Counter(f"{row.future}/{row.hedge}" for row in rows).items())
        ),
    }, trials


def write_results(
    windows: tuple[r1.Window, r1.Window],
    development: WindowScores,
    validation: WindowScores,
    dev_metrics: Mapping[str, Performance],
    *,
    ranked: Sequence[str],
    selection_basis: str,
    prior: PriorResults,
    inference: r1.Inference,
) -> None:
    """Write deterministic aggregates and trial rows after checking H1 against round one."""
    val_metrics = {
        rule: performance(rows, validation.days, inference)
        for rule, rows in validation.variants.items()
    }
    for sample, scores, window_metrics in (
        ("development", development, dev_metrics),
        ("validation", validation, val_metrics),
    ):
        reconcile_h1(scores.variants["H1"], scores.days, window_metrics["H1"], prior["h1"][sample])
    secondaries = prior["deflated_sharpe"]["development"]
    dsr = deflate_sharpe(
        development, dev_metrics, [secondaries[s]["sr"] for s in r1.SECONDARIES], inference
    )
    chosen = first_survivor(ranked, val_metrics)
    results: dict[str, object] = {
        "study": "OPS-1",
        "run_id": RUN_ID,
        "samples": {w.name: [w.start.isoformat(), w.end.isoformat()] for w in windows},
        "holdout": "unread",
        "decision_cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "h1_round_one_reconciliation": "passed",
        "selection": {
            "development_order": ranked,
            "basis": selection_basis,
            "chosen_variant": chosen,
            "validation_vetoes": [
                rule for rule in CANDIDATES if (val_metrics[rule].net_bp_per_pair or 0) <= 0
            ],
            "r8_uses_deliverable_maturity_span_proxy": True,
        },
        "deflated_sharpe": dsr,
    }
    variants: dict[str, object] = {}
    ledger: list[str] = []
    source_digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for rule, candidate_id in CANDIDATES.items():
        dev, val = dev_metrics[rule], val_metrics[rule]
        diagnostics, trials = dev_diagnostics(
            development.variants[rule], development.days, windows[0], inference
        )
        variants[rule] = {
            "candidate_id": candidate_id,
            "development": asdict(dev),
            "validation": {
                "pairs": val.pairs,
                "operation_days": val.operation_days,
                "net_bp_per_pair": val.net_bp_per_pair,
                "nw_t": val.nw_t,
            },
            "validation_seen": rule in VALIDATION_SEEN,
            "diagnostics": diagnostics,
        }
        dsr_probability = dsr["development_probability"][rule]
        note = R8_NOTE if rule == "R8" else "Validation-seen UB slice." if rule == "R1" else ""
        for sample, records in (
            (
                "development",
                [
                    *headline_trials(dev, development=True),
                    *trials,
                    (
                        "deflated_sharpe",
                        dsr_probability,
                        "probability",
                        dev.operation_days,
                        "desk-v1",
                    ),
                ],
            ),
            ("validation", headline_trials(val, development=False)),
        ):
            ledger.extend(
                json.dumps(
                    {
                        "candidate_id": candidate_id,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": n,
                        "cost_id": cost,
                        "code": source_digest,
                        "status": "ok" if value is not None else "failed",
                        "note": note,
                    },
                    allow_nan=False,
                )
                for metric, value, unit, n, cost in records
            )
    results["variants"] = variants
    results["r8_development_entry_replacements"] = development.r8_replacements
    (HERE / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text("\n".join(ledger) + "\n")


def main() -> None:
    """Replay the frozen extract with a development ranking and a validation veto."""
    development, validation = r1.load_windows()
    inference = r1.load_inference()
    raw_operations = ops1.fed_tsy_ops()
    assert len(raw_operations) == ops1.manifest()["counts"]["ops/fed_tsy_ops"]
    ops = r1.parse_operations(raw_operations, development.start, validation.end).eligible
    prior: PriorResults = json.loads((HERE.parent / "codex" / "results.json").read_text())
    fronts = r1.load_fronts()
    tape, _ = r1.load_tape(fronts)
    previous = prior_sessions(tape.calendar)
    models = desk_cost.load(ops1.study_dir() / "desk_cost.toml")
    market = Market(
        fronts=fronts,
        tape=tape,
        previous=previous,
        trailing_returns_bp=session_returns(tape, fronts, previous),
        curves=available_par_curves(ops1.gsw()),
        order_bp={root: models[root].order_cost_bp(desk_cost.DECISION_K) for root in ops1.ROOTS},
    )
    dev = score_window(tuple(op for op in ops if development.contains(op.day)), market)
    metrics = {rule: performance(rows, dev.days, inference) for rule, rows in dev.variants.items()}
    ranked, basis = development_order(metrics)
    val = score_window(tuple(op for op in ops if validation.contains(op.day)), market, dev.entries)
    write_results(
        (development, validation),
        dev,
        val,
        metrics,
        ranked=ranked,
        selection_basis=basis,
        prior=prior,
        inference=inference,
    )


if __name__ == "__main__":
    main()
