#!/usr/bin/env python3
"""Reproduce CRV-1 from its development and validation extract."""

from __future__ import annotations

import csv
import json
import math
import tomllib
from collections import Counter
from dataclasses import asdict, dataclass, replace
from itertools import pairwise, product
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
HOLIDAYS = AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
NOTICE_DAY = pd.offsets.CustomBusinessDay(calendar=HOLIDAYS)
DAY_KEY = ["session_date", "instrument_id", "symbol"]
MARKET_MINUTES = 540
SETTLE = 480  # 15:00 ET relative to the panel start at 07:00.
DECISIONS = np.arange(95, 476)
FOMC_BLOCK = (DECISIONS >= 419) & (DECISIONS <= 450)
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
    regression: bool = False


REGISTERED = (
    Structure("2s10s", ("ZT", "ZN"), (-1, 1)),
    Structure("2s5s", ("ZT", "ZF"), (-1, 1)),
    Structure("5s10s", ("ZF", "ZN"), (-1, 1)),
    Structure("10s30s", ("ZN", "ZB"), (-1, 1)),
    Structure("5s30s", ("ZF", "UB"), (-1, 1)),
    Structure("2s5s10s", ("ZT", "ZF", "ZN"), (-1, 2, -1)),
    Structure("5s10s30s", ("ZF", "ZN", "ZB"), (-1, 2, -1)),
)
STRUCTURES = (
    *REGISTERED,
    Structure("ZT-TN", ("ZT", "TN"), (-1, 1)),
    Structure("ZF-TN", ("ZF", "TN"), (-1, 1)),
    Structure("ZN-TN", ("ZN", "TN"), (-1, 1)),
    Structure("ZN-UB", ("ZN", "UB"), (-1, 1)),
    Structure("TN-UB", ("TN", "UB"), (-1, 1)),
    Structure("ZB-UB", ("ZB", "UB"), (-1, 1)),
    Structure("ZT-ZF-TN", ("ZT", "ZF", "TN"), (-1, 2, -1)),
    Structure("ZF-TN-UB", ("ZF", "TN", "UB"), (-1, 2, -1)),
    Structure("ZT-ZF-ZN-regression", ("ZT", "ZF", "ZN"), (-1, 2, -1), regression=True),
    Structure("ZF-TN-UB-regression", ("ZF", "TN", "UB"), (-1, 2, -1), regression=True),
)
STRUCTURE_MAP = {s.key: s for s in STRUCTURES}
AUCTION_TERM = dict(zip(ROOTS, (2, 5, 10, 10, 30, 30), strict=True))


@dataclass(frozen=True, slots=True)
class Spec:
    """A causal decision rule and its dated trading and sizing instructions."""

    structure: str
    signal: str
    hold: str
    trigger: float
    direction: str = "fade"
    size_k: float = 3.0
    timing: str = "all"
    sizing: str = "fixed"
    normalization: str = "pooled"
    delay_min: int = 0
    source: str = "current"

    @property
    def key(self) -> str:
        """Stable identifier for distinct evaluated rules."""
        base = f"{self.structure}/{self.signal}/{self.hold}/z{self.trigger:g}/{self.direction}"
        return (
            f"{base}/{self.size_k:g}k/{self.timing}/{self.sizing}/"
            f"{self.normalization}/delay{self.delay_min}/{self.source}"
        )


H1 = Spec("2s10s", "move60", "60m", 2.0)
WIDE_SIGNALS = (
    "move30",
    "move60",
    "move120",
    "move240",
    "level120",
    "day",
    "hour_against_day",
    "hour_with_day",
)
WIDE_HOLDS = ("30m", "60m", "120m", "settlement", "next_settlement")
WIDE_TRIGGERS = (2.0, 3.0)
WIDE_SIZES_K = (1.0, 3.0)
REFINE_TIMING = (
    "all",
    "morning",
    "midday",
    "afternoon",
    "late",
    "quiet",
    "quiet_late",
    "after_auction",
    "release_morning",
)
REFINE_TRIGGERS = (1.5, 2.0, 2.5, 3.0, 3.5)
REFINE_SIZES_K = (1.0, 2.0, 3.0)
REFINE_SIZING = ("fixed", "strength")
REFINE_PARENTS = 8
MIN_TRADES = 100
MIN_ACTIVE_DAYS = 60


@dataclass(frozen=True, slots=True)
class Terms:
    """Dated outright definition and delivery guard, tick in quoted price points."""

    first: pd.Timestamp
    last: pd.Timestamp
    notice: pd.Timestamp
    tick_points: float


@dataclass(frozen=True, slots=True)
class Market:
    """Selected outright bar arrays and tomorrow's mark of the same dated contract."""

    open_px: Float
    close_px: Float
    tick_points: Float
    notice: npt.NDArray[np.datetime64]
    next_settle_px: Float
    next_open_exact: Mask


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
    """Trading dates, last admissible entry dates and the announced overnight schedule proxy."""

    days: pd.DatetimeIndex
    masks: dict[str, Mask]
    next_dates: pd.DatetimeIndex
    next_rows: Int
    overnight_calendar: Mask
    overnight_within_window: dict[str, Mask]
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
    tomorrow = days + pd.Timedelta(days=1)
    fixed_early = ((tomorrow.month == 7) & (tomorrow.day == 3)) | (
        (tomorrow.month == 12) & (tomorrow.day == 24)
    )
    after_thanksgiving = (tomorrow.month == 11) & (tomorrow.day >= 23) & (tomorrow.day <= 29)
    early = fixed_early | (after_thanksgiving & (tomorrow.day_of_week == 4))
    overnight_calendar = (
        (tomorrow.day_of_week < 5)
        & ~tomorrow.isin(HOLIDAYS.holidays(days[0], tomorrow[-1]))
        & ~early
    )
    sample = Sample(
        days,
        masks,
        tomorrow,
        days.get_indexer(tomorrow),
        overnight_calendar,
        {key: tomorrow <= pd.Timestamp(windows[key][1]) for key in masks},
        load_events(days),
    )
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


def overnight_marks(
    bars: pd.DataFrame, picks: pd.DataFrame, days: pd.DatetimeIndex
) -> tuple[Float, Mask]:
    """Use the next date's open at settlement or its last earlier close, same dated contract."""
    before = bars.loc[bars["minute"].lt(SETTLE), [*DAY_KEY, "close"]].drop_duplicates(
        DAY_KEY, keep="last"
    )
    at = bars.loc[bars["minute"].eq(SETTLE), [*DAY_KEY, "open"]]
    wanted = picks[DAY_KEY].assign(session_date=picks["session_date"] + pd.Timedelta(days=1))
    marks = wanted.merge(at, how="left", on=DAY_KEY, validate="one_to_one").merge(
        before, how="left", on=DAY_KEY, validate="one_to_one"
    )
    price = marks["open"].fillna(marks["close"])
    tomorrow = days + pd.Timedelta(days=1)
    matched = price.set_axis(marks["session_date"]).reindex(tomorrow).to_numpy(dtype=float)
    exact = (
        marks["open"].notna().set_axis(marks["session_date"]).reindex(tomorrow, fill_value=False)
    )
    return matched, exact.to_numpy(dtype=bool)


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
    next_settle_px, next_open_exact = overnight_marks(prices, picks, days)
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
    return Market(
        open_px,
        close_px,
        dated["tick_points"].to_numpy(dtype=float),
        dated["notice"].to_numpy(dtype="datetime64[ns]"),
        next_settle_px,
        next_open_exact,
    ), audit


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


def standardize(move_bp: Float, clock_allowed: Mask, normalization: str) -> Float:
    """Divide a move by the sample SD of admissible observations on strictly earlier days."""
    observed_bp = np.where(clock_allowed, move_bp, np.nan)
    finite = np.isfinite(observed_bp)
    if normalization == "clock":
        count = prior_20(finite.astype(float))
        n_days = count
        values_bp = np.where(finite, observed_bp, 0.0)
        total_bp = prior_20(values_bp)
        total_sq_bp2 = prior_20(np.square(values_bp))
    else:
        count = prior_20(finite.sum(axis=1, keepdims=True).astype(float))
        n_days = prior_20(finite.any(axis=1, keepdims=True).astype(float))
        total_bp = prior_20(np.nansum(observed_bp, axis=1, keepdims=True))
        total_sq_bp2 = prior_20(np.nansum(np.square(observed_bp), axis=1, keepdims=True))
    with np.errstate(divide="ignore", invalid="ignore"):
        ss_bp2 = total_sq_bp2 - np.square(total_bp) / count
        std_bp = np.sqrt(np.maximum(ss_bp2, 0) / (count - 1))
        return np.where((n_days >= 10) & (std_bp > 0) & clock_allowed, move_bp / std_bp, np.nan)


def regression_weights(structure: Structure, marks_px: tuple[Float, ...]) -> Float:
    """Fit a minimum-variance DV01-neutral fly on earlier days' aligned 30m moves."""
    clocks = np.arange(60, SETTLE + 1, 30)  # 08:00 to 15:00 ET.
    short_bp, belly_bp, long_leg_bp = (
        long_bp(m[:, clocks[1:]], m[:, clocks[:-1]], DURATION[root])
        for root, m in zip(structure.roots, marks_px, strict=True)
    )
    x_bp, y_bp = short_bp - long_leg_bp, belly_bp - long_leg_bp
    good = np.isfinite(x_bp) & np.isfinite(y_bp)
    x_bp = np.where(good, x_bp, 0.0)
    y_bp = np.where(good, y_bp, 0.0)
    n = prior_20(good.sum(axis=1).astype(float))
    n_days = prior_20(good.any(axis=1).astype(float))
    x_sum_bp = prior_20(x_bp.sum(axis=1))
    y_sum_bp = prior_20(y_bp.sum(axis=1))
    with np.errstate(divide="ignore", invalid="ignore"):
        xy_bp2 = prior_20((x_bp * y_bp).sum(axis=1)) - x_sum_bp * y_sum_bp / n
        xx_bp2 = prior_20(np.square(x_bp).sum(axis=1)) - np.square(x_sum_bp) / n
        share = np.where((n_days >= 10) & (xx_bp2 > 0), np.clip(xy_bp2 / xx_bp2, 0.2, 0.8), np.nan)
    return np.column_stack((-2 * share, np.full(len(n), 2.0), -2 * (1 - share)))


@dataclass(frozen=True, slots=True)
class Inputs:
    """One structure's leg markets and weights, frozen at each trading day's start."""

    structure: Structure
    legs: tuple[Market, ...]
    marks_px: tuple[Float, ...]
    weights: Float


@dataclass(frozen=True, slots=True)
class Signal:
    """Standardized decision value and whether its required endpoint marks are fresh."""

    z: Float
    fresh: Mask


def prepare(structure: Structure, markets: dict[str, Market]) -> Inputs:
    """Construct per-session prices and fixed or lagged, duration-neutral hedge weights."""
    legs = tuple(markets[root] for root in structure.roots)
    marks_px = tuple(close_marks(m.close_px) for m in legs)
    n_days = len(legs[0].open_px)
    weights = (
        regression_weights(structure, marks_px)
        if structure.regression
        else np.broadcast_to(np.asarray(structure.weights, dtype=float), (n_days, len(legs)))
    )
    return Inputs(structure, legs, marks_px, weights)


def structure_move(inputs: Inputs, start: Int, end: Int) -> tuple[Float, Mask]:
    """Contemporaneous signed sum of completed, same-date price changes in yield bp."""
    move_bp = np.zeros((len(inputs.weights), len(start)))
    fresh = np.ones(move_bp.shape, dtype=bool)
    for i, (root, leg, marks_px) in enumerate(
        zip(inputs.structure.roots, inputs.legs, inputs.marks_px, strict=True)
    ):
        move_bp += inputs.weights[:, i, None] * long_bp(
            marks_px[:, end], marks_px[:, start], DURATION[root]
        )
        fresh &= (start > 0) & (end > 0) & np.isfinite(leg.close_px[:, np.maximum(start - 1, 0)])
        fresh &= np.isfinite(leg.close_px[:, np.maximum(end - 1, 0)])
    return np.where(end > start, move_bp, np.nan), fresh & (end > start)


def level_deviation(inputs: Inputs, window: int) -> tuple[Float, Mask]:
    """Compare known prices at t with mean of the preceding L as-of minute marks."""
    prior = np.maximum(DECISIONS - window, 0)
    move_bp = np.zeros((len(inputs.weights), len(DECISIONS)))
    fresh = np.ones(move_bp.shape, dtype=bool)
    for i, (root, leg, marks_px) in enumerate(
        zip(inputs.structure.roots, inputs.legs, inputs.marks_px, strict=True)
    ):
        prefix_px = np.pad(np.nancumsum(marks_px, axis=1), ((0, 0), (1, 0)))
        prefix_n = np.pad(np.cumsum(np.isfinite(marks_px), axis=1), ((0, 0), (1, 0)))
        n = prefix_n[:, DECISIONS] - prefix_n[:, prior]
        mean_px = np.where(
            n == window, (prefix_px[:, DECISIONS] - prefix_px[:, prior]) / window, np.nan
        )
        move_bp += inputs.weights[:, i, None] * long_bp(
            marks_px[:, DECISIONS], mean_px, DURATION[root]
        )
        fresh &= (prior > 0) & np.isfinite(leg.close_px[:, np.maximum(prior - 1, 0)])
        fresh &= np.isfinite(leg.close_px[:, DECISIONS - 1])
    return move_bp, fresh


def build_signal(
    inputs: Inputs, scheduled_fomc: Mask, kind: str, normalization: str = "pooled"
) -> Signal:
    """Compute study predictors from the start of each session and only earlier scales."""
    allowed = ~(scheduled_fomc[:, None] & FOMC_BLOCK)
    anchor = np.full_like(DECISIONS, 60)  # Completed 08:00 mark, same session.
    gate = np.ones(allowed.shape, dtype=bool)
    if kind.startswith("level"):
        move_bp, fresh = level_deviation(inputs, int(kind.removeprefix("level")))
    elif kind == "day":
        move_bp, fresh = structure_move(inputs, anchor, DECISIONS)
    else:
        lookback = 60 if kind.startswith("hour_") else int(kind.removeprefix("move"))
        prior = np.maximum(DECISIONS - lookback, 0)
        move_bp, fresh = structure_move(inputs, prior, DECISIONS)
        if kind.startswith("hour_"):
            earlier_bp, earlier_fresh = structure_move(inputs, anchor, prior)
            agreement = np.sign(move_bp) * np.sign(earlier_bp)
            gate = (agreement > 0) if kind == "hour_with_day" else (agreement < 0)
            fresh &= earlier_fresh
    z = standardize(move_bp, allowed, normalization)
    return Signal(np.where(gate, z, np.nan), fresh & gate)


def placebo_signal(signal: Signal) -> Signal:
    """Use one fixed-seed random donor 1 to 20 trading days back per receiver date."""
    donor = np.arange(len(signal.z)) - np.random.default_rng(SEED).integers(1, 21, len(signal.z))
    valid = donor[:, None] >= 0
    return Signal(
        np.where(valid, signal.z[np.maximum(donor, 0)], np.nan),
        valid & signal.fresh[np.maximum(donor, 0)],
    )


def trading_gate(sample: Sample, structure: Structure, timing: str) -> Mask:
    """Public arrival clocks and scheduled day filters; no outcome-dependent inputs."""
    calendar = sample.events
    quiet = ~(calendar.scheduled_fomc | calendar.release_0830)
    term_auction = np.logical_or.reduce(
        [calendar.auction[AUCTION_TERM[r]] for r in structure.roots]
    )
    session = np.ones(len(sample.days), dtype=bool)
    clocks = np.ones(len(DECISIONS), dtype=bool)
    if timing in {"morning", "release_morning"}:
        clocks = DECISIONS < 210  # 10:30 ET.
        if timing == "release_morning":
            session = calendar.release_0830
    if timing == "midday":
        clocks = (DECISIONS >= 210) & (DECISIONS < 360)
    if timing == "afternoon":
        clocks = DECISIONS >= 360
    if timing in {"late", "quiet_late"}:
        clocks = DECISIONS >= 420  # 14:00 ET.
    if timing in {"quiet", "quiet_late"}:
        session = quiet & ~term_auction
    if timing == "after_auction":
        clocks = (DECISIONS >= 365) & (DECISIONS < 420)
        session = term_auction
    if timing == "flat_by_settlement":
        clocks = DECISIONS + 60 <= SETTLE
    return session[:, None] & clocks & ~(calendar.scheduled_fomc[:, None] & FOMC_BLOCK)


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


def greedy_overnight(candidate: Mask, next_rows: Int) -> tuple[Int, Int]:
    """Select first entry per free date; an open position blocks the following calendar day."""
    active = candidate.any(axis=1)
    rows = np.arange(len(candidate))
    linked = np.r_[False, active[:-1] & (next_rows[:-1] == rows[1:])]
    run_start = np.maximum.accumulate(np.where(active & linked, 0, rows))
    selected = rows[active & ((rows - run_start) % 2 == 0)]
    return selected, candidate[selected].argmax(axis=1)


@dataclass(frozen=True, slots=True)
class Trades:
    """Scheduled entries and scored trades, with returns in yield bp per base DV01."""

    rows: Int
    slots: Int
    exit_rows: Int
    z: Float
    positive_side_bp: Float
    positive_side_today_bp: Float
    stress_charge_bp: Float
    weights: Float
    exact: Mask
    exit_exact: Mask
    today_exact: Mask
    signal_threshold_clocks: int
    threshold_clocks_missing_entry: int


def exit_plan(hold: str) -> Int:
    """Exit deadline as a minute on the entry date, or on tomorrow for next settlement."""
    settlement_clocks = {
        "settlement": SETTLE,
        "next_settlement": SETTLE,
        "settlement_minus_10m": SETTLE - 10,
        "settlement_plus_10m": SETTLE + 10,
    }
    if hold in settlement_clocks:
        return np.full_like(DECISIONS, settlement_clocks[hold])
    return DECISIONS + int(hold.removesuffix("m"))


def schedule(
    inputs: Inputs, sample: Sample, signal: Signal, spec: Spec, window: str
) -> tuple[Int, Int, Int, int, int]:
    """Determine entries before using any exit price. Same-clock reentry follows liquidation."""
    exit_slots = exit_plan(spec.hold)
    entry_slots = DECISIONS + spec.delay_min
    open_ok = np.logical_and.reduce(
        [np.isfinite(leg.open_px[:, entry_slots]) for leg in inputs.legs]
    )
    select = trading_gate(sample, inputs.structure, spec.timing)
    select &= (
        sample.masks[window][:, None] & (entry_slots < exit_slots) & (exit_slots < MARKET_MINUTES)
    )
    overnight = spec.hold == "next_settlement"
    if overnight:
        notice_ok = np.logical_and.reduce(
            [sample.next_dates.to_numpy(dtype="datetime64[ns]") < leg.notice for leg in inputs.legs]
        )
        select &= (sample.overnight_calendar & sample.overnight_within_window[window] & notice_ok)[
            :, None
        ]
    threshold = select & (np.abs(signal.z) >= spec.trigger)
    candidate = threshold & open_ok
    if overnight:
        rows, slots = greedy_overnight(candidate, sample.next_rows)
        exit_rows = sample.next_rows[rows]
    else:
        rows, slots = greedy_same_day(candidate, DECISIONS.searchsorted(exit_slots, side="left"))
        exit_rows = rows
    return rows, slots, exit_rows, int(threshold.sum()), int((threshold & ~open_ok).sum())


def price_trades(inputs: Inputs, sample: Sample, signal: Signal, spec: Spec, window: str) -> Trades:
    """Price selected trades without changing their schedule when a future mark is missing."""
    rows, slots, exit_rows, threshold_clocks, missing = schedule(
        inputs, sample, signal, spec, window
    )
    entry = DECISIONS[slots] + spec.delay_min
    due = exit_plan(spec.hold)[slots]
    overnight = spec.hold == "next_settlement"
    abs_w = np.abs(inputs.weights[rows])
    gross_bp, today_bp, stress_bp = np.zeros((3, len(rows)))
    exit_exact, today_exact = np.ones((2, len(rows)), dtype=bool)
    for i, (root, leg, marks_px) in enumerate(
        zip(inputs.structure.roots, inputs.legs, inputs.marks_px, strict=True)
    ):
        entry_px = leg.open_px[rows, entry]
        today_open_px = leg.open_px[rows, due]
        today_exit_px = deadline_price(today_open_px, marks_px[rows, due])
        today_exact &= np.isfinite(today_open_px)
        if overnight:
            exit_px = np.where(exit_rows >= 0, leg.next_settle_px[rows], np.nan)
            exit_exact &= leg.next_open_exact[rows]
        else:
            exit_px = today_exit_px
            exit_exact &= np.isfinite(today_open_px)
        weight = inputs.weights[rows, i]
        gross_bp += weight * long_bp(exit_px, entry_px, DURATION[root])
        today_bp += weight * long_bp(today_exit_px, entry_px, DURATION[root])
        stress_bp += (
            abs_w[:, i]
            * (leg.tick_points[rows] + FEE_USD / POINT_USD[root])
            * (10_000 / (entry_px * DURATION[root]))
        )
    z = signal.z[rows, slots]
    exact = signal.fresh[rows, slots] & exit_exact & today_exact & np.isfinite(gross_bp)
    return Trades(
        rows,
        slots,
        exit_rows,
        z,
        gross_bp,
        today_bp,
        stress_bp,
        abs_w,
        exact,
        exit_exact,
        today_exact,
        threshold_clocks,
        missing,
    )


def deadline_price(open_at_deadline_px: Float, known_before_deadline_px: Float) -> Float:
    """Prefer the deadline's open and fall back to the last completed bar before it."""
    return np.where(np.isfinite(open_at_deadline_px), open_at_deadline_px, known_before_deadline_px)


@dataclass(frozen=True, slots=True)
class Pnl:
    """Daily and per-trade outcomes in yield bp per base size, with explicit unresolved dates."""

    size_k: float
    daily_bp: dict[str, Float]
    trade_bp: dict[str, Float]
    executed_rows: Int
    executed_slots: Int
    scored: Mask
    exit_exact: Mask
    fully_exact: Mask
    unpriced_days: Mask
    universe: Mask
    threshold_clocks: int
    threshold_clocks_missing_entry: int


def size_multiplier(z: Float, spec: Spec) -> Float:
    """Scale all legs jointly, keeping DV01 neutrality and capping risk at 1.5 times base."""
    return (
        np.minimum(np.abs(z) / spec.trigger, 1.5) if spec.sizing == "strength" else np.ones(len(z))
    )


def charges_bp(
    roots: tuple[str, ...],
    absolute_weights: Float,
    size_k: float,
    models: dict[str, desk_cost.DeskCost],
) -> Float:
    """Round-trip all-in desk charge in bp per base DV01, evaluated internally only."""
    cost_bp = np.zeros(len(absolute_weights))
    for i, root in enumerate(roots):
        model = models[root]
        weight = absolute_weights[:, i]
        order_k = size_k * weight
        check(
            ((order_k >= model.dv01_min_k - 1e-10) & (order_k <= model.dv01_max_k + 1e-10)).all(),
            f"{root} order size is outside the fitted desk-cost domain",
        )
        # Vector form of DeskCost.round_trip_bp, including the zero floor.
        cost_bp += weight * 2 * np.maximum(model.c1_bp + model.c2_bp_per_k * order_k, 0)
    return cost_bp


def pnl_for(
    inputs: Inputs,
    sample: Sample,
    trades: Trades,
    spec: Spec,
    models: dict[str, desk_cost.DeskCost],
    *,
    exact_only: bool = False,
) -> Pnl:
    """Apply actual leg sizes and aggregate daily P&L, splitting overnight at today's 15:00."""
    mult = size_multiplier(trades.z, spec)
    position = mult * np.sign(trades.z) * (-1 if spec.direction == "fade" else 1)
    total_bp = position * trades.positive_side_bp
    today_bp = position * trades.positive_side_today_bp
    desk_bp = charges_bp(
        inputs.structure.roots, mult[:, None] * trades.weights, spec.size_k, models
    )
    stress_bp = mult * trades.stress_charge_bp
    labels = {"gross": np.zeros_like(desk_bp), "desk": desk_bp, "stress": stress_bp}
    n_days = len(sample.days)
    available = np.isfinite(total_bp) & np.isfinite(today_bp)
    scored = available & trades.exact if exact_only else available
    missing = ~available
    unpriced_days = np.zeros(n_days, dtype=bool)
    unpriced_days[trades.rows[missing]] = True
    due = trades.exit_rows[missing]
    unpriced_days[due[due >= 0]] = True
    trade_bp = {
        label: np.where(scored, total_bp - cost_bp, np.nan) for label, cost_bp in labels.items()
    }
    daily_bp = {}
    for label, amount_bp in trade_bp.items():
        started = trades.rows[scored]
        if spec.hold == "next_settlement":
            prior_bp = today_bp[scored] - 0.5 * labels[label][scored]
            daily = np.bincount(started, weights=prior_bp, minlength=n_days)
            daily += np.bincount(
                trades.exit_rows[scored], weights=amount_bp[scored] - prior_bp, minlength=n_days
            )
        else:
            daily = np.bincount(started, weights=amount_bp[scored], minlength=n_days)
        daily_bp[label] = daily.astype(float, copy=False)
    universe = (
        sample.days >= TN_LAUNCH if "TN" in inputs.structure.roots else np.ones(n_days, dtype=bool)
    )
    return Pnl(
        spec.size_k,
        daily_bp,
        trade_bp,
        trades.rows,
        trades.slots,
        scored,
        trades.exit_exact,
        trades.exact,
        unpriced_days,
        universe,
        trades.signal_threshold_clocks,
        trades.threshold_clocks_missing_entry,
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
    wanted = mask & pnl.universe
    usable = wanted & ~pnl.unpriced_days
    traded = pnl.scored & wanted[pnl.executed_rows]
    size_usd = 1000 * pnl.size_k
    n = int(usable.sum())
    n_trades = int(traded.sum())
    n_active = len(np.unique(pnl.executed_rows[traded]))
    result: Json = {
        "base_dv01_usd": size_usd,
        "calendar_days": int(wanted.sum()),
        "days": n,
        "trades": n_trades,
        "entry_days": n_active,
        "days_without_entries": n - n_active,
        "trades_per_day": n_trades / n if n else math.nan,
        "unpriced_days": int((wanted & pnl.unpriced_days).sum()),
        "scheduled_entries": int(wanted[pnl.executed_rows].sum()),
        "scored_trades_requiring_exit_fallback": int((traded & ~pnl.exit_exact).sum()),
        "scored_fully_exact_trades": int((traded & pnl.fully_exact).sum()),
    }
    for label, by_day in pnl.daily_bp.items():
        daily_bp = by_day[usable]
        measured = metrics(daily_bp, pnl.trade_bp[label][traded], size_usd)
        if label == "desk":
            skew, kurtosis = moments(daily_bp, float(daily_bp.std(ddof=1)) if n > 1 else math.nan)
            measured.update(sample_skew=skew, pearson_kurtosis=kurtosis)
        if detail:
            measured["concentration"] = concentration(daily_bp, dates[usable], size_usd)
        result[label] = measured
    return result


def by_year(pnl: Pnl, sample: Sample, window: str) -> Json:
    """Summarize each calendar year without merging development and validation observations."""
    mask = sample.masks[window]
    return {
        str(year): summary(pnl, sample.days, mask & (sample.days.year == year), detail=True)
        for year in sample.days[mask].year.unique()
        if (pnl.universe & (sample.days.year == year)).any()
    }


def exits_after_settlement(pnl: Pnl, spec: Spec) -> int:
    """Count priced intraday trades whose target exit is strictly later than 15:00 ET."""
    if spec.hold in {"settlement", "next_settlement"}:
        return 0
    return int((pnl.scored & (exit_plan(spec.hold)[pnl.executed_slots] > SETTLE)).sum())


def signal_for(inputs: Inputs, sample: Sample, spec: Spec) -> Signal:
    """Return the registered or diagnostic predictor with the selected earlier-day scale."""
    signal = build_signal(inputs, sample.events.scheduled_fomc, spec.signal, spec.normalization)
    return placebo_signal(signal) if spec.source == "placebo" else signal


def full_results(
    spec: Spec,
    sample: Sample,
    markets: dict[str, Market],
    models: dict[str, desk_cost.DeskCost],
    *,
    windows: tuple[str, ...] = ("development", "validation"),
    yearly: bool = True,
) -> tuple[Json, dict[str, Pnl]]:
    """Price a locked rule and its fixed-schedule, exact-mark diagnostic by window."""
    inputs = prepare(STRUCTURE_MAP[spec.structure], markets)
    signal = signal_for(inputs, sample, spec)
    reports, baseline = {}, {}
    for window in windows:
        trades = price_trades(inputs, sample, signal, spec, window)
        primary = pnl_for(inputs, sample, trades, spec, models)
        exact_only = pnl_for(inputs, sample, trades, spec, models, exact_only=True)
        reports[window] = {
            **summary(primary, sample.days, sample.masks[window], detail=True),
            "signal_threshold_clocks": trades.signal_threshold_clocks,
            "threshold_clocks_missing_entry_open": trades.threshold_clocks_missing_entry,
            "intraday_trades_exiting_after_1500": exits_after_settlement(primary, spec),
            "exact_minute_fixed_schedule": summary(
                exact_only, sample.days, sample.masks[window], detail=True
            ),
        }
        if yearly:
            reports[window]["by_year"] = by_year(primary, sample, window)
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
                label: contrast(daily_bp[eligible], flag[eligible], 1000 * pnl.size_k)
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
                "mean_usd_per_day": mean_bp * 3_000,
                **inference(mean_bp, diff_bp),
            }
    return reports


def holm(records: list[Json], field: str) -> None:
    """Apply step-down Holm to the declared family, retaining empty tests with p=1."""
    raw = np.array([item["raw_p"] for item in records])
    p_values = np.where(np.isfinite(raw), raw, 1.0)
    ranks = np.argsort(p_values, kind="stable")
    corrected = np.minimum(1, np.maximum.accumulate(p_values[ranks] * np.arange(len(raw), 0, -1)))
    for index, probability in zip(ranks, corrected, strict=True):
        records[index][field] = float(probability)


def dsr_reference(records: list[Json], n_tests: int) -> Json:
    """Construct Bailey and López de Prado's expected maximum from trial-level daily Sharpes."""
    annual = np.array([row["development"]["desk"]["annual_sharpe"] for row in records])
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
    return {"id": spec.key, **asdict(spec), "legs": asdict(STRUCTURE_MAP[spec.structure])}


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


def schedule_key(spec: Spec) -> tuple[str, str, float, str, str, int, str]:
    """Identify unaffected decisions when only direction or size changes."""
    return (
        spec.signal,
        spec.hold,
        spec.trigger,
        spec.timing,
        spec.normalization,
        spec.delay_min,
        spec.source,
    )


def sweep(
    specs: list[Spec],
    scope: str,
    sample: Sample,
    markets: dict[str, Market],
    models: dict[str, desk_cost.DeskCost],
    *,
    detail: bool = False,
) -> list[Json]:
    """Evaluate development only and reuse price labels for rules sharing their entry schedule."""
    rows = []
    for structure in STRUCTURES:
        choices = [spec for spec in specs if spec.structure == structure.key]
        if not choices:
            continue
        inputs = prepare(structure, markets)
        cached = {
            kind: build_signal(inputs, sample.events.scheduled_fomc, kind)
            for kind in sorted({spec.signal for spec in choices})
        }
        grouped: dict[tuple[str, str, float, str, str, int, str], list[Spec]] = {}
        for spec in choices:
            grouped.setdefault(schedule_key(spec), []).append(spec)
        for alternatives in grouped.values():
            rule = alternatives[0]
            trades = price_trades(inputs, sample, cached[rule.signal], rule, "development")
            for spec in alternatives:
                pnl = pnl_for(inputs, sample, trades, spec, models)
                result = summary(pnl, sample.days, sample.masks["development"], detail=detail)
                rows.append(record(spec, scope, result))
    return rows


def registered_specs() -> list[Spec]:
    """Declare the 252 registered strategy cells."""
    return [
        Spec(s.key, signal, hold, trigger, direction)
        for s, signal, hold, trigger, direction in product(
            REGISTERED,
            ("move15", "move60", "move180"),
            ("15m", "60m", "settlement"),
            (1.5, 2.5),
            ("fade", "follow"),
        )
    ]


def exploratory_specs() -> list[Spec]:
    """Declare the unfiltered exploratory stage, with one duplicate H1 removed later."""
    return [
        Spec(s.key, signal, hold, trigger, size_k=size)
        for s, signal, hold, trigger, size in product(
            STRUCTURES, WIDE_SIGNALS, WIDE_HOLDS, WIDE_TRIGGERS, WIDE_SIZES_K
        )
    ]


def rank_key(row: Json) -> tuple[float, float, str]:
    """Rank by desk-net development Sharpe, dollars per day and then stable specification key."""
    desk = row["development"]["desk"]
    return -desk["annual_sharpe"], -desk["mean_usd_per_day"], row["id"]


def ranking_eligible(row: Json) -> bool:
    """Select from development cells with enough trades and entry dates for a usable Sharpe."""
    pnl = row["development"]
    return (
        pnl["trades"] >= MIN_TRADES
        and pnl["entry_days"] >= MIN_ACTIVE_DAYS
        and math.isfinite(pnl["desk"]["annual_sharpe"])
    )


def ranked(rows: list[Json], *, require_sample: bool = True) -> list[Json]:
    """Return only rankable strategy records; do not use validation outcomes."""
    return sorted(
        [
            row
            for row in rows
            if math.isfinite(row["development"]["desk"]["annual_sharpe"])
            and (not require_sample or ranking_eligible(row))
        ],
        key=rank_key,
    )


def unique_specs(specs: list[Spec], seen: set[str]) -> list[Spec]:
    """Count each decision specification only once across the registered and exploratory search."""
    fresh = []
    for spec in specs:
        if spec.key not in seen:
            fresh.append(spec)
            seen.add(spec.key)
    return fresh


def choose_parents(wide: list[Json]) -> list[tuple[str, str, str]]:
    """Select the development-leading distinct structure/signal/hold triples."""
    keys = dict.fromkeys(
        (
            row["specification"]["structure"],
            row["specification"]["signal"],
            row["specification"]["hold"],
        )
        for row in ranked(wide)
    )
    return list(keys)[:REFINE_PARENTS]


def refinement_specs(parents: list[tuple[str, str, str]]) -> list[Spec]:
    """Cross the chosen development parents with the predeclared refinement axes."""
    return [
        Spec(*parent, trigger, size_k=size, timing=timing, sizing=sizing)
        for parent, trigger, size, timing, sizing in product(
            parents, REFINE_TRIGGERS, REFINE_SIZES_K, REFINE_TIMING, REFINE_SIZING
        )
    ]


def to_spec(row: Json) -> Spec:
    """Recover a strategy specification from a scored trial row."""
    fields = Spec.__dataclass_fields__
    obj = row["specification"]
    return Spec(**{key: obj[key] for key in fields})


def risk_quote(
    inputs: Inputs,
    sample: Sample,
    trades: dict[str, Trades],
    spec: Spec,
    models: dict[str, desk_cost.DeskCost],
    *,
    size_k: float,
) -> Json:
    """Reprice a fixed registered rule at a common base size and report only portfolio results."""
    quote_spec = replace(spec, size_k=size_k)
    results = {}
    for name, fills in trades.items():
        pnl = pnl_for(inputs, sample, fills, quote_spec, models)
        row = summary(pnl, sample.days, sample.masks[name])
        results[name] = {
            label: {
                field: row[label][field] for field in ("mean_usd_per_day", "nw_t", "annual_sharpe")
            }
            for label in ("desk", "stress")
        }
    return {"base_dv01_usd": 1000 * size_k, "windows": results}


def desk_view(
    inputs: Inputs,
    sample: Sample,
    trades: dict[str, Trades],
    spec: Spec,
    models: dict[str, desk_cost.DeskCost],
    *,
    development: Json,
) -> Json:
    """Maximize the development USD mean exactly over the common fitted DV01 interval."""
    roots = inputs.structure.roots
    legs = tuple((models[r], abs(w)) for r, w in zip(roots, inputs.structure.weights, strict=True))
    lo = max(model.dv01_min_k / w for model, w in legs)
    hi = min(model.dv01_max_k / w for model, w in legs)
    check(lo <= spec.size_k <= hi, "Registered desk size is outside the common fitted interval")
    knots = sorted(
        {
            lo,
            hi,
            *(
                -m.c1_bp / (m.c2_bp_per_k * w)
                for m, w in legs
                if m.c2_bp_per_k and lo < -m.c1_bp / (m.c2_bp_per_k * w) < hi
            ),
        }
    )
    gross_bp = development["gross"]["mean_bp_per_day"]
    frequency = development["trades_per_day"]
    candidates = knots.copy()
    for low, high in pairwise(knots):
        mid = (low + high) / 2
        active = [(m, w) for m, w in legs if m.c1_bp + m.c2_bp_per_k * w * mid > 0]
        slope_bp = sum(2 * w**2 * m.c2_bp_per_k for m, w in active)
        fixed_bp = sum(2 * w * m.c1_bp for m, w in active)
        if slope_bp > 0 and frequency > 0:
            optimum = (gross_bp - frequency * fixed_bp) / (2 * frequency * slope_bp)
            if low < optimum < high:
                candidates.append(optimum)

    def objective_usd(size_k: float) -> float:
        charge_bp = sum(
            w * model.round_trip_bp(min(size_k * w, model.dv01_max_k)) for model, w in legs
        )
        return float(1000 * size_k * (gross_bp - frequency * charge_bp))

    optimum = max(candidates, key=objective_usd)
    grid = [
        risk_quote(inputs, sample, trades, spec, models, size_k=float(k))
        if lo <= k <= hi
        else {"base_dv01_usd": 1000 * k, "status": "outside_fitted_range"}
        for k in range(1, 11)
    ]
    return {
        "specification": spec_json(spec),
        "fit_window": "development",
        "maximum_expected_development_usd_per_day": risk_quote(
            inputs, sample, trades, spec, models, size_k=optimum
        ),
        "size_grid": grid,
    }


def validation_screen(
    registered: list[Json],
    h1: Json,
    sample: Sample,
    markets: dict[str, Market],
    models: dict[str, desk_cost.DeskCost],
) -> tuple[Json, list[Json]]:
    """Screen frozen development-positive rules at registered size, plus the development leader."""
    candidates = [
        row for row in [h1, *registered] if row["development"]["desk"]["mean_bp_per_day"] > 0
    ]
    positive = {row["id"] for row in candidates}
    leader = ranked(registered, require_sample=False)[0]
    gross_leader = max(registered, key=lambda row: row["development"]["gross"]["annual_sharpe"])
    if leader["id"] not in positive:
        candidates.append(leader)
    views = []
    execution_checks = {}
    for structure in REGISTERED:
        choices = [
            item for item in candidates if item["specification"]["structure"] == structure.key
        ]
        if not choices:
            continue
        inputs = prepare(structure, markets)
        signals = {
            key: build_signal(inputs, sample.events.scheduled_fomc, key)
            for key in sorted({item["specification"]["signal"] for item in choices})
        }
        for row in choices:
            spec = to_spec(row)
            signal = signals[spec.signal]
            validation = price_trades(inputs, sample, signal, spec, "validation")
            v_pnl = pnl_for(inputs, sample, validation, spec, models)
            row["validation"] = summary(v_pnl, sample.days, sample.masks["validation"], detail=True)
            positive_both = (
                row["id"] in positive and row["validation"]["desk"]["mean_bp_per_day"] > 0
            )
            if positive_both:
                dev = price_trades(inputs, sample, signal, spec, "development")
                views.append(
                    desk_view(
                        inputs,
                        sample,
                        {"development": dev, "validation": validation},
                        spec,
                        models,
                        development=row["development"],
                    )
                )
            if positive_both or row["id"] == leader["id"]:
                execution_checks[spec.key] = full_results(
                    spec, sample, markets, models, yearly=False
                )[0]
    if gross_leader["id"] not in execution_checks:
        spec = to_spec(gross_leader)
        execution_checks[spec.key] = full_results(
            spec, sample, markets, models, windows=("development",), yearly=False
        )[0]
    return {
        "development_positive_cells": len(positive),
        "positive_in_both_at_3000_usd_base_dv01": len(views),
        "highest_development_desk_sharpe_cell": leader["id"],
        "highest_development_gross_sharpe_cell": gross_leader["id"],
        "headline_execution_checks": execution_checks,
    }, views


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
    seen_days, seen_slots = greedy_overnight(
        np.ones((8, 2), dtype=bool), np.array([1, 2, -1, 4, 5, 6, 7, -1])
    )
    np.testing.assert_array_equal(seen_days, [0, 2, 3, 5, 7])
    np.testing.assert_array_equal(seen_slots, np.zeros(5))
    synthetic_bp = np.arange(90, dtype=float).reshape(30, 3)
    eligible = np.ones(synthetic_bp.shape, dtype=bool)
    eligible[3, 1] = False
    z = standardize(synthetic_bp, eligible, "pooled")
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
    clock_gate = trading_gate(sample, structure, spec.timing)[chunk]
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
                markets[root].notice[chunk],
                markets[root].next_settle_px[chunk],
                markets[root].next_open_exact[chunk],
            )
            for root in structure.roots
        }
        z = build_signal(prepare(structure, leg_inputs), block, spec.signal, spec.normalization).z
        direction = -1 if spec.direction == "fade" else 1
        selected = np.where(clock_gate & (np.abs(z) >= spec.trigger), direction * np.sign(z), 0.0)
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
    before = signal_for(prepare(structure, markets), sample, spec).z
    after = signal_for(prepare(structure, altered), sample, spec).z
    np.testing.assert_array_equal(before[:row], after[:row])
    past = clock >= DECISIONS
    np.testing.assert_array_equal(before[row, past], after[row, past])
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


def compact(row: Json) -> Json:
    """Expose the economics and counts of a logged exploratory neighbour."""
    result = row["development"]
    return {
        "id": row["id"],
        "trades": result["trades"],
        "trades_per_day": result["trades_per_day"],
        "entry_days": result["entry_days"],
        "unpriced_days": result["unpriced_days"],
        "rank_eligible": ranking_eligible(row),
        **{
            label: {
                key: result[label][key] for key in ("mean_usd_per_day", "nw_t", "annual_sharpe")
            }
            for label in ("gross", "desk", "stress")
        },
    }


def neighbors(winner: Spec, trials: list[Json], id_map: dict[str, Json]) -> Json:
    """Display already-scored thresholds, sizing and clocks using development only."""
    changes = (
        *(replace(winner, trigger=q) for q in REFINE_TRIGGERS if q != winner.trigger),
        *(replace(winner, size_k=k) for k in REFINE_SIZES_K if k != winner.size_k),
        *(replace(winner, hold=h) for h in WIDE_HOLDS if h != winner.hold),
        *(
            replace(winner, timing=t)
            for t in ("all", "quiet", "late", "quiet_late")
            if t != winner.timing
        ),
        replace(winner, sizing="fixed" if winner.sizing == "strength" else "strength"),
    )
    same_parent = [
        row
        for row in trials
        if (
            row["specification"]["structure"],
            row["specification"]["signal"],
            row["specification"]["hold"],
        )
        == (winner.structure, winner.signal, winner.hold)
        and row["scope"] == "exploratory_wide"
    ]
    return {
        "one_change": [compact(id_map[s.key]) for s in changes if s.key in id_map],
        "unfiltered_parent": compact(ranked(same_parent)[0]) if ranked(same_parent) else None,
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


def development_search(
    sample: Sample,
    markets: dict[str, Market],
    models: dict[str, desk_cost.DeskCost],
    used: set[str],
) -> tuple[list[Json], Json]:
    """Run both exploratory stages on development and record all searched choices."""
    wide_grid = exploratory_specs()
    wide = sweep(unique_specs(wide_grid, used), "exploratory_wide", sample, markets, models)
    parents = choose_parents(wide)
    refine_grid = refinement_specs(parents)
    refine = sweep(unique_specs(refine_grid, used), "exploratory_refine", sample, markets, models)
    exploratory = [*wide, *refine]
    return exploratory, {
        "wide_nominal": len(wide_grid),
        "wide_distinct": len(wide),
        "refinement_nominal": len(refine_grid),
        "refinement_distinct": len(refine),
        "distinct_total": len(exploratory),
        "qualifying_for_rank": sum(ranking_eligible(row) for row in exploratory),
        "trial_ledger": "trials.csv",
        "wide": {
            "structures": [asdict(s) for s in STRUCTURES],
            "signals": WIDE_SIGNALS,
            "holds": WIDE_HOLDS,
            "thresholds": WIDE_TRIGGERS,
            "base_sizes_k": WIDE_SIZES_K,
        },
        "refinement": {
            "parents": parents,
            "thresholds": REFINE_TRIGGERS,
            "base_sizes_k": REFINE_SIZES_K,
            "timing": REFINE_TIMING,
            "sizing": REFINE_SIZING,
        },
    }


def run_study() -> tuple[Json, list[Json]]:
    """Run the registered trial, lock the exploratory choice on development, then validate."""
    test_boundaries()
    sample, markets, models, windows, audit = load_study()
    registered_grid = registered_specs()
    check(
        len(registered_grid) == len({spec.key for spec in registered_grid}) == 252,
        "Registered grid must contain exactly 252 distinct strategy cells",
    )
    registered = sweep(registered_grid, "registered_family", sample, markets, models, detail=True)
    used = {H1.key, *(spec.key for spec in registered_grid)}
    exploratory, variants = development_search(sample, markets, models, used)
    choice = ranked(exploratory)[0]
    winner = to_spec(choice)
    raw_leader = ranked(exploratory, require_sample=False)[0]
    winner_neighbors = neighbors(
        winner, exploratory, {row["id"]: row for row in [*registered, *exploratory]}
    )
    best_usd_at_3k = max(
        (
            row
            for row in exploratory
            if row["specification"]["size_k"] == 3.0
            and row["specification"]["sizing"] == "fixed"
            and ranking_eligible(row)
        ),
        key=lambda row: row["development"]["desk"]["mean_usd_per_day"],
    )

    # No validation P&L is computed above this boundary.
    h1_reports, h1_pnl = full_results(H1, sample, markets, models)
    h1_row = record(H1, "registered_h1", h1_reports["development"])
    placebo = replace(H1, source="placebo")
    placebo_reports, placebo_pnl = full_results(placebo, sample, markets, models)
    placebo_row = record(placebo, "registered_placebo", placebo_reports["development"])
    h1_minus_placebo = paired_control(sample, h1_pnl, placebo_pnl)
    paired_row = {
        "id": "H1-minus-donor-paired",
        "scope": "placebo_contrast",
        "test": "two-sided",
        "raw_p": h1_minus_placebo["development"]["desk"]["p_two_sided"],
    }
    condition_rows = conditioners(sample, h1_pnl, markets)
    family_tests = [*registered, *condition_rows]
    check(len(family_tests) == 257, "Registered Holm family must contain 257 tests")
    holm(family_tests, "holm_p")
    family_ref = dsr_reference(registered, len(family_tests))
    for row in registered:
        row["family_dsr_probability"] = dsr(row["development"], family_ref)
    screen, desk_quotes = validation_screen(registered, h1_row, sample, markets, models)

    winner_reports, winner_pnl = full_results(winner, sample, markets, models)
    checks = {
        "h1_same_clock_scale": replace(H1, normalization="clock"),
        "h1_exit_by_1500_entries_only": replace(H1, timing="flat_by_settlement"),
        "h1_entry_delayed_one_minute": replace(H1, delay_min=1),
        "exploratory_entry_delayed_one_minute": replace(winner, delay_min=1),
        "exploratory_repriced_at_3000_base_dv01": replace(winner, size_k=3.0),
    }
    if winner.sizing == "strength":
        checks["exploratory_at_fixed_3000_per_base_leg"] = replace(
            winner, size_k=3.0, sizing="fixed"
        )
    if winner.hold == "settlement":
        checks.update(
            exploratory_exit_1450=replace(winner, hold="settlement_minus_10m"),
            exploratory_exit_1510=replace(winner, hold="settlement_plus_10m"),
        )
    sensitivities, sensitivity_rows = {}, []
    for name, spec in checks.items():
        reports = (
            winner_reports
            if spec == winner
            else full_results(spec, sample, markets, models, yearly=False)[0]
        )
        sensitivities[name] = {"specification": spec_json(spec), "windows": reports}
        if spec.key not in used:
            sensitivity_rows.append(record(spec, "diagnostic", reports["development"]))
            used.add(spec.key)

    strategy_trials = [h1_row, placebo_row, *registered, *exploratory, *sensitivity_rows]
    all_trials = [*strategy_trials, *condition_rows, paired_row]
    check(
        len(strategy_trials) == len({row["id"] for row in strategy_trials}),
        "Duplicate in trial ledger",
    )
    holm(all_trials, "study_holm_p")
    study_ref = dsr_reference(strategy_trials, len(all_trials))
    winner_ref = dsr_reference(exploratory, len(exploratory))
    audit["synthetic_boundary_checks_passed"] = True
    causal_specs = {
        spec.key: spec
        for spec in (
            H1,
            winner,
            checks["h1_same_clock_scale"],
            Spec("ZF-TN-UB-regression", "level120", "settlement", 2.0),
            Spec("2s10s", "move240", "60m", 2.0),
            Spec("2s10s", "day", "60m", 2.0),
            Spec("2s10s", "hour_with_day", "60m", 2.0),
            Spec("2s10s", "hour_against_day", "60m", 2.0),
        )
    }
    audit["future_bar_corruption"] = {
        key: verify_causality(spec, sample, markets, full_tape=spec in (H1, winner))
        for key, spec in causal_specs.items()
    }
    cash_leader_dev = full_results(
        to_spec(best_usd_at_3k), sample, markets, models, windows=("development",), yearly=False
    )[0]["development"]
    results = {
        "study": "CRV-1",
        "windows": windows,
        "execution": {
            "timezone": NY,
            "decision_clocks_inclusive": ["08:35", "14:55"],
            "scheduled_fomc_block_inclusive": ["13:59", "14:30"],
            "entry": "open of the minute starting at t, required jointly across legs",
            "exit": "open of deadline minute, else last close strictly before deadline",
            "fixed_holds_can_exit_after_1500": True,
            "standardization": (
                "Pooled sample SD over allowed clocks of previous 20 regular sessions, "
                "at least ten dates"
            ),
            "nw_bandwidth": "floor(4 * (n / 100) ** (2 / 9))",
            "annualization_days": YEAR_DAYS,
        },
        "data_audit": audit,
        "h1": {
            "specification": spec_json(H1),
            "windows": h1_reports,
            "study_holm_p": h1_row["study_holm_p"],
            "study_dsr_probability": dsr(h1_row["development"], study_ref),
            "data_robustness": attrition(h1_pnl, sample, audit),
        },
        "placebo": {
            "seed": SEED,
            "donor_lags_inclusive": [1, 20],
            "windows": placebo_reports,
            "h1_minus_placebo_paired": h1_minus_placebo,
            "paired_study_holm_p": paired_row["study_holm_p"],
        },
        "family": {
            "n_tests": len(family_tests),
            "n_strategy_cells": len(registered),
            "n_contrasts": len(condition_rows),
            "dsr_reference": family_ref,
            "n_holm_p_below_0_05": sum(row["holm_p"] < 0.05 for row in family_tests),
            "strategy_cells": registered,
            "validation_screen": screen,
        },
        "conditioners": condition_rows,
        "kill_criteria": criteria(h1_reports),
        "desk_view_positive_cells": {
            "definition": "positive development and validation at registered $3k base DV01",
            "cells": desk_quotes,
        },
        "exploratory": {
            "label": "EXPLORATORY",
            "training_window": "development",
            "objective": "highest development annual Sharpe, then mean USD/day, then variant ID",
            "minimum_development_trades": MIN_TRADES,
            "minimum_development_entry_days": MIN_ACTIVE_DAYS,
            "variants_searched": variants,
            "best": {
                "specification": spec_json(winner),
                "windows": winner_reports,
                "study_holm_p": choice["study_holm_p"],
                "study_dsr_probability": dsr(choice["development"], study_ref),
                "exploratory_dsr_probability": dsr(choice["development"], winner_ref),
                "data_robustness": attrition(winner_pnl, sample, audit),
            },
            "dsr_reference": winner_ref,
            "neighbors_development_only": winner_neighbors,
            "unrestricted_development_sharpe_leader": compact(raw_leader),
            "largest_development_income_at_fixed_3000": {
                "specification": best_usd_at_3k["specification"],
                "development": cash_leader_dev,
            },
        },
        "diagnostics": sensitivities,
        "multiplicity": {
            "n_strategy_trials": len(strategy_trials),
            "n_contrasts": len(condition_rows) + 1,
            "n_distinct_diagnostic_rules": len(sensitivity_rows),
            "study_dsr_reference": study_ref,
            "counting": (
                "Matched mark and quality subsets, repetitions across windows, "
                "and cost views of locked trades are repeated measurements."
            ),
        },
        "n_variants_evaluated": len(all_trials),
    }
    return results, all_trials


def safe_json(value: Any) -> Any:
    """Convert nonfinite estimates to standard JSON null and no other study inputs to strings."""
    if isinstance(value, dict):
        return {key: safe_json(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [safe_json(item) for item in value]
    if isinstance(value, np.generic):
        return safe_json(value.item())
    return None if isinstance(value, float) and not math.isfinite(value) else value


def write_outputs(results: Json, ledger: list[Json]) -> None:
    """Write deterministic root-level P&L summaries and the local trial ledger inside this brief."""
    (OUT / "results.json").write_text(
        json.dumps(safe_json(results), indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    headers = (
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
        "trades",
        "net_usd_per_day",
        "nw_t",
        "stress_usd_per_day",
        "stress_annual_sharpe",
        "raw_p",
        "holm_p",
        "study_holm_p",
    )
    with (OUT / "trials.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        for row in ledger:
            development, spec = row.get("development", {}), row.get("specification", {})
            desk, stress = development.get("desk", {}), development.get("stress", {})
            passes = desk.get("mean_bp_per_day", math.nan) > 0 and desk.get("nw_t", math.nan) >= 2
            condition = (
                row.get("windows", {})
                .get("development", {})
                .get("true_minus_false", {})
                .get("desk", {})
            )
            writer.writerow(
                safe_json(
                    {
                        "date": results["windows"]["declared"],
                        "signal": "CRV-1",
                        "version": row["scope"],
                        "params": row["id"],
                        "target": spec.get("structure", "daily_contrast"),
                        "h": spec.get("hold", ""),
                        "net_bp_per_trade": desk.get("mean_bp_per_trade"),
                        "sharpe": desk.get("annual_sharpe"),
                        "n_obs": development.get("days"),
                        "gate_reached": "development",
                        "decision": ("development_pass" if passes else "development_fail")
                        if spec
                        else "contrast",
                        "notes": row["test"],
                        "trades": development.get("trades"),
                        "net_usd_per_day": desk.get(
                            "mean_usd_per_day", condition.get("mean_usd_per_day")
                        ),
                        "nw_t": desk.get("nw_t", condition.get("nw_t")),
                        "stress_usd_per_day": stress.get("mean_usd_per_day"),
                        "stress_annual_sharpe": stress.get("annual_sharpe"),
                        "raw_p": row["raw_p"],
                        "holm_p": row.get("holm_p"),
                        "study_holm_p": row["study_holm_p"],
                    }
                )
            )


def main() -> None:
    """Recompute the study from its no-holdout extract."""
    results, ledger = run_study()
    write_outputs(results, ledger)


if __name__ == "__main__":
    main()
