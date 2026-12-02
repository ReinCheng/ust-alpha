#!/usr/bin/env python3
"""Reproduce CRV-1 Round 2 from the predeclared grid and the no-holdout extract."""

from __future__ import annotations

import csv
import json
import math
import tomllib
from collections import Counter
from dataclasses import asdict, dataclass, replace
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
from ustalpha.studies import crv1

OUT = Path(__file__).resolve().parent
NY = "America/New_York"
ROOTS = crv1.ROOTS
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
POINT_USD = {root: 2_000 if root == "ZT" else 1_000 for root in ROOTS}
FEE_USD = 2.50
TN_LAUNCH = pd.Timestamp("2016-01-12")
MDP3_START = pd.Timestamp("2015-11-20")
KNOWN_GAP = pd.Timestamp("2014-10-03")
YEAR_DAYS = 252
DECISION_DV01_USD = 3_000
HOLIDAYS = AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
NOTICE_DAY = pd.offsets.CustomBusinessDay(calendar=HOLIDAYS)
DAY_KEY = ["session_date", "instrument_id", "symbol"]
MARKET_MINUTES = 540
SETTLE = 480  # 15:00 ET relative to the panel start at 07:00.
DECISIONS = np.arange(95, 476)
FOLLOWUP_CLOCKS = (DECISIONS >= 196) & (DECISIONS <= 420)  # 10:16 to 14:00 ET.
SEED = 7

type Float = npt.NDArray[np.float64]
type Int = npt.NDArray[np.intp]
type Mask = npt.NDArray[np.bool_]
type Json = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Structure:
    """Legs in short-to-long order and units of base DV01 signed long-price."""

    key: str
    roots: tuple[str, ...]
    weights: tuple[float, ...]


REGISTERED = (
    Structure("2s10s", ("ZT", "ZN"), (-1, 1)),
    Structure("2s5s", ("ZT", "ZF"), (-1, 1)),
    Structure("5s10s", ("ZF", "ZN"), (-1, 1)),
    Structure("10s30s", ("ZN", "ZB"), (-1, 1)),
    Structure("5s30s", ("ZF", "UB"), (-1, 1)),
    Structure("2s5s10s", ("ZT", "ZF", "ZN"), (-1, 2, -1)),
    Structure("5s10s30s", ("ZF", "ZN", "ZB"), (-1, 2, -1)),
)
STRUCTURE_MAP = {s.key: s for s in REGISTERED}
AUCTION_TERM = dict(zip(ROOTS, (2, 5, 10, 10, 30, 30), strict=True))


@dataclass(frozen=True, slots=True)
class Spec:
    """A same-session fade with a fixed hold from decision time, or a 15:00 exit."""

    structure: str
    lookback_min: int
    hold_min: int | None
    trigger: float
    quiet: bool = False
    confirmation_min: int = 0
    delay_min: int = 0
    source: str = "current"

    @property
    def key(self) -> str:
        """Identify a strategy and match unchanged H1 rules to their historical ledger IDs."""
        signal = f"move{self.lookback_min}"
        if self.confirmation_min:
            signal += f"+retrace{self.confirmation_min}"
        hold = f"{self.hold_min}m" if self.hold_min is not None else "settlement"
        timing = "quiet_1016_1400_exact" if self.quiet else "all"
        return (
            f"{self.structure}/{signal}/{hold}/z{self.trigger:g}/fade/3k/{timing}/"
            f"fixed/pooled/delay{self.delay_min}/{self.source}"
        )


H1 = Spec("2s10s", 60, 60, 2.0)


@dataclass(frozen=True, slots=True)
class Terms:
    """Dated outright definition and delivery guard, tick in quoted price points."""

    first: pd.Timestamp
    last: pd.Timestamp
    notice: pd.Timestamp
    tick_points: float


@dataclass(frozen=True, slots=True)
class Market:
    """The selected outright's same-session bar arrays and dated tick increment."""

    open_px: Float
    close_px: Float
    tick_points: Float


@dataclass(frozen=True, slots=True)
class Events:
    """Study calendar indicators, with scheduled and realised FOMC flags kept distinct."""

    scheduled_fomc: Mask
    realised_fomc: Mask
    release_0830: Mask
    auction: dict[int, Mask]
    last_of_month: Mask


@dataclass(frozen=True, slots=True)
class Sample:
    """New York trading-date labels, evaluation windows and event calendars."""

    days: pd.DatetimeIndex
    masks: dict[str, Mask]
    events: Events


def check(condition: bool | np.bool_, message: str) -> None:
    """Raise even when Python assertions are disabled."""
    if not condition:
        raise ValueError(message)


def load_events(days: pd.DatetimeIndex) -> Events:
    """Load public calendar labels in New York trading dates."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars/fomc_events.csv", parse_dates=["date"])
    releases = pd.read_csv(CONFIG_DIR / "events/us_bls_0830_2009_2026.csv", parse_dates=["date"])
    auctions = pd.read_csv(
        CONFIG_DIR / "calendars/treasury_auctions_notes_bonds.csv", parse_dates=["auction_date"]
    )
    nominal = auctions.loc[
        auctions["inflation_index_security"].eq("No") & auctions["floating_rate"].eq("No")
    ]
    month = days.to_period("M")
    return Events(
        days.isin(fomc.loc[fomc["scheduled"].eq(1), "date"]),
        days.isin(fomc["date"]),
        days.isin(releases.loc[releases["time_et"].eq("08:30"), "date"]),
        {
            tenor: days.isin(
                nominal.loc[nominal["original_security_term"].eq(f"{tenor}-Year"), "auction_date"]
            )
            for tenor in sorted(set(AUCTION_TERM.values()))
        },
        ~month.duplicated(keep="last"),
    )


def build_sample(sessions: pd.DataFrame, windows: Json) -> tuple[Sample, Json]:
    """Admit ZN regular sessions with own-date coverage at 14:59 ET or later."""
    dates = pd.to_datetime(sessions["session_date"])
    cutoff = pd.Timestamp(windows["holdout"][0])
    check(not dates.duplicated().any() and dates.lt(cutoff).all(), "Duplicate or holdout session")
    reg = sessions["regular"]
    check(reg.eq(sessions["n_bars"].gt(300)).all(), "Inconsistent extract regular flag")
    regular = reg & sessions["last_hm_own_date"].ge("14:59")
    days = pd.DatetimeIndex(dates[regular]).sort_values()
    masks = {
        key: (days >= pd.Timestamp(windows[key][0])) & (days <= pd.Timestamp(windows[key][1]))
        for key in ("development", "validation")
    }
    check((masks["development"] ^ masks["validation"]).all(), "Invalid research windows")
    sample = Sample(days, masks, load_events(days))
    audit = {
        "sessions_in_extract": len(sessions),
        "sessions_not_regular": int((~reg).sum()),
        "regular_sessions_ending_before_1459": int((reg & ~regular).sum()),
        "sessions_by_window": {key: int(mask.sum()) for key, mask in masks.items()},
        "known_outage_admitted": KNOWN_GAP in days,
        "fomc_scheduled": {
            key: int((mask & sample.events.scheduled_fomc).sum()) for key, mask in masks.items()
        },
        "fomc_realised": {
            key: int((mask & sample.events.realised_fomc).sum()) for key, mask in masks.items()
        },
        "release_0830": {
            key: int((mask & sample.events.release_0830).sum()) for key, mask in masks.items()
        },
    }
    return sample, audit


def terms_map(definitions: pd.DataFrame) -> dict[tuple[int, str], list[Terms]]:
    """Index definitions by joint instrument ID and raw symbol, with prior-month notice."""
    cols = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "expiration",
        "min_price_increment",
    ]
    terms: dict[tuple[int, str], list[Terms]] = {}
    for ident, sym, first, last, expiry, tick in definitions[cols].itertuples(
        index=False, name=None
    ):
        if not pd.isna(expiry) and not pd.isna(first) and not pd.isna(last) and 0 < tick < math.inf:
            notice = expiry.normalize().replace(day=1) - NOTICE_DAY
            terms.setdefault((int(ident), str(sym)), []).append(
                Terms(first.normalize(), last.normalize(), notice, float(tick))
            )
    return terms


def picks_for_root(
    days: pd.DatetimeIndex,
    roles: pd.DataFrame,
    terms: dict[tuple[int, str], list[Terms]],
    root: str,
) -> tuple[pd.DataFrame, Counter[str]]:
    """Use previous-session-volume front, or second from the front's first notice date."""
    check(not roles["session_date"].duplicated().any(), f"Duplicate {root} roll rows")
    table = roles.set_index("session_date")
    cols = ["front_id", "front_symbol", "second_id", "second_symbol"]
    counter: Counter[str] = Counter()
    rows = []
    for day, front_id, front_sym, second_id, second_sym in table.reindex(days)[cols].itertuples():
        if root == "TN" and day < TN_LAUNCH:
            counter["pre_launch"] += 1
            continue
        if pd.isna(front_id):
            counter["missing_front_role"] += 1
            continue
        for role, ident, sym in (("front", front_id, front_sym), ("second", second_id, second_sym)):
            if pd.isna(ident) or pd.isna(sym):
                counter[f"missing_{role}_role"] += 1
                break
            key = (int(ident), str(sym))
            matching = {
                (term.notice, term.tick_points)
                for term in terms.get(key, ())
                if term.first <= day <= term.last
            }
            check(len(matching) <= 1, f"Conflicting dated {root} definitions on {day.date()}")
            if not matching:
                counter[f"missing_{role}_definition"] += 1
                break
            notice, tick = matching.pop()
            if day < notice:
                rows.append((day, *key, notice, tick))
                counter[f"selected_{role}"] += 1
                break
            if role == "second":
                counter["second_at_or_after_notice"] += 1
    return pd.DataFrame(rows, columns=[*DAY_KEY, "notice", "tick_points"]), counter


def check_bars(bars: pd.DataFrame, roles: pd.DataFrame, cutoff: pd.Timestamp, root: str) -> None:
    """Check UTC order, minute alignment, data bounds and joint contract identity."""
    ts = bars["ts"]
    check(str(ts.dt.tz) == "UTC" and ts.is_monotonic_increasing, f"Unordered non-UTC {root} bars")
    day = bars["session_date"]
    local = ts.dt.tz_convert(NY)
    check(
        day.lt(cutoff).all() and day.eq(local.dt.tz_localize(None).dt.normalize()).all(),
        f"Unexpected holdout or inconsistent local dates for {root}",
    )
    check(
        (local.dt.minute.between(0, 59) & local.dt.hour.between(7, 15)).all()
        and ts.eq(ts.dt.floor("min")).all()
        and not bars.duplicated([*DAY_KEY, "ts"]).any(),
        f"Unexpected or duplicate minute keys for {root}",
    )
    marks = bars[["open", "close"]].to_numpy()
    check((np.isfinite(marks) & (marks > 0)).all(), f"Missing or invalid {root} marks")
    dated_roles = (
        bars[[*DAY_KEY, "is_front"]]
        .drop_duplicates()
        .merge(roles, on="session_date", how="left", validate="many_to_one")
    )
    front = dated_roles["instrument_id"].eq(dated_roles["front_id"]) & dated_roles["symbol"].eq(
        dated_roles["front_symbol"]
    )
    second = dated_roles["instrument_id"].eq(dated_roles["second_id"]) & dated_roles["symbol"].eq(
        dated_roles["second_symbol"]
    )
    check(
        dated_roles["is_front"].notna().all()
        and ((dated_roles["is_front"] & front) | (~dated_roles["is_front"] & second)).all(),
        f"Invalid {root} contract role",
    )


def root_market(
    bars: pd.DataFrame, days: pd.DatetimeIndex, picks: pd.DataFrame
) -> tuple[Market, Json]:
    """Conform the selected joint contract to day-by-minute matrices, with no overnight fill."""
    eastern = bars["ts"].dt.tz_convert(NY)
    prices = bars[[*DAY_KEY, "open", "close"]].assign(
        minute=(eastern.dt.hour - 7) * 60 + eastern.dt.minute
    )
    current = prices.merge(picks[DAY_KEY], on=DAY_KEY, how="inner", validate="many_to_one")
    row = days.get_indexer(pd.DatetimeIndex(current["session_date"]))
    minute = current["minute"].to_numpy(dtype=int)
    shape = (len(days), MARKET_MINUTES)
    open_px, close_px = np.full(shape, np.nan), np.full(shape, np.nan)
    open_px[row, minute] = current["open"].to_numpy()
    close_px[row, minute] = current["close"].to_numpy()
    dated = picks.set_index("session_date").reindex(days)
    audit = {
        "extract_rows": len(bars),
        "selected_rows": len(current),
        "days_with_selected_bars": int(np.isfinite(open_px).any(axis=1).sum()),
        "days_with_no_selected_bars": int((~np.isfinite(open_px).any(axis=1)).sum()),
        "exact_decision_open_fraction_on_selected_contract_days": float(
            np.isfinite(open_px[dated["tick_points"].notna(), :][:, DECISIONS]).mean()
        ),
    }
    return Market(open_px, close_px, dated["tick_points"].to_numpy(dtype=float)), audit


def load_study() -> tuple[Sample, dict[str, Market], dict[str, desk_cost.DeskCost], Json, Json]:
    """Read the named extract only and fail closed if sessions or bars reach the holdout."""
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["crv1"]
    manifest = crv1.manifest()
    check(
        manifest["windows"] == windows and tuple(manifest["roots"]) == ROOTS,
        "SEAS-1 extract manifest disagrees with CRV-1 windows or roots",
    )
    cutoff = pd.Timestamp(windows["holdout"][0])
    check(pd.Timestamp(manifest["span"][1]) == cutoff, "Unexpected extract endpoint")
    sessions = crv1.sessions()
    check(len(sessions) == manifest["counts"]["sessions"], "Session count differs from manifest")
    sample, audit = build_sample(sessions, windows)
    extract = crv1.study_dir()
    rolls = pd.read_parquet(extract / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"])
    check(rolls["session_date"].lt(cutoff).all(), "Holdout in roll panel")
    definitions = pd.read_parquet(
        extract / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "root",
            "instrument_class",
            "first_seen",
            "last_seen",
            "expiration",
            "min_price_increment",
        ],
    )
    terms = terms_map(
        definitions[definitions["root"].isin(ROOTS) & definitions["instrument_class"].eq("F")]
    )
    quality = pd.read_csv(extract / "quality.csv", parse_dates=["date_to"])
    tn = quality.loc[quality["root"].eq("TN") & quality["action"].eq("separate"), "date_to"]
    check(
        len(tn) == 1 and tn.iloc[0] + pd.Timedelta(days=1) == TN_LAUNCH,
        "TN product break differs from the brief",
    )
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet", columns=["date", "condition"]
    )
    degraded = pd.to_datetime(condition.loc[condition["condition"].eq("degraded"), "date"])
    audit["admitted_degraded_sessions"] = list(
        sample.days[sample.days.isin(degraded)].strftime("%Y-%m-%d")
    )
    audit["mdp2_sessions"] = int((sample.days < MDP3_START).sum())
    audit["first_and_last_admitted_session"] = [
        str(sample.days[0].date()),
        str(sample.days[-1].date()),
    ]
    markets = {}
    audit["by_root"] = {}
    for root in ROOTS:
        bars = crv1.bars_1m(root)
        bars["session_date"] = pd.to_datetime(bars["session_date"])
        roles = rolls.loc[rolls["root"].eq(root)]
        check(
            len(bars) == manifest["counts"][f"bars_1m/{root}"], f"Wrong manifest count for {root}"
        )
        check_bars(bars, roles, cutoff, root)
        picks, roll_counts = picks_for_root(sample.days, roles, terms, root)
        market, root_audit = root_market(bars, sample.days, picks)
        markets[root] = market
        audit["by_root"][root] = {**root_audit, "contract_selection": dict(roll_counts)}
        del bars
    costs = desk_cost.load(crv1.study_dir() / "desk_cost.toml")
    return sample, markets, costs, windows, audit


def close_marks(close_px: Float) -> Float:
    """At clock t, take the last close of a bar that started strictly before t, within day."""
    padded = np.pad(close_px, ((0, 0), (1, 0)), constant_values=np.nan)
    idx = np.where(np.isfinite(padded), np.arange(padded.shape[1]), 0)
    return np.take_along_axis(padded, np.maximum.accumulate(idx, axis=1), axis=1)


def long_bp(end_px: Float, start_px: Float, duration: float) -> Float:
    """Simple long-price return in price bp divided by the fixed contract duration."""
    return (end_px / start_px - 1.0) * (10_000.0 / duration)


def prior_20(totals: Float) -> Float:
    """Sum up to 20 session rows strictly before the current row, along axis zero."""
    cumulative = np.concatenate((np.zeros_like(totals[:1]), np.cumsum(totals, axis=0)))
    pos = np.arange(len(totals))
    return cumulative[pos] - cumulative[np.maximum(pos - 20, 0)]


def standardize(move_bp: Float, clock_allowed: Mask) -> Float:
    """Divide by the pooled sample SD of eligible clocks on strictly earlier dates."""
    observed_bp = np.where(clock_allowed, move_bp, np.nan)
    finite = np.isfinite(observed_bp)
    count = prior_20(finite.sum(axis=1, keepdims=True).astype(float))
    n_days = prior_20(finite.any(axis=1, keepdims=True).astype(float))
    total_bp = prior_20(np.nansum(observed_bp, axis=1, keepdims=True))
    total_sq_bp2 = prior_20(np.nansum(np.square(observed_bp), axis=1, keepdims=True))
    with np.errstate(divide="ignore", invalid="ignore"):
        ss_bp2 = total_sq_bp2 - np.square(total_bp) / count
        std_bp = np.sqrt(np.maximum(ss_bp2, 0) / (count - 1))
        return np.where((n_days >= 10) & (std_bp > 0) & clock_allowed, move_bp / std_bp, np.nan)


@dataclass(frozen=True, slots=True)
class Inputs:
    """A structure and its aligned legs, with closing prices as of each minute."""

    structure: Structure
    legs: tuple[Market, ...]
    marks_px: tuple[Float, ...]


@dataclass(frozen=True, slots=True)
class Signal:
    """A causal z-score and whether each required endpoint has an exact completed bar."""

    z: Float
    fresh: Mask


def prepare(structure: Structure, markets: dict[str, Market]) -> Inputs:
    """Align the fixed-DV01 structure's leg prices within each regular session."""
    legs = tuple(markets[root] for root in structure.roots)
    return Inputs(structure, legs, tuple(close_marks(leg.close_px) for leg in legs))


def structure_move(inputs: Inputs, start: Int, end: Int) -> tuple[Float, Mask]:
    """Contemporaneous signed sum of completed, same-date price changes in yield bp."""
    move_bp = np.zeros((len(inputs.legs[0].open_px), len(start)))
    fresh = np.ones(move_bp.shape, dtype=bool)
    for root, weight, leg, marks_px in zip(
        inputs.structure.roots, inputs.structure.weights, inputs.legs, inputs.marks_px, strict=True
    ):
        move_bp += weight * long_bp(marks_px[:, end], marks_px[:, start], DURATION[root])
        fresh &= (start > 0) & (end > 0) & np.isfinite(leg.close_px[:, np.maximum(start - 1, 0)])
        fresh &= np.isfinite(leg.close_px[:, np.maximum(end - 1, 0)])
    return np.where(end > start, move_bp, np.nan), fresh & (end > start)


def fomc_block(clocks: Int) -> Mask:
    """Return the inclusive 13:59 to 14:30 ET mask for minute indices on scheduled dates."""
    return (clocks >= 419) & (clocks <= 450)


def partial_retracement(excursion_bp: Float, remaining_bp: Float) -> Mask:
    """Require a counter-move without crossing the excursion's starting level."""
    return (np.sign(remaining_bp) == np.sign(excursion_bp)) & (
        np.abs(remaining_bp) < np.abs(excursion_bp)
    )


def build_signal(inputs: Inputs, scheduled_fomc: Mask, spec: Spec) -> Signal:
    """Compute completed-bar features and causal earlier-session scaling."""
    anchor = DECISIONS - spec.confirmation_min
    start = np.maximum(anchor - spec.lookback_min, 0)
    move_bp, fresh = structure_move(inputs, start, anchor)
    allowed = ~(scheduled_fomc[:, None] & fomc_block(DECISIONS))
    if spec.quiet:
        allowed &= FOLLOWUP_CLOCKS & fresh
    z = standardize(move_bp, allowed)
    if spec.confirmation_min:
        remaining_bp, remaining_fresh = structure_move(inputs, start, DECISIONS)
        fresh &= remaining_fresh
        z = np.where(fresh & partial_retracement(move_bp, remaining_bp), z, np.nan)
    return Signal(z, fresh)


def placebo_signal(signal: Signal) -> Signal:
    """Use one fixed-seed random donor 1 to 20 trading days back per receiver date."""
    donor = np.arange(len(signal.z)) - np.random.default_rng(SEED).integers(1, 21, len(signal.z))
    valid = donor[:, None] >= 0
    return Signal(
        np.where(valid, signal.z[np.maximum(donor, 0)], np.nan),
        valid & signal.fresh[np.maximum(donor, 0)],
    )


def trading_gate(sample: Sample, structure: Structure, spec: Spec) -> Mask:
    """Use public schedules to mask both decision and fill clocks on FOMC days."""
    calendar = sample.events
    blocked = fomc_block(DECISIONS) | fomc_block(DECISIONS + spec.delay_min)
    tradeable = ~(calendar.scheduled_fomc[:, None] & blocked)
    if spec.quiet:
        term_auction = np.logical_or.reduce(
            [calendar.auction[AUCTION_TERM[root]] for root in structure.roots]
        )
        quiet = ~(calendar.scheduled_fomc | calendar.release_0830 | term_auction)
        tradeable &= quiet[:, None] & FOLLOWUP_CLOCKS
    return tradeable


def greedy_same_day(candidate: Mask, next_slot: Int) -> tuple[Int, Int]:
    """Vectorize earliest admissible entries across dates, iterating by trade number."""
    n_days, n_slots = candidate.shape
    at_or_after = np.minimum.accumulate(
        np.where(candidate, np.arange(n_slots, dtype=np.int16), n_slots)[:, ::-1], axis=1
    )[:, ::-1]
    rows = np.arange(n_days)
    slots = at_or_after[:, 0]
    selected_rows, selected_slots = [], []
    # Each loop consumes one whole trade on each still-active date.
    while (live := slots < n_slots).any():
        rows = rows[live]
        entries = slots[live].astype(np.intp)
        selected_rows.append(rows)
        selected_slots.append(entries)
        following = next_slot[entries]
        slots = np.where(
            following < n_slots, at_or_after[rows, np.minimum(following, n_slots - 1)], n_slots
        )
    if not selected_rows:
        return np.empty(0, dtype=int), np.empty(0, dtype=int)
    all_rows, all_slots = np.concatenate(selected_rows), np.concatenate(selected_slots)
    order = np.lexsort((all_slots, all_rows))
    return all_rows[order], all_slots[order]


@dataclass(frozen=True, slots=True)
class Trades:
    """Scheduled entries and scored returns in yield bp per base DV01."""

    rows: Int
    slots: Int
    z: Float
    positive_side_bp: Float
    stress_charge_bp: Float
    exact: Mask
    exit_exact: Mask
    signal_threshold_clocks: int
    threshold_clocks_missing_entry: int


def exit_plan(spec: Spec) -> Int:
    """Keep the original decision-based deadline when entry is delayed."""
    return np.full_like(DECISIONS, SETTLE) if spec.hold_min is None else DECISIONS + spec.hold_min


def schedule(
    inputs: Inputs, sample: Sample, signal: Signal, spec: Spec, window: str
) -> tuple[Int, Int, int, int]:
    """Determine entries before reading exit marks, with no overlap at the decision clock."""
    exit_slots = exit_plan(spec)
    entry_slots = DECISIONS + spec.delay_min
    open_ok = np.logical_and.reduce(
        [np.isfinite(leg.open_px[:, entry_slots]) for leg in inputs.legs]
    )
    select = trading_gate(sample, inputs.structure, spec)
    select &= (
        sample.masks[window][:, None] & (entry_slots < exit_slots) & (exit_slots < MARKET_MINUTES)
    )
    threshold = select & (np.abs(signal.z) >= spec.trigger)
    candidate = threshold & open_ok
    rows, slots = greedy_same_day(candidate, DECISIONS.searchsorted(exit_slots, side="left"))
    return rows, slots, int(threshold.sum()), int((threshold & ~open_ok).sum())


def deadline_price(open_at_deadline_px: Float, known_before_deadline_px: Float) -> Float:
    """Prefer the deadline's open and fall back to the last completed bar before it."""
    return np.where(np.isfinite(open_at_deadline_px), open_at_deadline_px, known_before_deadline_px)


def price_trades(inputs: Inputs, sample: Sample, signal: Signal, spec: Spec, window: str) -> Trades:
    """Score selected trades at same-contract marks without reselecting on exit availability."""
    rows, slots, threshold_clocks, missing = schedule(inputs, sample, signal, spec, window)
    entry = DECISIONS[slots] + spec.delay_min
    due = exit_plan(spec)[slots]
    gross_bp, stress_bp = np.zeros((2, len(rows)))
    exit_exact = np.ones(len(rows), dtype=bool)
    for root, weight, leg, marks_px in zip(
        inputs.structure.roots, inputs.structure.weights, inputs.legs, inputs.marks_px, strict=True
    ):
        entry_px = leg.open_px[rows, entry]
        exit_open_px = leg.open_px[rows, due]
        exit_px = deadline_price(exit_open_px, marks_px[rows, due])
        exit_exact &= np.isfinite(exit_open_px)
        gross_bp += weight * long_bp(exit_px, entry_px, DURATION[root])
        stress_bp += (
            abs(weight)
            * (leg.tick_points[rows] + FEE_USD / POINT_USD[root])
            * (10_000 / (entry_px * DURATION[root]))
        )
    return Trades(
        rows,
        slots,
        signal.z[rows, slots],
        gross_bp,
        stress_bp,
        signal.fresh[rows, slots] & exit_exact & np.isfinite(gross_bp),
        exit_exact,
        threshold_clocks,
        missing,
    )


@dataclass(frozen=True, slots=True)
class Pnl:
    """Daily and trade outcomes in yield bp per base DV01, with explicit unpriced dates."""

    daily_bp: dict[str, Float]
    trade_bp: dict[str, Float]
    executed_rows: Int
    executed_slots: Int
    scored: Mask
    exit_exact: Mask
    fully_exact: Mask
    unpriced_days: Mask


def charges_bp(structure: Structure, models: dict[str, desk_cost.DeskCost]) -> float:
    """Apply the desk method twice per leg at its actual fixed order DV01."""
    cost_bp = 0.0
    for root, weight in zip(structure.roots, structure.weights, strict=True):
        model = models[root]
        order_k = DECISION_DV01_USD * abs(weight) / 1_000
        check(
            model.dv01_min_k <= order_k <= model.dv01_max_k,
            f"{root} decision order is outside the fitted desk-cost domain",
        )
        cost_bp += abs(weight) * model.round_trip_bp(order_k)
    return cost_bp


def pnl_for(
    inputs: Inputs,
    sample: Sample,
    trades: Trades,
    models: dict[str, desk_cost.DeskCost],
    *,
    exact_only: bool = False,
) -> Pnl:
    """Fade at fixed DV01 and aggregate each cost basis to a full-day series."""
    total_bp = -np.sign(trades.z) * trades.positive_side_bp
    labels = {
        "gross": 0.0,
        "desk": charges_bp(inputs.structure, models),
        "stress": trades.stress_charge_bp,
    }
    available = np.isfinite(total_bp) & np.isfinite(trades.stress_charge_bp)
    scored = available & trades.exact if exact_only else available
    unpriced_days = np.zeros(len(sample.days), dtype=bool)
    unpriced_days[trades.rows[~available]] = True
    trade_bp = {
        label: np.where(scored, total_bp - cost_bp, np.nan) for label, cost_bp in labels.items()
    }
    daily_bp = {
        label: np.bincount(
            trades.rows[scored], weights=amount_bp[scored], minlength=len(sample.days)
        ).astype(float, copy=False)
        for label, amount_bp in trade_bp.items()
    }
    return Pnl(
        daily_bp,
        trade_bp,
        trades.rows,
        trades.slots,
        scored,
        trades.exit_exact,
        trades.exact,
        unpriced_days,
    )


def hac_se(values: Float) -> tuple[float, int]:
    """Bartlett long-run standard error of a daily mean, including flat session rows."""
    n = len(values)
    if n < 10:
        return math.nan, 0
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    centred = values - values.mean()
    variance = float(centred @ centred) / n
    for offset in range(1, lag + 1):
        gamma = float(centred[offset:] @ centred[:-offset]) / n
        variance += 2 * (1 - offset / (lag + 1)) * gamma
    return (math.sqrt(variance / n) if variance > 0 else math.nan), lag


def inference(mean: float, errors: Float) -> Json:
    """Newey-West t, Student-t reference probabilities and 95% interval for a mean/contrast."""
    se, lag = hac_se(errors)
    t_value = mean / se
    df = len(errors) - 1
    margin = float(stats.t.ppf(0.975, df)) * se
    return {
        "nw_t": t_value,
        "nw_lag": lag,
        "p_greater": float(stats.t.sf(t_value, df)),
        "p_two_sided": float(2 * stats.t.sf(abs(t_value), df)),
        "ci95_bp_per_day": [mean - margin, mean + margin],
    }


def moments(daily_bp: Float, sd_bp: float) -> tuple[float, float]:
    """Bias-corrected skewness and Pearson kurtosis for the daily Sharpe calculation."""
    n = len(daily_bp)
    if n < 4 or not sd_bp > 0:
        return math.nan, math.nan
    z = (daily_bp - daily_bp.mean()) / (sd_bp * math.sqrt((n - 1) / n))
    z2 = np.square(z)
    g1 = float((z2 * z).mean())
    g2 = float(np.square(z2).mean()) - 3
    return (
        g1 * math.sqrt(n * (n - 1)) / (n - 2),
        3 + (n - 1) * ((n + 1) * g2 + 6) / ((n - 2) * (n - 3)),
    )


def concentration(daily_bp: Float, days: pd.DatetimeIndex, size_usd: float) -> Json:
    """Show tail dependence with winsorization, deletion, and a positive-P&L denominator."""
    if not len(daily_bp):
        return {}
    best = int(daily_bp.argmax())
    worst = int(daily_bp.argmin())
    low_bp, high_bp = np.quantile(daily_bp, [0.05, 0.95])
    positive_bp = daily_bp[daily_bp > 0]
    n_top = min(5, len(positive_bp))
    top_bp = np.partition(positive_bp, len(positive_bp) - n_top)[-n_top:] if n_top else positive_bp
    cum_bp = np.r_[0, np.cumsum(daily_bp)]
    return {
        "median_bp_per_day": float(np.median(daily_bp)),
        "median_usd_per_day": float(np.median(daily_bp)) * size_usd,
        "winsorized_5pct_usd_per_day": float(np.clip(daily_bp, low_bp, high_bp).mean()) * size_usd,
        "best_day": str(days[best].date()),
        "best_day_usd": float(daily_bp[best]) * size_usd,
        "worst_day": str(days[worst].date()),
        "worst_day_usd": float(daily_bp[worst]) * size_usd,
        "top_five_share_of_positive_day_pnl": float(top_bp.sum() / positive_bp.sum())
        if n_top
        else None,
        "mean_usd_per_day_without_top_five_positive_days": (
            float((daily_bp.sum() - top_bp.sum()) / (len(daily_bp) - n_top)) * size_usd
            if len(daily_bp) > n_top
            else None
        ),
        "max_drawdown_usd": float((cum_bp - np.maximum.accumulate(cum_bp)).min()) * size_usd,
    }


def metrics(daily_bp: Float, trade_bp: Float, size_usd: float) -> Json:
    """Measure P&L in base yield bp and dollars and annualize the daily Sharpe by sqrt(252)."""
    avg_bp = float(daily_bp.mean()) if len(daily_bp) else math.nan
    per_trade_bp = float(trade_bp.mean()) if len(trade_bp) else math.nan
    sd_bp = float(daily_bp.std(ddof=1)) if len(daily_bp) > 1 else math.nan
    return {
        "mean_bp_per_trade": per_trade_bp,
        "mean_usd_per_trade": per_trade_bp * size_usd,
        "mean_bp_per_day": avg_bp,
        "mean_usd_per_day": avg_bp * size_usd,
        "annual_sharpe": math.sqrt(YEAR_DAYS) * avg_bp / sd_bp if sd_bp > 0 else math.nan,
        "trade_hit_rate": float((trade_bp > 0).mean()) if len(trade_bp) else math.nan,
        **inference(avg_bp, daily_bp),
    }


def summary(pnl: Pnl, dates: pd.DatetimeIndex, mask: Mask, *, detail: bool = False) -> Json:
    """Keep all admissible flat dates, and account separately for genuinely unpriced labels."""
    usable = mask & ~pnl.unpriced_days
    traded = pnl.scored & mask[pnl.executed_rows]
    n = int(usable.sum())
    n_trades = int(traded.sum())
    n_active = len(np.unique(pnl.executed_rows[traded]))
    result: Json = {
        "base_dv01_usd": DECISION_DV01_USD,
        "calendar_days": int(mask.sum()),
        "days": n,
        "trades": n_trades,
        "entry_days": n_active,
        "days_without_entries": n - n_active,
        "trades_per_day": n_trades / n if n else math.nan,
        "unpriced_days": int((mask & pnl.unpriced_days).sum()),
        "scheduled_entries": int(mask[pnl.executed_rows].sum()),
        "scored_trades_requiring_exit_fallback": int((traded & ~pnl.exit_exact).sum()),
        "scored_fully_exact_trades": int((traded & pnl.fully_exact).sum()),
    }
    for label, by_day in pnl.daily_bp.items():
        daily_bp = by_day[usable]
        measured = metrics(daily_bp, pnl.trade_bp[label][traded], DECISION_DV01_USD)
        if label == "desk":
            skew, kurtosis = moments(daily_bp, float(daily_bp.std(ddof=1)) if n > 1 else math.nan)
            measured.update(sample_skew=skew, pearson_kurtosis=kurtosis)
        if detail:
            measured["concentration"] = concentration(daily_bp, dates[usable], DECISION_DV01_USD)
        result[label] = measured
    return result


def by_year(pnl: Pnl, sample: Sample, window: str) -> Json:
    """Summarize each calendar year without merging development and validation observations."""
    mask = sample.masks[window]
    return {
        str(year): summary(pnl, sample.days, mask & (sample.days.year == year), detail=True)
        for year in sample.days[mask].year.unique()
    }


def exits_after_settlement(pnl: Pnl, spec: Spec) -> int:
    """Count priced intraday trades whose target exit is strictly later than 15:00 ET."""
    return int((pnl.scored & (exit_plan(spec)[pnl.executed_slots] > SETTLE)).sum())


def signal_for(inputs: Inputs, sample: Sample, spec: Spec) -> Signal:
    """Return the registered or diagnostic predictor with the selected earlier-day scale."""
    signal = build_signal(inputs, sample.events.scheduled_fomc, spec)
    return placebo_signal(signal) if spec.source == "placebo" else signal


def full_results(
    spec: Spec,
    sample: Sample,
    markets: dict[str, Market],
    models: dict[str, desk_cost.DeskCost],
    *,
    windows: tuple[str, ...] = ("development", "validation"),
) -> tuple[Json, dict[str, Pnl]]:
    """Price a locked rule and its fixed-schedule, exact-mark diagnostic by window."""
    inputs = prepare(STRUCTURE_MAP[spec.structure], markets)
    signal = signal_for(inputs, sample, spec)
    reports, baseline = {}, {}
    for window in windows:
        trades = price_trades(inputs, sample, signal, spec, window)
        primary = pnl_for(inputs, sample, trades, models)
        exact_only = pnl_for(inputs, sample, trades, models, exact_only=True)
        reports[window] = {
            **summary(primary, sample.days, sample.masks[window], detail=True),
            "signal_threshold_clocks": trades.signal_threshold_clocks,
            "threshold_clocks_missing_entry_open": trades.threshold_clocks_missing_entry,
            "intraday_trades_exiting_after_1500": exits_after_settlement(primary, spec),
            "exact_minute_fixed_schedule": summary(
                exact_only, sample.days, sample.masks[window], detail=True
            ),
            "by_year": by_year(primary, sample, window),
        }
        baseline[window] = primary
    return reports, baseline


def contrast(daily_bp: Float, flag: Mask, size_usd: float) -> Json:
    """Estimate a true-minus-false daily contrast by OLS with Bartlett HAC residual scores."""
    n_true, n_false = int(flag.sum()), int((~flag).sum())
    if not (n_true and n_false):
        return {"mean_bp_per_day": math.nan, "mean_usd_per_day": math.nan, "p_two_sided": math.nan}
    mean_true_bp, mean_false_bp = float(daily_bp[flag].mean()), float(daily_bp[~flag].mean())
    diff_bp = mean_true_bp - mean_false_bp
    share = n_true / len(flag)
    score = np.where(
        flag, (daily_bp - mean_true_bp) / share, -(daily_bp - mean_false_bp) / (1 - share)
    )
    return {
        "mean_bp_per_day": diff_bp,
        "mean_usd_per_day": size_usd * diff_bp,
        **inference(diff_bp, score),
    }


def volatility_condition(sample: Sample, markets: dict[str, Market]) -> tuple[Mask, Mask]:
    """Compare prior 20-day realized H1 volatility with its expanding, prior-only median."""
    inputs = prepare(REGISTERED[0], markets)
    clocks = np.arange(DECISIONS[0], SETTLE + 1)
    changes_bp, _ = structure_move(inputs, clocks[:-1], clocks[1:])
    ss_bp2 = np.where(
        np.isfinite(changes_bp).all(axis=1), np.square(changes_bp).sum(axis=1), np.nan
    )
    vol_bp = np.sqrt(pd.Series(ss_bp2).shift(1).rolling(20, min_periods=10).mean())
    median_bp = vol_bp.shift(1).expanding(min_periods=10).median()
    known = (vol_bp.notna() & median_bp.notna()).to_numpy(dtype=bool)
    return vol_bp.gt(median_bp).to_numpy(dtype=bool), known


def conditioners(
    sample: Sample, baseline: dict[str, Pnl], markets: dict[str, Market]
) -> list[Json]:
    """Compute the five registered contrasts, with development as the testing window."""
    events = sample.events
    known = np.ones(len(sample.days), dtype=bool)
    flags = {
        "nominal_2y_or_10y_auction": (events.auction[2] | events.auction[10], known),
        "calendar_0830_release": (events.release_0830, known),
        "realised_fomc_event": (events.realised_fomc, known),
        "last_trading_day_of_month": (events.last_of_month, known),
        "high_prior_20d_realised_volatility": volatility_condition(sample, markets),
    }
    records = []
    for key, (flag, observed) in flags.items():
        reports: dict[str, Json] = {}
        for window, pnl in baseline.items():
            mask = sample.masks[window]
            eligible = mask & observed & ~pnl.unpriced_days
            estimates = {
                label: contrast(daily_bp[eligible], flag[eligible], DECISION_DV01_USD)
                for label, daily_bp in pnl.daily_bp.items()
            }
            reports[window] = {
                "unknown_flag_days": int((mask & ~observed).sum()),
                "true": summary(pnl, sample.days, eligible & flag, detail=True),
                "false": summary(pnl, sample.days, eligible & ~flag, detail=True),
                "true_minus_false": estimates,
            }
        records.append(
            {
                "id": key,
                "test": "two-sided",
                "scope": "registered_conditioner",
                "windows": reports,
                "raw_p": reports["development"]["true_minus_false"]["desk"]["p_two_sided"],
            }
        )
    return records


def paired_control(sample: Sample, main: dict[str, Pnl], control: dict[str, Pnl]) -> Json:
    """Matched session-day H1-minus-placebo inference, with full flat-day denominators."""
    reports: dict[str, Json] = {}
    for window, mask in sample.masks.items():
        keep = mask & ~main[window].unpriced_days & ~control[window].unpriced_days
        reports[window] = {}
        for label in ("gross", "desk", "stress"):
            diff_bp = (main[window].daily_bp[label] - control[window].daily_bp[label])[keep]
            mean_bp = float(diff_bp.mean())
            reports[window][label] = {
                "mean_bp_per_day": mean_bp,
                "mean_usd_per_day": mean_bp * DECISION_DV01_USD,
                **inference(mean_bp, diff_bp),
            }
    return reports


def delay_overlap(main: dict[str, Pnl], delayed: dict[str, Pnl]) -> Json:
    """Count scored dates and decision clocks common to the two entry schedules."""
    result = {}
    for window, base in main.items():
        late = delayed[window]
        base_dates = base.executed_rows[base.scored]
        late_dates = late.executed_rows[late.scored]
        base_keys = base_dates * len(DECISIONS) + base.executed_slots[base.scored]
        late_keys = late_dates * len(DECISIONS) + late.executed_slots[late.scored]
        result[window] = {
            "same_trading_dates": len(np.intersect1d(base_dates, late_dates)),
            "same_decision_clock_trades": len(np.intersect1d(base_keys, late_keys)),
        }
    return result


def holm(records: list[Json], field: str) -> None:
    """Apply step-down Holm to the declared family, retaining empty tests with p=1."""
    raw = np.array([item["raw_p"] for item in records])
    p_values = np.where(np.isfinite(raw), raw, 1.0)
    ranks = np.argsort(p_values, kind="stable")
    corrected = np.minimum(1, np.maximum.accumulate(p_values[ranks] * np.arange(len(raw), 0, -1)))
    for index, probability in zip(ranks, corrected, strict=True):
        records[index][field] = float(probability)


def dsr_reference(sharpes_annual: list[float], n_tests: int) -> Json:
    """Construct Bailey and López de Prado's expected maximum from trial-level daily Sharpes."""
    annual = np.array(sharpes_annual)
    daily = annual[np.isfinite(annual)] / math.sqrt(YEAR_DAYS)
    variance = float(daily.var(ddof=1))
    expected = math.sqrt(variance) * (
        (1 - np.euler_gamma) * stats.norm.isf(1 / n_tests)
        + np.euler_gamma * stats.norm.isf(1 / (n_tests * math.e))
    )
    return {
        "n_trials": n_tests,
        "n_finite_trial_sharpes": len(daily),
        "cross_sectional_daily_sharpe_variance": variance,
        "expected_null_max_daily_sharpe": float(expected),
    }


def dsr(development: Json, reference: Json) -> float:
    """Compute the deflated daily Sharpe probability using per-strategy nonnormal moments."""
    desk = development["desk"]
    sr = desk["annual_sharpe"] / math.sqrt(YEAR_DAYS)
    n = development["days"]
    variance = 1 - desk["sample_skew"] * sr + (desk["pearson_kurtosis"] - 1) * sr**2 / 4
    if n < 4 or not variance > 0:
        return math.nan
    z = (sr - reference["expected_null_max_daily_sharpe"]) * math.sqrt(n - 1) / math.sqrt(variance)
    return float(stats.norm.cdf(z))


def spec_json(spec: Spec) -> Json:
    """Serialize a decision rule and its structural weights without execution-cost inputs."""
    structure = STRUCTURE_MAP[spec.structure]
    return {
        "rule_id": spec.key,
        **asdict(spec),
        "direction": "fade",
        "legs": [
            {
                "root": root,
                "long_structure_weight": weight,
                "order_dv01_usd": DECISION_DV01_USD * abs(weight),
            }
            for root, weight in zip(structure.roots, structure.weights, strict=True)
        ],
    }


def record(spec: Spec, scope: str, developed: Json) -> Json:
    """Create a one-sided development strategy test."""
    return {
        "id": spec.key,
        "scope": scope,
        "specification": spec_json(spec),
        "development": developed,
        "test": "one-sided",
        "raw_p": developed["desk"]["p_greater"],
    }


def test_boundaries() -> None:
    """Use synthetic examples for minute boundaries, nonoverlap and prior-day normalization."""
    close_px = np.array([[100.0, np.nan, 101.0, 110.0], [np.nan, 205.0, 207.0, 209.0]])
    np.testing.assert_allclose(
        close_marks(close_px), [[np.nan, 100, 100, 101, 110], [np.nan, np.nan, 205, 207, 209]]
    )
    # At the third bar's opening clock, its close of 101 is still unknown.
    before_px = close_marks(close_px)[[0, 0], [2, 2]]
    np.testing.assert_array_equal(
        deadline_price(np.array([102.0, np.nan]), before_px), [102.0, 100.0]
    )
    candidates = np.array([[1, 1, 1, 1, 1], [0, 1, 0, 1, 1]], dtype=bool)
    seen_days, seen_slots = greedy_same_day(candidates, np.arange(2, 7))
    np.testing.assert_array_equal(seen_days, [0, 0, 0, 1, 1])
    np.testing.assert_array_equal(seen_slots, [0, 2, 4, 1, 3])
    synthetic_bp = np.arange(90, dtype=float).reshape(30, 3)
    eligible = np.ones(synthetic_bp.shape, dtype=bool)
    eligible[3, 1] = False
    z = standardize(synthetic_bp, eligible)
    check(np.isnan(z[:10]).all(), "Insufficient z-score warm-up")
    np.testing.assert_allclose(
        z[10], synthetic_bp[10] / synthetic_bp[:10][eligible[:10]].std(ddof=1)
    )
    np.testing.assert_allclose(z[29], synthetic_bp[29] / synthetic_bp[9:29].std(ddof=1))
    check(
        pd.Timestamp("2021-06-21").replace(day=1) - NOTICE_DAY == pd.Timestamp("2021-05-28"),
        "First notice guard skipped Memorial Day incorrectly",
    )
    check(
        pd.Timestamp("2018-04-30").replace(day=1) - NOTICE_DAY == pd.Timestamp("2018-03-29"),
        "First notice guard skipped Good Friday incorrectly",
    )
    np.testing.assert_array_equal(
        partial_retracement(
            np.array([4.0, -4.0, 4.0, -4.0, 4.0, 4.0, 4.0]),
            np.array([2.0, -2.0, -0.2, 0.2, 5.0, 4.0, 0.0]),
        ),
        [True, True, False, False, False, False, False],
    )
    test_entry_delay()


def test_entry_delay() -> None:
    """Exercise joint open pricing, the C1 boundary, and the unchanged exit deadline."""
    days = pd.DatetimeIndex(["2020-01-29", "2020-01-30"])
    all_days = np.ones(len(days), dtype=bool)
    scheduled = np.array([True, False])
    no_event = ~all_days
    sample = Sample(
        days, {"development": all_days}, Events(scheduled, scheduled, no_event, {}, no_event)
    )
    clock = 418  # 13:58 ET. Its delayed fill would fall inside the scheduled FOMC block.
    due = clock + 60
    open_px = np.full((len(days), MARKET_MINUTES), 100.0)
    close_px = open_px.copy()
    zn_px = open_px.copy()
    zn_px[:, clock + 1] = 101.0
    zn_px[:, due] = 102.0
    zn_px[:, due + 1] = 103.0
    ticks = np.ones(len(days))
    inputs = prepare(
        STRUCTURE_MAP["2s10s"],
        {"ZT": Market(open_px, close_px, ticks), "ZN": Market(zn_px, close_px, ticks)},
    )
    z = np.zeros((len(days), len(DECISIONS)))
    z[:, DECISIONS.searchsorted(clock)] = 3.0
    signal = Signal(z, np.ones_like(z, dtype=bool))
    base = price_trades(inputs, sample, signal, H1, "development")
    delayed = price_trades(inputs, sample, signal, replace(H1, delay_min=1), "development")
    np.testing.assert_array_equal(base.rows, [0, 1])
    np.testing.assert_array_equal(delayed.rows, [1])
    np.testing.assert_allclose(base.positive_side_bp, (102 / 100 - 1) * 10_000 / DURATION["ZN"])
    np.testing.assert_allclose(delayed.positive_side_bp, (102 / 101 - 1) * 10_000 / DURATION["ZN"])
    zn_px[1, clock + 1] = np.nan
    no_joint_open = price_trades(inputs, sample, signal, replace(H1, delay_min=1), "development")
    check(len(no_joint_open.rows) == 0, "Incomplete structure open admitted")


def verify_causality(
    spec: Spec, sample: Sample, markets: dict[str, Market], *, full_tape: bool
) -> Json:
    """Test corruption and truncation at bar ends, including the bar starting at decision t."""
    begin = int(sample.days.searchsorted(pd.Timestamp("2017-07-03")))
    chunk = slice(begin, begin + 38)
    days = sample.days[chunk]
    onset = (days.tz_localize(NY) + pd.Timedelta(hours=7)).tz_convert("UTC").as_unit("ns")
    minute_ns = int(pd.Timedelta(minutes=1).value)
    bar_ends = pd.to_datetime(
        (onset.asi8[:, None] + minute_ns * np.arange(1, MARKET_MINUTES + 1)).ravel(), utc=True
    )
    structure = STRUCTURE_MAP[spec.structure]
    block = sample.events.scheduled_fomc[chunk]
    clock_gate = trading_gate(sample, structure, spec)[chunk]
    shape = (len(days), MARKET_MINUTES)
    initial = pd.DataFrame(
        {
            f"{root}_{label}": matrix[chunk].ravel()
            for root in structure.roots
            for label, matrix in (
                ("open", markets[root].open_px),
                ("close", markets[root].close_px),
            )
        },
        index=bar_ends,
    )

    def decision(tape: pd.DataFrame) -> pd.DataFrame:
        complete = tape.reindex(bar_ends)
        leg_inputs = {
            root: Market(
                complete[f"{root}_open"].to_numpy(dtype=float).reshape(shape),
                complete[f"{root}_close"].to_numpy(dtype=float).reshape(shape),
                markets[root].tick_points[chunk],
            )
            for root in structure.roots
        }
        signal = build_signal(prepare(structure, leg_inputs), block, spec)
        z = placebo_signal(signal).z if spec.source == "placebo" else signal.z
        selected = np.where(clock_gate & (np.abs(z) >= spec.trigger), -np.sign(z), 0.0)
        grid_z = np.full(shape, np.nan)
        grid_side = np.zeros(shape)
        grid_z[:, DECISIONS - 1], grid_side[:, DECISIONS - 1] = z, selected
        return pd.DataFrame(
            {"z": grid_z.ravel(), "desired_side": grid_side.ravel()}, index=bar_ends
        ).reindex(tape.index)

    assert_causal(decision, initial, cut_points=5, seed=SEED, atol=1e-12)
    baseline = decision(initial)
    active = np.flatnonzero(baseline["desired_side"].ne(0).to_numpy())
    if not len(active):
        active = np.flatnonzero(baseline["z"].notna().to_numpy())
    check(bool(len(active)), f"Causal fixture never exercised a finite value for {spec.key}")
    cut = int(active[len(active) // 2])
    result = {
        "passed": True,
        "assert_causal_cut_points": 5,
        "fixture_sessions": len(days),
        "representative_decision_utc": str(bar_ends[cut]),
    }
    if full_tape:
        local_row, end_index = divmod(cut, MARKET_MINUTES)
        result.update(verify_full_tape(spec, sample, markets, (begin + local_row, end_index + 1)))
    return result


def verify_full_tape(
    spec: Spec, sample: Sample, markets: dict[str, Market], cut: tuple[int, int]
) -> Json:
    """Change every available input bar from the decision's own minute through the extract end."""
    structure = STRUCTURE_MAP[spec.structure]
    row, clock = cut
    start = row * MARKET_MINUTES + clock  # Bar starting at the decision clock.
    altered = {}
    n_fields = 0
    random = np.random.default_rng(SEED)
    for root in structure.roots:
        leg = markets[root]
        modified = []
        for px in (leg.open_px, leg.close_px):
            changed_px = px.copy()
            future_px = changed_px.ravel()[start:]
            n_fields += int(np.isfinite(future_px).sum())
            future_px *= random.uniform(1.5, 4.0, size=future_px.shape)
            modified.append(changed_px)
        altered[root] = replace(leg, open_px=modified[0], close_px=modified[1])
    before = signal_for(prepare(structure, markets), sample, spec)
    after = signal_for(prepare(structure, altered), sample, spec)
    past = clock >= DECISIONS
    for left, right in ((before.z, after.z), (before.fresh, after.fresh)):
        np.testing.assert_array_equal(left[:row], right[:row])
        np.testing.assert_array_equal(left[row, past], right[row, past])
    return {
        "entry_clock_inclusive_corruption": True,
        "finite_price_fields_corrupted_from_decision_to_extract_end": n_fields,
    }


def attrition(pnls: dict[str, Pnl], sample: Sample, audit: Json) -> Json:
    """Repeat headline desk and stress summaries without flagged or MDP 2 settlement dates."""
    not_degraded = ~sample.days.isin(pd.DatetimeIndex(audit["admitted_degraded_sessions"]))
    return {
        window: {
            "without_vendor_degraded_dates": summary(
                pnl, sample.days, sample.masks[window] & not_degraded, detail=True
            ),
            "mdp3_only": summary(
                pnl, sample.days, sample.masks[window] & (sample.days >= MDP3_START), detail=True
            ),
        }
        for window, pnl in pnls.items()
    }


def criteria(reports: Json) -> Json:
    """Evaluate the ordered H1 gates; validation statistics remain descriptive after a kill."""
    dev, val = (reports[key]["desk"] for key in ("development", "validation"))
    pass_dev = dev["mean_bp_per_day"] > 0 and dev["nw_t"] >= 2
    pass_val = val["mean_bp_per_day"] > 0
    return {
        "verdict": "watch" if pass_dev and pass_val else "reject",
        "development": {
            "status": "pass" if pass_dev else "triggered",
            "requires_positive_daily_net_and_nw_t_at_least": 2.0,
            "mean_bp_per_day": dev["mean_bp_per_day"],
            "nw_t": dev["nw_t"],
        },
        "validation": {
            "status": ("pass" if pass_val else "triggered") if pass_dev else "not_reached",
            "would_satisfy_positive_daily_net": pass_val,
            "mean_bp_per_day": val["mean_bp_per_day"],
            "nw_t": val["nw_t"],
        },
        "holdout": {
            "status": "owner_only_not_in_extract" if pass_dev and pass_val else "not_reached",
            "read": False,
            "validated_nw_t_min": 1.5,
        },
    }


def safe_json(value: Any) -> Any:
    """Convert nonfinite estimates to standard JSON null and no other study inputs to strings."""
    if isinstance(value, dict):
        return {key: safe_json(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [safe_json(item) for item in value]
    if isinstance(value, np.generic):
        return safe_json(value.item())
    return None if isinstance(value, float) and not math.isfinite(value) else value


def write_json(results: Json) -> None:
    """Atomically publish the declaration, the development lock, or the finished results."""
    target = OUT / "results.json"
    stage = target.with_name(".results.json.tmp")
    stage.write_text(
        json.dumps(safe_json(results), indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    stage.replace(target)


def read_declaration() -> tuple[Json, list[tuple[str, Spec]]]:
    """Read the on-disk declaration before any study data or candidate P&L is loaded."""
    prior = json.loads((OUT / "results.json").read_text())
    followup = prior["round2_followup"]
    declaration = {
        "study": prior["study"],
        "windows": prior["windows"],
        "round2_followup": {
            key: followup[key] for key in ("n_variants", "variants_declared", "design_declared")
        },
    }
    grid = followup["variants_declared"]
    total = followup["n_variants"]
    check(0 < len(grid) == total <= 20, "The declaration must contain at most 20 variants")
    declared = []
    for row in grid:
        delay = row["delay_min"]
        check(
            row["structure"] in STRUCTURE_MAP
            and row["lookback_min"] == 180
            and row["confirmation_min"] in {0, 15}
            and row["trigger"] > 0
            and delay in {0, 1}
            and row["role"] == ("delay_check" if delay else "candidate"),
            "Invalid follow-up declaration",
        )
        declared.append(
            (
                row["id"],
                Spec(
                    row["structure"],
                    row["lookback_min"],
                    None,
                    row["trigger"],
                    quiet=True,
                    confirmation_min=row["confirmation_min"],
                    delay_min=delay,
                ),
            )
        )
    by_id = dict(declared)
    check(len(by_id) == len({spec for _, spec in declared}) == total, "Duplicate declaration")
    for name, spec in declared:
        counterpart = name.removesuffix("-D") if spec.delay_min else f"{name}-D"
        check(
            by_id.get(counterpart) == replace(spec, delay_min=1 - spec.delay_min),
            f"Missing predeclared delay pair for {name}",
        )
    return declaration, declared


def sweep_followup(
    declared: list[tuple[str, Spec]],
    sample: Sample,
    markets: dict[str, Market],
    models: dict[str, desk_cost.DeskCost],
) -> list[Json]:
    """Score all declared trials on development, including the ineligible delay checks."""
    by_id = {}
    for structure in dict.fromkeys(spec.structure for _, spec in declared):
        inputs = prepare(STRUCTURE_MAP[structure], markets)
        choices = [(name, spec) for name, spec in declared if spec.structure == structure]
        signals = {
            confirmation_min: signal_for(inputs, sample, spec)
            for confirmation_min, spec in {
                spec.confirmation_min: spec for _, spec in choices
            }.items()
        }
        for name, spec in choices:
            trades = price_trades(
                inputs, sample, signals[spec.confirmation_min], spec, "development"
            )
            pnl = pnl_for(inputs, sample, trades, models)
            developed = summary(pnl, sample.days, sample.masks["development"])
            trial = record(spec, "round2_followup", developed)
            trial["id"] = name
            by_id[name] = trial
    return [by_id[name] for name, _ in declared]


def select_followup(declared: list[tuple[str, Spec]], trials: list[Json]) -> str:
    """Rank on desk-net development NW t, then annual Sharpe, then ID."""
    by_id = dict(declared)
    eligible = []
    for row in trials:
        desk = row["development"]["desk"]
        if by_id[row["id"]].delay_min == 0 and math.isfinite(desk["nw_t"]):
            eligible.append((-desk["nw_t"], -desk["annual_sharpe"], row["id"]))
    check(bool(eligible), "No declared candidate has a finite development t-statistic")
    return min(eligible)[-1]


def followup_window(measured: Json) -> Json:
    """Map the locked rule to the requested per-window result schema."""
    desk, stress, gross = (measured[name] for name in ("desk", "stress", "gross"))
    return {
        "n_days": measured["days"],
        "n_trades": measured["trades"],
        "n_entry_days": measured["entry_days"],
        "trades_per_day": measured["trades_per_day"],
        "mean_net_per_trade_bp": desk["mean_bp_per_trade"],
        "daily_net_bp": desk["mean_bp_per_day"],
        "nw_t": desk["nw_t"],
        "sharpe_annual": desk["annual_sharpe"],
        "usd_per_day": desk["mean_usd_per_day"],
        "stress_daily_net_bp": stress["mean_bp_per_day"],
        "stress_usd_per_day": stress["mean_usd_per_day"],
        "stress_nw_t": stress["nw_t"],
        "stress_sharpe_annual": stress["annual_sharpe"],
        "stress_mean_net_per_trade_bp": stress["mean_bp_per_trade"],
        "net_ci95_daily_bp": desk["ci95_bp_per_day"],
        "desk_trade_hit_rate": desk["trade_hit_rate"],
        "stress_trade_hit_rate": stress["trade_hit_rate"],
        "gross_per_trade_bp": gross["mean_bp_per_trade"],
        "gross_daily_bp": gross["mean_bp_per_day"],
        "gross_nw_t": gross["nw_t"],
        "scored_trades_requiring_exit_fallback": measured["scored_trades_requiring_exit_fallback"],
        "unpriced_days": measured["unpriced_days"],
    }


def trial_params(row: Json) -> str:
    """Return a canonical rule ID or a stable named contrast."""
    return row.get("specification", {}).get("rule_id", row["id"])


def correct_trials(trials: list[Json], followup: list[Json], historical: list[Json]) -> Json:
    """Correct the declared follow-up and the full historical search plus new round."""
    rules_now = {trial_params(row) for row in trials}
    check(len(rules_now) == len(trials), "Duplicate Round 2 test")
    new_history = [row for row in historical if row["params"] not in rules_now]
    prior_tests = [{"raw_p": float(row["raw_p"] or "nan")} for row in new_history]
    holm([*prior_tests, *trials], "study_holm_p")
    holm(followup, "followup_holm_p")

    def sharpe(row: Json) -> float:
        return float(row["development"]["desk"]["annual_sharpe"])

    strategies = [row for row in trials if row["test"] == "one-sided"]
    prior_sharpes = [
        float(old["sharpe"] or "nan") for old in new_history if old["notes"] == "one-sided"
    ]
    study_ref = dsr_reference(
        [*prior_sharpes, *(sharpe(row) for row in strategies)], len(new_history) + len(trials)
    )
    followup_ref = dsr_reference([sharpe(row) for row in followup], len(followup))
    for row in strategies:
        row["study_dsr_probability"] = dsr(row["development"], study_ref)
    for row in followup:
        row["followup_dsr_probability"] = dsr(row["development"], followup_ref)
    return {
        "prior_tests": len(historical),
        "replaced_prior_tests": len(historical) - len(new_history),
        "n_new_or_reestimated_tests": len(trials),
        "n_strategy_tests": len(prior_sharpes) + len(strategies),
        "n_contrasts": study_ref["n_trials"] - len(prior_sharpes) - len(strategies),
        "study_dsr_reference": study_ref,
        "followup_dsr_reference": followup_ref,
        "counting": (
            "Historical rules reestimated in Round 2 count once; added rules count separately. "
            "The strategy Sharpe variance excludes contrasts. The study-wide count includes "
            "all tested hypotheses, including historical size trials and both delay checks. "
            "Stress, fixed-schedule exact marks and yearly breakdowns reuse locked strategies."
        ),
    }


def read_ledger() -> tuple[list[str], list[Json], list[Json]]:
    """Recover decision-size public rows and use restricted rows only for full-search inference."""
    with (OUT / "trials.csv").open(newline="") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        check(bool(fields), "Trial ledger has no columns")
        public = [row for row in reader if not row["version"].startswith("round2_")]
    archive = json.loads((OUT / "desk_view_private.json").read_text())
    check(fields == archive["round1_additional_trial_columns"], "Historical ledger format changed")
    private = [
        dict(zip(archive["round1_additional_trial_columns"], row, strict=True))
        for row in archive["round1_additional_trial_rows"]
    ]
    full = sorted([*public, *private], key=lambda row: row["params"])
    check(len(full) == len({row["params"] for row in full}) == 5_113, "Incomplete Round 1 history")
    return list(fields or ()), public, full


def write_ledger(fields: list[str], prior_public: list[Json], trials: list[Json]) -> None:
    """Keep the authorized decision-size history and append every new test, including failures."""
    target = OUT / "trials.csv"
    stage = target.with_name(".trials.csv.tmp")
    with stage.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(prior_public)
        for row in trials:
            developed = row.get("development", {})
            desk, stress = developed.get("desk", {}), developed.get("stress", {})
            contrast_desk = row.get("development_contrast", {})
            spec = row.get("specification", {})
            threshold = 2.5 if row["scope"] == "round2_followup" else 2.0
            passes = (
                desk.get("mean_bp_per_day", math.nan) > 0
                and desk.get("nw_t", math.nan) >= threshold
            )
            writer.writerow(
                safe_json(
                    {
                        "date": "2026-12-02",
                        "signal": "CRV-1b" if row["scope"] == "round2_followup" else "CRV-1",
                        "version": row["scope"],
                        "params": trial_params(row),
                        "target": spec.get("structure", "daily_contrast"),
                        "h": (spec["hold_min"] or "15:00") if spec else "",
                        "net_bp_per_trade": desk.get("mean_bp_per_trade"),
                        "sharpe": desk.get("annual_sharpe"),
                        "n_obs": developed.get("days"),
                        "gate_reached": "development",
                        "decision": ("development_pass" if passes else "development_fail")
                        if spec
                        else "contrast",
                        "notes": row["test"]
                        + (f" ({row['id']})" if row["scope"] == "round2_followup" else ""),
                        "trades": developed.get("trades"),
                        "net_usd_per_day": desk.get(
                            "mean_usd_per_day", contrast_desk.get("mean_usd_per_day")
                        ),
                        "nw_t": desk.get("nw_t", contrast_desk.get("nw_t")),
                        "stress_usd_per_day": stress.get("mean_usd_per_day"),
                        "stress_annual_sharpe": stress.get("annual_sharpe"),
                        "raw_p": row["raw_p"],
                        "holm_p": row.get("followup_holm_p"),
                        "study_holm_p": row["study_holm_p"],
                    }
                )
            )
    stage.replace(target)


def contrast_row(name: str, measured: Json) -> Json:
    """Create a two-sided paired-day hypothesis from the locked daily series."""
    return {
        "id": name,
        "scope": "round2_h1_contrast",
        "test": "two-sided",
        "raw_p": measured["p_two_sided"],
        "development_contrast": measured,
    }


def verdict_followup(winner: Spec, primary: Json) -> tuple[bool, str]:
    """Apply the two Amendment 2 conditions independently of the stress and multiplicity tests."""
    dev, val = (primary[window]["desk"] for window in ("development", "validation"))
    passed = dev["nw_t"] >= 2.5 and val["mean_bp_per_day"] > 0
    entry = " after a partial retracement" if winner.confirmation_min else ""
    mechanism = (
        f"The DV01-neutral {winner.structure} package fades a large relative-price move{entry}. "
        "The calendar filter targets temporary pressure on quieter days, and one round trip "
        "per session caps turnover."
    )
    assessment = (
        "The desk-cost gate supports a single owner-run holdout. Consider the stress and delay "
        "checks alongside that gate."
        if passed
        else (
            f"The rule misses Amendment 2 with development t {dev['nw_t']:.2f} and validation "
            f"net {val['mean_bp_per_day']:+.4f} bp/day. The validation annual Sharpe is "
            f"{val['annual_sharpe']:.2f}. After removing the five best validation days, the "
            f"desk mean is "
            f"{val['concentration']['mean_usd_per_day_without_top_five_positive_days']:+.0f} "
            "USD/day."
        )
    )
    return passed, f"{mechanism} {assessment}"


def run_study() -> None:
    """Declare before scoring, lock on development, validate the locked pair, then publish."""
    results, declared = read_declaration()
    followup = results["round2_followup"]
    followup["status"] = "declared_before_evaluation"
    write_json(results)

    test_boundaries()
    sample, markets, models, windows, audit = load_study()
    check(results["windows"] == windows, "The extract differs from the declared study windows")
    cells = sweep_followup(declared, sample, markets, models)
    winner_id = select_followup(declared, cells)
    rules = dict(declared)
    winner, delayed_winner = rules[winner_id], rules[f"{winner_id}-D"]
    followup.update(
        status="development_choice_locked",
        spec={
            **spec_json(winner),
            "id": winner_id,
            "delay_check_id": f"{winner_id}-D",
            **followup["design_declared"],
            "signal_mark": "Every leg has its exact completed bar close at each needed endpoint.",
            "structure_return": "Sum of fixed signed weights times long-price return in yield bp.",
            "entry_fill": "First eligible signal with joint opens at the entry clock.",
            "exit_fill": "Deadline open per leg, else its last close strictly before the deadline.",
            "positions_per_session": 1,
        },
        development_trials=cells,
    )
    write_json(results)

    selected, selected_pnl = full_results(winner, sample, markets, models)
    selected_delay, selected_delay_pnl = full_results(delayed_winner, sample, markets, models)
    cell_by_id = {row["id"]: row for row in cells}
    for name, reports in ((winner_id, selected), (f"{winner_id}-D", selected_delay)):
        locked = cell_by_id[name]["development"]["desk"]["nw_t"]
        np.testing.assert_equal(reports["development"]["desk"]["nw_t"], locked)

    h1, h1_pnl = full_results(H1, sample, markets, models)
    h1_delay_spec = replace(H1, delay_min=1)
    h1_delay, h1_delay_pnl = full_results(h1_delay_spec, sample, markets, models)
    donor_spec = replace(H1, source="placebo")
    donor, donor_pnl = full_results(donor_spec, sample, markets, models)
    donor_delay_spec = replace(donor_spec, delay_min=1)
    donor_delay, donor_delay_pnl = full_results(donor_delay_spec, sample, markets, models)
    matched = paired_control(sample, h1_pnl, donor_pnl)
    matched_delay = paired_control(sample, h1_delay_pnl, donor_delay_pnl)
    matches = [
        contrast_row("H1-minus-donor-paired", matched["development"]["desk"]),
        contrast_row("H1-delay-minus-donor-delay-paired", matched_delay["development"]["desk"]),
    ]
    condition_rows = conditioners(sample, h1_pnl, markets)
    for row in condition_rows:
        row["scope"] = "round2_h1_conditioner"
        row["development_contrast"] = row["windows"]["development"]["true_minus_false"]["desk"]
    h1_trial, h1_delay_trial, donor_trial, donor_delay_trial = [
        record(spec, scope, measured["development"])
        for scope, spec, measured in (
            ("round2_h1", H1, h1),
            ("round2_h1_delay", h1_delay_spec, h1_delay),
            ("round2_h1_placebo", donor_spec, donor),
            ("round2_h1_placebo_delay", donor_delay_spec, donor_delay),
        )
    ]
    all_trials = [
        *cells,
        h1_trial,
        h1_delay_trial,
        donor_trial,
        donor_delay_trial,
        *matches,
        *condition_rows,
    ]
    fields, prior_public, prior_all = read_ledger()
    corrections = correct_trials(all_trials, cells, prior_all)
    passed, rationale = verdict_followup(winner, selected)
    followup.update(
        status="complete",
        **{window: followup_window(reports) for window, reports in selected.items()},
        one_minute_later_entry={
            window: followup_window(reports) for window, reports in selected_delay.items()
        },
        delay_overlap=delay_overlap(selected_pnl, selected_delay_pnl),
        concentration={
            window: {cost: reports[cost]["concentration"] for cost in ("desk", "stress")}
            for window, reports in selected.items()
        },
        by_year={window: reports["by_year"] for window, reports in selected.items()},
        passes_gate=passed,
        gate={
            "development_nw_t_min": 2.5,
            "development_nw_t_passes": selected["development"]["desk"]["nw_t"] >= 2.5,
            "validation_daily_net_positive": selected["validation"]["desk"]["mean_bp_per_day"] > 0,
            "holdout_read": False,
        },
        why_a_desk_would_trade_it=rationale,
    )
    fixture_specs = {(s.structure, s.confirmation_min): s for _, s in reversed(declared)}
    fixture_specs[(winner.structure, winner.confirmation_min)] = winner
    audit["synthetic_boundary_checks_passed"] = True
    audit["future_bar_corruption"] = {
        spec.key: verify_causality(spec, sample, markets, full_tape=spec in (H1, winner))
        for spec in (H1, donor_spec, *fixture_specs.values())
    }
    results.update(
        study="CRV-1",
        execution={
            "timezone": NY,
            "h1_decision_clocks_inclusive": ["08:35", "14:55"],
            "scheduled_fomc_block_inclusive": ["13:59", "14:30"],
            "fomc_block_applied_to": ["decision", "entry", "signal_scaling_decision_clocks"],
            "entry": "Open of the bar starting when the decision bar ends; require all legs.",
            "delay_check": "Keep the exit deadline and require joint opens one minute later.",
            "exit": "Open of the deadline minute, else the last close strictly before that minute.",
            "h1_fixed_holds_can_exit_after_1500": True,
            "nw_bandwidth": "floor(4 * (n / 100) ** (2 / 9))",
            "annualization_days": YEAR_DAYS,
        },
        data_audit=audit,
        h1={
            "specification": spec_json(H1),
            "windows": h1,
            "one_minute_later_entry": h1_delay,
            "delay_overlap": delay_overlap(h1_pnl, h1_delay_pnl),
            "development_test": h1_trial,
            "delay_development_test": h1_delay_trial,
            "data_robustness": attrition(h1_pnl, sample, audit),
        },
        placebo={
            "seed": SEED,
            "donor_lags_inclusive": [1, 20],
            "windows": donor,
            "one_minute_later_entry": donor_delay,
            "development_test": donor_trial,
            "delay_development_test": donor_delay_trial,
            "h1_minus_placebo_paired": matched,
            "delayed_h1_minus_delayed_placebo_paired": matched_delay,
            "contrast_tests": matches,
        },
        conditioners=condition_rows,
        kill_criteria=criteria(h1),
        multiplicity=corrections,
    )
    write_ledger(fields, prior_public, all_trials)
    write_json(results)


if __name__ == "__main__":
    run_study()
