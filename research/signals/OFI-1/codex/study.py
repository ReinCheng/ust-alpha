"""Recompute OFI-1 from the holdout-free extract.

Run `uv run --locked --offline python -B research/signals/OFI-1/codex/study.py` to recompute
Round 2. The Round 1 results and ledger supply the archived trial count and Sharpe dispersion.
Intraday offsets refer to New York time. Price and cost inputs stay in memory.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import logging
import math
import tomllib
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import ofi1

OUT = Path(__file__).resolve().parent
LOG = logging.getLogger("ofi1")
NY = "America/New_York"
ROOTS = ofi1.ROOTS
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
POINT_USD = {root: 2_000 if root == "ZT" else 1_000 for root in ROOTS}
FEE_USD = 2.50
DV01_K = 3.0
YEAR_DAYS = 252
LOOKBACK_DAYS = 20
MIN_HISTORY_DAYS = 10
PLACEBO_SEED = 20261201
TN_LAUNCH = pd.Timestamp("2016-01-12")
MDP2_LAST = pd.Timestamp("2015-11-19")
FND_BUSINESS_DAY = pd.offsets.CustomBusinessDay(
    calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
)
DATE_KEY = ["session_date", "instrument_id", "symbol"]
OPEN_MIN = 7 * 60
DAY_MINUTES = 9 * 60
CLOCKS = np.arange(8 * 60 + 35, 14 * 60 + 56)
DECISIONS = CLOCKS - OPEN_MIN
N_CLOCKS = len(CLOCKS)
MORNING = CLOCKS < 10 * 60 + 30
MIDDAY = (CLOCKS >= 10 * 60 + 30) & (CLOCKS < 13 * 60 + 30)
AFTERNOON = CLOCKS >= 13 * 60 + 30
FOMC_PM = CLOCKS >= 14 * 60
SETTLEMENT = CLOCKS >= 14 * 60 + 50
BASKET = "ZF+ZN+ZB+UB"

type Array = npt.NDArray[np.float64]
type Bool = npt.NDArray[np.bool_]
type Indices = npt.NDArray[np.int64]
type Json = dict[str, Any]
type Weights = tuple[tuple[str, float], ...]
type FlowKey = tuple[str, int, str]

STRUCTURES: dict[str, Weights] = {
    **{root: ((root, 1.0),) for root in ROOTS},
    BASKET: (("ZF", 0.25), ("ZN", 0.25), ("ZB", 0.25), ("UB", 0.25)),
    "ZT+ZF+ZN": (("ZT", 1 / 3), ("ZF", 1 / 3), ("ZN", 1 / 3)),
    "ZT-ZN": (("ZT", 0.5), ("ZN", -0.5)),
    "ZF-ZN": (("ZF", 0.5), ("ZN", -0.5)),
    "ZN-TN": (("ZN", 0.5), ("TN", -0.5)),
    "ZN-ZB": (("ZN", 0.5), ("ZB", -0.5)),
    "ZN-UB": (("ZN", 0.5), ("UB", -0.5)),
    "2ZN-ZT-UB": (("ZT", -0.25), ("ZN", 0.5), ("UB", -0.25)),
}
REGISTERED_STRUCTURES = (*ROOTS, BASKET)


@dataclass(frozen=True, slots=True)
class Rule:
    """Trading rule. Source can differ from the traded structure."""

    target: str
    source: str
    lookback_min: int
    horizon_min: int
    threshold_pct: int
    direction: str = "continuation"
    normalization: str = "ratio"
    filter: str = "all"
    sizing: str = "unit"

    def key(self) -> FlowKey:
        """The inputs common to all rules with the same flow feature."""
        return self.source, self.lookback_min, self.normalization

    def label(self) -> str:
        """Stable identifier for the exact specification."""
        return "/".join(str(v) for v in asdict(self).values())


H1 = Rule("ZN", "ZN", 5, 5, 80)
H2 = replace(H1, threshold_pct=0, direction="large_reversal")
PRICE_SIGN = replace(H1, direction="price_sign")
PRICE_ONLY = replace(H1, normalization="past_price", direction="price_sign")
PLACEBO = replace(H1, direction="placebo")


STRIP_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
STRIP_LOOKBACK_MIN = 10
STRIP_MIN_AGREEMENT = 4
STRIP_ENTRY_DELAY_MIN = 1
FOMC_EMBARGO_MIN = 13 * 60 + 59
LAST_STRIP_DECISION_MIN = 14 * 60 + 30
SETTLE_MIN = 15 * 60
FOLLOWUP_GATE_T = 2.5
ROUND2_SAMPLES = {
    "round2_followup": ("B", "tick-rule", "development", 100, 60),
    "round2_ofi1f": ("F", "true aggressor", "calibration", 40, 30),
}


def round2_declarations() -> dict[str, Json]:
    """Register each candidate and all decision rules before loading either flow feed."""
    grid = [("ZF", z, hold, False) for z, hold in itertools.product((2.5, 3.0, 3.5), (10, 20, 30))]
    grid.extend(("ZF", z, hold, True) for z, hold in itertools.product((2.5, 3.0), (10, 20)))
    grid.extend(
        (root, 3.0, hold, False) for root, hold in itertools.product(("ZN", "ZB", "UB"), (10, 20))
    )
    grid.append(("ZF", 4.0, 10, False))
    if len(grid) > 20 or len(grid) != len(set(grid)):
        raise ValueError("Invalid round-two variant grid")
    setup = {
        "decision_dv01_usd_per_order": 3_000,
        "strip_roots": list(STRIP_ROOTS),
        "weights": "equal across all five roots",
        "lookback_min": STRIP_LOOKBACK_MIN,
        "normalizer": (
            "per root and clock, RMS of the same ten-minute signed volume over up to 20 "
            "strictly earlier regular sessions, at least 10 with positive classified volume; "
            "each current leg also requires positive classified volume"
        ),
        "agreement": "at least four of five per-root normalized flows have the strip mean's sign",
        "side": "negative sign of the mean of the five normalized flows",
        "price_gate_if_enabled": (
            "the target's five-minute close-to-close price move through decision time has the "
            "strip mean's sign and reaches its prior-20-session pooled absolute 90th percentile"
        ),
        "decision_clocks_et": "08:35 through 14:30 inclusive",
        "scheduled_fomc": "skip the entire scheduled statement date",
        "entry_delay_min": STRIP_ENTRY_DELAY_MIN,
        "exit": "scheduled entry plus hold_min, by 15:00 ET, exact open or strictly earlier close",
        "fills": "require the exact entry open; one position at a time; lock to scheduled exit",
        "calendar": "all regular ZN sessions in the scoring window, flats including warmup",
        "timing_diagnostic": (
            "same scheduled signals; also mark t and t+2 with a fixed exit deadline"
        ),
        "placebo": "seeded donor date from the preceding 20 regular sessions at each same clock",
    }
    blocks = {}
    for key, (prefix, feed, selection_window, min_trades, min_days) in ROUND2_SAMPLES.items():
        variants = [
            {
                "id": f"{prefix}{i:02d}",
                "target": root,
                "strip_z_min": z,
                "hold_min": hold,
                "require_same_side_large_price_move": price_gate,
            }
            for i, (root, z, hold, price_gate) in enumerate(grid, 1)
        ]
        blocks[key] = {
            "variants_declared": variants,
            "n_variants": len(variants),
            "common_spec": {**setup, "flow_feed": feed},
            "selection": {
                "window": selection_window,
                "min_trades": min_trades,
                "min_active_days": min_days,
                "prefer_supported_cells_meeting_nw_t": (
                    FOLLOWUP_GATE_T if selection_window == "development" else None
                ),
                "rank": "max desk daily Sharpe, then higher NW t, then first declared",
                "fallback": "if none meet support, rank all with estimable Sharpe",
            },
        }
    return blocks


def register_round2() -> Json:
    """Persist the Round 2 declarations and reject any mismatch on recomputation."""
    path = OUT / "results.json"
    results: Json = json.loads(path.read_text())
    declarations = round2_declarations()
    missing = []
    for key, block in declarations.items():
        if key not in results:
            missing.append(key)
            results[key] = {**block, "status": "declared before scoring"}
        elif any(results[key].get(field) != value for field, value in block.items()):
            raise ValueError(f"Round 2 declaration disagrees with results.json for {key}")
    if missing:
        write_json(path, results)
    return results


@dataclass(frozen=True, slots=True)
class Flow:
    """Signed and classified contract volume per minute start."""

    signed: Array
    classified: Array

    def window(self, rows: slice) -> Flow:
        """Select a block of dates."""
        return Flow(self.signed[rows], self.classified[rows])


@dataclass(frozen=True, slots=True)
class Market:
    """One dated contract per root and session, on a dense local minute grid."""

    open: Array
    close: Array
    tick_points: Array

    def window(self, rows: slice) -> Market:
        """Select a block of dates."""
        return Market(self.open[rows], self.close[rows], self.tick_points[rows])


@dataclass(frozen=True, slots=True)
class Terms:
    """Tick in price points and first notice date of a joint ID/symbol definition."""

    first: date
    last: date
    tick_points: float
    notice: date


def session_calendar(windows: Json, sessions: pd.DataFrame) -> tuple[pd.DatetimeIndex, Json]:
    """Apply the ZN regular-day and own-date closing-bar rules."""
    dates = pd.DatetimeIndex(sessions["session_date"])
    good_n = sessions["n_bars"] > 300
    if not sessions["regular"].eq(good_n).all() or not dates.is_unique:
        raise ValueError("Inconsistent flags or duplicate ZN sessions")
    good_close = sessions["last_hm_own_date"].ge("14:59")
    counts = {}
    covered = np.zeros(len(dates), dtype=bool)
    for window in ("development", "validation", "calibration"):
        start, end = windows[window]
        mask = (dates >= start) & (dates <= end)
        covered |= mask
        counts[window] = {
            "sessions_in_calendar": int(mask.sum()),
            "at_most_300_bars": int((mask & ~good_n).sum()),
            "regular_but_no_1459_or_later": int((mask & good_n & ~good_close).sum()),
            "included": int((mask & good_n & good_close).sum()),
            "first_calendar_session": dates[mask].min().date().isoformat(),
            "last_calendar_session": dates[mask].max().date().isoformat(),
        }
    if not covered.all():
        raise ValueError("Unexpected session outside the allowed windows")
    return dates[good_n & good_close].sort_values(), counts


def make_terms(
    definitions: pd.DataFrame, rolls: pd.DataFrame
) -> dict[tuple[int, str], list[Terms]]:
    """Index outright definitions for both point-in-time rolls roles."""
    columns = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "min_price_increment",
        "expiration",
    ]
    ids = set(rolls["front_id"]) | set(rolls["second_id"].dropna())
    by_contract: dict[tuple[int, str], list[Terms]] = defaultdict(list)
    first_notices: dict[pd.Timestamp, date] = {}
    for ident, sym, first, last, tick, expiry in definitions.loc[
        definitions["instrument_id"].isin(ids), columns
    ].itertuples(index=False, name=None):
        if pd.isna(expiry) or pd.isna(first) or pd.isna(last) or not np.isfinite(tick) or tick <= 0:
            continue
        if expiry not in first_notices:
            first_notices[expiry] = (expiry.replace(day=1) - FND_BUSINESS_DAY).date()
        by_contract[(ident, sym)].append(
            Terms(first.date(), last.date(), float(tick), first_notices[expiry])
        )
    return by_contract


def contract_terms(
    terms: dict[tuple[int, str], list[Terms]], ident: int, symbol: str, day: date
) -> tuple[float, date] | None:
    """Take tick and first notice from the joint definition valid on day."""
    matches = {
        (t.tick_points, t.notice)
        for t in terms.get((ident, symbol), ())
        if t.first <= day <= t.last
    }
    if len(matches) > 1:
        raise ValueError(f"Ambiguous dated definition for {symbol} on {day}")
    return next(iter(matches), None)


def contract_map(
    root: str,
    dates: pd.DatetimeIndex,
    rolls: pd.DataFrame,
    terms: dict[tuple[int, str], list[Terms]],
) -> tuple[pd.DataFrame, Counter[str]]:
    """Select the front or the second on each eligible session, before reading flow or prices."""
    names = ["front_id", "front_symbol", "second_id", "second_symbol"]
    roles = rolls.loc[rolls["root"].eq(root)].set_index("session_date")[names].reindex(dates)
    rows = []
    audit: Counter[str] = Counter()
    for i, (day, front, front_sym, second, second_sym) in enumerate(roles.itertuples()):
        if root == "TN" and day < TN_LAUNCH:
            audit["before_tn_launch"] += 1
            continue
        if pd.isna(front):
            audit["missing_roll_role"] += 1
            continue
        day_date = day.date()
        front_terms = contract_terms(terms, int(front), front_sym, day_date)
        if front_terms is None:
            audit["missing_dated_front_definition"] += 1
            continue
        tick_points, notice = front_terms
        if day_date < notice:
            rows.append((day, int(front), front_sym, True, i, tick_points))
            continue
        second_terms = (
            None if pd.isna(second) else contract_terms(terms, int(second), second_sym, day_date)
        )
        if second_terms is None or day_date >= second_terms[1]:
            audit["no_safe_second_on_first_notice"] += 1
            continue
        rows.append((day, int(second), second_sym, False, i, second_terms[0]))
        audit["used_second_on_first_notice"] += 1
    columns = [*DATE_KEY, "expected_front", "day_number", "tick_points"]
    return pd.DataFrame(rows, columns=columns), audit


def selected_rows(
    source: pd.DataFrame, contracts: pd.DataFrame, windows: Json, *, true_flow: bool = False
) -> pd.DataFrame:
    """Attach dense offsets after checking UTC, allowed dates and the contracted bar identities."""
    day = pd.to_datetime(source["session_date"])
    ts = source["ts"]
    start, end = windows["calibration"]
    allowed = day.between(start, end)
    if not true_flow:
        allowed |= day.between(windows["development"][0], windows["validation"][1])
    if str(ts.dt.tz) != "UTC" or not ts.is_monotonic_increasing or not allowed.all():
        raise ValueError("Unexpected dates or unordered non-UTC data")
    selected = source.assign(session_date=day).merge(
        contracts, on=DATE_KEY, validate="many_to_one", how="inner"
    )
    local = selected["ts"].dt.tz_convert(NY)
    minute = local.dt.hour * 60 + local.dt.minute - OPEN_MIN
    if (
        not local.dt.tz_localize(None).dt.normalize().eq(selected["session_date"]).all()
        or not selected["ts"].dt.floor("min").eq(selected["ts"]).all()
        or not minute.between(0, DAY_MINUTES - 1).all()
        or not selected["is_front"].eq(selected["expected_front"]).all()
    ):
        raise ValueError("Inconsistent bar clock, date or roll role")
    selected["minute_number"] = minute
    if selected.duplicated(["day_number", "minute_number"]).any():
        raise ValueError("Duplicate selected minute")
    return selected


def dense(frame: pd.DataFrame, column: str, n: int, default: float) -> Array:
    """Put a minute-start value onto a date and minute grid."""
    result = np.full((n, DAY_MINUTES), default)
    result[frame["day_number"].to_numpy(), frame["minute_number"].to_numpy()] = frame[column]
    return result


def dense_flow(frame: pd.DataFrame, n: int, *, true_flow: bool = False) -> tuple[Flow, Json, Bool]:
    """Store signed and classified volume, preserving missing-row coverage for the audit."""
    columns = ["buy_volume", "sell_volume", "unsigned_volume"]
    missing = frame[columns].isna().sum()
    if true_flow:
        # The extract uses SQL sum(size) FILTER by side, which is NULL for an empty side.
        frame = frame.assign(**{column: frame[column].fillna(0) for column in columns})
    buy, sell, unsigned = (dense(frame, col, n, 0.0) for col in columns)
    if not all(np.isfinite(a).all() and (a >= 0).all() for a in (buy, sell, unsigned)):
        raise ValueError("Nonfinite or negative flow volume")
    present = dense(frame.assign(present=1), "present", n, 0.0).astype(bool)
    classified = buy + sell
    audit = {
        "selected_rows": len(frame),
        "classified_minutes": int(np.count_nonzero(classified)),
        "unsigned_share_of_volume": float(unsigned.sum() / (classified.sum() + unsigned.sum())),
        "null_counts_by_side": missing.to_dict(),
    }
    return Flow(buy - sell, classified), audit, present


def load_root(
    root: str,
    dates: pd.DatetimeIndex,
    calibration: slice,
    contracts: pd.DataFrame,
    windows: Json,
) -> tuple[Market, Flow, Flow, Json]:
    """Load aligned price, tick flow and true flow arrays for the selected contracts."""
    n = len(dates)
    bars = selected_rows(ofi1.bars_1m(root), contracts, windows)
    tick_points = np.full(n, np.nan)
    tick_points[contracts["day_number"].to_numpy()] = contracts["tick_points"]
    opens, closes = (dense(bars, col, n, np.nan) for col in ("open", "close"))
    if not (
        np.isfinite(bars[["open", "close"]].to_numpy()).all()
        and (bars[["open", "close"]].to_numpy() > 0).all()
    ):
        raise ValueError(f"{root}: nonpositive or nonfinite price")
    price_rows = len(bars)
    del bars
    ticks = selected_rows(ofi1.tickflow_1m(root), contracts, windows)
    tick, tick_audit, tick_present = dense_flow(ticks, n)
    del ticks
    mismatches = int(np.count_nonzero(tick_present != np.isfinite(opens)))
    if mismatches:
        raise ValueError(f"{root}: {mismatches} unmatched tick-rule and price rows")
    true = selected_rows(ofi1.flow_1m(root), contracts, windows, true_flow=True)
    true["day_number"] -= calibration.start
    true_flow, true_audit, true_present = dense_flow(
        true, calibration.stop - calibration.start, true_flow=True
    )
    true_audit["price_minutes_without_flow_row"] = int(
        np.count_nonzero(np.isfinite(opens[calibration]) & ~true_present)
    )
    true_audit["flow_rows_without_price_minute"] = int(
        np.count_nonzero(~np.isfinite(opens[calibration]) & true_present)
    )
    input_audit = {"price_rows": price_rows, "tick_rule": tick_audit, "true_flow": true_audit}
    input_audit["per_window"] = {}
    for window in ("development", "validation", "calibration"):
        a, b = windows[window]
        rows = (dates >= a) & (dates <= b)
        eligible = rows & ((dates >= TN_LAUNCH) if root == "TN" else True)
        counts = np.isfinite(opens[eligible][:, DECISIONS]).sum(axis=1)
        input_audit["per_window"][window] = {
            "eligible_days": int(eligible.sum()),
            "no_trade_at_any_decision_clock_days": int(np.count_nonzero(counts == 0)),
            "decision_clocks_with_entry_bar": int(counts.sum()),
            "no_resolved_contract_days": int(np.count_nonzero(~np.isfinite(tick_points[eligible]))),
        }
    return Market(opens, closes, tick_points), tick, true_flow, input_audit


def previous_bars(closes: Array) -> tuple[Array, Indices]:
    """At each boundary, return the close and start of the latest strictly earlier trade bar."""
    locations = np.where(np.isfinite(closes), np.arange(DAY_MINUTES), -1)
    latest = np.maximum.accumulate(locations, axis=1)
    latest = np.pad(latest, ((0, 0), (1, 0)), constant_values=-1)
    values = np.take_along_axis(closes, np.maximum(latest, 0), axis=1)
    values[latest < 0] = np.nan
    return values, latest


def price_return_bp(start: Array, end: Array, root: str) -> Array:
    """Price return converted to yield-bp P&L units, positive for long price appreciation."""
    return ((end - start) / start) * (10_000 / DURATION[root])


def trailing_volume(values: Array, lookback: int) -> Array:
    """Sum minute volumes from t-L through t-1 at each decision clock."""
    cum = np.pad(np.cumsum(values, axis=1), ((0, 0), (1, 0)))
    return cum[:, DECISIONS] - cum[:, DECISIONS - lookback]


def divide(numerator: Array, denominator: Array) -> Array:
    """Divide by a positive quantity and represent undefined observations by NaN."""
    result = np.full_like(numerator, np.nan)
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def prior_mean(values: Array) -> Array:
    """At each clock, average that clock over the preceding 20 days."""
    return (
        pd.DataFrame(values)
        .shift(1)
        .rolling(LOOKBACK_DAYS, min_periods=MIN_HISTORY_DAYS)
        .mean()
        .to_numpy()
    )


def normalize_flow(flow: Flow, lookback: int, mode: str) -> Array:
    """Compute an imbalance, trailing-volume scaled flow, or same-clock prior z-score."""
    signed = trailing_volume(flow.signed, lookback)
    current = trailing_volume(flow.classified, lookback)
    if mode == "ratio":
        return divide(signed, current)
    if mode == "trailing_volume":
        return divide(signed, prior_mean(np.where(current > 0, current, np.nan)))
    if mode != "zscore":
        raise ValueError(f"Unknown flow normalization {mode}")
    signed[current <= 0] = np.nan
    mean = prior_mean(signed)
    variance = np.maximum(prior_mean(signed**2) - mean**2, 0)
    return np.clip(divide(signed - mean, np.sqrt(variance)), -5, 5)


def prior_quantiles(score: Array, quantiles: tuple[int, ...]) -> dict[int, Array]:
    """Percentiles of absolute scores at all clocks of up to 20 strictly earlier days."""
    padded = np.pad(np.abs(score), ((LOOKBACK_DAYS, 0), (0, 0)), constant_values=np.nan)
    prior = sliding_window_view(padded, LOOKBACK_DAYS, axis=0)[: len(score)]
    days_with_score = np.isfinite(padded).any(axis=1)
    eligible = (
        sliding_window_view(days_with_score, LOOKBACK_DAYS)[: len(score)].sum(axis=1)
        >= MIN_HISTORY_DAYS
    )
    thresholds = {q: np.full(len(score), np.nan) for q in quantiles}
    dates = np.flatnonzero(eligible)
    for group in np.array_split(dates, max(1, math.ceil(len(dates) / 64))):
        if not len(group):
            continue
        pooled = prior[group].reshape(len(group), -1)
        pooled.sort(axis=1)
        last = np.isfinite(pooled).sum(axis=1) - 1
        i = np.arange(len(group))
        for q in quantiles:
            rank = last * (q / 100)
            lo, hi = np.floor(rank).astype(int), np.ceil(rank).astype(int)
            thresholds[q][group] = pooled[i, lo] + (rank - lo) * (pooled[i, hi] - pooled[i, lo])
    return thresholds


def schedule(candidate: Bool, horizon: int) -> tuple[Indices, Indices]:
    """Take the first available decision, next eligible at its scheduled exit; vectorize by day."""
    if horizon == 1 or not candidate.any():
        return np.nonzero(candidate)
    n = candidate.shape[1]
    follow = np.minimum.accumulate(np.where(candidate, np.arange(n), n)[:, ::-1], axis=1)[:, ::-1]
    day = np.arange(len(candidate))
    clock = follow[:, 0]
    days, clocks = [], []
    while len(day):
        live = clock < n
        day, clock = day[live], clock[live]
        days.append(day)
        clocks.append(clock)
        can_continue = clock + horizon < n
        day, clock = day[can_continue], clock[can_continue]
        clock = follow[day, clock + horizon]
    return np.concatenate(days), np.concatenate(clocks)


@dataclass(frozen=True, slots=True)
class Events:
    """Known session filters and realized statement dates for the descriptive conditioner."""

    release_0830: Bool
    scheduled_fomc: Bool
    realized_fomc: Bool
    high_vol: Bool
    vol_known: Bool

    def window(self, rows: slice) -> Events:
        """Select a block of dates."""
        return Events(*(getattr(self, f)[rows] for f in self.__dataclass_fields__))

    def gate(self, rule: Rule) -> Bool:
        """Return a broadcastable eligibility mask at the decision clock."""
        clocks = {
            "all": np.array(True),
            "morning": MORNING,
            "midday": MIDDAY,
            "afternoon": AFTERNOON,
            "settlement": SETTLEMENT,
            "exit_by_settlement": CLOCKS + rule.horizon_min <= 15 * 60,
        }
        if rule.filter in clocks:
            return clocks[rule.filter]
        if rule.filter == "release_morning":
            return self.release_0830[:, None] & (CLOCKS < 9 * 60 + 30)
        if rule.filter == "scheduled_fomc_pm":
            return self.scheduled_fomc[:, None] & (CLOCKS >= 14 * 60 + 15)
        days = {
            "no_0830_release": ~self.release_0830,
            "no_scheduled_fomc": ~self.scheduled_fomc,
            "high_vol": self.high_vol,
            "low_vol": self.vol_known & ~self.high_vol,
        }
        return days[rule.filter][:, None]


def volatility_state(zn: Market) -> tuple[Bool, Bool]:
    """Compare prior 20-day RMS realized volatility with its strictly earlier expanding median."""
    at_boundary, _ = previous_bars(zn.close)
    a, b = 8 * 60 + 30 - OPEN_MIN, 15 * 60 - OPEN_MIN
    changes_bp = price_return_bp(at_boundary[:, a:b], at_boundary[:, a + 1 : b + 1], "ZN")
    observed = np.isfinite(changes_bp).any(axis=1)
    daily_var = pd.Series(np.where(observed, np.nansum(changes_bp**2, axis=1), np.nan))
    trailing_bp = np.sqrt(daily_var.shift(1).rolling(LOOKBACK_DAYS).mean())
    median_bp = trailing_bp.shift(1).expanding(min_periods=LOOKBACK_DAYS).median()
    return trailing_bp.gt(median_bp).to_numpy(), (
        median_bp.notna() & trailing_bp.notna()
    ).to_numpy()


def read_events(dates: pd.DatetimeIndex, zn: Market, calibration_start: int) -> Events:
    """Read release dates and split trailing volatility at the extract's sample gap."""
    releases = pd.concat(
        [
            pd.read_csv(CONFIG_DIR / "events" / file, usecols=["date", "time_et"])
            for file in ("us_bls_0830_2009_2026.csv", "us_events_2025_2026.csv")
        ],
        ignore_index=True,
    )
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    actual = pd.to_datetime(fomc.loc[fomc["statement_et"].notna(), "date"])
    scheduled = pd.to_datetime(fomc.loc[fomc["scheduled"].eq(1), "date"])
    high_h, known_h = volatility_state(zn.window(slice(0, calibration_start)))
    high_f, known_f = volatility_state(zn.window(slice(calibration_start, None)))
    return Events(
        dates.isin(pd.to_datetime(releases.loc[releases["time_et"].eq("08:30"), "date"])),
        dates.isin(scheduled),
        dates.isin(actual),
        np.concatenate((high_h, high_f)),
        np.concatenate((known_h, known_f)),
    )


@dataclass(frozen=True, slots=True)
class Marks:
    """Trade returns per unit and stress in bp, with zero lag for exact exit opens."""

    up_bp: Array
    stress_bp: Array
    exit_lag_min: Indices
    has_entry: Bool


@dataclass(frozen=True, slots=True)
class Feature:
    """Decision score and previous-session absolute-score thresholds."""

    score: Array
    quantile: dict[int, Array]


@dataclass(frozen=True, slots=True)
class Tape:
    """Filled trades and slot diagnostics. All amounts are per USD 3k gross DV01."""

    dates: pd.DatetimeIndex
    eligible: Bool
    day: Indices
    clock: Indices
    gross_bp: Array
    desk_bp: Array
    stress_bp: Array
    exit_lag_min: Indices
    size_fraction: Array
    n_signals: int | None
    n_signals_missing_entry: int | None
    n_excluded_diagnostic: int | None = 0

    def take(self, trades: Bool, dates: Bool | None = None) -> Tape:
        """Restrict fills and optionally the eligible session denominator."""
        return replace(
            self,
            eligible=self.eligible if dates is None else (self.eligible & dates),
            day=self.day[trades],
            clock=self.clock[trades],
            gross_bp=self.gross_bp[trades],
            desk_bp=self.desk_bp[trades],
            stress_bp=self.stress_bp[trades],
            exit_lag_min=self.exit_lag_min[trades],
            size_fraction=self.size_fraction[trades],
            n_signals=None,
            n_signals_missing_entry=None,
            n_excluded_diagnostic=None,
        )

    def daily(self, trade_values: Array | None = None) -> Array:
        """Sum a trade value or count trades by date, retaining days without fills."""
        return np.bincount(self.day, weights=trade_values, minlength=len(self.dates)).astype(float)


def round_trip_bp(model: desk_cost.DeskCost, size_k: Array) -> Array:
    """Vectorize the two-order desk model while respecting its complete fitted range."""
    if len(size_k) and ((size_k < model.dv01_min_k).any() or (size_k > model.dv01_max_k).any()):
        raise ValueError("A simulated order is outside its instrument's desk cost fit")
    return 2 * np.maximum(model.c1_bp + model.c2_bp_per_k * size_k, 0)


def long_marks(market: Market, root: str, horizon: int, delay: int) -> tuple[Array, Array, Indices]:
    """Mark the long return and one-tick round trip on one selected daily contract."""
    entry_at, deadline_at = DECISIONS + delay, DECISIONS + delay + horizon
    entry = market.open[:, entry_at]
    exact = market.open[:, deadline_at]
    earlier, earlier_at = previous_bars(market.close)
    fallback = earlier[:, deadline_at]
    lag_min = np.where(np.isfinite(exact), 0, deadline_at - earlier_at[:, deadline_at])
    exit_price = np.where(np.isfinite(exact), exact, fallback)
    up_bp = price_return_bp(entry, exit_price, root)
    entry_dv01_usd = entry * POINT_USD[root] * DURATION[root] / 10_000
    tick_usd = market.tick_points * POINT_USD[root]
    stress_bp = (tick_usd[:, None] + FEE_USD) / entry_dv01_usd
    return up_bp, stress_bp, lag_min


class Engine:
    """Feature history for one continuous sample and a separate scoring window within it."""

    def __init__(
        self,
        dates: pd.DatetimeIndex,
        markets: dict[str, Market],
        flows: dict[str, Flow],
        events: Events,
        models: dict[str, desk_cost.DeskCost],
        *,
        scoring: slice,
    ) -> None:
        self.dates = dates
        self.markets = markets
        self.flows = flows
        self.events = events
        self.models = models
        self.scoring = scoring
        self._past: dict[str, Feature] = {}
        self._mark_target = ""
        self._marks: dict[tuple[int, int], Marks] = {}

    def past(self, target: str) -> Feature:
        """Return the same-contract five-minute price move using only closes strictly before t."""
        if target not in self._past:
            score = np.zeros((len(self.dates), N_CLOCKS))
            for root, weight in STRUCTURES[target]:
                earlier, _ = previous_bars(self.markets[root].close)
                score += weight * price_return_bp(
                    earlier[:, DECISIONS - 5], earlier[:, DECISIONS], root
                )
            self._past[target] = Feature(score, prior_quantiles(score, (80, 90)))
        return self._past[target]

    def feature(self, key: FlowKey, quantiles: tuple[int, ...]) -> Feature:
        """Build the source score, aggregating normalized leg scores by signed DV01 weight."""
        source, lookback, mode = key
        if mode == "past_price":
            return self.past(source)
        score = np.zeros((len(self.dates), N_CLOCKS))
        for root, weight in STRUCTURES[source]:
            score += weight * normalize_flow(self.flows[root], lookback, mode)
        return Feature(score, prior_quantiles(score, quantiles))

    def mark(self, target: str, horizon: int, delay: int = 0) -> Marks:
        """Compute synchronous target-leg marks for the scoring window only."""
        if target != self._mark_target:
            self._marks.clear()
            self._mark_target = target
        key = horizon, delay
        if key not in self._marks:
            shape = len(self.dates[self.scoring]), N_CLOCKS
            up_bp, stress_bp = np.zeros(shape), np.zeros(shape)
            lag_min = np.zeros(shape, dtype=np.int64)
            has_entry = np.ones(shape, dtype=bool)
            for root, weight in STRUCTURES[target]:
                market = self.markets[root].window(self.scoring)
                leg_bp, leg_stress_bp, leg_lag = long_marks(market, root, horizon, delay)
                up_bp += weight * leg_bp
                stress_bp += abs(weight) * leg_stress_bp
                np.maximum(lag_min, leg_lag, out=lag_min)
                has_entry &= np.isfinite(market.open[:, DECISIONS + delay])
            self._marks[key] = Marks(up_bp, stress_bp, lag_min, has_entry)
        return self._marks[key]

    def orders(self, rule: Rule, feature: Feature, rows: slice) -> Array:
        """Propose a side at t using flow and prices ending by t, before the entry is observable."""
        score = feature.score[rows]
        if rule.direction == "placebo":
            donors = placebo_donors(len(self.dates))[rows]
            score = feature.score[np.maximum(donors, 0)].copy()
            score[donors < 0] = np.nan
        passed = np.isfinite(score)
        if rule.threshold_pct:
            passed &= np.abs(score) >= feature.quantile[rule.threshold_pct][rows, None]
        side = np.sign(score)
        if rule.direction in {
            "large_reversal",
            "price_sign",
            "aligned",
            "disagree",
            "fade_aligned",
        }:
            past = self.past(rule.target)
            past_bp = past.score[rows]
            if rule.direction in {"large_reversal", "fade_aligned"}:
                passed &= np.abs(past_bp) >= past.quantile[90][rows, None]
            if rule.direction in {"aligned", "fade_aligned"}:
                passed &= side * past_bp > 0
            if rule.direction == "disagree":
                passed &= side * past_bp < 0
            if rule.direction == "price_sign":
                passed &= np.isfinite(past_bp)
                side = np.sign(past_bp)
            if rule.direction in {"large_reversal", "fade_aligned"}:
                side = -side
        passed &= self.events.window(rows).gate(rule)
        return np.where(passed, side, 0.0)

    def run(
        self,
        rule: Rule,
        feature: Feature,
        *,
        exact_exits: bool = False,
        delay: int = 0,
    ) -> Tape:
        """Schedule at literal entry clocks and optionally re-mark the same trades."""
        dates = self.dates[self.scoring]
        has_tn = any(
            root == "TN" for name in (rule.target, rule.source) for root, _ in STRUCTURES[name]
        )
        eligible = np.asarray(dates >= TN_LAUNCH) if has_tn else np.ones(len(dates), dtype=bool)
        side = self.orders(rule, feature, self.scoring)
        proposed = (side != 0) & eligible[:, None]
        literal = self.mark(rule.target, rule.horizon_min)
        fillable = literal.has_entry
        day, clock = schedule(proposed & fillable, rule.horizon_min)
        n_fills = len(day)
        marks = self.mark(rule.target, rule.horizon_min, delay)
        keep = marks.has_entry[day, clock]
        if exact_exits:
            keep &= marks.exit_lag_min[day, clock] == 0
        day, clock = day[keep], clock[keep]
        if not np.isfinite(marks.up_bp[day, clock]).all():
            raise ValueError("An entry has no same-session exit or fallback")
        size_fraction = order_size_fraction(rule, feature, self.scoring, day, clock)
        gross_bp = marks.up_bp[day, clock] * side[day, clock] * size_fraction
        cost_bp = np.zeros(len(day))
        for root, weight in STRUCTURES[rule.target]:
            leg_size = size_fraction * abs(weight)
            cost_bp += leg_size * round_trip_bp(self.models[root], DV01_K * leg_size)
        return Tape(
            dates,
            eligible,
            day,
            clock,
            gross_bp,
            gross_bp - cost_bp,
            gross_bp - marks.stress_bp[day, clock] * size_fraction,
            marks.exit_lag_min[day, clock],
            size_fraction,
            int(proposed.sum()),
            int(np.count_nonzero(proposed & ~fillable)),
            n_fills - len(day),
        )


def order_size_fraction(
    rule: Rule, feature: Feature, rows: slice, day: Indices, clock: Indices
) -> Array:
    """Size a direction from full DV01 or a half-to-full taper using past-only quantiles."""
    scaled = np.ones(len(day))
    if rule.sizing == "taper":
        abs_score = np.abs(feature.score[rows][day, clock])
        lower = feature.quantile[rule.threshold_pct][rows][day]
        upper = feature.quantile[99][rows][day]
        np.divide(abs_score - lower, upper - lower, out=scaled, where=upper > lower)
        return 0.5 + 0.5 * np.clip(scaled, 0, 1)
    return scaled


def placebo_donors(n: int) -> Indices:
    """Draw one donor per session uniformly from up to twenty strictly earlier sessions."""
    rng = np.random.default_rng(PLACEBO_SEED)
    offsets = np.arange(n)
    return np.where(
        offsets >= MIN_HISTORY_DAYS,
        offsets - rng.integers(1, np.clip(offsets, 1, LOOKBACK_DAYS) + 1),
        -1,
    )


def needed_quantiles(rules: list[Rule]) -> tuple[int, ...]:
    """Prepare each absolute-score quantile only once for a group of trials."""
    return tuple(
        sorted(
            {r.threshold_pct for r in rules if r.threshold_pct}
            | ({99} if any(r.sizing == "taper" for r in rules) else set())
        )
    )


def registered_rules() -> list[Rule]:
    """The 336 preregistered strategy cells, including H1."""
    return [
        Rule(name, name, lookback, horizon, q, direction)
        for name, lookback, horizon, q, direction in itertools.product(
            REGISTERED_STRUCTURES,
            (1, 5, 15),
            (1, 5, 15, 30),
            (80, 95),
            ("continuation", "large_reversal"),
        )
    ]


def exploration_grid(registered: list[Rule]) -> dict[Rule, str]:
    """Declare unique exploratory rules before reading returns. First block claims duplicates."""
    rules: dict[Rule, str] = {}
    seen = set(registered)
    directions = ("continuation", "large_reversal")

    def add(block: str, rule: Rule) -> None:
        if rule not in seen:
            seen.add(rule)
            rules[rule] = block

    for name, length, hold, q, direction in itertools.product(
        STRUCTURES,
        (1, 3, 5, 10, 15, 30),
        (3, 5, 10, 15, 30),
        (80, 90, 95),
        directions,
    ):
        add("shape_and_time_scale", Rule(name, name, length, hold, q, direction))
    for name, length, hold, q, direction, mode in itertools.product(
        STRUCTURES,
        (5, 15),
        (5, 15, 30),
        (80, 95),
        directions,
        ("trailing_volume", "zscore"),
    ):
        add("flow_normalization", Rule(name, name, length, hold, q, direction, mode))
    for name, length, hold, q, direction in itertools.product(
        STRUCTURES,
        (5, 15),
        (5, 15, 30),
        (80, 95),
        ("aligned", "disagree", "fade_aligned"),
    ):
        add("flow_and_past_return", Rule(name, name, length, hold, q, direction))
    for name, hold, q, direction, gate in itertools.product(
        REGISTERED_STRUCTURES,
        (5, 15, 30),
        (80, 95),
        directions,
        (
            "morning",
            "midday",
            "afternoon",
            "settlement",
            "exit_by_settlement",
            "release_morning",
            "no_0830_release",
            "no_scheduled_fomc",
            "scheduled_fomc_pm",
            "high_vol",
            "low_vol",
        ),
    ):
        add("decision_time_and_events", Rule(name, name, 5, hold, q, direction, filter=gate))
    links = (
        ("ZT", "ZF"),
        ("ZT", "ZN"),
        ("ZF", "ZT"),
        ("ZF", "ZN"),
        ("ZF", "ZB"),
        ("ZN", "ZT"),
        ("ZN", "ZF"),
        ("ZN", "TN"),
        ("ZN", "ZB"),
        ("ZN", "UB"),
        ("ZB", "ZN"),
        ("UB", "ZN"),
        (BASKET, "ZN"),
    )
    for (source, name), length, hold, q, direction in itertools.product(
        links,
        (1, 5, 15),
        (3, 5, 10, 15, 30),
        (80, 95),
        directions,
    ):
        add("cross_contract", Rule(name, source, length, hold, q, direction))
    for name, length, hold, q, direction in itertools.product(
        REGISTERED_STRUCTURES,
        (5, 15),
        (5, 15, 30),
        (80, 95),
        directions,
    ):
        add("size_by_signal", Rule(name, name, length, hold, q, direction, sizing="taper"))
    return rules


def lag_for(n: int) -> int:
    """Registered Bartlett lag for daily inference."""
    return math.floor(4 * (n / 100) ** (2 / 9))


def sharpe(values: Array) -> float:
    """Annualized Sharpe of a zero-inclusive daily series."""
    sd = float(values.std(ddof=1)) if len(values) > 1 else 0
    return float(values.mean() / sd * math.sqrt(YEAR_DAYS)) if sd else math.nan


def daily_estimate(values: Array) -> Json:
    """Mean, annualized Sharpe and Newey-West t on a daily P&L series in yield bp."""
    n = len(values)
    mean = float(values.mean()) if n else math.nan
    t = desk_cost.nw_t(values)
    return {
        "mean_bp_per_day": mean,
        "mean_usd_per_day_at_3k_dv01": mean * 3_000,
        "nw_t": t,
        "annual_sharpe": sharpe(values),
    }


def daily_series(tape: Tape, values: Array) -> Array:
    """Return the full eligible daily sequence for one trade P&L measure."""
    return tape.daily(values)[tape.eligible]


def p_side(t: float, n: int, *, two_sided: bool = False) -> float:
    """Translate HAC t to a t-reference p value with date degrees of freedom."""
    if n < 10 or not np.isfinite(t):
        return math.nan
    return float(2 * stats.t.sf(abs(t), n - 1) if two_sided else stats.t.sf(t, n - 1))


def loo_t(values: Array) -> Array:
    """Compute all leave-one-day-out HAC t statistics after closing the omitted date's slot."""
    n = len(values) - 1
    if n < 10:
        return np.full(n + 1, np.nan)
    i = np.arange(n)[None, :]
    sample = values[i + (i >= np.arange(n + 1)[:, None])]
    mu = sample.mean(axis=1)
    sample -= mu[:, None]
    var = np.einsum("ij,ij->i", sample, sample)
    lag = lag_for(n)
    for k in range(1, lag + 1):
        var += 2 * (1 - k / (lag + 1)) * np.einsum("ij,ij->i", sample[:, k:], sample[:, :-k])
    return divide(mu * n, np.sqrt(np.maximum(var, 0)))


def concentration(values_bp: Array, dates: pd.DatetimeIndex) -> Json:
    """Influence and tail summaries on the zero-inclusive daily P&L in yield bp."""
    if not len(values_bp):
        return {}
    lo, hi = np.quantile(values_bp, (0.05, 0.95))
    largest, worst = int(np.argmax(values_bp)), int(np.argmin(values_bp))
    leave_out = loo_t(values_bp)
    finite = leave_out[np.isfinite(leave_out)]
    return {
        "median_day_bp": float(np.median(values_bp)),
        "winsorized_5pct_mean_bp_per_day": float(np.clip(values_bp, lo, hi).mean()),
        "largest_day": dates[largest].date().isoformat(),
        "largest_day_bp": float(values_bp[largest]),
        "worst_day": dates[worst].date().isoformat(),
        "worst_day_bp": float(values_bp[worst]),
        "mean_ex_largest_day_bp": (
            float((values_bp.sum() - values_bp[largest]) / (len(values_bp) - 1))
            if len(values_bp) > 1
            else math.nan
        ),
        "leave_one_out_nw_t_range": [float(finite.min()), float(finite.max())]
        if len(finite)
        else [],
    }


def summarize(tape: Tape, *, detail: bool = False, years: bool = False) -> Json:
    """Summarize trade economics and daily inference under gross, desk and stress marks."""
    days = tape.dates[tape.eligible]
    n, fills = len(days), len(tape.day)
    total_by_day = tape.daily()[tape.eligible]
    result: Json = {
        "eligible_days": n,
        "trades": fills,
        "trades_per_day": fills / n if n else math.nan,
        "days_with_trades": int(np.count_nonzero(total_by_day)),
    }
    for kind, trade_bp in zip(
        ("gross", "desk", "stress"), (tape.gross_bp, tape.desk_bp, tape.stress_bp), strict=True
    ):
        by_day = daily_series(tape, trade_bp)
        result[kind] = daily_estimate(by_day)
        result[kind]["mean_bp_per_trade"] = float(trade_bp.mean()) if fills else math.nan
        result[kind]["trade_hit_rate"] = float((trade_bp > 0).mean()) if fills else math.nan
        if detail and kind != "gross":
            result[kind]["concentration"] = concentration(by_day, days)
    if detail:
        falls = tape.exit_lag_min[tape.exit_lag_min > 0]
        result["fills"] = {
            "nonzero_signal_clocks_before_position_lock": tape.n_signals,
            "signal_clocks_missing_entry_before_position_lock": tape.n_signals_missing_entry,
            "fallback_exit_trades": len(falls),
            "fallback_max_lag_min": int(falls.max()) if len(falls) else 0,
            "omitted_in_matched_fill_diagnostic": tape.n_excluded_diagnostic,
            "mean_fraction_of_3k_dv01": float(tape.size_fraction.mean()) if fills else math.nan,
        }
    if years:
        result["by_year"] = {
            str(y): summarize(tape.take(tape.dates.year[tape.day] == y, tape.dates.year == y))
            for y in sorted(set(days.year))
        }
    return result


def compact(tape: Tape) -> Json:
    """Store enough for a complete grid audit while keeping the result artifact small."""
    n = int(tape.eligible.sum())
    days = tape.daily()[tape.eligible]
    net_bp = daily_series(tape, tape.desk_bp)
    stress_bp = daily_series(tape, tape.stress_bp)
    net_sharpe = sharpe(net_bp)
    return {
        "eligible_days": n,
        "days_with_trades": int(np.count_nonzero(days)),
        "trades": len(tape.day),
        "trades_per_day": round(len(tape.day) / n, 8),
        "gross_bp_per_day": float(tape.gross_bp.sum()) / n,
        "desk_bp_per_day": float(net_bp.mean()),
        "desk_bp_per_trade": float(tape.desk_bp.mean()) if len(tape.day) else math.nan,
        "desk_nw_t": desk_cost.nw_t(net_bp),
        "desk_annual_sharpe": net_sharpe,
        "desk_trade_hit_rate": float((tape.desk_bp > 0).mean()) if len(tape.day) else math.nan,
        "stress_bp_per_day": float(stress_bp.mean()),
        "stress_bp_per_trade": float(tape.stress_bp.mean()) if len(tape.day) else math.nan,
        "stress_nw_t": desk_cost.nw_t(stress_bp),
        "stress_annual_sharpe": sharpe(stress_bp),
        "_skew": float(stats.skew(net_bp, bias=False)) if np.isfinite(net_sharpe) else math.nan,
        "_kurtosis": (
            float(stats.kurtosis(net_bp, fisher=False, bias=False))
            if np.isfinite(net_sharpe)
            else math.nan
        ),
    }


def paired_trade_contrast(tape_a: Tape, tape_b: Tape, *, detail: bool = True) -> Json:
    """Compare two simulations on the same days with paired HAC inference."""
    if not tape_a.dates.equals(tape_b.dates) or not np.array_equal(
        tape_a.eligible, tape_b.eligible
    ):
        raise ValueError("Paired daily series have different eligible samples")
    out = {}
    for kind in ("gross", "desk", "stress"):
        diff_bp = daily_series(tape_a, getattr(tape_a, f"{kind}_bp")) - daily_series(
            tape_b, getattr(tape_b, f"{kind}_bp")
        )
        est = daily_estimate(diff_bp)
        out[kind] = {
            **est,
            "p_two_sided": p_side(est["nw_t"], len(diff_bp), two_sided=True),
        }
        if detail:
            out[kind]["concentration"] = concentration(diff_bp, tape_a.dates[tape_a.eligible])
    return out


def hac_total(scores: Array) -> Array:
    """Bartlett HAC covariance of summed, date-clustered score contributions."""
    centered = scores - scores.mean(axis=0)
    cov = centered.T @ centered
    lag = lag_for(len(scores))
    for k in range(1, lag + 1):
        cross = centered[k:].T @ centered[:-k]
        cov += (1 - k / (lag + 1)) * (cross + cross.T)
    return cov


def condition_groups(tape: Tape, events: Events) -> dict[str, list[tuple[str, Bool, Bool]]]:
    """Trade labels and day denominators for the five preregistered conditioner tests."""
    all_days = tape.eligible
    f = events.realized_fomc
    return {
        "time_of_day": [
            ("08:35_to_10:29", MORNING[tape.clock], all_days),
            ("10:30_to_13:29", MIDDAY[tape.clock], all_days),
            ("13:30_to_14:55", AFTERNOON[tape.clock], all_days),
        ],
        "release_0830": [
            ("08:30_release", events.release_0830[tape.day], events.release_0830),
            ("other_dates", ~events.release_0830[tape.day], ~events.release_0830),
        ],
        "fomc_1400_to_1455": [
            ("statement_dates", f[tape.day] & FOMC_PM[tape.clock], f),
            ("other_dates", ~f[tape.day] & FOMC_PM[tape.clock], ~f),
        ],
        "trailing_high_vol": [
            ("above_prior_median", events.high_vol[tape.day], events.high_vol),
            (
                "at_or_below_prior_median",
                (events.vol_known & ~events.high_vol)[tape.day],
                events.vol_known & ~events.high_vol,
            ),
        ],
        "settlement_1450_to_1455": [
            ("14:50_to_14:55", SETTLEMENT[tape.clock], all_days),
            ("other_clocks", ~SETTLEMENT[tape.clock], all_days),
        ],
    }


def conditional_hac(tape: Tape, groups: list[Tape], kind: str) -> Json:
    """Two-sided contrasts of net bp per trade with a daily HAC ratio-score covariance."""
    n = int(tape.eligible.sum())
    estimates, influences = [], []
    for book in groups:
        counts = book.daily()[tape.eligible]
        pnl_bp = book.daily(getattr(book, f"{kind}_bp"))[tape.eligible]
        if not counts.sum():
            return {"p_two_sided": math.nan}
        mean = float(pnl_bp.sum() / counts.sum())
        estimates.append(mean)
        influences.append((pnl_bp - mean * counts) / counts.mean())
    diff_bp = np.array(estimates[:-1]) - estimates[-1]
    scores = np.column_stack(influences[:-1]) - influences[-1][:, None]
    covariance = hac_total(scores) / n**2
    if not np.isfinite(covariance).all() or np.linalg.matrix_rank(covariance) < len(diff_bp):
        return {"differences_bp_per_trade_vs_last_group": diff_bp.tolist(), "p_two_sided": math.nan}
    se = np.sqrt(np.diag(covariance))
    test_t = diff_bp / se
    stat = float(diff_bp @ np.linalg.solve(covariance, diff_bp))
    n_df = len(diff_bp)
    return {
        "differences_bp_per_trade_vs_last_group": diff_bp.tolist(),
        "nw_t_by_difference": test_t.tolist(),
        "wald_chi2": stat,
        "wald_df": n_df,
        "p_two_sided": p_side(float(test_t[0]), n, two_sided=True)
        if n_df == 1
        else float(stats.chi2.sf(stat, n_df)),
    }


def conditioners(tape: Tape, event: Events) -> dict[str, Json]:
    """Report realized H1 subgroup performance and their two-sided desk and stress contrasts."""
    out = {}
    for key, groups in condition_groups(tape, event).items():
        books = [tape.take(filter_trades, filter_days) for _, filter_trades, filter_days in groups]
        tests = {kind: conditional_hac(tape, books, kind) for kind in ("desk", "stress")}
        out[key] = {
            "raw_p": tests["desk"]["p_two_sided"],
            "tests": tests,
            "groups": {
                group[0]: summarize(book, detail=True)
                for group, book in zip(groups, books, strict=True)
            },
        }
        # Candidate-clock counts belong to the parent schedule, not its realized subgroups.
        for group in out[key]["groups"].values():
            del group["fills"]
    return out


def flow_regression(engine: Engine, feature: Feature, decision_mask: Bool | None = None) -> Json:
    """OLS of forward price return on I5 and past price with day-clustered HAC standard errors."""
    rows = engine.scoring
    flow = feature.score[rows]
    past_bp = engine.past("ZN").score[rows]
    forward_bp = engine.mark("ZN", 5).up_bp
    good = np.isfinite(forward_bp) & np.isfinite(flow) & np.isfinite(past_bp)
    if decision_mask is not None:
        good &= decision_mask
    day, clock = np.nonzero(good)
    n_days = len(flow)
    y = forward_bp[day, clock]
    x = np.column_stack((np.ones(len(day)), flow[day, clock], past_bp[day, clock]))
    gram = x.T @ x
    beta = np.linalg.solve(gram, x.T @ y)
    residual = y - x @ beta
    restricted = x[:, (0, 2)]
    res_price = y - restricted @ np.linalg.lstsq(restricted, y, rcond=None)[0]
    bread = np.linalg.inv(gram)
    daily_scores = np.column_stack(
        [np.bincount(day, weights=residual * x[:, col], minlength=n_days) for col in range(3)]
    )
    cov = bread @ hac_total(daily_scores) @ bread
    uncertainty = np.sqrt(np.diag(cov))
    total_var = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float((residual**2).sum()) / total_var
    r2_price = 1 - float((res_price**2).sum()) / total_var
    coefs = {}
    for i, name in enumerate(("intercept_bp", "flow_bp_per_unit_imbalance", "past_bp_per_bp")):
        t = float(beta[i] / uncertainty[i])
        delta = float(stats.t.ppf(0.975, n_days - 1) * uncertainty[i])
        coefs[name] = {
            "estimate": float(beta[i]),
            "hac_t": t,
            "p_two_sided": p_side(t, n_days, two_sided=True),
            "ci95": [float(beta[i]) - delta, float(beta[i]) + delta],
        }
    return {
        "n_clock_observations": len(day),
        "n_days": n_days,
        "n_days_with_observations": int(np.unique(day).size),
        "daily_hac_lag": lag_for(n_days),
        "r2_past_return_only": r2_price,
        "r2_with_flow": r2,
        "incremental_r2": r2 - r2_price,
        "coefs": coefs,
    }


def holm(rows: list[Json]) -> None:
    """Adjust one complete family, retaining unestimable rows at p=1."""
    raw = np.array([row["raw_p"] for row in rows])
    p = np.where(np.isfinite(raw), raw, 1)
    order = np.argsort(p, kind="stable")
    adjusted = np.minimum(1, np.maximum.accumulate(p[order] * np.arange(len(rows), 0, -1)))
    for i, adj in zip(order, adjusted, strict=True):
        rows[i]["holm_p"] = float(adj)


def adjust_price_and_placebo(contrasts: dict[str, Json], regression: Json) -> None:
    """Adjust the flow slope and paired comparator p values within each flow and window."""
    flow_regressor = regression["coefs"]["flow_bp_per_unit_imbalance"]
    estimates = [*(row["desk"] for row in contrasts.values()), flow_regressor]
    tests = [{"raw_p": estimate["p_two_sided"]} for estimate in estimates]
    holm(tests)
    for estimate, test in zip(estimates, tests, strict=True):
        estimate["holm_p_among_price_and_placebo_contrasts"] = test["holm_p"]


def sharpe_moments(annual_sharpes: list[float]) -> Json:
    """Return additive moments for daily Sharpes, omitting unestimable trials."""
    values = np.asarray(annual_sharpes) / math.sqrt(YEAR_DAYS)
    finite = values[np.isfinite(values)]
    mean = float(finite.mean()) if len(finite) else 0.0
    return {
        "n": len(finite),
        "mean_daily_sharpe": mean,
        "sum_squared_deviations": float(np.square(finite - mean).sum()),
    }


def sharpe_benchmark(
    annual_sharpes: list[float], n_tests: int, *, archived_moments: Json | None = None
) -> Json:
    """Expected maximum daily Sharpe under a zero-mean null with empirical trial variance."""
    current = sharpe_moments(annual_sharpes)
    n, sums = current["n"], current["sum_squared_deviations"]
    if archived_moments:
        old_n = archived_moments["n"]
        delta = current["mean_daily_sharpe"] - archived_moments["mean_daily_sharpe"]
        sums += archived_moments["sum_squared_deviations"] + delta**2 * n * old_n / (n + old_n)
        n += old_n
    var = sums / (n - 1)
    expected_max = math.sqrt(var) * (
        (1 - np.euler_gamma) * stats.norm.ppf(1 - 1 / n_tests)
        + np.euler_gamma * stats.norm.ppf(1 - 1 / (math.e * n_tests))
    )
    return {
        "n_tests": n_tests,
        "n_sharpes_for_variance": n,
        "cross_sectional_daily_sharpe_variance": var,
        "expected_max_daily_sharpe": float(expected_max),
    }


def deflated_sharpe(row: Json, benchmark: Json) -> float:
    """Bailey and López de Prado statistic with skew, Pearson kurtosis, and a trial benchmark."""
    sr = row["desk_annual_sharpe"] / math.sqrt(YEAR_DAYS)
    if not np.isfinite(sr):
        return math.nan
    skew, kurtosis = row["_skew"], row["_kurtosis"]
    den = math.sqrt(1 - skew * sr + (kurtosis - 1) * sr**2 / 4)
    z = (sr - benchmark["expected_max_daily_sharpe"]) * math.sqrt(row["eligible_days"] - 1) / den
    return float(stats.norm.cdf(z))


def equivalent_cost(target: str, models: dict[str, desk_cost.DeskCost]) -> desk_cost.DeskCost:
    """Equivalent cost model for a fixed gross-DV01 structure through its common fitted domain."""
    weights = STRUCTURES[target]
    if len(weights) == 1:
        return models[weights[0][0]]
    legs = [(models[root], abs(weight)) for root, weight in weights]
    lo = max(model.dv01_min_k / w for model, w in legs)
    hi = min(model.dv01_max_k / w for model, w in legs)
    if lo > hi or any(
        min(
            model.order_cost_bp(lo * w, extrapolate=True),
            model.order_cost_bp(hi * w, extrapolate=True),
        )
        <= 0
        for model, w in legs
    ):
        raise ValueError(
            "Equivalent cost requires an overlapping fit with a linear cost on each leg"
        )
    return desk_cost.DeskCost(
        target,
        sum(model.c1_bp * w for model, w in legs),
        sum(model.c2_bp_per_k * w**2 for model, w in legs),
        lo,
        hi,
    )


def desk_view(target: str, dev: Tape, val: Tape, models: dict[str, desk_cost.DeskCost]) -> Json:
    """Compute the fitted maximum development USD P&L and a 1k-20k Sharpe curve."""
    model = equivalent_cost(target, models)
    gross_per_trade_bp = float(dev.gross_bp.mean())
    size, _ = model.max_pnl_size(gross_per_trade_bp)
    options = [0.0, model.dv01_min_k, model.dv01_max_k, size]
    optimum_k = max(options, key=lambda k: model.trade_pnl_usd(gross_per_trade_bp, k))

    def estimate(tape: Tape, k: float) -> Array:
        net_bp = daily_series(tape, tape.gross_bp) - tape.daily()[
            tape.eligible
        ] * model.round_trip_bp(k)
        return net_bp * (1_000 * k)

    opt = {}
    for name, tape in (("development", dev), ("validation", val)):
        usd = estimate(tape, optimum_k)
        opt[name] = {
            "mean_usd_per_day": float(usd.mean()),
            "nw_t": desk_cost.nw_t(usd),
            "annual_sharpe": sharpe(usd),
        }
    return {
        "development_max_pnl_gross_dv01_k": optimum_k,
        "at_development_size": opt,
        "annual_sharpe_by_gross_dv01_k": {
            str(k): {
                name: sharpe(estimate(tape, k))
                for name, tape in (("development", dev), ("validation", val))
            }
            if model.dv01_min_k <= k <= model.dv01_max_k
            else None
            for k in range(1, 21)
        },
    }


def run_rules(
    engine: Engine, rules: list[Rule], *, show_progress: bool = False
) -> dict[Rule, Json]:
    """Run the declared cells, reusing features within each target, source and lookback."""
    targets: dict[str, dict[FlowKey, list[Rule]]] = defaultdict(lambda: defaultdict(list))
    for rule in rules:
        targets[rule.target][rule.key()].append(rule)
    results = {}
    for target, groups in targets.items():
        for key, group in groups.items():
            feature = engine.feature(key, needed_quantiles(group))
            for rule in group:
                results[rule] = compact(engine.run(rule, feature))
        if show_progress:
            LOG.info("Scored %d development variants through %s", len(results), target)
    return results


def tape_for(engine: Engine, rule: Rule, **kwargs: Any) -> Tape:
    """Run one frozen specification with its own required training-history quantiles."""
    return engine.run(rule, engine.feature(rule.key(), needed_quantiles([rule])), **kwargs)


def spec(rule: Rule) -> Json:
    """Record a complete trade and flow specification with explicit DV01 weights."""
    return {
        "id": rule.label(),
        **asdict(rule),
        "target_dv01_weights": dict(STRUCTURES[rule.target]),
        "source_signed_flow_weights": dict(STRUCTURES[rule.source]),
    }


def eligible_to_rank(row: Json) -> bool:
    """Minimum development support for a finalist, without filtering the trial count."""
    return (
        row["eligible_days"] >= YEAR_DAYS
        and row["days_with_trades"] >= 60
        and row["trades"] >= 100
        and np.isfinite(row["desk_annual_sharpe"])
    )


def select_finalists(
    exploration: dict[Rule, str], development: dict[Rule, Json]
) -> tuple[Rule, Rule]:
    """Freeze the development Sharpe and USD-per-day leaders before scoring validation."""
    can_rank = [r for r in exploration if eligible_to_rank(development[r])]
    if not can_rank:
        raise ValueError("No exploratory specification has enough development observations to rank")
    by_sharpe = max(
        can_rank,
        key=lambda r: (development[r]["desk_annual_sharpe"], development[r]["desk_nw_t"]),
    )
    by_pnl = max(
        can_rank, key=lambda r: (development[r]["desk_bp_per_day"], development[r]["desk_nw_t"])
    )
    return by_sharpe, by_pnl


def neighbors(winner: Rule, universe: dict[Rule, Json]) -> dict[str, Rule]:
    """Use already-counted adjacent clock, lookback, and threshold cells and the parent gate."""
    out = {}
    for field in ("horizon_min", "lookback_min", "threshold_pct"):
        value = getattr(winner, field)
        valid = sorted(
            v
            for v in {getattr(r, field) for r in universe}
            if v != value and replace(winner, **{field: v}) in universe
        )
        below = [v for v in valid if v < value]
        above = [v for v in valid if v > value]
        if below:
            out[f"shorter_or_lower_{field}"] = replace(winner, **{field: below[-1]})
        if above:
            out[f"longer_or_higher_{field}"] = replace(winner, **{field: above[0]})
    for label, parent in (
        ("all_clocks_parent", replace(winner, filter="all")),
        ("ratio_parent", replace(winner, normalization="ratio")),
        ("unit_sizing_parent", replace(winner, sizing="unit")),
        ("unconditioned_continuation", replace(winner, direction="continuation")),
        ("same_contract_source", replace(winner, source=winner.target)),
    ):
        if parent in universe and parent != winner:
            out[label] = parent
    return out


@dataclass(frozen=True, slots=True)
class StudyInput:
    """Price, flow and calendar state from the permitted extract and repository calendars."""

    dates: pd.DatetimeIndex
    markets: dict[str, Market]
    tick: dict[str, Flow]
    true: dict[str, Flow]
    events: Events
    models: dict[str, desk_cost.DeskCost]
    development: slice
    validation: slice
    calibration: slice
    audit: Json
    windows: Json
    degraded_dates: pd.DatetimeIndex

    def engine(self, history: slice, scoring: slice, *, true: bool = False) -> Engine:
        """Create one engine with relative window indices and no cross-gap feature history."""
        return Engine(
            self.dates[history],
            {root: market.window(history) for root, market in self.markets.items()},
            self.true if true else {root: flow.window(history) for root, flow in self.tick.items()},
            self.events.window(history),
            self.models,
            scoring=scoring,
        )


def read_inputs() -> StudyInput:
    """Read only the study extract and checked-in calendars; reject any out-of-window session."""
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["ofi1"]
    manifest = ofi1.manifest()
    if manifest["study"] != "OFI-1" or manifest["windows"] != windows:
        raise ValueError("Extract manifest does not match the OFI-1 declarations")
    dates, audit = session_calendar(windows, ofi1.sessions())
    first_val = dates.searchsorted(windows["validation"][0])
    first_cal = dates.searchsorted(windows["calibration"][0])
    dev, val, cal = slice(0, first_val), slice(first_val, first_cal), slice(first_cal, len(dates))
    extract = ofi1.study_dir()
    rolls = pd.read_parquet(extract / "rolls.parquet")
    if rolls.duplicated(["root", "session_date"]).any():
        raise ValueError("Duplicate root-date role")
    defs = pd.read_parquet(
        extract / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "min_price_increment",
            "first_seen",
            "last_seen",
            "expiration",
        ],
    )
    terms = make_terms(defs, rolls)
    markets, tick, true, by_root = {}, {}, {}, {}
    for root in ROOTS:
        contracts, roll_audit = contract_map(root, dates, rolls, terms)
        markets[root], tick[root], true[root], by_root[root] = load_root(
            root, dates, cal, contracts, windows
        )
        by_root[root]["rolls"] = dict(roll_audit)
    quality = pd.read_csv(extract / "quality.csv")
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet", columns=["date", "condition"]
    )
    degraded = pd.DatetimeIndex(condition.loc[condition["condition"].eq("degraded"), "date"])
    audit = {
        "manifest_counts": manifest["counts"],
        "calendar": audit,
        "roots": by_root,
        "quality_rules_affecting_sample": quality.loc[
            quality["root"].isin(("*", *ROOTS))
            & (
                quality["date_to"].ge(windows["development"][0])
                & quality["date_from"].le(windows["validation"][1])
                | quality["date_to"].ge(windows["calibration"][0])
                & quality["date_from"].le(windows["calibration"][1])
            ),
            ["date_from", "date_to", "root", "schema", "action", "reason"],
        ].to_dict(orient="records"),
        "degraded_eligible_dates": {
            name: dates[sl][dates[sl].isin(degraded)].strftime("%Y-%m-%d").tolist()
            for name, sl in (("development", dev), ("validation", val), ("calibration", cal))
        },
    }
    models = desk_cost.load(extract / "desk_cost.toml")
    LOG.info("Loaded and checked all six contract panels")
    return StudyInput(
        dates,
        markets,
        tick,
        true,
        read_events(dates, markets["ZN"], first_cal),
        models,
        dev,
        val,
        cal,
        audit,
        windows,
        degraded,
    )


def matched_features(a: Array, b: Array) -> Json:
    """Matched-clock true/tick correlation and sign agreement among finite scores."""
    keep = np.isfinite(a) & np.isfinite(b)
    aa, bb = a[keep], b[keep]
    nonzero = (aa != 0) & (bb != 0)
    return {
        "matched_clocks": int(keep.sum()),
        "pearson_r": float(np.corrcoef(aa, bb)[0, 1]),
        "nonzero_sign_agreement": float(np.mean(np.sign(aa[nonzero]) == np.sign(bb[nonzero]))),
        "matched_nonzero_sign_clocks": int(nonzero.sum()),
    }


def calibration_study(data: StudyInput, best: Rule) -> tuple[Json, Engine, Engine]:
    """Apply two frozen rules to true and tick-rule flow on the identical calibration dates."""
    all_cal = slice(None)
    actual = data.engine(data.calibration, all_cal, true=True)
    proxy = data.engine(data.calibration, all_cal)
    stats_by_root = {}
    for root in ROOTS:
        a, b = actual.flows[root], proxy.flows[root]
        stats_by_root[root] = {
            "one_minute_0700_to_1600": matched_features(
                divide(a.signed, a.classified), divide(b.signed, b.classified)
            ),
            "five_minute_decision_clocks": matched_features(
                normalize_flow(a, 5, "ratio"), normalize_flow(b, 5, "ratio")
            ),
        }
    out: Json = {"flow_agreement_by_root": stats_by_root, "use": "seen, design only"}
    for label, rule in (("h1", H1), ("frozen_exploratory_best", best)):
        a = actual.feature(rule.key(), needed_quantiles([rule]))
        b = proxy.feature(rule.key(), needed_quantiles([rule]))
        at = actual.run(rule, a)
        bt = proxy.run(rule, b)
        ids_a, ids_b = at.day * N_CLOCKS + at.clock, bt.day * N_CLOCKS + bt.clock
        common = np.intersect1d(ids_a, ids_b).size
        out[label] = {
            "rule": spec(rule),
            "true": summarize(at, detail=True, years=True),
            "tick": summarize(bt, detail=True, years=True),
            "true_minus_tick_paired": paired_trade_contrast(at, bt),
            "score_agreement": matched_features(a.score, b.score),
            "matching_entry_clocks": int(common),
            "entry_clock_jaccard": common / (len(ids_a) + len(ids_b) - common),
        }
        if rule == H1:
            price = tape_for(actual, PRICE_ONLY)
            out["flow_beyond_price"] = {
                "true_regression": flow_regression(actual, a),
                "tick_regression": flow_regression(proxy, b),
                "price_only_trigger_shared": summarize(price, detail=True, years=True),
            }
            for name, engine, tape, feature in (("true", actual, at, a), ("tick", proxy, bt, b)):
                sign_control = engine.run(PRICE_SIGN, feature)
                placebo = engine.run(PLACEBO, feature)
                contrasts = {
                    "h1_minus_sign_control_paired": paired_trade_contrast(tape, sign_control),
                    "h1_minus_price_only_paired": paired_trade_contrast(tape, price),
                    "h1_minus_placebo_paired": paired_trade_contrast(tape, placebo),
                }
                adjust_price_and_placebo(contrasts, out["flow_beyond_price"][f"{name}_regression"])
                out["flow_beyond_price"][name] = {
                    "price_sign_on_flow_trigger": summarize(sign_control, detail=True, years=True),
                    **contrasts,
                }
                out.setdefault("h1_placebo", {})[name] = summarize(placebo, detail=True, years=True)
    return out, actual, proxy


def boundary_checks() -> None:
    """Verify deadline, rolling-history and one-position timing on synthetic examples."""
    target = DECISIONS[0]
    raw_open = np.full((1, DAY_MINUTES), np.nan)
    raw_close = raw_open.copy()
    raw_open[0, target] = 100
    raw_close[0, target] = 100.1
    raw_open[0, target + 4] = 100.15
    raw_close[0, target + 4] = 100.2
    raw_open[0, target + 5] = 100.3
    raw_close[0, target + 5] = 250
    raw_open[0, target + 6] = 500
    raw_close[0, target + 6] = 501
    tick = np.array([0.015625])
    up, _, lag = long_marks(Market(raw_open, raw_close, tick), "ZN", 5, 0)
    np.testing.assert_allclose(up[0, 0], 0.3 / 100 * 10_000 / DURATION["ZN"])
    np.testing.assert_equal(lag[0, 0], 0)
    raw_open[0, target + 5] = np.nan
    up, _, lag = long_marks(Market(raw_open, raw_close, tick), "ZN", 5, 0)
    np.testing.assert_allclose(up[0, 0], 0.2 / 100 * 10_000 / DURATION["ZN"])
    np.testing.assert_equal(lag[0, 0], 1)

    candidates = np.zeros((1, 11), dtype=bool)
    candidates[0, [0, 1, 4, 5, 6, 10]] = True
    np.testing.assert_array_equal(schedule(candidates, 5)[1], [0, 5, 10])
    values = np.arange(31, dtype=float).reshape(-1, 1)
    q = prior_quantiles(values, (80,))[80]
    np.testing.assert_allclose(
        q[10:], [np.quantile(values[max(0, d - 20) : d], 0.8) for d in range(10, 31)]
    )
    np.testing.assert_equal(np.isnan(q[:10]).all(), True)
    diag = np.random.default_rng(31).normal(size=27)
    np.testing.assert_allclose(
        loo_t(diag), [desk_cost.nw_t(np.delete(diag, i)) for i in range(len(diag))]
    )


def library_causality_check() -> None:
    """Exercise the library corruption and truncation test at minute availability timestamps."""
    rng = np.random.default_rng(921)
    start = pd.Timestamp("2022-03-16T11:00:00Z")
    index = pd.date_range(start + pd.Timedelta(minutes=1), periods=DAY_MINUTES, freq="min")
    data = pd.DataFrame(
        {
            "close": 130 + np.cumsum(rng.normal(0, 0.01, DAY_MINUTES)),
            "signed": rng.integers(-100, 100, DAY_MINUTES),
            "classified": rng.integers(100, 900, DAY_MINUTES),
        },
        index=index,
    )

    def compute(frame: pd.DataFrame) -> pd.DataFrame:
        n = len(frame)
        cols = frame.to_numpy(dtype=float)
        close = np.full((1, DAY_MINUTES), np.nan)
        signed, gross = np.zeros_like(close), np.zeros_like(close)
        close[0, :n], signed[0, :n], gross[0, :n] = cols.T
        asof, _ = previous_bars(close)
        move_bp = price_return_bp(asof[:, DECISIONS - 5], asof[:, DECISIONS], "ZN")[0]
        flow = normalize_flow(Flow(signed, gross), 5, "ratio")[0]
        clock_index = start + pd.to_timedelta(DECISIONS, unit="min")
        return pd.DataFrame({"flow": flow, "past_bp": move_bp}, index=clock_index)

    assert_causal(compute, data, cut_points=9)


def order_snapshot(
    engine: Engine,
    rule: Rule,
    day: int,
    clock: int,
) -> Array:
    """Decision and intended size before t's bar starts, conditional on any existing position."""
    feature = engine.feature(rule.key(), needed_quantiles([rule]))
    orders = engine.orders(rule, feature, slice(day, day + 1))
    earlier = DECISIONS[:clock]
    present = np.ones(len(earlier), dtype=bool)
    for root, _ in STRUCTURES[rule.target]:
        present &= np.isfinite(engine.markets[root].open[day, earlier])
    earlier_entries = schedule((orders[:, :clock] != 0) & present, rule.horizon_min)[1]
    busy = len(earlier_entries) > 0 and earlier_entries[-1] + rule.horizon_min > clock
    direction = 0.0 if busy else orders[0, clock]
    intended_size = (
        order_size_fraction(rule, feature, slice(None), np.array([day]), np.array([clock]))[0]
        if direction != 0
        else 0.0
    )
    return np.array(
        [
            direction,
            intended_size,
            float(busy),
            orders[0, clock],
            feature.score[day, clock],
            engine.past(rule.target).score[day, clock],
            float(engine.events.high_vol[day]),
            float(engine.events.vol_known[day]),
            *(feature.quantile[q][day] for q in needed_quantiles([rule])),
        ]
    )


def corruption_check(engine: Engine, rules: list[Rule], clock: int) -> Json:
    """Overwrite all decision inputs stamped t or later through the end of the sample."""
    dates = engine.dates[-100:]
    shape = (len(dates), DAY_MINUTES)
    day = len(dates) - 3
    after = np.arange(np.prod(shape)).reshape(shape) >= day * DAY_MINUTES + DECISIONS[clock]
    before_market = {r: m.window(slice(-len(dates), None)) for r, m in engine.markets.items()}
    before_flow = {r: f.window(slice(-len(dates), None)) for r, f in engine.flows.items()}
    bad_market = {
        r: Market(
            np.where(after, 950 + np.nan_to_num(m.open) * 2, m.open),
            np.where(after, 750 + np.nan_to_num(m.close) * 3, m.close),
            m.tick_points,
        )
        for r, m in before_market.items()
    }
    bad_flow = {
        r: Flow(
            np.where(after, 1e6 - f.signed, f.signed),
            np.where(after, 2e6 + f.classified, f.classified),
        )
        for r, f in before_flow.items()
    }
    events = engine.events.window(slice(-len(dates), None))
    a_vol, a_known = volatility_state(before_market["ZN"])
    b_vol, b_known = volatility_state(bad_market["ZN"])
    a = Engine(
        dates,
        before_market,
        before_flow,
        replace(events, high_vol=a_vol, vol_known=a_known),
        engine.models,
        scoring=slice(None),
    )
    b = Engine(
        dates,
        bad_market,
        bad_flow,
        replace(events, high_vol=b_vol, vol_known=b_known),
        engine.models,
        scoring=slice(None),
    )
    for rule in rules:
        np.testing.assert_allclose(
            order_snapshot(a, rule, day, clock),
            order_snapshot(b, rule, day, clock),
            rtol=0,
            atol=0,
            equal_nan=True,
        )
    timestamp = dates[day].tz_localize(NY) + pd.Timedelta(minutes=int(CLOCKS[clock]))
    return {
        "decision_utc": timestamp.tz_convert("UTC").isoformat(),
        "rules": [r.label() for r in rules],
        "corrupted_minutes_per_root_including_missing_slots": int(after.sum()),
        "n_roots_corrupted": len(bad_flow),
        "passed": True,
    }


def public_cell(row: Json) -> Json:
    """Remove DSR working moments from the compact trial summary."""
    return {key: val for key, val in row.items() if not key.startswith("_")}


def historical_headlines(engine: Engine, data: StudyInput) -> tuple[Json, dict[str, Tape]]:
    """Run the registered ZN hypotheses, controls, fill checks and five conditioners."""
    feature = engine.feature(H1.key(), (80,))
    h1 = engine.run(H1, feature)
    book = {
        "h1": h1,
        "h2": engine.run(H2, feature),
        "price_sign_on_flow_trigger": engine.run(PRICE_SIGN, feature),
        "price_only_trigger": tape_for(engine, PRICE_ONLY),
        "placebo": engine.run(PLACEBO, feature),
        "h1_exact_exit_only": engine.run(H1, feature, exact_exits=True),
        "h1_one_minute_delay": engine.run(H1, feature, delay=1),
    }
    contrasts = {
        k: paired_trade_contrast(h1, book[k])
        for k in (
            "price_sign_on_flow_trigger",
            "price_only_trigger",
            "placebo",
        )
    }
    regression = flow_regression(engine, feature)
    adjust_price_and_placebo(contrasts, regression)

    post_mdp2 = h1.dates > MDP2_LAST
    no_degraded = ~h1.dates.isin(data.degraded_dates)
    results = {
        "h1": summarize(h1, detail=True, years=True),
        "h2": summarize(book["h2"], detail=True, years=True),
        "placebo": summarize(book["placebo"], detail=True, years=True),
        "flow_beyond_price": {
            k: summarize(book[k], detail=True, years=True)
            for k in (
                "price_sign_on_flow_trigger",
                "price_only_trigger",
            )
        }
        | {"regression": regression, "paired_h1_minus_control": contrasts},
        "conditioners": conditioners(h1, engine.events.window(engine.scoring)),
        "sensitivities": {
            "exact_exit_open_only": summarize(book["h1_exact_exit_only"], detail=True),
            "one_minute_delay": summarize(book["h1_one_minute_delay"], detail=True),
            "post_mdp2": summarize(h1.take(post_mdp2[h1.day], post_mdp2), detail=True),
            "exclude_vendor_degraded": summarize(
                h1.take(no_degraded[h1.day], no_degraded), detail=True
            ),
        },
    }
    return results, book


def family_study(
    registered: list[Rule],
    development: dict[Rule, Json],
    validation: dict[Rule, Json],
    development_engine: Engine,
    validation_engine: Engine,
    *,
    dev_conditioners: dict[str, Json],
) -> Json:
    """Adjust the full preregistered family and size every strategy positive in both samples."""
    n_tests = len(registered) + len(dev_conditioners)
    if n_tests != 341:
        raise AssertionError("Expected exactly 341 preregistered secondary tests")
    benchmark = sharpe_benchmark(
        [development[rule]["desk_annual_sharpe"] for rule in registered], n_tests
    )
    cells, desk = [], []
    for rule in registered:
        a, b = development[rule], validation[rule]
        p = p_side(a["desk_nw_t"], a["eligible_days"])
        cells.append(
            {
                "rule": spec(rule),
                "p_sidedness": "one-sided",
                "development": public_cell(a),
                "validation": public_cell(b),
                "raw_p": p,
                "deflated_sharpe_probability": deflated_sharpe(a, benchmark),
            }
        )
        if a["desk_bp_per_day"] > 0 and b["desk_bp_per_day"] > 0:
            d_book = tape_for(development_engine, rule)
            v_book = tape_for(validation_engine, rule)
            desk.append(
                {
                    "rule": spec(rule),
                    **desk_view(rule.target, d_book, v_book, development_engine.models),
                }
            )
    conditioner_rows = [
        {"id": k, "raw_p": v["raw_p"], "p_sidedness": "two-sided"}
        for k, v in dev_conditioners.items()
    ]
    holm(cells + conditioner_rows)
    for row in conditioner_rows:
        dev_conditioners[row["id"]]["holm_p"] = row["holm_p"]
    best = max(registered, key=lambda r: development[r]["desk_annual_sharpe"])
    best_row = next(cell for cell in cells if cell["rule"]["id"] == best.label())
    return {
        "n_tests": n_tests,
        "n_strategy_cells": len(cells),
        "n_conditioners": len(conditioner_rows),
        "sharpe_benchmark": benchmark,
        "n_strategy_cells_positive_in_development": sum(
            development[r]["desk_bp_per_day"] > 0 for r in registered
        ),
        "n_strategy_cells_positive_in_validation": sum(
            validation[r]["desk_bp_per_day"] > 0 for r in registered
        ),
        "n_strategy_cells_positive_in_both": len(desk),
        "n_tests_passing_holm_5pct": sum(row["holm_p"] <= 0.05 for row in cells + conditioner_rows),
        "n_strategies_passing_holm_5pct": sum(row["holm_p"] <= 0.05 for row in cells),
        "best_development_sharpe_cell": {
            "rule": spec(best),
            "development": summarize(tape_for(development_engine, best), detail=True, years=True),
            "validation": summarize(tape_for(validation_engine, best), detail=True, years=True),
            "holm_p": best_row["holm_p"],
            "deflated_sharpe_probability": best_row["deflated_sharpe_probability"],
        },
        "cells": cells,
        "conditioner_tests": conditioner_rows,
        "desk_view": desk,
    }


def paired_calibration_tests(calibration: Json) -> None:
    """Adjust the scoped true-versus-tick contrasts across the two frozen rules."""
    paired = [
        calibration[k]["true_minus_tick_paired"]["desk"] for k in ("h1", "frozen_exploratory_best")
    ]
    tests = [{"raw_p": a["p_two_sided"]} for a in paired]
    holm(tests)
    for a, b in zip(paired, tests, strict=True):
        a["holm_p"] = b["holm_p"]


def gates(dev: Json, val: Json, calibration: Json, windows: Json) -> Json:
    """Evaluate the declared economics and determine whether either holdout can be scored."""
    a, b = dev["h1"]["desk"], val["h1"]["desk"]
    kill1 = a["mean_bp_per_day"] <= 0 or not a["nw_t"] >= 2.0
    kill2 = b["mean_bp_per_day"] <= 0
    return {
        "development_h1": {
            "verdict": "reject" if kill1 else "pass",
            "nonpositive_net": a["mean_bp_per_day"] <= 0,
            "nw_t_below_2": not a["nw_t"] >= 2,
            "desk": a,
            "stress": dev["h1"]["stress"],
            "placebo_desk": dev["placebo"]["desk"],
            "placebo_stress": dev["placebo"]["stress"],
        },
        "validation_h1": {
            "verdict": "reject" if kill2 else "pass",
            "nonpositive_net": kill2,
            "desk": b,
            "stress": val["h1"]["stress"],
            "placebo_desk": val["placebo"]["desk"],
            "placebo_stress": val["placebo"]["stress"],
        },
        "ofi1l_holdout": {
            "dates": windows["holdout"],
            "criteria_1_and_2_passed": not (kill1 or kill2),
            "verdict": "ineligible" if kill1 or kill2 else "awaiting_owner_run",
            "scored": False,
            "data_in_extract": False,
        },
        "ofi1l_status": "reject" if kill1 or kill2 else "watch",
        "ofi1f_forward_holdout": {
            "dates": windows["holdout_forward"],
            "verdict": "pending_round_2_rule_and_forward_data",
            "scored": False,
            "data_in_extract": False,
            "calibration_h1_desk": calibration["h1"]["true"]["desk"],
            "calibration_h1_stress": calibration["h1"]["true"]["stress"],
        },
    }


def study() -> tuple[Json, list[Json]]:
    """Run the declared protocol and freeze all exploratory decisions before validation."""
    boundary_checks()
    library_causality_check()
    data = read_inputs()
    registered = registered_rules()
    exploration = exploration_grid(registered)
    develop = data.engine(data.development, slice(None))
    development = run_rules(develop, registered + list(exploration), show_progress=True)
    winner, economic = select_finalists(exploration, development)
    nearby = neighbors(winner, development)
    LOG.info("Froze the development leaders and %d neighboring cells", len(nearby))
    validate = data.engine(slice(0, data.calibration.start), data.validation)
    validation = run_rules(
        validate,
        registered
        + [r for r in dict.fromkeys([winner, economic, *nearby.values()]) if r not in registered],
    )
    dev, dev_books = historical_headlines(develop, data)
    val, _ = historical_headlines(validate, data)
    h2_tests = [
        {"raw_p": p_side(a["h2"]["desk"]["nw_t"], a["h2"]["eligible_days"])} for a in (dev, val)
    ]
    holm(h2_tests)
    for results, test in zip((dev, val), h2_tests, strict=True):
        results["h2"]["one_sided_test"] = test

    family = family_study(
        registered, development, validation, develop, validate, dev_conditioners=dev["conditioners"]
    )
    best_d, best_v = tape_for(develop, winner), tape_for(validate, winner)
    fill_diagnostics = {}
    extra_metrics = {k: compact(v) for k, v in dev_books.items() if k != "h1"}
    for label, kwargs in (
        ("exact_exit_open_only", {"exact_exits": True}),
        ("one_minute_delay", {"delay": 1}),
    ):
        d, v = tape_for(develop, winner, **kwargs), tape_for(validate, winner, **kwargs)
        fill_diagnostics[label] = {
            "development": summarize(d, detail=True),
            "validation": summarize(v, detail=True),
        }
        extra_metrics[f"best_{label}"] = compact(d)

    trial_counts = {
        "preregistered_strategy_cells": len(registered),
        "preregistered_conditioners": len(dev["conditioners"]),
        "exploratory_strategy_cells": len(exploration),
        "other_named_strategy_and_fill_cells": len(extra_metrics),
        "incremental_flow_regression": 1,
    }
    total = sum(trial_counts.values())
    search_benchmark = sharpe_benchmark(
        [development[r]["desk_annual_sharpe"] for r in exploration], len(exploration)
    )
    full_benchmark = sharpe_benchmark(
        [
            r["desk_annual_sharpe"]
            for r in itertools.chain(development.values(), extra_metrics.values())
        ],
        total,
    )
    cal, true_engine, tick_engine = calibration_study(data, winner)
    paired_calibration_tests(cal)
    LOG.info("Completed all window estimates and calibration comparisons")

    registered_tests = {cell["rule"]["id"]: cell for cell in family["cells"]}
    ledger = []
    for group, rules in (("registered", registered), ("exploratory", exploration)):
        for rule in rules:
            a, b = development[rule], validation.get(rule)
            tested = registered_tests.get(rule.label())
            trial = public_cell(a)
            if tested is not None:
                trial.update({key: tested[key] for key in ("raw_p", "holm_p")})
            ledger.append(
                {
                    "group": group,
                    "block": exploration.get(rule, group),
                    "specification": rule.label(),
                    "decision": "positive development mean"
                    if a["desk_bp_per_day"] > 0
                    else "nonpositive",
                    "development": trial,
                    "validation": public_cell(b) if b is not None else {},
                }
            )
    ledger.extend(
        {
            "group": "conditioner",
            "block": "registered",
            "specification": row["id"],
            "decision": "holm p <= 0.05" if row["holm_p"] <= 0.05 else "holm p > 0.05",
            "development": {"raw_p": row["raw_p"], "holm_p": row["holm_p"]},
            "validation": {},
        }
        for row in family["conditioner_tests"]
    )
    ledger.extend(
        {
            "group": "diagnostic",
            "block": "strategy_or_fill",
            "specification": k,
            "decision": "positive development mean" if v["desk_bp_per_day"] > 0 else "nonpositive",
            "development": public_cell(v),
            "validation": {},
        }
        for k, v in extra_metrics.items()
    )
    ledger.append(
        {
            "group": "diagnostic",
            "block": "flow_beyond_price",
            "specification": "forward 5m return on I5 and prior 5m return",
            "decision": "incremental slope",
            "development": {
                "raw_p": dev["flow_beyond_price"]["regression"]["coefs"][
                    "flow_bp_per_unit_imbalance"
                ]["p_two_sided"],
            },
            "validation": {},
        }
    )
    if len(ledger) != total:
        raise AssertionError("Trial log length does not match the evaluated count")
    other = None
    if economic != winner:
        other = {
            "rule": spec(economic),
            "development": summarize(tape_for(develop, economic), detail=True, years=True),
            "validation": summarize(tape_for(validate, economic), detail=True, years=True),
        }
    return {
        "signal": "OFI-1",
        "windows": data.windows,
        "n_variants_evaluated": total,
        "variant_counts": trial_counts,
        "daily_statistics": {
            "sessions_per_year": YEAR_DAYS,
            "calendar_days_without_trades": "zero P&L from instrument launch, including warmup",
            "hac_lag_rule": "floor(4*(T/100)^(2/9))",
            "threshold": "linear quantile over all decision clocks in previous 20 eligible dates",
            "threshold_minimum_days_with_any_score": MIN_HISTORY_DAYS,
            "placebo_seed": PLACEBO_SEED,
        },
        "h1": {
            name: results["h1"] for name, results in (("development", dev), ("validation", val))
        },
        "h2": {
            name: results["h2"] for name, results in (("development", dev), ("validation", val))
        },
        "placebo": {
            name: results["placebo"]
            for name, results in (("development", dev), ("validation", val))
        },
        "flow_beyond_price": {
            name: results["flow_beyond_price"]
            for name, results in (("development", dev), ("validation", val))
        },
        "conditioners": {
            name: results["conditioners"]
            for name, results in (("development", dev), ("validation", val))
        },
        "h1_fill_and_quality_sensitivities": {
            name: results["sensitivities"]
            for name, results in (("development", dev), ("validation", val))
        },
        "family": family,
        "kill_criteria": gates(dev, val, cal, data.windows),
        "exploratory": {
            "label": "EXPLORATORY: ranked on development only",
            "ranks_on": "maximum desk net annual Sharpe; NW t breaks ties",
            "minimum_rank_support": {"eligible_days": YEAR_DAYS, "active_days": 60, "trades": 100},
            "n_variants": len(exploration),
            "n_variants_with_rank_support": sum(
                eligible_to_rank(development[r]) for r in exploration
            ),
            "n_variants_positive_in_development": sum(
                development[r]["desk_bp_per_day"] > 0 for r in exploration
            ),
            "block_counts": dict(Counter(exploration.values())),
            "best": {
                "rule": spec(winner),
                "development": summarize(best_d, detail=True, years=True),
                "validation": summarize(best_v, detail=True, years=True),
                "fill_sensitivities": fill_diagnostics,
                "deflated_sharpe_exploratory": deflated_sharpe(
                    development[winner], search_benchmark
                ),
                "deflated_sharpe_full_study": deflated_sharpe(development[winner], full_benchmark),
            },
            "dev_usd_per_day_leader_if_different": other,
            "sharpe_benchmark_search": search_benchmark,
            "sharpe_benchmark_full_study": full_benchmark,
            "already_counted_neighbors": {
                key: {
                    "rule": spec(rule),
                    "development": public_cell(development[rule]),
                    "validation": public_cell(validation[rule]),
                }
                for key, rule in nearby.items()
            },
        },
        "calibration": cal,
        "data_audit": data.audit,
        "causality_and_boundary_checks": {
            "library_corruption_and_truncation": True,
            "synthetic_exit_overlap_quantile_and_influence_checks": True,
            "development": corruption_check(
                develop,
                [
                    H1,
                    H2,
                    winner,
                    replace(H1, sizing="taper"),
                    replace(H1, normalization="zscore"),
                    replace(H1, source="ZF", filter="high_vol"),
                ],
                15,
            ),
            "validation": corruption_check(validate, [H1, H2, winner], 377),
            "calibration_true": corruption_check(true_engine, [H1, winner], 12),
            "calibration_tick": corruption_check(tick_engine, [H1, winner], 374),
        },
    }, ledger


@dataclass(frozen=True, slots=True)
class StripSignal:
    """Equal-weighted normalized signed volume and same-side contract count."""

    score: Array
    agreement: Indices


def strip_signal(flows: dict[str, Flow]) -> StripSignal:
    """Form the ten-minute strip score from completed minute bars and prior-session RMS."""
    legs = []
    for root in STRIP_ROOTS:
        flow = flows[root]
        signed = trailing_volume(flow.signed, STRIP_LOOKBACK_MIN)
        classified = trailing_volume(flow.classified, STRIP_LOOKBACK_MIN)
        signed[classified <= 0] = np.nan
        legs.append(divide(signed, np.sqrt(prior_mean(signed**2))))
    leg_scores = np.stack(legs)
    score = leg_scores.mean(axis=0)
    agreement = np.count_nonzero(np.sign(leg_scores) * np.sign(score) > 0, axis=0)
    return StripSignal(score, agreement)


def fomc_entry_allowed(events: Events, entry_delay: int) -> Bool:
    """C1 blocks both decisions and their delayed entries from 13:59 on scheduled dates."""
    return ~events.scheduled_fomc[:, None] | (CLOCKS + entry_delay < FOMC_EMBARGO_MIN)


def strip_orders(
    engine: Engine, trial: Json, signal: StripSignal, *, placebo: bool = False
) -> Array:
    """Return fade orders at the decision clock from the strip, calendar and past target move."""
    rows = engine.scoring
    score, agreement = signal.score[rows], signal.agreement[rows]
    if placebo:
        donor = placebo_donors(len(engine.dates))[rows]
        score = np.where(donor[:, None] >= 0, signal.score[np.maximum(donor, 0)], np.nan)
        agreement = signal.agreement[np.maximum(donor, 0)]
    passed = (np.abs(score) >= trial["strip_z_min"]) & (agreement >= STRIP_MIN_AGREEMENT)
    passed &= ~engine.events.scheduled_fomc[rows, None]
    deadline = CLOCKS + STRIP_ENTRY_DELAY_MIN + trial["hold_min"]
    passed &= (CLOCKS <= LAST_STRIP_DECISION_MIN) & (deadline <= SETTLE_MIN)
    if trial["require_same_side_large_price_move"]:
        past = engine.past(trial["target"])
        passed &= np.abs(past.score[rows]) >= past.quantile[90][rows, None]
        passed &= score * past.score[rows] > 0
    return np.where(passed, -np.sign(score), 0.0)


def round2_fills(
    engine: Engine,
    root: str,
    side: Array,
    deadline_min: int,
    delay_min: int,
    *,
    matched_to: Tape | None = None,
) -> Tape:
    """Book or re-mark one outright with a fixed decision-to-exit deadline and USD 3k DV01."""
    dates = engine.dates[engine.scoring]
    has_side = side != 0
    allowed = fomc_entry_allowed(engine.events.window(engine.scoring), delay_min)
    proposed = has_side & allowed
    hold_min = deadline_min - delay_min
    marks = engine.mark(root, hold_min, delay_min)
    dropped_on_remark = 0
    if matched_to is None:
        day, clock = schedule(proposed & marks.has_entry, hold_min)
    else:
        day, clock = matched_to.day, matched_to.clock
        keep = proposed[day, clock] & marks.has_entry[day, clock]
        dropped_on_remark = int(np.count_nonzero(~keep))
        day, clock = day[keep], clock[keep]
    gross_bp = side[day, clock] * marks.up_bp[day, clock]
    stress_bp = marks.stress_bp[day, clock]
    if not (np.isfinite(gross_bp).all() and np.isfinite(stress_bp).all()):
        raise ValueError(f"{root}: filled trade lacks a valid same-contract return or stress mark")
    cost_bp = round_trip_bp(engine.models[root], np.array([DV01_K]))[0]
    return Tape(
        dates=dates,
        eligible=np.ones(len(dates), dtype=bool),
        day=day,
        clock=clock,
        gross_bp=gross_bp,
        desk_bp=gross_bp - cost_bp,
        stress_bp=gross_bp - stress_bp,
        exit_lag_min=marks.exit_lag_min[day, clock],
        size_fraction=np.ones(len(day)),
        n_signals=int(proposed.sum()),
        n_signals_missing_entry=int(np.count_nonzero(proposed & ~marks.has_entry)),
        n_excluded_diagnostic=dropped_on_remark,
    )


def round2_metrics(tape: Tape, *, detail: bool = False) -> Json:
    """Export zero-inclusive daily and per-fill economics, all at the decision DV01."""
    summary = summarize(tape, detail=detail, years=detail)
    gross, net, stress = (summary[name] for name in ("gross", "desk", "stress"))
    metrics = {
        "n_days": summary["eligible_days"],
        "n_trades": summary["trades"],
        "n_active_days": summary["days_with_trades"],
        "trades_per_day": summary["trades_per_day"],
        "mean_net_per_trade_bp": net["mean_bp_per_trade"],
        "daily_net_bp": net["mean_bp_per_day"],
        "nw_t": net["nw_t"],
        "sharpe_annual": net["annual_sharpe"],
        "usd_per_day": net["mean_usd_per_day_at_3k_dv01"],
        "desk_hit_rate": net["trade_hit_rate"],
        "mean_gross_per_trade_bp": gross["mean_bp_per_trade"],
        "daily_gross_bp": gross["mean_bp_per_day"],
        "gross_nw_t": gross["nw_t"],
        "stress_mean_net_per_trade_bp": stress["mean_bp_per_trade"],
        "stress_daily_net_bp": stress["mean_bp_per_day"],
        "stress_nw_t": stress["nw_t"],
        "stress_sharpe_annual": stress["annual_sharpe"],
        "stress_usd_per_day": stress["mean_usd_per_day_at_3k_dv01"],
        "trades_dropped_on_remark": tape.n_excluded_diagnostic,
        "fallback_exit_trades": int(np.count_nonzero(tape.exit_lag_min)),
        "fallback_exit_max_lag_min": int(tape.exit_lag_min.max()) if len(tape.day) else 0,
    }
    if detail:
        metrics.update(
            fills=summary["fills"],
            by_year=summary["by_year"],
            concentration={name: summary[name]["concentration"] for name in ("desk", "stress")},
        )
    return metrics


def gross_timing_split(
    engine: Engine, root: str, side: Array, immediate: Tape, delayed: Tape
) -> Json:
    """Split gross on fills marked at both t and t+1, using the t-open as both denominators."""
    ix0 = immediate.day * N_CLOCKS + immediate.clock
    ix1 = delayed.day * N_CLOCKS + delayed.clock
    _, a, b = np.intersect1d(ix0, ix1, assume_unique=True, return_indices=True)
    day, clock = immediate.day[a], immediate.clock[a]
    opens = engine.markets[root].open[engine.scoring]
    first, second = opens[day, DECISIONS[clock]], opens[day, DECISIONS[clock] + 1]
    early_bp = side[day, clock] * price_return_bp(first, second, root)
    late_bp = delayed.gross_bp[b] * (second / first)
    np.testing.assert_allclose(early_bp + late_bp, immediate.gross_bp[a], rtol=0, atol=1e-12)
    return {
        "n_matched_trades": len(day),
        "n_days": int(immediate.eligible.sum()),
        **{
            label: {
                "mean_gross_per_trade_bp": float(values.mean()) if len(values) else math.nan,
                **daily_estimate(
                    np.bincount(day, weights=values, minlength=len(immediate.dates))[
                        immediate.eligible
                    ]
                ),
            }
            for label, values in (("0_to_1m", early_bp), ("1m_to_deadline", late_bp))
        },
    }


def timing_and_placebo(
    engine: Engine,
    root: str,
    side: Array,
    placebo_side: Array,
    *,
    deadline_min: int,
    main_delay_min: int,
    primary: Tape,
) -> Json:
    """Report selected-rule timing, gross attribution and a past-day placebo."""
    delays = tuple(range(main_delay_min + 2))
    tapes = {
        delay: primary
        if delay == main_delay_min
        else round2_fills(engine, root, side, deadline_min, delay, matched_to=primary)
        for delay in delays
    }
    placebo = round2_fills(engine, root, placebo_side, deadline_min, main_delay_min)
    controls = {
        f"entry_t_plus_{d}": round2_metrics(tapes[d]) for d in delays if d != main_delay_min
    }
    contrasts = {"primary_minus_placebo": paired_trade_contrast(primary, placebo, detail=False)}
    later = tapes[main_delay_min + 1]
    primary_ids = primary.day * N_CLOCKS + primary.clock
    later_ids = later.day * N_CLOCKS + later.clock
    on_same_fills = primary.take(np.isin(primary_ids, later_ids, assume_unique=True))
    contrasts["primary_minus_one_minute_later_on_matched_fills"] = paired_trade_contrast(
        on_same_fills, later, detail=False
    )
    for mark in ("gross", "desk", "stress"):
        holm_contrasts([delta[mark] for delta in contrasts.values()])
    return {
        **round2_metrics(primary, detail=True),
        "timing": {
            "main_entry_delay_min": main_delay_min,
            "exit_min_after_decision": deadline_min,
            "same_scheduled_signals": controls,
            "gross_split_common_t_open_denominator": gross_timing_split(
                engine, root, side, tapes[0], tapes[1]
            ),
        },
        "placebo": round2_metrics(placebo),
        "paired_two_sided_contrasts": contrasts,
    }


def holm_contrasts(estimates: list[Json]) -> None:
    """Adjust a family of pre-specified two-sided contrasts on the decision mark."""
    tests = [{"raw_p": estimate["p_two_sided"]} for estimate in estimates]
    holm(tests)
    for estimate, test in zip(estimates, tests, strict=True):
        estimate["holm_p"] = test["holm_p"]


def round2_h1(engine: Engine) -> tuple[Json, Tape]:
    """Update H1 and its registered controls with the C1 calendar and C2 timing."""
    feature = engine.feature(H1.key(), (80,))
    side = engine.orders(H1, feature, engine.scoring)
    placebo = engine.orders(PLACEBO, feature, engine.scoring)
    tape = round2_fills(engine, "ZN", side, 5, 0)
    report = timing_and_placebo(
        engine, "ZN", side, placebo, deadline_min=5, main_delay_min=0, primary=tape
    )
    contrasts = report["paired_two_sided_contrasts"]
    reports = {}
    for label, comparator in (
        ("price_sign_on_flow_trigger", PRICE_SIGN),
        ("price_only", PRICE_ONLY),
    ):
        inputs = feature if comparator == PRICE_SIGN else engine.past("ZN")
        orders = engine.orders(comparator, inputs, engine.scoring)
        control = round2_fills(engine, "ZN", orders, 5, 0)
        reports[label] = round2_metrics(control)
        contrasts[f"primary_minus_{label}"] = paired_trade_contrast(tape, control, detail=False)
    mask = fomc_entry_allowed(engine.events.window(engine.scoring), 0)
    regression = flow_regression(engine, feature, mask)
    slope = regression["coefs"]["flow_bp_per_unit_imbalance"]
    for mark in ("gross", "desk", "stress"):
        estimates = [delta[mark] for delta in contrasts.values()]
        if mark == "desk":
            estimates.append(slope)
        holm_contrasts(estimates)
    report["flow_beyond_price"] = {"strategies": reports, "regression": regression}
    return report, tape


def score_strip_variant(engine: Engine, trial: Json, feature: StripSignal) -> tuple[Tape, Array]:
    """Execute one declared strip variant at its delayed entry and fixed hold."""
    side = strip_orders(engine, trial, feature)
    deadline = trial["hold_min"] + STRIP_ENTRY_DELAY_MIN
    return round2_fills(engine, trial["target"], side, deadline, STRIP_ENTRY_DELAY_MIN), side


def round2_selection(engine: Engine, feature: StripSignal, block: Json) -> tuple[Json, list[Json]]:
    """Evaluate the registered grid and freeze a winner using just the engine's scoring window."""
    rows = []
    selection = block["selection"]
    for trial in block["variants_declared"]:
        tape, _ = score_strip_variant(engine, trial, feature)
        row = compact(tape)
        rows.append(
            {
                "id": trial["id"],
                **row,
                "raw_p": p_side(row["desk_nw_t"], row["eligible_days"]),
                "rank_support": row["trades"] >= selection["min_trades"]
                and row["days_with_trades"] >= selection["min_active_days"],
            }
        )
    holm(rows)
    estimable = [row for row in rows if np.isfinite(row["desk_annual_sharpe"])]
    supported = [row for row in estimable if row["rank_support"]]
    floor = selection["prefer_supported_cells_meeting_nw_t"]
    meets_floor = [row for row in supported if floor is not None and row["desk_nw_t"] >= floor]
    if not estimable:
        raise ValueError("No declared variant has estimable daily Sharpe")
    winner = max(
        meets_floor or supported or estimable,
        key=lambda row: (row["desk_annual_sharpe"], row["desk_nw_t"]),
    )
    trial = next(trial for trial in block["variants_declared"] if trial["id"] == winner["id"])
    return trial, rows


def describe_strip_rule(engine: Engine, trial: Json, feature: StripSignal) -> tuple[Json, Tape]:
    """Re-mark the single chosen strip rule and its placebo in one window."""
    primary, side = score_strip_variant(engine, trial, feature)
    placebo_side = strip_orders(engine, trial, feature, placebo=True)
    detail = timing_and_placebo(
        engine,
        trial["target"],
        side,
        placebo_side,
        deadline_min=trial["hold_min"] + STRIP_ENTRY_DELAY_MIN,
        main_delay_min=STRIP_ENTRY_DELAY_MIN,
        primary=primary,
    )
    return detail, primary


def private_desk_view(tape: Tape, model: desk_cost.DeskCost) -> Json:
    """Reprice a frozen outright tape over fitted sizes for the private desk artifact."""
    if not len(tape.day):
        return {"status": "no trades"}
    gross_mean_bp = float(tape.gross_bp.mean())
    lo, hi = model.dv01_min_k, model.dv01_max_k
    opt, _ = model.max_pnl_size(gross_mean_bp)
    sizes_k = [0.0, lo, hi, opt]
    if model.c2_bp_per_k != 0:
        zero_cost_k = -model.c1_bp / model.c2_bp_per_k
        if lo <= zero_cost_k <= hi:
            sizes_k.append(zero_cost_k)
    opt_k = max(sizes_k, key=lambda k: model.trade_pnl_usd(gross_mean_bp, k))
    daily_gross_bp = daily_series(tape, tape.gross_bp)
    daily_trades = tape.daily()[tape.eligible]

    def estimate(k: float) -> Json:
        usd = (daily_gross_bp - daily_trades * model.round_trip_bp(k)) * (1_000 * k)
        return {"usd_per_day": float(usd.mean()), "sharpe_annual": sharpe(usd)}

    return {
        "max_pnl_order_dv01_usd": opt_k * 1_000,
        "at_max_pnl_size": estimate(opt_k),
        "by_order_dv01_usd": {str(k * 1_000): estimate(k) for k in range(1, 21) if lo <= k <= hi},
    }


def round2_causality_checks() -> None:
    """Test the strip's same-clock history and minute availability."""
    starts = pd.date_range("2026-01-05T12:00:00Z", freq="B", periods=31)
    offsets = np.arange(DECISIONS[0] - STRIP_LOOKBACK_MIN, DECISIONS[0] + 10)
    index = pd.DatetimeIndex(
        [start + pd.Timedelta(minutes=int(m) + 1) for start in starts for m in offsets]
    )
    rng = np.random.default_rng(401)
    data = pd.DataFrame(
        rng.integers(-100, 101, size=(len(index), len(STRIP_ROOTS))),
        index=index,
        columns=list(STRIP_ROOTS),
    )

    def compute(frame: pd.DataFrame) -> pd.DataFrame:
        day = starts.normalize().searchsorted(frame.index.normalize())
        minute = (frame.index - starts[day]) // pd.Timedelta(minutes=1) - 1
        flows = {}
        for root in STRIP_ROOTS:
            signed = np.zeros((len(starts), DAY_MINUTES))
            volume = np.zeros_like(signed)
            signed[day, minute] = frame[root]
            volume[day, minute] = 500
            flows[root] = Flow(signed, volume)
        signal = strip_signal(flows)
        clock = np.searchsorted(DECISIONS, minute + 1)
        decisions = clock < len(DECISIONS)
        decisions &= DECISIONS[clock] == minute + 1
        rows = day[decisions], clock[decisions]
        return pd.DataFrame(
            {"score": signal.score[rows], "agreement": signal.agreement[rows]},
            index=frame.index[decisions],
        )

    assert_causal(compute, data, cut_points=19)
    verified = compute(data)
    day_11 = verified.index.normalize() == starts[10].normalize()
    assert verified.loc[day_11, "score"].notna().all()
    assert verified.loc[verified.index < starts[10], "score"].isna().all()
    signed = data.to_numpy().reshape(len(starts), len(offsets), len(STRIP_ROOTS))
    sums = signed[:, :STRIP_LOOKBACK_MIN].sum(axis=1)
    leg_z = sums[10] / np.sqrt(np.mean(sums[:10] ** 2, axis=0))
    first_clock = verified.loc[day_11].iloc[0]
    np.testing.assert_allclose(first_clock["score"], leg_z.mean())
    np.testing.assert_equal(first_clock["agreement"], np.count_nonzero(leg_z * leg_z.mean() > 0))


def round2_fill_checks() -> None:
    """Exercise the FOMC embargo, fixed exit and additive gross split on synthetic fills."""
    market_open = np.full((2, DAY_MINUTES), np.nan)
    first = DECISIONS[0]
    market_open[:, first : first + 7] = [100, 101, 102, 104, 105, 106, 200]
    market = Market(market_open, market_open.copy(), np.full(2, 0.015625))
    flags = np.zeros(2, dtype=bool)
    events = Events(flags, np.array([True, False]), flags, flags, flags)
    models = {"ZN": desk_cost.DeskCost("test", 0.1, 0, 1, 4)}
    engine = Engine(
        pd.date_range("2026-01-05", periods=2),
        {"ZN": market},
        {},
        events,
        models,
        scoring=slice(None),
    )
    last_pre = int(np.searchsorted(CLOCKS, FOMC_EMBARGO_MIN)) - 1
    np.testing.assert_array_equal(fomc_entry_allowed(events, 0)[0, last_pre : last_pre + 2], [1, 0])
    np.testing.assert_array_equal(fomc_entry_allowed(events, 1)[0, last_pre : last_pre + 2], [0, 0])
    assert fomc_entry_allowed(events, 1)[1].all()
    side = np.zeros((2, N_CLOCKS))
    side[0, [0, 1]] = 1
    immediate = round2_fills(engine, "ZN", side, 5, 0)
    delayed = round2_fills(engine, "ZN", side, 5, 1, matched_to=immediate)
    np.testing.assert_array_equal(immediate.clock, [0])
    np.testing.assert_array_equal(delayed.clock, [0])
    np.testing.assert_allclose(delayed.gross_bp, price_return_bp(101, 106, "ZN"))
    split = gross_timing_split(engine, "ZN", side, immediate, delayed)
    np.testing.assert_allclose(
        split["0_to_1m"]["mean_gross_per_trade_bp"], price_return_bp(100, 101, "ZN")
    )
    np.testing.assert_allclose(
        split["1m_to_deadline"]["mean_gross_per_trade_bp"],
        (106 - 101) / 100 * 10_000 / DURATION["ZN"],
    )


def ledger_metrics(metrics: Json) -> Json:
    """Project a headline's aggregates onto the study ledger's established columns."""
    return {
        "eligible_days": metrics["n_days"],
        "trades": metrics["n_trades"],
        "desk_bp_per_trade": metrics["mean_net_per_trade_bp"],
        "desk_bp_per_day": metrics["daily_net_bp"],
        "desk_nw_t": metrics["nw_t"],
        "desk_annual_sharpe": metrics["sharpe_annual"],
        "stress_bp_per_day": metrics["stress_daily_net_bp"],
    }


def round2_trial_ledger(h1: Json, followups: dict[str, Json]) -> list[Json]:
    """Log all declared cells plus separately counted fixed rules, controls and timing marks."""
    dev, val = h1["development"], h1["validation"]
    rows = []
    for label, a, b in (
        ("H1 C1", dev, val),
        (
            "H1 t+1 fixed-exit",
            dev["timing"]["same_scheduled_signals"]["entry_t_plus_1"],
            val["timing"]["same_scheduled_signals"]["entry_t_plus_1"],
        ),
        ("H1 shifted-date placebo", dev["placebo"], val["placebo"]),
        *(
            (label, metrics, val["flow_beyond_price"]["strategies"][label])
            for label, metrics in dev["flow_beyond_price"]["strategies"].items()
        ),
    ):
        rows.append(
            {
                "group": "round2_h1",
                "block": "fixed_rule_or_control",
                "specification": label,
                "decision": "fixed",
                "development": ledger_metrics(a),
                "validation": ledger_metrics(b),
            }
        )
    rows.append(
        {
            "group": "round2_h1",
            "block": "contrast",
            "specification": "C1 H1 flow beyond price",
            "decision": "incremental slope",
            "development": {
                "raw_p": dev["flow_beyond_price"]["regression"]["coefs"][
                    "flow_bp_per_unit_imbalance"
                ]["p_two_sided"],
            },
            "validation": {},
        }
    )
    for group, block in followups.items():
        window = block["selection"]["window"]
        a, b = block[window], block["validation"]
        chosen = block["spec"]["id"]
        rows.extend(
            {
                "group": group,
                "block": window,
                "specification": row["id"],
                "decision": "selected" if row["id"] == chosen else "evaluated",
                "development": row,
                "validation": ledger_metrics(b)
                if window == "development" and row["id"] == chosen
                else {},
            }
            for row in block["selection_results"]
        )
        controls = {
            **a["timing"]["same_scheduled_signals"],
            "placebo": a["placebo"],
        }
        validation_controls = (
            {**b["timing"]["same_scheduled_signals"], "placebo": b["placebo"]}
            if window == "development"
            else {}
        )
        for label, alternative in controls.items():
            rows.append(
                {
                    "group": group,
                    "block": f"{window}_diagnostic",
                    "specification": f"{chosen} {label}",
                    "decision": "fixed diagnostic",
                    "development": ledger_metrics(alternative),
                    "validation": (
                        ledger_metrics(validation_controls[label])
                        if label in validation_controls
                        else {}
                    ),
                }
            )
    return rows


def round2_inference(
    archive_moments: Json,
    ledger: list[Json],
    h1_tapes: dict[str, Tape],
    followups: dict[str, Json],
    h1: Json,
) -> Json:
    """Use the full trial count and observed cross-sectional Sharpe variance."""
    current = [row["development"].get("desk_annual_sharpe", math.nan) for row in ledger]
    archived_count = archive_moments["n_tests"]
    benchmark = sharpe_benchmark(
        current, archived_count + len(ledger), archived_moments=archive_moments
    )
    for label, block in followups.items():
        for row in block["selection_results"]:
            row["deflated_sharpe_probability"] = deflated_sharpe(row, benchmark)
        selected = next(
            row for row in block["selection_results"] if row["id"] == block["spec"]["id"]
        )
        block["deflated_sharpe_probability"] = selected["deflated_sharpe_probability"]
        block["one_sided_selection_test"] = {
            k: selected[k] for k in ("raw_p", "holm_p", "rank_support")
        }
        if label == "round2_followup":
            val = block["validation"]
            block["validation_one_sided_p"] = p_side(val["nw_t"], val["n_days"])
        block["selection_results"] = [public_cell(row) for row in block["selection_results"]]
    for window, tape in h1_tapes.items():
        h1[window]["deflated_sharpe_probability"] = deflated_sharpe(compact(tape), benchmark)
    return {
        "round1_count": archived_count,
        "round2_selection_cells": sum(block["n_variants"] for block in followups.values()),
        "round2_fixed_rules_controls_and_marks": len(ledger)
        - sum(block["n_variants"] for block in followups.values()),
        "full_trial_sharpe_benchmark": benchmark,
        "sharpe_variance_samples": (
            "Round 1 development trial Sharpes, Round 2 development (tick) and calibration (true) "
            "trial Sharpes, including fixed trading and timing controls; unestimable Sharpes "
            "contribute to count and are omitted from the variance"
        ),
        "strategy_holm": (
            "one-sided within each 20-cell selection family and across four H1 windows"
        ),
        "contrast_holm": (
            "two-sided by P&L mark within each rule and window, with H1 flow slope in desk family"
        ),
    }


def describe_economics(metrics: Json, *, passes_gate: bool | None = None) -> str:
    """Describe the desk case from the economically relevant observed window."""
    observation = "calibration" if passes_gate is None else "validation"
    sharpe_net = metrics["sharpe_annual"]
    sharpe_text = f"{sharpe_net:.2f}" if np.isfinite(sharpe_net) else "unestimable"
    mechanism = (
        "A desk would fade a synchronized burst if temporary price pressure left enough "
        "reversion after the entry delay to cover execution."
    )
    net = metrics["usd_per_day"]
    stress = metrics["stress_usd_per_day"]
    observation_line = (
        f"At the decision size, {observation} desk net was {net:+.0f} USD/day "
        f"with annual Sharpe {sharpe_text}. Stress was {stress:+.0f} USD/day."
    )
    ruling = {
        None: "The frozen rule is for one forward research test.",
        True: "The rule qualifies for the historical holdout under Amendment 1.",
        False: "The rule failed the Amendment 1 holdout gate.",
    }[passes_gate]
    if not sharpe_net >= 2 or stress <= 0:
        ruling += " The observed net economics fall short of a standalone desk trade."
    return f"{mechanism} {observation_line} {ruling}"


def revise_h1(engines: dict[str, Engine]) -> tuple[Json, dict[str, Tape]]:
    """Apply C1 through C4 to H1 across historical windows and paired calibration feeds."""
    reports, tapes = {}, {}
    tests = []
    for name, engine in engines.items():
        reports[name], tapes[name] = round2_h1(engine)
        row = reports[name]
        tests.append({"raw_p": p_side(row["nw_t"], row["n_days"])})
    holm(tests)
    for row, test in zip(reports.values(), tests, strict=True):
        row["one_sided_strategy_test"] = test
    true_minus_tick = paired_trade_contrast(
        tapes["calibration_true"], tapes["calibration_tick"], detail=False
    )
    for estimate in true_minus_tick.values():
        holm_contrasts([estimate])
    reports["calibration_true_minus_tick"] = true_minus_tick
    return reports, tapes


def forward_pending(windows: Json) -> Json:
    """Register the forward decision and explicit missing results before future data exists."""
    fields = (
        "n_days",
        "n_trades",
        "trades_per_day",
        "mean_net_per_trade_bp",
        "daily_net_bp",
        "nw_t",
        "sharpe_annual",
        "usd_per_day",
        "stress_daily_net_bp",
    )
    return {
        **dict.fromkeys(fields),
        "dates": windows["holdout_forward"],
        "status": "pending owner merge and one forward run",
        "scored": False,
        "kill_4": "daily net <= 0 rejects; positive net validates at NW t >= 1.5, otherwise watch",
    }


def round2_verification() -> Json:
    """Run the timing and causality fixtures before opening the study extract."""
    boundary_checks()
    library_causality_check()
    round2_causality_checks()
    round2_fill_checks()
    return {
        "assert_causal_strip_history_and_minute_availability": True,
        "assert_causal_h1_flow_and_price": True,
        "synthetic_fomc_boundary_fixed_exit_and_additive_gross_split": True,
    }


def round2_study(results: Json) -> tuple[Json, list[Json], Json]:
    """Freeze winners on their stated samples before scoring the historical validation winner."""
    checked = round2_verification()
    data = read_inputs()
    engines = {
        "development": data.engine(data.development, slice(None)),
        "validation": data.engine(slice(0, data.calibration.start), data.validation),
        "calibration_true": data.engine(data.calibration, slice(None), true=True),
        "calibration_tick": data.engine(data.calibration, slice(None)),
    }
    candidates, design_rows = {}, {}
    features = {
        name: strip_signal(engines[name].flows) for name in ("development", "calibration_true")
    }
    selection_windows = {"round2_followup": "development", "round2_ofi1f": "calibration_true"}
    needs_write = False
    for key, name in selection_windows.items():
        block = results[key]
        trial, design_rows[key] = round2_selection(engines[name], features[name], block)
        candidates[key] = trial
        declared_spec = {
            **block["common_spec"],
            **trial,
            "target_duration": DURATION[trial["target"]],
        }
        if "spec" not in block:
            block["spec"] = declared_spec
            block["status"] = "selection frozen before validation scoring"
            needs_write = True
        elif block["spec"] != declared_spec:
            raise ValueError(f"Frozen rule differs from the replicated selection for {key}")
        LOG.info(
            "Froze %s from %s only (%d declared cells)", trial["id"], name, block["n_variants"]
        )
    if needs_write:
        write_json(OUT / "results.json", results)

    h1, h1_tapes = revise_h1(engines)
    a, b = h1["development"], h1["validation"]
    kill1 = a["daily_net_bp"] <= 0 or not a["nw_t"] >= 2
    kill2 = b["daily_net_bp"] <= 0
    h1.update(
        {
            "spec": {
                **spec(H1),
                "decision_dv01_usd_per_order": 3_000,
                "scheduled_fomc_no_entry_et": "13:59 through 14:55 inclusive",
                "pre_settlement_decisions_skipped_by_default": False,
                "threshold_history": "unchanged full registered clock pool across prior sessions",
            },
            "kill_criteria": {
                "kill_1_development": {
                    "triggered": kill1,
                    "verdict": "reject" if kill1 else "pass",
                },
                "kill_2_validation": {"triggered": kill2, "verdict": "reject" if kill2 else "pass"},
                "kill_3_holdout": {
                    "dates": data.windows["holdout"],
                    "scored": False,
                    "verdict": "ineligible after kills 1 and 2"
                    if kill1 or kill2
                    else "pending owner run",
                },
                "kill_4_forward": forward_pending(data.windows),
                "ofi1l_h1_status": "reject" if kill1 or kill2 else "watch",
            },
        }
    )
    private = {
        "round2_h1": {
            name: private_desk_view(tape, data.models["ZN"]) for name, tape in h1_tapes.items()
        }
    }
    followups = {}
    for key, selection in selection_windows.items():
        trial = candidates[key]
        window = results[key]["selection"]["window"]
        selected, tape = describe_strip_rule(engines[selection], trial, features[selection])
        followups[key] = block = {
            **results[key],
            "selection_results": design_rows[key],
            window: selected,
            "concentration": {window: selected["concentration"]},
            "status": "evaluated",
        }
        model = data.models[trial["target"]]
        private[key] = {window: private_desk_view(tape, model)}
        if window == "calibration":
            block["validation"] = forward_pending(data.windows)
            block["forward_history"] = (
                "Use the frozen rule and prior eligible true-flow sessions from the calibration "
                "and forward panels, omitting unscored dates between them. Use an ex-ante "
                "scheduled FOMC calendar covering the full forward window."
            )
            block["why_a_desk_would_trade_it"] = describe_economics(selected)
        else:
            validate = engines["validation"]
            val, val_tape = describe_strip_rule(validate, trial, strip_signal(validate.flows))
            passes_t = bool(selected["nw_t"] >= FOLLOWUP_GATE_T)
            positive_val = bool(val["daily_net_bp"] > 0)
            block.update(
                {
                    "validation": val,
                    "n_variants_scored_in_validation": 1,
                    "passes_gate": passes_t and positive_val,
                    "gate": {
                        "development_nw_t_at_least_2_5": passes_t,
                        "positive_validation_net": positive_val,
                        "historical_holdout_scored": False,
                    },
                    "why_a_desk_would_trade_it": describe_economics(
                        val, passes_gate=passes_t and positive_val
                    ),
                }
            )
            block["concentration"]["validation"] = val["concentration"]
            private[key]["validation"] = private_desk_view(val_tape, model)
    ledger = round2_trial_ledger(h1, followups)
    inference = round2_inference(results["round1_sharpe_moments"], ledger, h1_tapes, followups, h1)
    return (
        {
            **results,
            **followups,
            "round2_h1": h1,
            "round2_inference": inference,
            "round2_checks": {**checked, "holdouts_scored": False},
            "round1_archive": "All unprefixed study result blocks are the Round 1 record.",
        },
        ledger,
        private,
    )


def json_safe(value: Any) -> Any:
    """Convert NumPy scalars and statistical NA values to standard JSON types."""
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    if isinstance(value, np.generic):
        return json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_json(path: Path, value: Json) -> None:
    """Atomically write a deterministic JSON artifact in the study folder."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(json_safe(value), indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def archive_round1_sizing(results: Json, ledger: list[dict[str, str]], private: Json) -> None:
    """Keep legacy split and tapered sizes private, with their full variance in C4."""
    if "round1_sharpe_moments" not in results:
        sharpes = [float(row["desk_annual_sharpe"]) for row in ledger if row["desk_annual_sharpe"]]
        moments = sharpe_moments(sharpes)
        previous = results["exploratory"]["sharpe_benchmark_full_study"]
        np.testing.assert_equal(moments["n"], previous["n_sharpes_for_variance"])
        np.testing.assert_allclose(
            moments["sum_squared_deviations"] / (moments["n"] - 1),
            previous["cross_sectional_daily_sharpe_variance"],
        )
        results["round1_sharpe_moments"] = {**moments, "n_tests": len(ledger)}
    sized = private.setdefault("round1_legacy_size_archive", {})
    for i, row in enumerate(ledger):
        if row["group"] not in {"registered", "exploratory"}:
            continue
        target = row["specification"].split("/", 1)[0]
        if target in ROOTS and row["block"] != "size_by_signal":
            continue
        if row["decision"] == "archived privately":
            continue
        sized.setdefault("trial_rows", {})[row["specification"]] = row
        ledger[i] = {
            **{field: row[field] for field in ("group", "block", "specification")},
            "decision": "archived privately",
        }

    family = results["family"]
    for i, row in enumerate(family["cells"]):
        if row["rule"]["target"] not in ROOTS and "development" in row:
            sized.setdefault("registered_cells", {})[row["rule"]["id"]] = row
            family["cells"][i] = {"rule": row["rule"], "status": "archived privately"}
    leader = family["best_development_sharpe_cell"]
    if leader["rule"]["target"] not in ROOTS and "development" in leader:
        sized["registered_leader"] = leader
        family["best_development_sharpe_cell"] = {
            "rule": leader["rule"],
            "status": "archived privately",
        }
    size_view = family.pop("desk_view", None)
    if size_view:
        sized["registered_desk_view"] = size_view


def write_ledger(archive: list[dict[str, str]], ledger: list[Json]) -> None:
    """Preserve Round 1 and replace the Round 2 portion of the local trial ledger."""
    fields = (
        "group",
        "block",
        "specification",
        "decision",
        "eligible_days",
        "trades",
        "desk_bp_per_trade",
        "desk_bp_per_day",
        "desk_nw_t",
        "desk_annual_sharpe",
        "stress_bp_per_day",
        "validation_desk_bp_per_day",
        "validation_desk_nw_t",
        "validation_desk_annual_sharpe",
        "raw_p",
        "holm_p",
    )
    path = OUT / "trials.csv"
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(archive)
        for row in ledger:
            b = row["validation"]
            flat = {
                **row,
                **row["development"],
                **{
                    f"validation_{f}": b[f]
                    for f in ("desk_bp_per_day", "desk_nw_t", "desk_annual_sharpe")
                    if f in b
                },
            }
            writer.writerow(json_safe(flat))
    temporary.replace(path)


def main() -> None:
    """Score Round 2 and write decision and private size aggregates to separate artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--declare-round2", action="store_true", help="write the variant registry")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    results = register_round2()
    if options.declare_round2:
        return
    with (OUT / "trials.csv").open(newline="") as stream:
        archive = [row for row in csv.DictReader(stream) if not row["group"].startswith("round2_")]
    if len(archive) != results["n_variants_evaluated"]:
        raise ValueError("Archived Round 1 trial count differs from results.json")
    private_path = OUT / "desk_view_private.json"
    old_private = json.loads(private_path.read_text()) if private_path.exists() else {}
    archive_round1_sizing(results, archive, old_private)
    results, ledger, private = round2_study(results)
    private["round1_legacy_size_archive"] = old_private["round1_legacy_size_archive"]
    write_json(private_path, private)
    write_json(OUT / "results.json", results)
    write_ledger(archive, ledger)
    LOG.info("Wrote %d Round 2 trials with %d archived Round 1 trials", len(ledger), len(archive))


if __name__ == "__main__":
    main()
