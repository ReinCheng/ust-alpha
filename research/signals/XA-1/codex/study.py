"""Rebuild the XA-1 decision-size results and development trial ledger.

Run with ``uv run --locked python research/signals/XA-1/codex/study.py`` and set
``USTALPHA_DATA_DIR`` to the XA-1 extract.
"""

from __future__ import annotations

import csv
import json
import math
import tomllib
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import xa1

OUT = Path(__file__).resolve().parent
PRIVATE_VIEW = OUT / "desk_view_private.json"
NY = "America/New_York"
BARS_START = 7 * 60
BARS_END = 16 * 60
SETTLE = 15 * 60 - BARS_START
CLOCKS = np.arange(8 * 60 + 35 - BARS_START, 14 * 60 + 55 - BARS_START + 1)
WALL_CLOCKS = CLOCKS + BARS_START
HISTORY = 20
MIN_HISTORY = 10
MIN_SEARCH_TRADE_DAYS = 100
ORDER_DV01_USD = 3_000
STRESS_FEE_USD = 2.50
SESSIONS_PER_YEAR = 252
ROUND1_FOMC_END_MINUTE = 14 * 60 + 30
PLACEBO_SEED = 731042
THINNING_SEED = 271828
TN_START = pd.Timestamp("2016-01-12")
MDP2_END = pd.Timestamp("2015-11-19")
RUN_DATE = "2026-12-02"
DURATION = dict(zip(xa1.ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
POINT_USD = {root: 2_000 if root == "ZT" else 1_000 for root in xa1.ROOTS}
STRUCTURES = {
    **{root: ((root, 1),) for root in xa1.ROOTS},
    "level_ZF_ZN_UB": (("ZF", 1), ("ZN", 1), ("UB", 1)),
    "slope_ZF_UB": (("ZF", -1), ("UB", 1)),
    "fly_ZF_ZN_UB": (("ZF", -1), ("ZN", 2), ("UB", -1)),
}
SINGLE_LEADERS = tuple((root,) for root in xa1.CROSS)
MULTI_LEADERS = (("ES", "NQ"), ("ES", "CL", "6J"), xa1.CROSS)
FND_BUSINESS_DAY = pd.offsets.CustomBusinessDay(
    calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
)
PNL_COLUMNS = ("gross", "desk", "stress")
DATE_KEY = ["session_date", "instrument_id", "symbol"]

type Array = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]
type Index = npt.NDArray[np.intp]
type Json = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Rule:
    """One decision rule. A signed target weight of one is a USD 3k DV01 order."""

    leaders: tuple[str, ...]
    target: str
    lookback_min: int
    hold_min: int
    threshold_z: float
    score: str = "gap"
    gate: str = "all"
    strength: bool = False
    marks: str = "exact"
    scale: str = "historical_gaps"
    execution: str = "registered"

    @property
    def key(self) -> str:
        """Stable, unique ledger key for the rule."""
        return "|".join(
            (
                "+".join(self.leaders),
                self.target,
                f"L{self.lookback_min}",
                f"h{self.hold_min}",
                f"z{self.threshold_z:g}",
                self.score,
                self.gate,
                "strength" if self.strength else "fixed",
                self.marks,
                self.scale,
                self.execution,
            )
        )

    def describe(self) -> Json:
        """Machine-readable rule, including the direction and weight of every target leg."""
        return {
            "id": self.key,
            "leaders": self.leaders,
            "target": self.target,
            "target_legs_in_decision_size_units": dict(STRUCTURES[self.target]),
            "lookback_min": self.lookback_min,
            "holding_min": self.hold_min,
            "threshold_abs_z": self.threshold_z,
            "score": self.score,
            "gate": self.gate,
            "strength_weighted_admission": self.strength,
            "return_marks": self.marks,
            "scale": self.scale,
            "execution": self.execution,
        }


H1 = Rule(("ES",), "ZN", 5, 5, 2.0)
BETA_ZERO = replace(H1, score="beta_zero")
PLACEBO = replace(H1, score="earlier_day_placebo")
H1_SENSITIVITIES = {
    "exact_exit": replace(H1, execution="exact_exit"),
    "one_minute_delay": replace(H1, execution="delay_1min"),
    "last_known_feature_close": replace(H1, marks="last_known_within_1min"),
    "fixed_current_beta_scale": replace(H1, scale="current_beta_on_past_returns"),
    "full_gap_history": replace(H1, scale="twenty_observed_gap_days"),
}


def family_rules() -> list[Rule]:
    """The registered 324 one-sided strategy cells, in declaration order."""
    return [
        Rule(leaders, target, lag, horizon, z)
        for leaders, target, lag, horizon, z in product(
            SINGLE_LEADERS, ("ZF", "ZN", "UB"), (1, 5, 15), (1, 5, 15), (1.5, 2.5)
        )
    ]


def search_rules(registered: Sequence[Rule]) -> tuple[list[Rule], Json]:
    """Declare the exploratory grids before any results or validation enter selection."""
    breadth = [
        Rule(leaders, target, lag, horizon, z, score)
        for leaders, target, lag, horizon, z, score in product(
            SINGLE_LEADERS + MULTI_LEADERS,
            STRUCTURES,
            (5, 15),
            (5, 15, 30, 60),
            (1.5, 2.5),
            ("gap", "leader_only"),
        )
    ]
    gates = [
        Rule(leaders, target, lag, horizon, 2.0, score, gate, strength)
        for leaders, target, lag, horizon, score, (gate, strength) in product(
            (("ES",), ("CL",), MULTI_LEADERS[1], xa1.CROSS),
            ("ZN", "UB", "level_ZF_ZN_UB"),
            (5, 15),
            (5, 15, 30),
            ("gap", "leader_only"),
            (
                ("all", True),
                ("positive_stock_bond_beta", False),
                ("negative_stock_bond_beta", False),
                ("0830_release_morning", False),
                ("scheduled_FOMC_after_1430", False),
                ("neither_scheduled_FOMC_nor_0830_release", False),
            ),
        )
    ]
    aligned = [
        Rule(leaders, target, lag, horizon, z, "leader_aligned_gap")
        for leaders, target, lag, horizon, z in product(
            (("ES",), ("NQ",), ("CL",), ("6J",), *MULTI_LEADERS),
            ("ZF", "ZN", "UB", "level_ZF_ZN_UB"),
            (1, 5, 15),
            (5, 15, 30),
            (2.0, 3.5),
        )
    ]
    seen = set(registered)
    rules: list[Rule] = []
    counts = {}
    for name, grid in (("breadth", breadth), ("gates_and_strength", gates), ("aligned", aligned)):
        added = [rule for rule in grid if rule not in seen]
        if len(set(added)) != len(added):
            raise AssertionError("Exploratory grid has duplicate rules")
        rules.extend(added)
        seen.update(added)
        counts[name] = {"declared": len(grid), "new_trials": len(added)}
    return rules, counts


@dataclass(frozen=True, slots=True)
class ContractTerms:
    """Dated definition bounds, first notice, and price-point tick."""

    first_seen: date
    last_seen: date
    notice: date
    tick_points: float


def contract_terms(definitions: pd.DataFrame) -> dict[tuple[int, str], list[ContractTerms]]:
    """Match dated outright definitions by the joint instrument ID and raw symbol."""
    usable = definitions["root"].isin(xa1.ROOTS) & definitions["instrument_class"].eq("F")
    cols = ["instrument_id", "raw_symbol", "first_seen", "last_seen", "expiration"]
    cols.append("min_price_increment")
    lookup = defaultdict(list)
    notice_dates: dict[tuple[int, int], date] = {}
    for ident, symbol, first, last, expiry, tick in definitions.loc[usable, cols].itertuples(
        index=False, name=None
    ):
        if (
            pd.isna(first)
            or pd.isna(last)
            or pd.isna(expiry)
            or not math.isfinite(tick)
            or tick <= 0
        ):
            continue
        month = (expiry.year, expiry.month)
        if month not in notice_dates:
            notice_dates[month] = (expiry.replace(day=1) - FND_BUSINESS_DAY).date()
        lookup[(int(ident), str(symbol))].append(
            ContractTerms(first.date(), last.date(), notice_dates[month], float(tick))
        )
    return dict(lookup)


def dated_term(
    lookup: dict[tuple[int, str], list[ContractTerms]], ident: int, symbol: str, day: date
) -> tuple[date, float] | None:
    """Use the terms of this contract valid on its session date."""
    terms = {
        (term.notice, term.tick_points)
        for term in lookup.get((ident, symbol), ())
        if term.first_seen <= day <= term.last_seen
    }
    if len(terms) > 1:
        msg = f"Conflicting tick or first notice for {symbol} on {day}"
        raise ValueError(msg)
    return next(iter(terms), None)


def pick_contracts(
    days: pd.DatetimeIndex,
    rolls: pd.DataFrame,
    definitions: dict[tuple[int, str], list[ContractTerms]],
    root: str,
) -> tuple[pd.DataFrame, Counter[str]]:
    """Use the volume front, then its second from first notice, with no intraday switching."""
    cols = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    audit: Counter[str] = Counter()
    selected = []
    sample = rolls["session_date"].isin(days)
    if root == "TN":
        audit["before_TN_launch"] = int((days < TN_START).sum())
        sample &= rolls["session_date"].ge(TN_START)
    eligible_rows = rolls.loc[sample, cols]
    audit["missing_roll_row"] = len(days) - audit["before_TN_launch"] - len(eligible_rows)
    for day, front_id, front_symbol, second_id, second_symbol in eligible_rows.itertuples(
        index=False, name=None
    ):
        ident, symbol = int(front_id), str(front_symbol)
        term = dated_term(definitions, ident, symbol, day.date())
        if term is None:
            audit["missing_dated_front_definition"] += 1
            continue
        if term[0] <= day.date():
            if pd.isna(second_id) or pd.isna(second_symbol):
                audit["no_second_on_or_after_first_notice"] += 1
                continue
            ident, symbol = int(second_id), str(second_symbol)
            term = dated_term(definitions, ident, symbol, day.date())
            if term is None or term[0] <= day.date():
                audit["unsafe_or_undefined_second"] += 1
                continue
            audit["second_selected"] += 1
        selected.append((day, ident, symbol, term[1]))
    return pd.DataFrame(selected, columns=[*DATE_KEY, "tick_points"]), audit


@dataclass(frozen=True, slots=True)
class Panel:
    """One dated contract per New York session, minute starts stored on a fixed intraday grid."""

    opens: Array
    closes: Array
    ticks_points: Array

    def take(self, rows: slice) -> Panel:
        """Take contiguous sessions without copying the minute data."""
        return Panel(self.opens[rows], self.closes[rows], self.ticks_points[rows])


@dataclass(frozen=True, slots=True)
class Market:
    """Session grids and event flags. Price observations never bridge two session rows."""

    days: pd.DatetimeIndex
    panels: dict[str, Panel]
    scheduled_fomc: BoolArray
    realized_fomc: BoolArray
    scheduled_0830: BoolArray
    degraded: BoolArray

    def take(self, rows: slice) -> Market:
        """Partition development, or create a causal-check sample."""
        return Market(
            self.days[rows],
            {root: panel.take(rows) for root, panel in self.panels.items()},
            self.scheduled_fomc[rows],
            self.realized_fomc[rows],
            self.scheduled_0830[rows],
            self.degraded[rows],
        )

    def eligible(self, target: str) -> BoolArray:
        """Common regular-session denominator, restricted to the product's live history."""
        if any(root == "TN" for root, _ in STRUCTURES[target]):
            return self.days >= TN_START
        return np.ones(len(self.days), dtype=bool)


def validate_bars(
    bars: pd.DataFrame, cutoff: pd.Timestamp, expected_rows: int, root: str
) -> pd.DataFrame:
    """Validate UTC bar keys, dates, and price availability, then attach clock indices."""
    ts = bars["ts"]
    if len(bars) != expected_rows or str(ts.dt.tz) != "UTC" or not ts.is_monotonic_increasing:
        msg = f"Unexpected row count or non-ordered UTC timestamps for {root}"
        raise ValueError(msg)
    ny = ts.dt.tz_convert(NY)
    dates = pd.to_datetime(bars["session_date"])
    minutes = ny.dt.hour * 60 + ny.dt.minute
    if (
        dates.ge(cutoff).any()
        or not dates.eq(ny.dt.tz_localize(None).dt.normalize()).all()
        or not minutes.between(BARS_START, BARS_END - 1).all()
        or not ts.eq(ts.dt.floor("min")).all()
    ):
        msg = f"Out-of-window, off-grid or mislabeled timestamps for {root}"
        raise ValueError(msg)
    prices = bars[["open", "close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        msg = f"Nonpositive or missing open/close for {root}"
        raise ValueError(msg)
    return bars.assign(session_date=dates, minute=minutes - BARS_START)


def check_roles(bars: pd.DataFrame, rolls: pd.DataFrame, root: str) -> None:
    """Validate the extract's front/second labels against the dated roll roles."""
    roles = (
        bars[[*DATE_KEY, "is_front"]]
        .drop_duplicates()
        .merge(rolls, on="session_date", how="left", validate="many_to_one")
    )
    front = roles["instrument_id"].eq(roles["front_id"]) & roles["symbol"].eq(roles["front_symbol"])
    back = roles["instrument_id"].eq(roles["second_id"]) & roles["symbol"].eq(
        roles["second_symbol"]
    )
    if not ((roles["is_front"] & front) | (~roles["is_front"] & back)).all():
        msg = f"Bar belongs to an unexpected dated contract for {root}"
        raise ValueError(msg)


def price_panel(bars: pd.DataFrame, days: pd.DatetimeIndex, tick_points: Array, root: str) -> Panel:
    """Index bars by session and clock, preserving missing minutes as NaN."""
    identity = bars[[*DATE_KEY]].drop_duplicates()
    if identity["session_date"].duplicated().any():
        msg = f"More than one contract on the same session for {root}"
        raise ValueError(msg)
    if bars.duplicated(["session_date", "minute"]).any():
        msg = f"Duplicate minute keys for {root}"
        raise ValueError(msg)
    row = days.get_indexer(bars["session_date"])
    col = bars["minute"].to_numpy(dtype=np.intp)
    kept = (row >= 0) & (col <= SETTLE)
    opens = np.full((len(days), SETTLE + 1), np.nan)
    closes = np.full_like(opens, np.nan)
    opens[row[kept], col[kept]] = bars["open"].to_numpy()[kept]
    closes[row[kept], col[kept]] = bars["close"].to_numpy()[kept]
    return Panel(opens, closes, tick_points)


def session_calendar(manifest: Json, cutoff: pd.Timestamp) -> tuple[pd.DatetimeIndex, Json]:
    """Apply the SEAS-1 and OFI-1 regular-day and 14:59 rules on the extract calendar."""
    sessions = xa1.sessions()
    dates = pd.to_datetime(sessions["session_date"])
    if len(dates) != manifest["counts"]["sessions"] or dates.duplicated().any():
        raise ValueError("The session count does not match the extract or has duplicates")
    if dates.ge(cutoff).any() or not sessions["regular"].eq(sessions["n_bars"] > 300).all():
        raise ValueError("Unexpected holdout day or regular-session flag")
    traded_to_close = sessions["last_hm_own_date"].ge("14:59")
    chosen = sessions["regular"] & traded_to_close
    audit = {
        "extract_sessions": len(sessions),
        "nonregular_sessions": int((~sessions["regular"]).sum()),
        "regular_but_not_to_1459": int((sessions["regular"] & ~traded_to_close).sum()),
        "usable_sessions": int(chosen.sum()),
        "first_usable_date": str(dates[chosen].min().date()),
        "last_usable_date": str(dates[chosen].max().date()),
    }
    return pd.DatetimeIndex(dates[chosen].sort_values(), name="session_date"), audit


def event_flags(days: pd.DatetimeIndex, panels: dict[str, Panel]) -> Market:
    """Attach known calendar masks and the realized FOMC conditioner label."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv", parse_dates=["date"])
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv", parse_dates=["date"])
    conditions = pd.read_parquet(
        xa1.study_dir() / "dataset_condition.parquet", columns=["date", "condition"]
    )
    return Market(
        days,
        panels,
        days.isin(fomc.loc[fomc["scheduled"].eq(1), "date"]),
        days.isin(fomc["date"]),
        days.isin(bls.loc[bls["time_et"].eq("08:30"), "date"]),
        days.isin(pd.to_datetime(conditions.loc[conditions["condition"].eq("degraded"), "date"])),
    )


def load_market() -> tuple[Market, Json, Json]:
    """Read only the XA-1 extract and repository calendars, with a hard holdout boundary."""
    manifest = xa1.manifest()
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["xa1"]
    cutoff = pd.Timestamp(windows["holdout"][0])
    if manifest["study"] != "XA-1" or manifest["windows"] != windows:
        raise ValueError("Extract name or declared windows do not match XA-1")
    if manifest["span"] != [windows["development"][0], windows["holdout"][0]]:
        raise ValueError("Wrong extract boundary for XA-1")
    days, audit = session_calendar(manifest, cutoff)
    directory = xa1.study_dir()
    quality = pd.read_csv(directory / "quality.csv")
    flagged_tn_end = quality.loc[quality["root"].eq("TN") & quality["action"].eq("separate")]
    if pd.to_datetime(flagged_tn_end["date_to"]).tolist() != [TN_START - pd.Timedelta(days=1)]:
        raise ValueError("Review the extract's historical TN product-definition flag")
    rolls = pd.read_parquet(directory / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"])
    if rolls["session_date"].ge(cutoff).any() or rolls.duplicated(["root", "session_date"]).any():
        raise ValueError("Roll table has duplicates or contains the excluded holdout")
    terms = contract_terms(pd.read_parquet(directory / "instruments.parquet"))
    panels, coverage = load_panels(days, rolls, terms, cutoff, manifest["counts"])
    audit.update(
        coverage=coverage,
        extract_end_exclusive=str(cutoff.date()),
        known_outage_2014_10_03_in_regular_calendar=pd.Timestamp("2014-10-03") in days,
        holdout_trade_bars=0,
    )
    return event_flags(days, panels), windows, audit


def load_panels(
    days: pd.DatetimeIndex,
    rolls: pd.DataFrame,
    terms: dict[tuple[int, str], list[ContractTerms]],
    cutoff: pd.Timestamp,
    extract_counts: dict[str, int],
) -> tuple[dict[str, Panel], Json]:
    """Build one-contract grids and count their missing observations before backtesting."""
    panels, coverage = {}, {}
    for root in xa1.ROOTS:
        bars = validate_bars(xa1.bars_1m(root), cutoff, extract_counts[f"bars_1m/{root}"], root)
        dated_rolls = rolls.loc[rolls["root"].eq(root)]
        check_roles(bars, dated_rolls, root)
        contracts, audit = pick_contracts(days, dated_rolls, terms, root)
        clean = bars.merge(contracts[DATE_KEY], on=DATE_KEY, how="inner", validate="many_to_one")
        ticks = contracts.set_index("session_date")["tick_points"].reindex(days).to_numpy(float)
        panels[root] = price_panel(clean, days, ticks, root)
        coverage[root] = {"routed_sessions": len(contracts), **audit}
    for root in xa1.CROSS:
        bars = validate_bars(xa1.xbars_1m(root), cutoff, extract_counts[f"xbars_1m/{root}"], root)
        first = bars["session_date"].min()
        # The builder seeds the first leader date with its own volume winner. Skip it.
        clean = bars.loc[bars["session_date"].gt(first)]
        panels[root] = price_panel(clean, days, np.full(len(days), np.nan), root)
        coverage[root] = {"excluded_self_selected_first_date": str(first.date())}
    for root, panel in panels.items():
        eligible = days >= TN_START if root == "TN" else np.ones(len(days), dtype=bool)
        present = np.isfinite(panel.opens[eligible])
        coverage[root].update(
            sample_sessions=int(eligible.sum()),
            sessions_with_no_bars_0700_to_1500=int((~present.any(axis=1)).sum()),
            exact_open_fraction_at_decision_clocks=float(present[:, CLOCKS].mean()),
            exact_1459_bar_fraction=float(present[:, SETTLE - 1].mean()),
        )
    return panels, coverage


def last_bar_indices(close: Array) -> Index:
    """Locate the last completed observation through each bar index, or -1 at the start."""
    positions = np.arange(close.shape[1], dtype=np.intp)
    return np.maximum.accumulate(np.where(np.isfinite(close), positions, -1), axis=1)


def last_known(close: Array, indices: Index, clocks: Index, max_age: int | None = None) -> Array:
    """Read close marks through the supplied bar-start indices without crossing sessions."""
    latest = indices[:, clocks]
    valid = latest >= 0
    if max_age is not None:
        valid &= clocks - latest <= max_age
    marks = np.take_along_axis(close, np.maximum(latest, 0), axis=1)
    return np.where(valid, marks, np.nan)


def completed_return_pbps(close: Array, lag: int, last_within_minute: bool) -> Array:
    """Close-to-close price bps. A decision at t reads no bar starting at or after t."""
    start, end = CLOCKS - lag - 1, CLOCKS - 1
    if last_within_minute:
        previous = last_bar_indices(close)
        anchor, now = last_known(close, previous, start, 1), last_known(close, previous, end, 1)
    else:
        anchor, now = close[:, start], close[:, end]
    return 10_000 * (now / anchor - 1.0)


def decision_calendar(
    scheduled_fomc: BoolArray,
    *,
    blackout_end_minute: int = ROUND1_FOMC_END_MINUTE,
    delay_min: int = 0,
) -> BoolArray:
    """Exclude the scheduled FOMC blackout at the decision or shifted fill clock."""
    clocks = WALL_CLOCKS + delay_min
    fomc_interval = (clocks >= 13 * 60 + 59) & (clocks <= blackout_end_minute)
    return ~(scheduled_fomc[:, None] & fomc_interval)


def prior_sum(by_day: Array) -> Array:
    """Sum over the preceding 20 regular sessions. The current row is excluded."""
    prefix = np.concatenate((np.zeros_like(by_day[:1]), np.cumsum(by_day, axis=0)), axis=0)
    start = np.maximum(0, np.arange(len(by_day)) - HISTORY)
    return prefix[:-1] - prefix[start]


def sample_sd(total: Array, squares: Array, count: Array, available: BoolArray) -> Array:
    """Sample standard deviation around the historical mean, with explicit minimum samples."""
    with np.errstate(invalid="ignore", divide="ignore"):
        variance = (squares - total**2 / count) / (count - 1.0)
        return np.where(available & (count > 1) & (variance > 0), np.sqrt(variance), np.nan)


def prior_sd(values: Array, allowed: BoolArray, min_days: int = MIN_HISTORY) -> Array:
    """Pooled standard deviation of finite, allowed previous-day minute values."""
    valid = allowed & np.isfinite(values)
    clean = np.where(valid, values, 0.0)
    n = valid.sum(axis=1).astype(float)
    days = prior_sum((n > 0).astype(float))
    return sample_sd(
        prior_sum(clean.sum(axis=1)),
        prior_sum((clean**2).sum(axis=1)),
        prior_sum(n),
        days >= min_days,
    )


@dataclass(frozen=True, slots=True)
class Moments:
    """Prior paired sums for an intercept OLS or a fixed-slope residual variance."""

    n: Array
    days: Array
    x_sum: Array
    y_sum_bp: Array
    xx: Array
    xy: Array
    yy_bp2: Array


def paired_moments(x_pbps: Array, y_bp: Array, allowed: BoolArray) -> Moments:
    """Use complete leader/target pairs and accumulate sums strictly before the current day."""
    paired = allowed & np.isfinite(y_bp) & np.isfinite(x_pbps).all(axis=2)
    x = np.where(paired[..., None], x_pbps, 0.0)
    y = np.where(paired, y_bp, 0.0)
    n = paired.sum(axis=1).astype(float)
    return Moments(
        prior_sum(n),
        prior_sum((n > 0).astype(float)),
        prior_sum(x.sum(axis=1)),
        prior_sum(y.sum(axis=1)),
        prior_sum(np.einsum("dmk,dml->dkl", x, x)),
        prior_sum(np.einsum("dmk,dm->dk", x, y)),
        prior_sum(np.einsum("dm,dm->d", y, y)),
    )


def prior_beta(x_pbps: Array, y_bp: Array, allowed: BoolArray, lag: int) -> Array:
    """Fit OLS slopes in target bp per leader pbps on non-overlapping prior-session pairs."""
    nonoverlap = (CLOCKS - CLOCKS[0]) % lag == 0
    moments = paired_moments(x_pbps[:, nonoverlap], y_bp[:, nonoverlap], allowed[:, nonoverlap])
    n = np.maximum(moments.n, 1)
    average_x = moments.x_sum / n[:, None]
    centered_xx = moments.xx - average_x[..., None] * moments.x_sum[:, None, :]
    centered_xy = moments.xy - average_x * moments.y_sum_bp[:, None]
    n_leaders = x_pbps.shape[2]
    beta = np.full((len(y_bp), n_leaders), np.nan)
    history = (moments.days >= MIN_HISTORY) & (moments.n > n_leaders + 1)
    if n_leaders == 1:
        valid = history & (centered_xx[:, 0, 0] > 0)
        beta[valid, 0] = centered_xy[valid, 0] / centered_xx[valid, 0, 0]
    elif history.any():
        eigenvalues = np.linalg.eigvalsh(centered_xx[history])
        full_rank = eigenvalues[:, 0] > np.maximum(eigenvalues[:, -1], 0.0) * 1e-12
        valid_rows = np.flatnonzero(history)[full_rank]
        beta[valid_rows] = np.linalg.solve(
            centered_xx[valid_rows], centered_xy[valid_rows, :, None]
        )[:, :, 0]
    return beta


def current_beta_scale(x_pbps: Array, y_bp: Array, allowed: BoolArray, beta: Array) -> Array:
    """Sensitivity: apply today's known slopes to all of the previous 20 sessions' returns."""
    m = paired_moments(x_pbps, y_bp, allowed)
    total_bp = np.einsum("dk,dk->d", beta, m.x_sum) - m.y_sum_bp
    squares_bp2 = (
        np.einsum("dk,dkl,dl->d", beta, m.xx, beta)
        - 2 * np.einsum("dk,dk->d", beta, m.xy)
        + m.yy_bp2
    )
    return sample_sd(total_bp, squares_bp2, m.n, m.days >= MIN_HISTORY)


def earlier_day_rows(n: int) -> Index:
    """Draw one causal predecessor for each day, shared across every clock on that day."""
    day = np.arange(n)
    choices = np.random.default_rng(PLACEBO_SEED).random(n)
    offsets = (choices * np.minimum(day, HISTORY)).astype(np.intp) + 1
    return day - offsets


@dataclass(frozen=True, slots=True)
class Signal:
    """Score and normalization in bp, standardized z, and an optional leader-agreement mask."""

    beta: Array
    value_bp: Array
    scale_bp: Array
    z: Array
    agreement: BoolArray | None = None


def signal_scores(
    x_pbps: Array, y_bp: Array, allowed: BoolArray, lag: int, modes: set[tuple[str, str]]
) -> dict[tuple[str, str], Signal]:
    """Compute requested gap, placebo, stand-alone leader or pure-reversal signals."""
    beta = prior_beta(x_pbps, y_bp, allowed, lag)
    implied_bp = np.einsum("dmk,dk->dm", x_pbps, beta)
    gap_bp = implied_bp - y_bp
    values = {"gap": gap_bp, "leader_aligned_gap": gap_bp, "leader_only": implied_bp}
    if any(score == "earlier_day_placebo" for score, _ in modes):
        shuffled = x_pbps[earlier_day_rows(len(y_bp))]
        shuffled[0] = np.nan
        values["earlier_day_placebo"] = np.einsum("dmk,dk->dm", shuffled, beta) - y_bp
    if any(score == "beta_zero" for score, _ in modes):
        values["beta_zero"] = -y_bp
    agreement = None
    if any(score == "leader_aligned_gap" for score, _ in modes):
        leader_z = implied_bp / prior_sd(implied_bp, allowed)[:, None]
        agreement = (np.sign(implied_bp) == np.sign(gap_bp)) & (np.abs(leader_z) >= 1)
    result = {}
    for mode in sorted(modes):
        score, scale = mode
        value = values[score]
        if scale == "current_beta_on_past_returns":
            sigma_bp = current_beta_scale(x_pbps, y_bp, allowed, beta)
        else:
            min_days = HISTORY if scale == "twenty_observed_gap_days" else MIN_HISTORY
            sigma_bp = prior_sd(value, allowed, min_days)
        slopes = np.zeros_like(beta) if score == "beta_zero" else beta
        mask = agreement if score == "leader_aligned_gap" else None
        result[mode] = Signal(slopes, value, sigma_bp, value / sigma_bp[:, None], mask)
    return result


def entry_candidates(
    rule: Rule, signal: Signal, allowed: BoolArray, gate: BoolArray, rng_uniform: Array
) -> BoolArray:
    """Orders requested from a flat position, without looking at any entry or exit bar."""
    magnitude = np.abs(signal.z)
    candidates = allowed & gate & (magnitude >= rule.threshold_z)
    if signal.agreement is not None:
        candidates &= signal.agreement
    if rule.strength:
        probability = np.minimum(1.0, 0.25 + (magnitude - rule.threshold_z) / 2.5)
        candidates &= rng_uniform < probability
    return candidates


def nonoverlap_entries(candidates: BoolArray, hold_min: int) -> tuple[Index, Index]:
    """Pick earliest fillable signals while flat, advancing by trade ordinal across dates."""
    if hold_min == 1:
        return candidates.nonzero()
    width = candidates.shape[1]
    clocks = np.arange(width, dtype=np.int16)
    hits = np.where(candidates, clocks, width).astype(np.int16, copy=False)
    next_hit = np.minimum.accumulate(hits[:, ::-1], axis=1)[:, ::-1]
    rows = np.flatnonzero(next_hit[:, 0] < width)
    cols = next_hit[rows, 0].astype(np.intp)
    picked_rows, picked_cols = [], []
    while rows.size:
        picked_rows.append(rows)
        picked_cols.append(cols)
        advance = cols + hold_min
        inside = advance < width
        rows = rows[inside]
        cols = next_hit[rows, advance[inside]].astype(np.intp)
        exists = cols < width
        rows, cols = rows[exists], cols[exists]
    if not picked_rows:
        return np.empty(0, dtype=np.intp), np.empty(0, dtype=np.intp)
    return np.concatenate(picked_rows), np.concatenate(picked_cols)


@dataclass(frozen=True, slots=True)
class Fills:
    """Entry availability and marked forward P&L in units of the USD 3k DV01 order."""

    in_session: BoolArray
    can_fill: BoolArray
    long_bp: Array
    stress_bp: Array
    used_exit_fallback: BoolArray


def leg_fills(
    panel: Panel, last_indices: Index, entry_clock: Index, exit_clock: Index, root: str
) -> tuple[Array, Array, BoolArray, BoolArray]:
    """Use the exact entry open and exact exit open or last completed close before exit."""
    entry = panel.opens[:, entry_clock]
    exit_open = panel.opens[:, exit_clock]
    fallback = ~np.isfinite(exit_open)
    exit_close = last_known(panel.closes, last_indices, exit_clock - 1)
    mark = np.where(fallback, exit_close, exit_open)
    forward_bp = (mark / entry - 1.0) * (10_000 / DURATION[root])
    stress_points = panel.ticks_points[:, None] + STRESS_FEE_USD / POINT_USD[root]
    stress_bp = stress_points / entry * (10_000 / DURATION[root])
    return forward_bp, stress_bp, np.isfinite(entry), fallback


@dataclass(frozen=True, slots=True)
class Evaluation:
    """Filled strategy tickets with their session/clock keys and three P&L series."""

    days: pd.DatetimeIndex
    eligible: BoolArray
    score_days: BoolArray
    row: Index
    clock: Index
    pnl_bp: Array
    fallback: BoolArray
    candidate_count: Index
    unfillable_count: Index
    excluded_fallback_count: Index

    def daily(self, pnl_column: int) -> Array:
        """Total reference bp per session, with zeros on eligible sessions without fills."""
        return np.bincount(self.row, self.pnl_bp[:, pnl_column], minlength=len(self.days))

    def take(self, days: BoolArray, clocks: BoolArray | None = None) -> Evaluation:
        """Restrict the reporting denominator or partition trades by decision-clock band."""
        eligible = self.eligible & days
        mask = eligible[self.row]
        if clocks is not None:
            mask &= clocks[self.clock]
        return replace(
            self,
            eligible=eligible,
            row=self.row[mask],
            clock=self.clock[mask],
            pnl_bp=self.pnl_bp[mask],
            fallback=self.fallback[mask],
        )


def simulate(
    market: Market, rule: Rule, signal: Signal, intent: BoolArray, fills: Fills, *, cost_bp: float
) -> Evaluation:
    """Submit from flat and charge two orders for every fill while honoring planned deadlines."""
    eligible = market.eligible(rule.target)
    candidates = intent & fills.in_session & eligible[:, None]
    row, clock = nonoverlap_entries(candidates & fills.can_fill, rule.hold_min)
    fallback = fills.used_exit_fallback[row, clock]
    excluded = np.zeros(len(market.days), dtype=np.intp)
    if rule.execution == "exact_exit":
        # Restrict marks only after simulating inventory and the attempted fill at t.
        excluded = np.bincount(row[fallback], minlength=len(market.days))
        row, clock, fallback = row[~fallback], clock[~fallback], fallback[~fallback]
    gross_bp = np.sign(signal.z[row, clock]) * fills.long_bp[row, clock]
    stress_bp = fills.stress_bp[row, clock]
    if not np.isfinite(gross_bp).all() or not np.isfinite(stress_bp).all():
        raise ValueError("A filled entry has no valid dated stress tick or in-session exit mark")
    pnl_bp = np.column_stack((gross_bp, gross_bp - cost_bp, gross_bp - stress_bp))
    return Evaluation(
        market.days,
        eligible,
        np.isfinite(signal.z).any(axis=1),
        row,
        clock,
        pnl_bp,
        fallback,
        candidates.sum(axis=1),
        (candidates & ~fills.can_fill).sum(axis=1),
        excluded,
    )


def fixed_costs(
    models: dict[str, desk_cost.DeskCost], targets: Sequence[str] | None = None
) -> dict[str, float]:
    """Use two desk orders per leg at the specified size, inside its calibrated range."""
    costs = {}
    for target in STRUCTURES if targets is None else targets:
        round_trip_bp = 0.0
        for root, weight in STRUCTURES[target]:
            model = models[root]
            size_k = abs(weight) * ORDER_DV01_USD / 1_000
            if not model.dv01_min_k <= size_k <= model.dv01_max_k:
                msg = f"Decision size for {root} in {target} is outside the fitted desk range"
                raise ValueError(msg)
            round_trip_bp += abs(weight) * model.round_trip_bp(size_k)
        costs[target] = round_trip_bp
    return costs


class Lab:
    """Run a declared rule list on one prefix of the extract, reusing identical input grids."""

    def __init__(
        self,
        market: Market,
        cost_bp: dict[str, float],
        *,
        fomc_blackout_end_minute: int | None = None,
    ) -> None:
        self.market = market
        self.cost_bp = cost_bp
        end_minute = (
            ROUND1_FOMC_END_MINUTE if fomc_blackout_end_minute is None else fomc_blackout_end_minute
        )
        self.allowed = decision_calendar(market.scheduled_fomc, blackout_end_minute=end_minute)
        self.delayed_entry_allowed = (
            self.allowed
            if fomc_blackout_end_minute is None
            else decision_calendar(
                market.scheduled_fomc, blackout_end_minute=end_minute, delay_min=1
            )
        )
        self.uniform = np.random.default_rng(THINNING_SEED).random(self.allowed.shape)
        self.marks: dict[tuple[str, int, bool], Array] = {}
        self.last_indices = {
            root: last_bar_indices(panel.closes)
            for root, panel in market.panels.items()
            if root in xa1.ROOTS
        }
        self.regime: dict[int, Array] = {}

    def return_pbps(self, root: str, lag: int, asof: bool) -> Array:
        """Cache causal close-to-close price bps by instrument, lookback and mark policy."""
        key = (root, lag, asof)
        if key not in self.marks:
            self.marks[key] = completed_return_pbps(self.market.panels[root].closes, lag, asof)
        return self.marks[key]

    def target_bp(self, target: str, lag: int, asof: bool) -> Array:
        """Sum signed fixed-DV01 leg moves, with bond-price gains positive for a long."""
        return sum(
            (weight / DURATION[root]) * self.return_pbps(root, lag, asof)
            for root, weight in STRUCTURES[target]
        )

    def gate(self, rule: Rule) -> BoolArray:
        """A calendar- or price-known filter at the requested decision clock."""
        name = rule.gate
        if name == "all":
            return np.ones((1, 1), dtype=bool)
        if name == "0830_release_morning":
            return self.market.scheduled_0830[:, None] & (WALL_CLOCKS < 10 * 60 + 30)
        if name == "scheduled_FOMC_after_1430":
            return self.market.scheduled_fomc[:, None] & (WALL_CLOCKS > 14 * 60 + 30)
        if name == "neither_scheduled_FOMC_nor_0830_release":
            return ~(self.market.scheduled_0830 | self.market.scheduled_fomc)[:, None]
        lag = rule.lookback_min
        if lag not in self.regime:
            es = self.return_pbps("ES", lag, False)[..., None]
            self.regime[lag] = prior_beta(es, self.target_bp("ZN", lag, False), self.allowed, lag)
        if name == "positive_stock_bond_beta":
            return self.regime[lag] > 0
        if name == "negative_stock_bond_beta":
            return self.regime[lag] < 0
        msg = f"Unrecognized gate {name}"
        raise ValueError(msg)

    def fills(self, target: str, hold_min: int, delay_min: int = 0) -> Fills:
        """Compute long and stress payoff grids without conditioning orders on exit prices."""
        entry = CLOCKS + delay_min
        deadline = entry + hold_min
        expiry = np.minimum(deadline, SETTLE)
        forward_bp, stress_bp = np.zeros(self.allowed.shape), np.zeros(self.allowed.shape)
        can_fill = np.ones(self.allowed.shape, dtype=bool)
        fallback = np.zeros_like(can_fill)
        for root, weight in STRUCTURES[target]:
            leg_bp, stressed_bp, traded, used_fallback = leg_fills(
                self.market.panels[root], self.last_indices[root], entry, expiry, root
            )
            forward_bp += weight * leg_bp
            stress_bp += abs(weight) * stressed_bp
            can_fill &= traded
            fallback |= used_fallback
        return Fills(deadline <= SETTLE, can_fill, forward_bp, stress_bp, fallback)

    def score_group(self, group: Sequence[Rule]) -> dict[tuple[str, str], Signal]:
        """Score rules sharing a target, lookback, leaders and mark policy."""
        rule = group[0]
        asof = rule.marks != "exact"
        x = np.stack([self.return_pbps(root, rule.lookback_min, asof) for root in rule.leaders], 2)
        return signal_scores(
            x,
            self.target_bp(rule.target, rule.lookback_min, asof),
            self.allowed,
            rule.lookback_min,
            {(s.score, s.scale) for s in group},
        )

    def run(self, rules: Sequence[Rule]) -> Iterator[tuple[Rule, Evaluation]]:
        """Use vectorized minute operations and yield each rule's daily and per-trade outcomes."""
        by_target = defaultdict(lambda: defaultdict(list))
        for rule in rules:
            by_target[rule.target][(rule.leaders, rule.lookback_min, rule.marks)].append(rule)
        for target, groups in by_target.items():
            fills: dict[tuple[int, int], Fills] = {}
            for group in groups.values():
                signals = self.score_group(group)
                for rule in group:
                    horizon = (rule.hold_min, int(rule.execution == "delay_1min"))
                    if horizon not in fills:
                        fills[horizon] = self.fills(target, *horizon)
                    signal = signals[(rule.score, rule.scale)]
                    intent = entry_candidates(
                        rule, signal, self.allowed, self.gate(rule), self.uniform
                    )
                    if horizon[1]:
                        intent &= self.delayed_entry_allowed
                    yield (
                        rule,
                        simulate(
                            self.market,
                            rule,
                            signal,
                            intent,
                            fills[horizon],
                            cost_bp=self.cost_bp[target],
                        ),
                    )


def lag_count(n: int) -> int:
    """Bartlett Newey-West lag convention for daily observations."""
    return math.floor(4 * (n / 100) ** (2 / 9))


def hac_se(influence: Array) -> float:
    """Newey-West standard error of a sample mean or a linearized ratio estimate."""
    n = len(influence)
    if n < 10:
        return math.nan
    centered = influence - influence.mean()
    lag = lag_count(n)
    variance = float(centered @ centered)
    for shift in range(1, lag + 1):
        weight = 1 - shift / (lag + 1)
        variance += 2 * weight * float(centered[shift:] @ centered[:-shift])
    return math.sqrt(variance) / n if variance > 0 else math.nan


def estimate(mean: float, influence: Array, unit: str) -> Json:
    """Two-sided HAC test and 95% interval using daily time order."""
    n, se = len(influence), hac_se(influence)
    t_value = mean / se
    half_width = float(stats.t.ppf(0.975, n - 1)) * se
    return {
        "estimate": mean,
        "unit": unit,
        "ci95": [mean - half_width, mean + half_width],
        "n_session_observations": n,
        "nw_lag": lag_count(n),
        "nw_t": t_value,
        "p_two_sided": float(2 * stats.t.sf(abs(t_value), n - 1)),
    }


def mean_or_nan(x: Array) -> float:
    """Sample mean, undefined on the empty sample."""
    return float(x.mean()) if x.size else math.nan


def concentration(daily_bp: Array, days: pd.DatetimeIndex) -> Json:
    """Daily tail contributions and exact leave-one-session-out HAC t range."""
    if not len(days):
        return {}
    largest = int(np.abs(daily_bp).argmax())
    best = int(daily_bp.argmax())
    q05, q95 = np.quantile(daily_bp, [0.05, 0.95])
    high_abs = np.sort(np.abs(daily_bp))
    total_abs = float(high_abs.sum())
    t_values = [desk_cost.nw_t(np.delete(daily_bp, i)) for i in range(len(days))]
    finite_t = [value for value in t_values if math.isfinite(value)]

    def day_pnl(i: int) -> Json:
        return {
            "date": str(days[i].date()),
            "pnl_bp": float(daily_bp[i]),
            "pnl_usd": float(daily_bp[i] * ORDER_DV01_USD),
            "mean_without_bp_per_day": mean_or_nan(np.delete(daily_bp, i)),
            "mean_without_usd_per_day": mean_or_nan(np.delete(daily_bp, i)) * ORDER_DV01_USD,
        }

    return {
        "median_bp_per_day": float(np.median(daily_bp)),
        "median_usd_per_day": float(np.median(daily_bp) * ORDER_DV01_USD),
        "winsor_5pct_mean_bp_per_day": float(daily_bp.clip(q05, q95).mean()),
        "winsor_5pct_mean_usd_per_day": float(daily_bp.clip(q05, q95).mean() * ORDER_DV01_USD),
        "largest_abs_day": day_pnl(largest),
        "largest_winning_day": day_pnl(best),
        "top5_abs_day_share_of_abs_pnl": float(high_abs[-5:].sum()) / total_abs
        if total_abs
        else None,
        "leave_one_out_nw_t_range": [min(finite_t), max(finite_t)] if finite_t else [None, None],
    }


def pnl_metrics(daily_bp: Array, trades_bp: Array) -> Json:
    """Daily risk and inference, with realized trade-level mean and hit rate."""
    mean_bp = mean_or_nan(daily_bp)
    n = len(daily_bp)
    sd_bp = float(daily_bp.std(ddof=1)) if n > 1 else math.nan
    t_value = desk_cost.nw_t(daily_bp)
    return {
        "mean_bp_per_trade": mean_or_nan(trades_bp),
        "mean_bp_per_day": mean_bp,
        "mean_usd_per_day": mean_bp * ORDER_DV01_USD,
        "nw_t": t_value,
        "nw_lag": lag_count(n),
        "p_one_sided_positive": float(stats.t.sf(t_value, n - 1)),
        "annual_sharpe": mean_bp / sd_bp * math.sqrt(SESSIONS_PER_YEAR) if sd_bp > 0 else math.nan,
        "hit_rate_per_trade": float((trades_bp > 0).mean()) if len(trades_bp) else math.nan,
    }


def summary(evaluation: Evaluation, *, detail: bool = False) -> Json:
    """Aggregate tickets and daily P&L on the explicitly eligible session denominator."""
    eligible = evaluation.eligible
    days = evaluation.days[eligible]
    n, n_trades = len(days), len(evaluation.row)
    n_trade_days = np.unique(evaluation.row).size
    result: Json = {
        "days": n,
        "score_available_days": int((eligible & evaluation.score_days).sum()),
        "trade_days": n_trade_days,
        "flat_days": n - n_trade_days,
        "trades": n_trades,
        "trades_per_day": n_trades / n if n else math.nan,
        "exit_fallback_trades": int(evaluation.fallback.sum()),
    }
    for col, name in enumerate(PNL_COLUMNS):
        daily_bp = evaluation.daily(col)[eligible]
        block = pnl_metrics(daily_bp, evaluation.pnl_bp[:, col])
        if detail:
            mean_bp = block["mean_bp_per_day"]
            block["ci95_mean_bp_per_day"] = estimate(mean_bp, daily_bp, "bp/day")["ci95"]
            block["concentration"] = concentration(daily_bp, days)
        result[name] = block
    return result


def window_masks(days: pd.DatetimeIndex, declared: Json) -> dict[str, BoolArray]:
    """Return separate registered development and validation reporting masks."""
    out = {}
    for window in ("development", "validation"):
        start, end = map(pd.Timestamp, declared[window])
        out[window] = (days >= start) & (days <= end)
    if (out["development"] & out["validation"]).any() or not (
        out["development"] | out["validation"]
    ).all():
        raise ValueError("Market dates do not partition into the two declared windows")
    return out


def window_summaries(
    evaluation: Evaluation, masks: dict[str, BoolArray], *, detail: bool = False
) -> Json:
    """Summarize the two windows separately, retaining unfilled and mark-audit counts."""
    out = {}
    for name, mask in masks.items():
        sub = evaluation.take(mask)
        result = summary(sub, detail=detail)
        if detail:
            eligible = sub.eligible
            result["order_and_mark_audit"] = {
                "signals_before_inventory_check": int(sub.candidate_count[eligible].sum()),
                "no_exact_entry_before_inventory_check": int(sub.unfillable_count[eligible].sum()),
                "fallback_trades_excluded_from_exact_exit_audit": int(
                    sub.excluded_fallback_count[eligible].sum()
                ),
            }
        out[name] = result
    return out


def by_year(evaluation: Evaluation, masks: dict[str, BoolArray]) -> Json:
    """Gross, desk and stress annually, without combining windows or dropping flat days."""
    return {
        name: {
            str(year): summary(evaluation.take(mask & (evaluation.days.year == year)))
            for year in sorted(evaluation.days[mask].year.unique())
        }
        for name, mask in masks.items()
    }


def paired_pnl(
    left: Evaluation, right: Evaluation, masks: dict[str, BoolArray], both_scored: bool = True
) -> Json:
    """Contrast strategies on common sessions, with HAC on their signed daily differences."""
    eligible = left.eligible & right.eligible
    if both_scored:
        eligible &= left.score_days & right.score_days
    out = {}
    for window, mask in masks.items():
        keep = mask & eligible
        out[window] = {}
        for i, name in enumerate(PNL_COLUMNS):
            delta_bp = (left.daily(i) - right.daily(i))[keep]
            fit = estimate(mean_or_nan(delta_bp), delta_bp, "bp/day")
            fit["estimate_usd_per_day"] = fit["estimate"] * ORDER_DV01_USD
            if name == "desk":
                fit["concentration"] = concentration(delta_bp, left.days[keep])
            out[window][name] = fit
    return out


def ratio_influence(total_bp: Array, denominator: Array) -> tuple[float, Array]:
    """Estimate a daily-clustered ratio of totals and its centered influence series."""
    average_count = mean_or_nan(denominator)
    if not average_count > 0:
        return math.nan, np.full_like(total_bp, np.nan)
    mean_bp = float(total_bp.mean()) / average_count
    return mean_bp, (total_bp - mean_bp * denominator) / average_count


def conditioner(
    h1: Evaluation,
    mask: BoolArray,
    left: BoolArray,
    right: BoolArray,
    *,
    per_trade: bool,
) -> Json:
    """Contrast H1 cohorts with day-level HAC, including calendar gaps between cohort days."""
    block = h1.take(h1.score_days & mask)
    if per_trade:
        left_pnl = block.take(block.eligible, left)
        right_pnl = block.take(block.eligible, right)
        dl = np.bincount(left_pnl.row, minlength=len(block.days))
        dr = np.bincount(right_pnl.row, minlength=len(block.days))
        unit = "bp/trade"
    else:
        left_pnl = block.take(left)
        right_pnl = block.take(right)
        dl, dr = left_pnl.eligible, right_pnl.eligible
        unit = "bp/day"
    # For ratio HAC, days outside a cohort contribute zero numerator and denominator.
    eligible = block.eligible
    result: Json = {"left": summary(left_pnl), "right": summary(right_pnl), "contrasts": {}}
    for index, label in enumerate(PNL_COLUMNS):
        m1, u1 = ratio_influence(left_pnl.daily(index)[eligible], dl[eligible].astype(float))
        m2, u2 = ratio_influence(right_pnl.daily(index)[eligible], dr[eligible].astype(float))
        result["contrasts"][label] = estimate(m1 - m2, u1 - u2, unit)
    return result


def conditioning_tests(lab: Lab, evaluation: Evaluation, masks: dict[str, BoolArray]) -> list[Json]:
    """The six registered two-sided contrasts, using executed H1 trades only."""
    es_pbps = lab.return_pbps("ES", H1.lookback_min, False)
    beta = prior_beta(es_pbps[..., None], lab.target_bp("ZN", 5, False), lab.allowed, 5)[:, 0]
    sampled = (CLOCKS - CLOCKS[0]) % H1.lookback_min == 0
    vol_pbps = prior_sd(es_pbps, lab.allowed & sampled)
    vol_median = pd.Series(vol_pbps).shift(1).expanding(min_periods=HISTORY).median().to_numpy()
    vol_known = np.isfinite(vol_pbps) & np.isfinite(vol_median)
    morning = WALL_CLOCKS < 10 * 60 + 30
    midday = (WALL_CLOCKS >= 10 * 60 + 30) & (WALL_CLOCKS < 13 * 60 + 30)
    late = WALL_CLOCKS >= 13 * 60 + 30
    market = lab.market
    groups = (
        ("positive_minus_negative_h1_beta", beta > 0, beta < 0, False),
        ("0830_release_minus_other_days", market.scheduled_0830, ~market.scheduled_0830, False),
        ("realized_fomc_minus_other_days", market.realized_fomc, ~market.realized_fomc, False),
        ("morning_minus_midday", morning, midday, True),
        ("late_minus_midday", late, midday, True),
        (
            "high_minus_low_trailing_leader_vol",
            vol_known & (vol_pbps > vol_median),
            vol_known & (vol_pbps <= vol_median),
            False,
        ),
    )
    return [
        {
            "id": name,
            "test": "two_sided",
            **{
                window: conditioner(evaluation, mask, left, right, per_trade=per_trade)
                for window, mask in masks.items()
            },
        }
        for name, left, right, per_trade in groups
    ]


def holm(p_values: Sequence[float]) -> Array:
    """Joint Holm step-down correction, retaining undefined tests conservatively at p=1."""
    p = np.asarray(p_values, dtype=float)
    p = np.where(np.isfinite(p), p, 1.0)
    order = np.argsort(p, kind="stable")
    adjusted = np.empty_like(p)
    adjusted[order] = np.minimum(1.0, np.maximum.accumulate(p[order] * np.arange(len(p), 0, -1)))
    return adjusted


def deflated_sharpe(daily_bp: Array, trial_sharpes_annual: Sequence[float]) -> Json:
    """Bailey and López de Prado (2014) DSR using the empirical variance of trial Sharpes."""
    n_trials = len(trial_sharpes_annual)
    sr_grid = np.array(trial_sharpes_annual) / math.sqrt(SESSIONS_PER_YEAR)
    finite = sr_grid[np.isfinite(sr_grid)]
    variance = float(finite.var(ddof=1)) if len(finite) > 1 else math.nan
    expected_max = math.sqrt(variance) * (
        (1.0 - np.euler_gamma) * float(stats.norm.isf(1.0 / n_trials))
        + np.euler_gamma * float(stats.norm.isf(1.0 / (n_trials * math.e)))
    )
    result = {
        "n_trials": n_trials,
        "finite_trial_sharpes": len(finite),
        "cross_sectional_daily_sharpe_variance": variance,
        "expected_max_daily_sharpe": expected_max,
        "n_daily_observations": len(daily_bp),
    }
    sd_bp = float(daily_bp.std(ddof=1))
    if not sd_bp > 0:
        return {**result, "probability": None}
    sr = float(daily_bp.mean()) / sd_bp
    skew = float(stats.skew(daily_bp, bias=False))
    kurtosis = float(stats.kurtosis(daily_bp, fisher=False, bias=False))
    denominator = math.sqrt(1.0 - skew * sr + (kurtosis - 1.0) * sr**2 / 4.0)
    z = (sr - expected_max) * math.sqrt(len(daily_bp) - 1) / denominator
    return {
        **result,
        "probability": float(stats.norm.cdf(z)),
        "log_probability": float(stats.norm.logcdf(z)),
        "daily_sharpe": sr,
        "skewness": skew,
        "pearson_kurtosis": kurtosis,
    }


def fixture_checks() -> None:
    """Check exact feature timing, fallback exits, greedy occupancy, and trailing moments."""
    k = int(CLOCKS[0])
    price = np.full((1, SETTLE + 1), 100.0)
    price[0, k - 1] = 101.0
    price[0, k] = 8_000.0
    marks_pbps = completed_return_pbps(price, 5, False)
    np.testing.assert_allclose(marks_pbps[0, 0], 100.0)
    start, deadline = np.array([k]), np.array([k + 5])
    opens, closes = np.full_like(price, 100.0), np.full_like(price, 102.0)
    opens[0, k + 5] = 103.0
    closes[0, k + 5] = 104.0
    panel = Panel(opens, closes, np.array([1 / 64]))
    gross_bp, _, entry_present, fallback = leg_fills(
        panel, last_bar_indices(closes), start, deadline, "ZN"
    )
    assert entry_present[0, 0]
    assert not fallback[0, 0]
    np.testing.assert_allclose(gross_bp[0, 0], 300.0 / DURATION["ZN"])
    opens[0, k + 5] = np.nan
    gross_bp, _, _, fallback = leg_fills(panel, last_bar_indices(closes), start, deadline, "ZN")
    assert fallback[0, 0]
    np.testing.assert_allclose(gross_bp[0, 0], 200.0 / DURATION["ZN"])
    candidate = np.zeros((2, 11), dtype=bool)
    candidate[0, [0, 1, 2, 5, 7, 10]] = True
    candidate[1, [3, 6, 8]] = True
    rows, cols = nonoverlap_entries(candidate, 5)
    np.testing.assert_array_equal(cols[rows == 0], [0, 5, 10])
    np.testing.assert_array_equal(cols[rows == 1], [3, 8])
    allowed = decision_calendar(np.array([True, False]))
    assert WALL_CLOCKS[0] == 8 * 60 + 35
    assert WALL_CLOCKS[-1] == 14 * 60 + 55
    np.testing.assert_array_equal(WALL_CLOCKS[~allowed[0]], np.arange(13 * 60 + 59, 14 * 60 + 31))
    assert allowed[1].all()

    rng = np.random.default_rng(93)
    x = rng.normal(size=(45, len(CLOCKS), 1))
    y = 1.8 * x[..., 0] + 3.0 + rng.normal(size=x.shape[:2])
    schedule = np.ones(x.shape[:2], dtype=bool)
    s = signal_scores(x, y, schedule, 5, {("gap", "historical_gaps")})[("gap", "historical_gaps")]
    fit_day = 30
    reference_x = x[fit_day - HISTORY : fit_day, ::5, 0].ravel()
    reference_y = y[fit_day - HISTORY : fit_day, ::5].ravel()
    ref_slope = np.polyfit(reference_x, reference_y, 1)[0]
    ref_sd_bp = np.std(s.value_bp[fit_day - HISTORY : fit_day], ddof=1)
    np.testing.assert_allclose(s.beta[fit_day, 0], ref_slope, atol=1e-12)
    np.testing.assert_allclose(s.scale_bp[fit_day], ref_sd_bp, atol=1e-12)
    np.testing.assert_allclose(s.value_bp[fit_day], ref_slope * x[fit_day, :, 0] - y[fit_day])
    assert np.isnan(s.beta[MIN_HISTORY - 1, 0])
    assert np.isnan(s.scale_bp[2 * MIN_HISTORY - 1])
    np.testing.assert_allclose(
        estimate(float(reference_x.mean()), reference_x, "pbps")["nw_t"],
        desk_cost.nw_t(reference_x),
    )
    np.testing.assert_allclose(holm([0.02, 0.01, 0.2]), [0.04, 0.03, 0.2])


def library_causality_check(lookback_min: int = 5, n_leaders: int = 2) -> None:
    """Use the repository corruption, truncation and purity checks on each scoring mode."""
    days = pd.date_range("2018-01-02", periods=53, freq="B")
    clock_offsets = BARS_START + np.arange(SETTLE + 1)
    local = days.to_numpy()[:, None] + clock_offsets.astype("timedelta64[m]")
    utc = pd.DatetimeIndex(local.ravel()).tz_localize(NY).tz_convert("UTC")
    rng = np.random.default_rng(93)
    n_columns = n_leaders + 1
    source = pd.DataFrame(np.exp(rng.normal(0, 0.003, (len(utc), n_columns))) * 100, index=utc)
    calendar = decision_calendar(np.zeros(len(days), dtype=bool))
    shape = (len(days), SETTLE + 1)
    modes = {
        ("gap", "historical_gaps"),
        ("gap", "current_beta_on_past_returns"),
        ("gap", "twenty_observed_gap_days"),
        ("beta_zero", "historical_gaps"),
        ("earlier_day_placebo", "historical_gaps"),
        ("leader_only", "historical_gaps"),
        ("leader_aligned_gap", "historical_gaps"),
    }

    def factor_fn(frame: pd.DataFrame) -> pd.DataFrame:
        marks = frame.reindex(utc).to_numpy().reshape(*shape, n_columns)
        returns = [
            completed_return_pbps(marks[:, :, i], lookback_min, False) for i in range(n_columns)
        ]
        xs = np.stack(returns[:-1], axis=2)
        ys_bp = returns[-1] / DURATION["ZN"]
        signals = signal_scores(xs, ys_bp, calendar, lookback_min, modes)
        result = {}
        for (score, scale), signal in signals.items():
            values = np.full(shape, np.nan)
            values[:, CLOCKS] = signal.z
            result[f"{score}:{scale}"] = values.ravel()
            if signal.agreement is not None:
                agreed = np.zeros(shape, dtype=bool)
                agreed[:, CLOCKS] = signal.agreement
                result["leader_agreement"] = agreed.ravel()
        return pd.DataFrame(result, index=utc).reindex(frame.index)

    assert_causal(factor_fn, source, cut_points=7, seed=93)


def decision_snapshot(lab: Lab, row: int, column: int) -> Array:
    """H1 beta, scale, gap, score and signed order at a clock, accounting for prior fills."""
    s = lab.score_group([H1])[(H1.score, H1.scale)]
    f = lab.fills(H1.target, H1.hold_min)
    intents = entry_candidates(H1, s, lab.allowed, lab.gate(H1), lab.uniform)
    earlier = intents[row : row + 1, :column] & f.can_fill[row : row + 1, :column]
    _, previous = nonoverlap_entries(earlier, H1.hold_min)
    flat = not len(previous) or bool(previous[-1] + H1.hold_min <= column)
    z = float(s.z[row, column])
    order = np.sign(z) if flat and intents[row, column] else 0.0
    return np.array([s.beta[row, 0], s.scale_bp[row], s.value_bp[row, column], z, order])


def corrupt_from_clock(market: Market, row: int, clock: int, *, truncate: bool) -> Market:
    """Destroy all close and open observations at or beyond the selected bar-start timestamp."""
    after = (np.arange(len(market.days))[:, None] > row) | (
        (np.arange(len(market.days))[:, None] == row) & (np.arange(SETTLE + 1) >= clock)
    )
    rng = np.random.default_rng(811)
    panels = {}
    for root, panel in market.panels.items():
        opens, closes = panel.opens.copy(), panel.closes.copy()
        for mark in (opens, closes):
            if truncate:
                mark[after] = np.nan
            else:
                mark[after] *= rng.uniform(2.0, 10.0, int(after.sum()))
        panels[root] = Panel(opens, closes, panel.ticks_points)
    return replace(market, panels=panels)


def extract_causality_check(market: Market, cost_bp: dict[str, float]) -> Json:
    """Test real development and validation clocks, including destruction of the entry bar at t."""
    tested, checked_orders = [], 0
    for date_text, requested_hm in (
        ("2011-08-09", 11 * 60),
        ("2018-12-19", 13 * 60 + 54),
        ("2022-06-15", 14 * 60 + 31),
    ):
        row = int(market.days.searchsorted(pd.Timestamp(date_text)))
        sample = market.take(slice(row - 45, row + 4))
        lab = Lab(sample, cost_bp)
        s = lab.score_group([H1])[(H1.score, H1.scale)]
        eligible_clock = lab.allowed[45] & np.isfinite(s.z[45])
        active = eligible_clock & (np.abs(s.z[45]) >= H1.threshold_z)
        choices = np.flatnonzero(active if active.any() else eligible_clock)
        if not len(choices):
            raise AssertionError("Noninformative extract causality-check date")
        col = int(choices[np.argmin(np.abs(WALL_CLOCKS[choices] - requested_hm))])
        before = decision_snapshot(lab, 45, col)
        for truncate in (False, True):
            corrupted = corrupt_from_clock(sample, 45, int(CLOCKS[col]), truncate=truncate)
            after = decision_snapshot(Lab(corrupted, cost_bp), 45, col)
            np.testing.assert_equal(before, after)
        timestamp = (sample.days[45] + pd.Timedelta(minutes=int(WALL_CLOCKS[col]))).tz_localize(NY)
        tested.append(timestamp.tz_convert("UTC").isoformat())
        checked_orders += int(before[-1] != 0)
    if not checked_orders:
        raise AssertionError("Causality test did not exercise any submitted order")
    return {
        "status": "passed",
        "tested_decisions_utc": tested,
        "nonzero_orders_tested": checked_orders,
    }


def development_grid(lab: Lab, rules: Sequence[Rule]) -> dict[Rule, Json]:
    """Complete the eligible-session metrics of each declared variant on development only."""
    return {rule: summary(value) for rule, value in lab.run(rules)}


def ordered_by_sharpe(
    grid: dict[Rule, Json], rules: Sequence[Rule], kind: str = "desk"
) -> list[Rule]:
    """Finite development Sharpe first, then daily USD P&L and stable key."""
    finite = [rule for rule in rules if math.isfinite(grid[rule][kind]["annual_sharpe"])]
    return sorted(
        finite,
        key=lambda rule: (
            -grid[rule][kind]["annual_sharpe"],
            -grid[rule][kind]["mean_usd_per_day"],
            rule.key,
        ),
    )


def selection_neighbors(winner: Rule, grid: dict[Rule, Json]) -> list[Json]:
    """Read nearby evaluated cells changing exactly one declared score, gate or clock parameter."""
    fields = (
        "leaders",
        "target",
        "lookback_min",
        "hold_min",
        "threshold_z",
        "score",
        "gate",
        "strength",
    )
    neighbors = []
    for rule, outcome in grid.items():
        if (rule.marks, rule.scale, rule.execution) != (
            winner.marks,
            winner.scale,
            winner.execution,
        ):
            continue
        changed = [f for f in fields if getattr(rule, f) != getattr(winner, f)]
        if len(changed) == 1:
            neighbors.append(
                {"changed": changed[0], "rule": rule.describe(), "development": outcome}
            )
    return neighbors


def explore_development(
    grid: dict[Rule, Json], rules: Sequence[Rule], search_counts: Json
) -> tuple[Rule, Json]:
    """Freeze the maximum Sharpe rule, requiring at least 100 days with a filled trade."""
    supported = [rule for rule in rules if grid[rule]["trade_days"] >= MIN_SEARCH_TRADE_DAYS]
    ranked = ordered_by_sharpe(grid, supported)
    if not ranked:
        raise ValueError("No exploratory variant met the declared minimum development trade days")
    winner = ranked[0]
    by_cash = max(supported, key=lambda rule: grid[rule]["desk"]["mean_usd_per_day"])
    by_stress = ordered_by_sharpe(grid, supported, "stress")[0]
    desk_targets = [
        rule
        for rule in supported
        if grid[rule]["desk"]["mean_usd_per_day"] >= 3_000
        and grid[rule]["desk"]["annual_sharpe"] >= 2
    ]
    context = {
        "label": "EXPLORATORY",
        "selection": (
            "Maximum development desk-net annual Sharpe with at least 100 trade days. "
            "Ties use P&L/day and stable ID."
        ),
        "variants_searched": len(rules),
        "grids": search_counts,
        "variants_eligible_for_selection": len(supported),
        "variants_meeting_both_desk_targets_in_development": len(desk_targets),
        "variants_development_desk_sharpe_at_least_2": sum(
            grid[rule]["desk"]["annual_sharpe"] >= 2 for rule in supported
        ),
        "best_by_development_usd_per_day": {
            "rule": by_cash.describe(),
            "development": grid[by_cash],
        },
        "best_by_development_stress_sharpe": {
            "rule": by_stress.describe(),
            "development": grid[by_stress],
        },
        "one_parameter_neighbors_evaluated_in_development": selection_neighbors(winner, grid),
    }
    return winner, context


def validation_grid(lab: Lab, rules: Sequence[Rule], validation: BoolArray) -> dict[Rule, Json]:
    """Apply all registered family rules to the distinct validation window."""
    return {rule: summary(value.take(validation)) for rule, value in lab.run(rules)}


def trial_p(row: Json) -> float:
    """One-sided desk-strategy or two-sided conditioner p used for Holm."""
    if row["test"] == "one_sided_positive":
        return float(row["development"]["desk"]["p_one_sided_positive"])
    return float(row["development"]["contrasts"]["desk"]["p_two_sided"])


def assemble_family(
    rules: Sequence[Rule],
    development: dict[Rule, Json],
    validation: dict[Rule, Json],
    conditioners: list[Json],
    *,
    best: Rule,
    evaluation: Evaluation,
    masks: dict[str, BoolArray],
) -> tuple[Json, list[Rule]]:
    """Summarize the registered 330-test Holm family and its decision-size survivors."""
    cells = [
        {
            **rule.describe(),
            "test": "one_sided_positive",
            "development": development[rule],
            "validation": validation[rule],
        }
        for rule in rules
    ]
    all_tests = cells + conditioners
    if len(cells) != 324 or len(all_tests) != 330:
        raise AssertionError("Unexpected registered family count")
    for row, adjusted in zip(all_tests, holm([trial_p(row) for row in all_tests]), strict=True):
        row["holm_p"] = float(adjusted)
    positive = [
        rule
        for rule in rules
        if development[rule]["desk"]["mean_bp_per_day"] > 0
        and validation[rule]["desk"]["mean_bp_per_day"] > 0
    ]
    best_record = next(row for row in cells if row["id"] == best.key)
    best_sample_bp = evaluation.daily(1)[evaluation.eligible & masks["development"]]
    top = {
        "rule": best.describe(),
        "windows": window_summaries(evaluation, masks, detail=True),
        "holm_p": best_record["holm_p"],
        "deflated_sharpe": deflated_sharpe(
            best_sample_bp, [development[rule]["desk"]["annual_sharpe"] for rule in rules]
        ),
    }
    return {
        "n_strategy_cells": len(cells),
        "n_conditioner_tests": len(conditioners),
        "n_tests": len(all_tests),
        "n_holm_pass_005": sum(row["holm_p"] <= 0.05 for row in all_tests),
        "n_strategy_cells_holm_pass_005": sum(row["holm_p"] <= 0.05 for row in cells),
        "best_development_desk_sharpe": top,
        "n_positive_development_and_validation": len(positive),
        "cells": cells,
    }, positive


def kill_criteria(window_stats: Json) -> Json:
    """Apply the registered economic/statistical criteria to H1 only."""
    d, v = window_stats["development"]["desk"], window_stats["validation"]["desk"]
    d_pass = bool(d["mean_bp_per_day"] > 0 and d["nw_t"] >= 2)
    v_pass = bool(v["mean_bp_per_day"] > 0)
    return {
        "development": {
            "verdict": "pass" if d_pass else "fail",
            "requires": "positive daily net and NW t >= 2",
        },
        "validation": {"verdict": "pass" if v_pass else "fail", "requires": "positive daily net"},
        "holdout": {
            "verdict": "absent from extract" if d_pass and v_pass else "ineligible",
            "evaluated": False,
            "requires": "positive daily net and NW t >= 1.5 for validated",
        },
        "h1_status": "awaiting_holdout" if d_pass and v_pass else "reject",
    }


def fixed_size_desk_view(
    positives: Sequence[Rule],
    development: dict[Rule, Json],
    validation: dict[Rule, Json],
    family: Json,
) -> list[Json]:
    """Review every positive registered cell at the sole decision size."""
    holm_by_id = {row["id"]: row["holm_p"] for row in family["cells"]}
    return [
        {
            "rule": rule.describe(),
            "development": development[rule],
            "validation": validation[rule],
            "holm_p": holm_by_id[rule.key],
        }
        for rule in ordered_by_sharpe(development, positives)
    ]


def quality_subsamples(h1: Evaluation, market: Market, masks: dict[str, BoolArray]) -> Json:
    """Audit H1 by degradation and feed era, retaining the original fitted rule and trades."""
    after_mdp2 = market.days > MDP2_END
    return {
        "scheduled_and_realized_event_counts": {
            window: {
                "scheduled_fomc_days": int((mask & market.scheduled_fomc).sum()),
                "realized_fomc_days": int((mask & market.realized_fomc).sum()),
                "scheduled_0830_bls_days": int((mask & market.scheduled_0830).sum()),
                "vendor_degraded_days": int((mask & market.degraded).sum()),
            }
            for window, mask in masks.items()
        },
        "development_mdp2": summary(h1.take(masks["development"] & ~after_mdp2)),
        "development_post_mdp2": summary(h1.take(masks["development"] & after_mdp2)),
        "without_vendor_degraded_days": {
            window: summary(h1.take(mask & ~market.degraded)) for window, mask in masks.items()
        },
    }


def beta_by_year(lab: Lab) -> Json:
    """Count positive and negative stock/bond price beta days by calendar year."""
    s = lab.score_group([H1])[(H1.score, H1.scale)]
    output = {}
    for year in lab.market.days.year.unique():
        beta = s.beta[lab.market.days.year == year, 0]
        output[str(year)] = {
            "positive_beta_days": int((beta > 0).sum()),
            "negative_beta_days": int((beta < 0).sum()),
            "zero_beta_days": int((beta == 0).sum()),
            "undefined_beta_days": int((~np.isfinite(beta)).sum()),
        }
    return output


def trial_counts(
    development: dict[Rule, Json], conditioners: list[Json], paired: dict[str, Json]
) -> tuple[Json, dict[str, float]]:
    """Count all distinct strategy runs and extra two-sided hypotheses for study-wide Holm."""
    ps = {rule.key: result["desk"]["p_one_sided_positive"] for rule, result in development.items()}
    ps.update({row["id"]: trial_p(row) for row in conditioners})
    ps.update({name: row["development"]["desk"]["p_two_sided"] for name, row in paired.items()})
    adjusted = {name: float(p) for name, p in zip(ps, holm(list(ps.values())), strict=True)}
    return {
        "distinct_strategy_variants": len(development),
        "conditioner_contrasts": len(conditioners),
        "paired_strategy_contrasts": len(paired),
        "study_wide_hypotheses": len(ps),
        "study_wide_holm_p_le_005": sum(value <= 0.05 for value in adjusted.values()),
        "variants_with_finite_development_desk_sharpe": sum(
            math.isfinite(result["desk"]["annual_sharpe"]) for result in development.values()
        ),
    }, adjusted


def result_number(value: float) -> float | None:
    """Round-trip finite values to JSON and map undefined results to explicit null."""
    return float(value) if math.isfinite(value) else None


def json_value(value: Any) -> Any:
    """Render public results as strict JSON with no nonfinite numeric literals."""
    if isinstance(value, dict):
        return {k: json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(element) for element in value]
    if isinstance(value, np.generic):
        return json_value(value.item())
    if isinstance(value, float):
        return result_number(value)
    return value


def strategy_ledger(grid: dict[Rule, Json], source: dict[Rule, str]) -> list[Json]:
    """One local trials.csv row per evaluated strategy, including loss and zero-fill cases."""
    output = []
    for rule, summary_row in grid.items():
        desk, stress = summary_row["desk"], summary_row["stress"]
        mean_bp = desk["mean_bp_per_day"]
        has_double_weight_leg = any(abs(weight) == 2 for _, weight in STRUCTURES[rule.target])
        if summary_row["trades"] == 0:
            verdict = "no_fills"
        else:
            verdict = "positive" if mean_bp > 0 else "nonpositive"
        output.append(
            {
                "date": RUN_DATE,
                "signal": "XA-1",
                "version": source[rule],
                "params": rule.key,
                "target": rule.target,
                "h": rule.hold_min,
                "n_obs": summary_row["days"],
                "n_trade_days": summary_row["trade_days"],
                "n_trades": summary_row["trades"],
                # Gross minus net on the fly would disclose the larger belly order's cost.
                "gross_bp_per_day": None
                if has_double_weight_leg
                else summary_row["gross"]["mean_bp_per_day"],
                "net_bp_per_trade": desk["mean_bp_per_trade"],
                "desk_net_bp_per_day": mean_bp,
                "desk_net_usd_per_day": desk["mean_usd_per_day"],
                "desk_nw_t": desk["nw_t"],
                "sharpe": desk["annual_sharpe"],
                "stress_net_bp_per_day": None
                if has_double_weight_leg
                else stress["mean_bp_per_day"],
                "stress_nw_t": None if has_double_weight_leg else stress["nw_t"],
                "stress_sharpe": None if has_double_weight_leg else stress["annual_sharpe"],
                "raw_p": desk["p_one_sided_positive"],
                "gate_reached": "development",
                "decision": verdict,
            }
        )
    return output


def contrast_ledger(conditioners: list[Json], paired: dict[str, Json]) -> list[Json]:
    """One row per executed two-sided test, separate from return-producing variants."""
    rows = [
        (row["id"], "conditioner", row["development"]["contrasts"]["desk"]) for row in conditioners
    ]
    rows.extend(
        (name, "paired_contrast", row["development"]["desk"]) for name, row in paired.items()
    )
    return [
        {
            "date": RUN_DATE,
            "signal": "XA-1",
            "version": kind,
            "params": name,
            "target": "ZN" if not name.startswith("exploratory_") else "",
            "n_obs": fit["n_session_observations"],
            "desk_nw_t": fit["nw_t"],
            "raw_p": fit["p_two_sided"],
            "gate_reached": "development",
            "decision": "contrast",
            "notes": fit["unit"],
        }
        for name, kind, fit in rows
    ]


def write_text(path: Path, contents: str) -> None:
    """Replace a study artifact atomically using an owner-only temporary file."""
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(contents)
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path: Path, contents: Json) -> None:
    """Serialize a study artifact as strict JSON."""
    write_text(path, json.dumps(json_value(contents), indent=1, allow_nan=False) + "\n")


def write_trial_ledger(records: list[Json]) -> None:
    """Keep historical mixed-size trial counts public and their outcomes private."""
    fields = list(dict.fromkeys(field for row in records for field in row))
    metadata = (
        "date",
        "signal",
        "version",
        "params",
        "target",
        "h",
        "n_obs",
        "n_trade_days",
        "n_trades",
    )
    public, private = [], []
    for row in records:
        if any(abs(weight) != 1 for _, weight in STRUCTURES.get(row["target"], ())):
            private.append(row)
            public.append(
                {
                    **{field: row[field] for field in metadata},
                    "gate_reached": row["gate_reached"],
                    "decision": "private_round1",
                    "notes": "Mixed-size round-one metrics stored in desk_view_private.json",
                }
            )
        else:
            public.append(row)
    if private:
        write_json(PRIVATE_VIEW, {"study": "XA-1", "round1_mixed_size_trials": private})
    with StringIO(newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(json_value(public))
        write_text(OUT / "trials.csv", file.getvalue())


def save_outputs(output: Json, ledger: list[Json], adjusted: dict[str, float]) -> None:
    """Write the round-one aggregate results and trial ledger."""
    write_json(OUT / "results.json", output)
    records = [{**row, "study_wide_holm_p": adjusted[row["params"]]} for row in ledger]
    write_trial_ledger(records)


def paired_controls(
    h1: Evaluation,
    evaluated: dict[Rule, Evaluation],
    winner: Rule,
    own_returns: Rule,
    masks: dict[str, BoolArray],
) -> dict[str, Json]:
    """Use same-date differences for the two preregistered controls and the locked winner."""
    return {
        "h1_minus_beta_zero": paired_pnl(h1, evaluated[BETA_ZERO], masks),
        "h1_minus_earlier_day_placebo": paired_pnl(h1, evaluated[PLACEBO], masks),
        "exploratory_winner_minus_beta_zero": paired_pnl(
            evaluated[winner], evaluated[own_returns], masks
        ),
    }


def setup_development(lab: Lab) -> tuple[dict[Rule, Json], dict[Rule, str], list[Rule], Rule, Json]:
    """Enumerate all candidates, evaluate only development and freeze the exploratory choice."""
    family = family_rules()
    primary = [H1, BETA_ZERO, PLACEBO, *H1_SENSITIVITIES.values()]
    search, counts = search_rules([*family, *primary])
    kinds = {
        **dict.fromkeys(family, "registered_family"),
        H1: "registered_h1",
        BETA_ZERO: "registered_control",
        PLACEBO: "registered_control",
        **dict.fromkeys(H1_SENSITIVITIES.values(), "h1_sensitivity"),
        **dict.fromkeys(search, "exploratory"),
    }
    print(
        f"Development run: {len(family)} registered cells and {len(search)} exploratory variants",
        flush=True,
    )
    grid = development_grid(lab, list(kinds))
    if len(grid) != len(kinds):
        raise AssertionError("Missing development trial")
    winner, exploration = explore_development(grid, search, counts)
    print(f"Development selection locked: {winner.key}", flush=True)
    return grid, kinds, family, winner, exploration


def prefix_check(
    early: dict[Rule, Evaluation], full: dict[Rule, Evaluation], dev: BoolArray
) -> None:
    """Verify that appending validation preserves every development fill and P&L mark."""
    for rule, first in early.items():
        after = full[rule].take(dev)
        np.testing.assert_array_equal(first.row, after.row)
        np.testing.assert_array_equal(first.clock, after.clock)
        np.testing.assert_array_equal(first.pnl_bp, after.pnl_bp)


def methodology() -> Json:
    """Serialize implementation conventions that affect reproducibility or comparisons."""
    return {
        "price_basis": "UTC minute-start trade bars. Session clocks use New York local time.",
        "yield_bp_sign": "Price bps divided by fixed duration. A long profits on lower yields.",
        "weights": (
            "A signed leg weight of one is one USD 3k DV01 order. "
            "Structure bp is summed P&L divided by USD 3k reference DV01."
        ),
        "decision": (
            "08:35 through 14:55 inclusive. Scheduled FOMC decisions skip 13:59 through 14:30 "
            "inclusive. A new fill may share the previous scheduled exit clock."
        ),
        "fills": (
            "Exact minute open at entry. Open at the deadline, or last same-session close "
            "strictly before it. Exits obey 15:00 New York. Missing exact opens leave orders "
            "unfilled. Structure legs use the same entry clock."
        ),
        "beta": (
            "Prior 20 regular sessions, at least ten with eligible paired observations, on "
            "non-overlapping clocks anchored at 08:35. OLS with intercept. Only slopes enter "
            "the implied move."
        ),
        "gap_scale": (
            "Sample SD of gaps calculated with their own historical betas, pooled across "
            "every allowed decision clock in the prior 20 sessions with at least ten finite "
            "gap days. z is an uncentered gap divided by that SD."
        ),
        "placebo": (
            "Draw one predecessor per session uniformly from available offsets 1 to 20, "
            "preserving its same-clock intraday path. Beta still uses genuine pairs. "
            "Scale uses trailing placebo gaps."
        ),
        "placebo_seed": PLACEBO_SEED,
        "strength_admission": (
            "A seeded U accepts a full decision-size ticket with probability "
            "min(1, 0.25 + (|z| - cutoff)/2.5) once the threshold is met."
        ),
        "strength_seed": THINNING_SEED,
        "stress": (
            "One dated tick and USD 2.50 per contract round trip, converted at the entry "
            "price and fixed duration."
        ),
        "daily_denominator": (
            "Eligible regular sessions through 15:00 include zero-fill and calibration days. "
            "TN begins 2016-01-12. Paired comparisons use sessions with both signals defined."
        ),
        "selection": (
            "All tuning uses only development. Validation includes registered cells, H1 and "
            "the fixed exploratory winner with their diagnostics. Rolling features carry "
            "strictly past histories into validation."
        ),
        "holm": (
            "330 registered tests with one-sided strategy p and two-sided conditioner p. "
            "Separate study-wide Holm includes every ledger entry. Tail probabilities for "
            "NW t use Student t with eligible daily observations minus one degree of freedom."
        ),
        "deflated_sharpe": (
            "Empirical cross-sectional daily Sharpe variance includes losing strategies. "
            "The trial count includes all attempted strategy variants. Undefined Sharpes are "
            "excluded from the variance. The standard iid-moment formula uses daily P&L."
        ),
        "trial_ledger": (
            "Local trials.csv is ready for the owner to merge into research/trials.csv. "
            "Historical mixed-size fly metrics are in desk_view_private.json."
        ),
    }


def run_study(market: Market, windows: Json, cost_bp: dict[str, float], audit: Json) -> None:
    """Run development, lock selection and then produce the validation results."""
    masks = window_masks(market.days, windows)
    n_dev = int(masks["development"].sum())
    lab_dev = Lab(market.take(slice(0, n_dev)), cost_bp)
    dev, sources, family_specs, winner, exploration = setup_development(lab_dev)
    winner_diagnostics = {
        "exact_exit": replace(winner, execution="exact_exit"),
        "one_minute_delay": replace(winner, execution="delay_1min"),
        "matched_beta_zero": replace(winner, score="beta_zero"),
    }
    new_diagnostics = [rule for rule in winner_diagnostics.values() if rule not in dev]
    dev.update(development_grid(lab_dev, new_diagnostics))
    sources.update(dict.fromkeys(new_diagnostics, "exploratory_winner_diagnostic"))
    prefix = dict(lab_dev.run([H1, winner]))
    del lab_dev

    lab_full = Lab(market, cost_bp)
    best_family = ordered_by_sharpe(dev, family_specs)[0]
    evaluate_full = [H1, BETA_ZERO, PLACEBO, best_family, winner, *H1_SENSITIVITIES.values()]
    focused = dict(
        lab_full.run(list(dict.fromkeys([*evaluate_full, *winner_diagnostics.values()])))
    )
    prefix_check(prefix, focused, masks["development"])
    audit["causality"] = extract_causality_check(market, cost_bp)
    h1 = focused[H1]
    conditioners = conditioning_tests(lab_full, h1, masks)
    contrasts = paired_controls(h1, focused, winner, winner_diagnostics["matched_beta_zero"], masks)
    val = validation_grid(lab_full, family_specs, masks["validation"])
    family, positives = assemble_family(
        family_specs,
        dev,
        val,
        conditioners,
        best=best_family,
        evaluation=focused[best_family],
        masks=masks,
    )
    counts, adjusted = trial_counts(dev, conditioners, contrasts)
    sharpes = [row["desk"]["annual_sharpe"] for row in dev.values()]
    output = compile_results(
        lab_full,
        windows=windows,
        masks=masks,
        audit=audit,
        focused=focused,
        winner=winner,
        winner_diagnostics=winner_diagnostics,
        exploration=exploration,
        family=family,
        conditioners=conditioners,
        contrasts=contrasts,
        sharpes=sharpes,
        counts=counts,
        adjusted=adjusted,
    )
    output["desk_view"] = {
        "decision_size_dv01_usd_per_order": ORDER_DV01_USD,
        "method": "Every registered strategy cell with positive desk net in both windows",
        "n_positive_cells": len(positives),
        "cells": fixed_size_desk_view(positives, dev, val, family),
    }
    ledger = [*strategy_ledger(dev, sources), *contrast_ledger(conditioners, contrasts)]
    save_outputs(output, ledger, adjusted)
    print(
        f"Wrote {len(dev)} distinct strategy trials and {len(ledger)} total ledger rows", flush=True
    )


def compile_results(
    lab: Lab,
    *,
    windows: Json,
    masks: dict[str, BoolArray],
    audit: Json,
    focused: dict[Rule, Evaluation],
    winner: Rule,
    winner_diagnostics: dict[str, Rule],
    exploration: Json,
    family: Json,
    conditioners: list[Json],
    contrasts: dict[str, Json],
    sharpes: list[float],
    counts: Json,
    adjusted: dict[str, float],
) -> Json:
    """Compile public metrics for H1 and the frozen exploratory winner at the authorized size."""
    h1, best = focused[H1], focused[winner]
    h1_stats = window_summaries(h1, masks, detail=True)
    winner_stats = window_summaries(best, masks, detail=True)
    dev = masks["development"]
    h1_dsr = deflated_sharpe(h1.daily(1)[dev & h1.eligible], sharpes)
    winner_dsr = deflated_sharpe(best.daily(1)[dev & best.eligible], sharpes)
    exploration.update(
        winner=winner.describe(),
        windows=winner_stats,
        by_year=by_year(best, masks),
        development_study_wide_holm_p=adjusted[winner.key],
        development_deflated_sharpe=winner_dsr,
        diagnostics={
            name: window_summaries(focused[rule], masks, detail=True)
            for name, rule in winner_diagnostics.items()
        },
        winner_minus_matched_beta_zero=contrasts["exploratory_winner_minus_beta_zero"],
    )
    audit.update(quality_subsamples(h1, lab.market, masks))
    return {
        "study": "XA-1",
        "sample_windows": windows,
        "decision_size_dv01_usd_per_order": ORDER_DV01_USD,
        "n_variants_evaluated": counts["distinct_strategy_variants"],
        "trial_counts": counts,
        "methodology": methodology(),
        "self_checks": {
            "synthetic_boundaries_and_sign": "passed",
            "assert_causal_scoring_modes": "passed",
            "development_fills_equal_after_appending_validation": "passed",
            "extract_future_bar_corruption": audit.pop("causality"),
        },
        "h1": {
            "rule": H1.describe(),
            "windows": h1_stats,
            "by_year": by_year(h1, masks),
            "beta_sign_days_by_year": beta_by_year(lab),
            "development_study_wide_holm_p": adjusted[H1.key],
            "development_deflated_sharpe": h1_dsr,
            "sensitivities": {
                name: {"rule": rule.describe(), "windows": window_summaries(focused[rule], masks)}
                for name, rule in H1_SENSITIVITIES.items()
            },
        },
        "kill_criteria": kill_criteria(h1_stats),
        "placebo": {
            "rule": PLACEBO.describe(),
            "windows": window_summaries(focused[PLACEBO], masks, detail=True),
            "h1_minus_placebo": contrasts["h1_minus_earlier_day_placebo"],
        },
        "beta_zero_contrast": {
            "rule": BETA_ZERO.describe(),
            "windows": window_summaries(focused[BETA_ZERO], masks, detail=True),
            "h1_minus_beta_zero": contrasts["h1_minus_beta_zero"],
        },
        "family": family,
        "conditioners": conditioners,
        "data_quality": audit,
        "exploratory": exploration,
    }


def main() -> None:
    """Read the study extract, verify the trading engine and write reproducible study results."""
    fixture_checks()
    library_causality_check()
    market, windows, audit = load_market()
    cost_bp = fixed_costs(desk_cost.load(xa1.study_dir() / "desk_cost.toml"))
    run_study(market, windows, cost_bp, audit)


if __name__ == "__main__":
    main()
