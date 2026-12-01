"""Recompute the SEAS-1 study from the holdout-free extract.

Run from the worktree with `.venv/bin/python -B research/signals/SEAS-1/codex/study.py`.
Only aggregate P&L and diagnostics are saved. All position clocks are New York wall time.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import tomllib
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
import statsmodels.api as sm
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import seas1

OUT = Path(__file__).resolve().parent
NY = "America/New_York"
ROOTS = seas1.ROOTS
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
POINT_USD = {root: 2_000 if root == "ZT" else 1_000 for root in ROOTS}
ORDER_DV01_USD = 3_000
STRESS_FEE_USD = 2.50
SESSIONS_PER_YEAR = 252
TN_LAUNCH = pd.Timestamp("2016-01-12")
MDP2_LAST = pd.Timestamp("2015-11-19")
KNOWN_OUTAGE = pd.Timestamp("2014-10-03")
DATE_KEY = ("session_date", "instrument_id", "symbol")
FND_BUSINESS_DAY = pd.offsets.CustomBusinessDay(
    calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
)

type Array = npt.NDArray[np.float64]
type Json = dict[str, Any]
type Contract = tuple[int, str]
type Weights = tuple[tuple[str, float], ...]


def minute(hhmm: str) -> int:
    """Convert an ET clock to minutes since local midnight."""
    h, m = map(int, hhmm.split(":"))
    return 60 * h + m


def clock_label(value: int) -> str:
    """Render an ET clock."""
    return f"{value // 60:02d}:{value % 60:02d}"


AT_OPEN, ONFH, AT_11, AT_1130, AT_1430, AT_15 = map(
    minute, ("08:20", "08:50", "11:00", "11:30", "14:30", "15:00")
)
REGISTERED_ENTRIES = tuple(map(minute, ("14:00", "14:30", "14:45")))
SEARCH_ENTRIES = tuple(map(minute, ("14:00", "14:15", "14:30", "14:40", "14:45", "14:50", "14:55")))
SEARCH_ENDS = tuple(map(minute, ("14:45", "14:50", "14:55", "15:05", "15:10", "15:15")))
NEIGHBOR_ENTRIES = tuple(map(minute, ("14:15", "14:30", "14:45")))
FOLLOWUP_ENTRIES = tuple(map(minute, ("14:30", "14:40")))
FOLLOWUP_DECLARED_UTC = "2026-12-01T08:56:40Z"
CLOCKS = tuple(
    sorted(
        {
            AT_OPEN,
            ONFH,
            AT_11,
            AT_1130,
            AT_15,
            AT_15 - 1,
            AT_1430 + 1,
            *(entry - 1 for entry in FOLLOWUP_ENTRIES),
            *(entry + 1 for entry in SEARCH_ENTRIES),
            *(end - 1 for end in SEARCH_ENDS),
            *(end + 5 for end in SEARCH_ENDS),
            *SEARCH_ENTRIES,
            *SEARCH_ENDS,
            *(entry - offset for entry in SEARCH_ENTRIES for offset in (60, 120)),
        }
    )
)


@dataclass(frozen=True, slots=True)
class Terms:
    """Dated tick in price points and first notice date of a joint symbol/ID definition."""

    first: date
    last: date
    tick_points: float
    notice: date


@dataclass(frozen=True, slots=True)
class Market:
    """Own and previous close marks, with ages in minutes after the marked bar ended."""

    price: pd.DataFrame
    age_min: pd.DataFrame
    prev_close: pd.Series
    prev_age_min: pd.Series
    tick_points: pd.Series


@dataclass(frozen=True, slots=True)
class Structure:
    """Fixed weights in units of USD 3k DV01, and whether legs use separate forecasts."""

    weights: Weights
    independent: bool = False

    @property
    def base_dv01_usd(self) -> float:
        """Gross DV01 of the unscaled structure."""
        return ORDER_DV01_USD * sum(abs(weight) for _, weight in self.weights)


@dataclass(frozen=True, slots=True)
class Strategy:
    """A strategy specified by its tradable, decision clock, signal and trading rule."""

    structure: str
    predictor: str
    start: int
    end: int
    sizing: str = "sign"
    gate: str = "all"
    decision: int | None = None

    @property
    def decision_clock(self) -> int:
        """Return the ET decision clock, separate from any delayed fill."""
        return self.start if self.decision is None else self.decision

    @property
    def key(self) -> str:
        """Stable ID that fully identifies the rule."""
        clocks = f"{clock_label(self.start)}-{clock_label(self.end)}"
        decision = "" if self.decision is None else f"@{clock_label(self.decision)}"
        return f"{self.structure}/{self.predictor}/{clocks}{decision}/{self.sizing}/{self.gate}"

    def specification(self) -> Json:
        """Serialize the trading rule, with gross base risk and signed leg weights."""
        item = STRUCTURES[self.structure]
        return {
            "id": self.key,
            "structure": self.structure,
            "leg_weights": dict(item.weights),
            "base_gross_dv01_usd": item.base_dv01_usd,
            "independent_leg_signals": item.independent,
            "predictor": self.predictor,
            "decision_et": clock_label(self.decision_clock),
            "entry_et": clock_label(self.start),
            "exit_et": clock_label(self.end),
            "sizing": self.sizing,
            "filter": self.gate,
        }


STRUCTURES = {
    **{root: Structure(((root, 1.0),)) for root in ROOTS},
    "ZF+ZN+ZB+UB": Structure(tuple((r, 1.0) for r in ("ZF", "ZN", "ZB", "UB"))),
    "ZF+ZN+ZB+UB_leg_signals": Structure(
        tuple((r, 1.0) for r in ("ZF", "ZN", "ZB", "UB")), independent=True
    ),
    "ZN+ZB+UB": Structure((("ZN", 1.0), ("ZB", 1.0), ("UB", 1.0))),
    "ZF+ZN": Structure((("ZF", 1.0), ("ZN", 1.0))),
    "ZB+UB": Structure((("ZB", 1.0), ("UB", 1.0))),
    "all_six": Structure(tuple((r, 1.0) for r in ROOTS)),
    "ZN-ZT": Structure((("ZN", 1.0), ("ZT", -1.0))),
    "ZB-ZF": Structure((("ZB", 1.0), ("ZF", -1.0))),
    "UB-ZN": Structure((("UB", 1.0), ("ZN", -1.0))),
    "TN-ZN": Structure((("TN", 1.0), ("ZN", -1.0))),
    "UB-ZB": Structure((("UB", 1.0), ("ZB", -1.0))),
    "ZN_fly": Structure((("ZT", -0.5), ("ZN", 1.0), ("ZB", -0.5))),
}
STRIP = STRUCTURES["ZF+ZN+ZB+UB"].weights
H1 = Strategy("ZN", "rod", AT_1430, AT_15)
PLACEBO = Strategy("ZN", "rod", AT_11, AT_1130)
DELAYED = Strategy("ZN", "rod", AT_1430 + 1, AT_15, decision=AT_1430)
FOLLOWUP_SPECS = tuple(
    Strategy(root, "rod", entry, exit_clock, gate=gate, decision=entry - 1)
    for root, entry, exit_clock, gate in itertools.product(
        ("UB", "ZB"), FOLLOWUP_ENTRIES, (AT_15 - 5, AT_15), ("all", "skip_scheduled_fomc")
    )
)
FOLLOWUP_SELECTION = "Highest finite development desk-net Newey-West t, then stable strategy ID."


@dataclass(frozen=True, slots=True)
class Pnl:
    """Daily P&L in USD; NaN denotes an ineligible date and zero includes genuine flats."""

    days: pd.DatetimeIndex
    gross_usd: Array
    desk_usd: Array
    stress_usd: Array
    trading: npt.NDArray[np.bool_]
    base_dv01_usd: float

    def take(self, mask: npt.NDArray[np.bool_]) -> Pnl:
        """Restrict a chronological P&L stream to the given dates."""
        return Pnl(
            self.days[mask],
            self.gross_usd[mask],
            self.desk_usd[mask],
            self.stress_usd[mask],
            self.trading[mask],
            self.base_dv01_usd,
        )


def regular_days(sessions: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DatetimeIndex:
    """Use ZN regular sessions with an own-date bar whose start is at or after 14:59 ET."""
    dates = pd.to_datetime(sessions["session_date"])
    if dates.duplicated().any() or dates.ge(cutoff).any():
        msg = "Duplicate session date or session in the excluded holdout"
        raise ValueError(msg)
    if not sessions["regular"].eq(sessions["n_bars"] > 300).all():
        msg = "Regular flag does not agree with the extract's session count rule"
        raise ValueError(msg)
    keep = sessions["regular"] & sessions["last_hm_own_date"].ge("14:59")
    return pd.DatetimeIndex(dates[keep].sort_values(), name="session_date")


def first_notice(expiration: pd.Timestamp) -> date:
    """Use the business day preceding the delivery month, including the Good Friday closure."""
    return (expiration.replace(day=1) - FND_BUSINESS_DAY).date()


def definition_map(definitions: pd.DataFrame) -> dict[Contract, list[Terms]]:
    """Index outright ticks and expirations by the joint ID and raw contract symbol."""
    cols = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "min_price_increment",
        "expiration",
    ]
    terms: dict[Contract, list[Terms]] = {}
    for ident, symbol, start, end, tick, expiry in definitions[cols].itertuples(index=False):
        if pd.isna(expiry) or pd.isna(start) or pd.isna(end) or not np.isfinite(tick) or tick <= 0:
            continue
        item = Terms(start.date(), end.date(), float(tick), first_notice(expiry))
        terms.setdefault((int(ident), str(symbol)), []).append(item)
    return terms


def terms_at(terms: dict[Contract, list[Terms]], key: Contract, day: date) -> Terms | None:
    """Get tick and first notice from an interval covering the entry date."""
    choices = {(t.tick_points, t.notice): t for t in terms.get(key, ()) if t.first <= day <= t.last}
    if len(choices) > 1:
        msg = f"Ambiguous dated definition for {key[1]} on {day}"
        raise ValueError(msg)
    return next(iter(choices.values()), None)


def dated_contracts(
    days: pd.DatetimeIndex, root_rolls: pd.DataFrame, terms: dict[Contract, list[Terms]], root: str
) -> tuple[pd.DataFrame, Counter[str]]:
    """Map each entry date to its safe dated contract using only the prescribed roll roles."""
    if root_rolls["session_date"].duplicated().any():
        msg = f"Duplicate roll dates for {root}"
        raise ValueError(msg)
    role_columns = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    roles = {
        pd.Timestamp(day): (
            (int(front_id), str(front_symbol)),
            (int(second_id), str(second_symbol))
            if pd.notna(second_id) and pd.notna(second_symbol)
            else None,
        )
        for day, front_id, front_symbol, second_id, second_symbol in root_rolls[
            role_columns
        ].itertuples(index=False, name=None)
    }
    rows = []
    counts: Counter[str] = Counter()
    for day in days:
        if root == "TN" and day < TN_LAUNCH:
            counts["before_ultra_10y_launch"] += 1
            continue
        if day not in roles:
            counts["missing_roll_row"] += 1
            continue
        contract, second = roles[day]
        term = terms_at(terms, contract, day.date())
        if term is None:
            counts["no_dated_front_definition"] += 1
            continue
        if term.notice <= day.date():
            if second is None:
                counts["no_second_on_first_notice"] += 1
                continue
            contract = second
            term = terms_at(terms, contract, day.date())
            if term is None or term.notice <= day.date():
                counts["second_not_usable_on_first_notice"] += 1
                continue
            counts["used_second_on_first_notice"] += 1
        rows.append((day, *contract, term.tick_points))
    cols = [*DATE_KEY, "tick_points"]
    return pd.DataFrame(rows, columns=cols), counts


def input_bars(bars: pd.DataFrame, root_rolls: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """Validate the bar timestamps and roles and attach each bar's local minute number."""
    ts = bars["ts"]
    if str(ts.dt.tz) != "UTC" or not ts.is_monotonic_increasing:
        msg = "Trade bars require ordered UTC timestamps"
        raise ValueError(msg)
    if bars.duplicated([*DATE_KEY, "ts"]).any() or not ts.eq(ts.dt.floor("min")).all():
        msg = "Duplicate bars or timestamps off the minute grid"
        raise ValueError(msg)
    local = ts.dt.tz_convert(NY)
    day = pd.to_datetime(bars["session_date"])
    if day.ge(cutoff).any() or not local.dt.tz_localize(None).dt.normalize().eq(day).all():
        msg = "Unexpected holdout or bar date inconsistent with its own New York date"
        raise ValueError(msg)
    if not np.isfinite(bars["close"]).all() or not bars["close"].gt(0).all():
        msg = "Nonpositive or missing trade-bar close"
        raise ValueError(msg)
    roles = bars[[*DATE_KEY, "is_front"]].assign(session_date=day).drop_duplicates()
    roles = roles.merge(root_rolls, on="session_date", validate="many_to_one", how="left")
    front = roles["instrument_id"].eq(roles["front_id"]) & roles["symbol"].eq(roles["front_symbol"])
    second = roles["instrument_id"].eq(roles["second_id"]) & roles["symbol"].eq(
        roles["second_symbol"]
    )
    if not ((roles["is_front"] & front) | (~roles["is_front"] & second)).all():
        msg = "Bar does not match its joint ID, symbol and dated roll role"
        raise ValueError(msg)
    return bars.assign(session_date=day, local_minute=local.dt.hour * 60 + local.dt.minute)


def mark_prices(
    wanted: pd.DataFrame, bars: pd.DataFrame, clocks: tuple[int, ...]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Find the last close with start strictly before each clock, per dated contract."""
    indexed = wanted.reset_index(drop=True).assign(request=lambda f: np.arange(len(f)))
    matches = bars[[*DATE_KEY, "local_minute", "close"]].merge(
        indexed, on=list(DATE_KEY), how="inner", sort=False, validate="many_to_one"
    )
    matches = matches.sort_values(["request", "local_minute"])
    marks = np.full((len(wanted), len(clocks)), np.nan)
    ages = np.full_like(marks, np.nan)
    local_minute = matches["local_minute"].to_numpy()
    close = matches["close"].to_numpy(dtype=float)
    thresholds = np.asarray(clocks)
    for request, idx in matches.groupby("request", sort=False).indices.items():
        row = cast(int, request)
        times = local_minute[idx]
        latest = times.searchsorted(thresholds, side="left") - 1
        known = latest >= 0
        marks[row, known] = close[idx[latest[known]]]
        ages[row, known] = thresholds[known] - times[latest[known]] - 1
    index = pd.MultiIndex.from_frame(wanted[list(DATE_KEY)])
    return pd.DataFrame(marks, index, clocks), pd.DataFrame(ages, index, clocks)


def linked_requests(
    days: pd.DatetimeIndex, picks: pd.DataFrame
) -> tuple[pd.MultiIndex, pd.MultiIndex, pd.DataFrame]:
    """Request today's contract on both dates, including when it was previously second."""
    current = picks[list(DATE_KEY)]
    prior_map = pd.Series(days, index=days).shift(1)
    previous = current.assign(session_date=current["session_date"].map(prior_map))
    wanted = pd.concat([current, previous.dropna(subset=["session_date"])], ignore_index=True)
    return (
        pd.MultiIndex.from_frame(current),
        pd.MultiIndex.from_frame(previous),
        wanted.drop_duplicates(ignore_index=True),
    )


def market_marks(
    days: pd.DatetimeIndex, picks: pd.DataFrame, bars: pd.DataFrame
) -> tuple[Market, pd.DataFrame]:
    """Get entry-day marks and the previous 15:00 mark of precisely the same contract."""
    current, previous, wanted = linked_requests(days, picks)
    marks, ages = mark_prices(wanted, bars, CLOCKS)
    pick_days = pd.DatetimeIndex(picks["session_date"])
    market = Market(
        marks.reindex(current).set_axis(pick_days).reindex(days),
        ages.reindex(current).set_axis(pick_days).reindex(days),
        marks[AT_15].reindex(previous).set_axis(pick_days).reindex(days),
        ages[AT_15].reindex(previous).set_axis(pick_days).reindex(days),
        picks.set_index("session_date")["tick_points"].reindex(days),
    )
    return market, picks[list(DATE_KEY)]


def sign(values: pd.Series) -> pd.Series:
    """Return the sign of a numeric series, preserving its date index and missing values."""
    data = np.sign(values.to_numpy(dtype=float))
    return pd.Series(data, index=values.index, name=values.name)


def h1_position(frame: pd.DataFrame) -> pd.Series:
    """Set the position from the previous close and the bar known by the decision clock."""
    return sign(frame["entry"].div(frame["previous"]).sub(1))


def check_position_bars(
    bars: pd.DataFrame, current: pd.DataFrame, market: Market, clock: int
) -> Json:
    """Corrupt mark inputs from the decision onward, holding each realized prior close fixed."""
    future = bars["local_minute"].ge(clock)
    changed = bars.assign(close=bars["close"].where(~future, 100_000 - 2 * bars["close"]))
    marks, _ = mark_prices(current, changed, (clock, AT_15))
    marks = marks.set_axis(pd.DatetimeIndex(current["session_date"])).reindex(market.price.index)
    mark_days = pd.DatetimeIndex(market.price.index)
    known_at = (mark_days + pd.Timedelta(minutes=clock)).tz_localize(NY).tz_convert("UTC")
    frame = pd.DataFrame(
        {"entry": market.price[clock], "previous": market.prev_close, "exit": market.price[AT_15]}
    )
    assert_causal(h1_position, frame.set_axis(known_at))
    perturbed = frame.assign(entry=marks[clock], exit=marks[AT_15])
    pd.testing.assert_series_equal(h1_position(frame), h1_position(perturbed))
    finite = np.isfinite(frame["exit"]) & np.isfinite(perturbed["exit"])
    exit_changed = int(frame.loc[finite, "exit"].ne(perturbed.loc[finite, "exit"]).sum())
    if not exit_changed:
        msg = "Post-decision bar test failed to change any exit marks"
        raise AssertionError(msg)
    return {
        "positions_compared": int(h1_position(frame).notna().sum()),
        "decision_et": clock_label(clock),
        "bars_corrupted_on_or_after_decision": int(future.sum()),
        "exit_marks_changed": exit_changed,
        "passed": True,
    }


def day_text(day: pd.Timestamp) -> str:
    """Render an exchange session label without an intraday clock."""
    return day.date().isoformat()


def coverage(market: Market, current: pd.DataFrame, counts: Counter[str], n_bars: int) -> Json:
    """Summarize coverage by root without saving marks or individual fills."""
    present = market.tick_points.notna()
    known = present & market.prev_close.notna() & market.price[[AT_1430, AT_15]].notna().all(axis=1)
    mark_ages = {
        "previous_close": market.prev_age_min,
        "entry": market.age_min[AT_1430],
        "exit": market.age_min[AT_15],
    }
    links = current.set_index("session_date")[["instrument_id", "symbol"]].reindex(present.index)
    changed = present & present.shift(1, fill_value=False) & links.ne(links.shift(1)).any(axis=1)
    return {
        "bar_rows": n_bars,
        "contract_selection": dict(counts),
        "n_dated_contracts_selected": int(present.sum()),
        "n_missing_previous_close_after_selection": int((present & market.prev_close.isna()).sum()),
        "n_session_to_session_contract_switches": int(changed.sum()),
        "n_switches_with_same_contract_previous_close": int(
            (changed & market.prev_close.notna()).sum()
        ),
        "n_scoreable_1430_1500": int(known.sum()),
        "first_scoreable_1430_1500": day_text(known.index[known][0]) if known.any() else None,
        "last_scoreable_1430_1500": day_text(known.index[known][-1]) if known.any() else None,
        "marks_on_scoreable_days": {
            name: {
                "stale_after_bar_end": int((age[known] > 0).sum()),
                "max_age_min": float(age[known].max()),
                "days_with_gap_over_15_min": [
                    day_text(day) for day in age.index[known & age.gt(15)]
                ],
            }
            for name, age in mark_ages.items()
        },
    }


def causal_z(rod: pd.Series) -> pd.Series:
    """Divide today's price return by the sample SD of the preceding 60 calendar sessions."""
    return rod.div(rod.shift(1).rolling(60, min_periods=60).std().replace(0, np.nan))


def volatility(frame: pd.DataFrame) -> pd.DataFrame:
    """Use only pre-date history for 20-session close-to-close volatility and its median."""
    carry = frame["close_close_pbps"].shift(1)
    vol_pbps = carry.rolling(20, min_periods=20).std()
    median_pbps = (
        vol_pbps.shift(1).rolling(SESSIONS_PER_YEAR, min_periods=SESSIONS_PER_YEAR).median()
    )
    return pd.DataFrame({"vol_pbps": vol_pbps, "median_pbps": median_pbps})


def rod_state(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute causal, lagged scale and previous-year absolute-move threshold for the ROD."""
    rod = frame["rod_pbps"]
    top_pbps = (
        rod.abs().shift(1).rolling(SESSIONS_PER_YEAR, min_periods=SESSIONS_PER_YEAR).quantile(2 / 3)
    )
    return pd.DataFrame({"z": causal_z(rod), "top_pbps": top_pbps})


@dataclass(frozen=True, slots=True)
class Events:
    """Separate realized FOMC labels from the scheduled statement and 08:30 calendars."""

    realized_fomc: pd.DatetimeIndex
    scheduled_fomc: pd.DatetimeIndex
    bls: pd.DatetimeIndex

    def macro_filter(self, days: pd.DatetimeIndex) -> npt.NDArray[np.bool_]:
        """Tag scheduled FOMC dates and payroll/CPI releases for afternoon decisions."""
        return days.isin(self.scheduled_fomc) | days.isin(self.bls)


def load_events() -> Events:
    """Use the supplied FOMC statement and 08:30 ET BLS event calendars."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars/fomc_events.csv", parse_dates=["date"])
    releases = pd.read_csv(CONFIG_DIR / "events/us_bls_0830_2009_2026.csv", parse_dates=["date"])
    qualifying = releases["event"].isin(["empsit", "cpi"]) & releases["time_et"].eq("08:30")
    return Events(
        pd.DatetimeIndex(fomc["date"]),
        pd.DatetimeIndex(fomc.loc[fomc["scheduled"].eq(1), "date"]),
        pd.DatetimeIndex(releases.loc[qualifying, "date"]),
    )


class Evaluation:
    """Causal feature caches and same-contract USD P&L for arbitrary fixed strategy specs."""

    def __init__(
        self, markets: dict[str, Market], costs: dict[str, desk_cost.DeskCost], events: Events
    ) -> None:
        self.markets = markets
        self.costs = costs
        self.events = events
        zn = markets["ZN"]
        self.days = pd.DatetimeIndex(zn.price.index)
        self.vol_inputs = pd.DataFrame(
            {"close_close_pbps": zn.price[AT_15].div(zn.prev_close).sub(1).mul(10_000)}
        )
        self.vol = volatility(self.vol_inputs)
        self.move = cache(self._move)
        self.signal = cache(self._signal)
        self.rod_z = cache(self._rod_z)
        self.targets = cache(self._targets)
        self.round_trip = cache(self._round_trip)

    def _move(self, weights: Weights, kind: str, decision_clock: int) -> pd.Series:
        """Combine signed yield-equivalent returns in bp, using only marks known at decision."""
        combined = pd.Series(0.0, index=self.days)
        for root, weight in weights:
            book = self.markets[root]
            top, bottom = self.move_marks(book.price, book.prev_close, kind, decision_clock)
            combined = combined + weight * top.div(bottom).sub(1).mul(10_000 / DURATION[root])
        return combined / sum(abs(weight) for _, weight in weights)

    @staticmethod
    def move_marks(
        marks: pd.DataFrame, previous: pd.Series, kind: str, decision_clock: int
    ) -> tuple[pd.Series, pd.Series]:
        """Select the two input marks or ages for a named pre-decision move."""
        if kind in ("rod", "onfh", "overnight"):
            end = {"rod": decision_clock, "onfh": ONFH, "overnight": AT_OPEN}[kind]
            return marks[end], previous
        start = {
            "rth": AT_OPEN,
            "midday": AT_11,
            "last_hour": decision_clock - 60,
            "last_two_hours": decision_clock - 120,
        }[kind]
        return marks[decision_clock], marks[start]

    def _signal(
        self, weights: Weights, predictor: str, decision_clock: int, sizing: str, gate: str
    ) -> pd.Series:
        """Produce continuous position in units of the nominal signed leg DV01."""
        rod_bp = self.move(weights, "rod", decision_clock)
        if predictor == "agree":
            onfh_bp = self.move(weights, "onfh", decision_clock)
            rod_sign = sign(rod_bp)
            direction = rod_sign.where(rod_sign.eq(sign(onfh_bp)), 0)
            direction = direction.where(rod_bp.notna() & onfh_bp.notna())
        elif predictor == "fade_rod":
            direction = -sign(rod_bp)
        elif predictor == "strip_rod":
            direction = sign(self.move(STRIP, "rod", decision_clock))
        elif predictor == "zn_rod":
            direction = sign(self.move(STRUCTURES["ZN"].weights, "rod", decision_clock))
        else:
            direction = sign(self.move(weights, predictor, decision_clock))

        if sizing == "signed_z" or gate in ("large_rod", "very_large_rod"):
            z = self.rod_z(weights, decision_clock)
        if sizing == "signed_z":
            direction = direction * z.abs().clip(upper=2)
        if sizing == "vol_target":
            vol_scale = self.vol["median_pbps"].div(self.vol["vol_pbps"].replace(0, np.nan))
            direction = direction * vol_scale.clip(0.5, 1.5)

        if gate in ("large_rod", "very_large_rod"):
            limit = 1.0 if gate == "large_rod" else 1.5
            direction = (direction * z.abs().ge(limit)).where(z.notna())
        if gate in ("high_vol", "low_vol"):
            current, median = self.vol["vol_pbps"], self.vol["median_pbps"]
            high = current > median
            direction = (direction * (high if gate == "high_vol" else ~high)).where(
                current.notna() & median.notna()
            )
        if gate in ("macro", "quiet"):
            macro = self.events.macro_filter(self.days)
            direction = direction * (macro if gate == "macro" else ~macro)
        if gate == "skip_scheduled_fomc":
            direction = direction * ~self.days.isin(self.events.scheduled_fomc)
        return direction

    def _rod_z(self, weights: Weights, decision_clock: int) -> pd.Series:
        """Causal 60-observation SD scale of the same structure's ROD return."""
        return causal_z(self.move(weights, "rod", decision_clock))

    def _targets(self, root: str, start: int, end: int) -> tuple[Array, Array]:
        """Long-side target and one-tick-plus-commission stress charge in yield bp."""
        market = self.markets[root]
        entry = market.price[start]
        gross_bp = market.price[end].div(entry).sub(1).mul(10_000 / DURATION[root])
        cost_points = market.tick_points + STRESS_FEE_USD / POINT_USD[root]
        stress_bp = cost_points.div(entry).mul(10_000 / DURATION[root])
        return gross_bp.to_numpy(dtype=float), stress_bp.to_numpy(dtype=float)

    def _round_trip(self, root: str, dv01_k: float) -> float:
        """Evaluate the in-range, all-in desk model for two orders, in yield bp."""
        return self.costs[root].round_trip_bp(dv01_k)

    def evaluate(
        self, spec: Strategy, mask: npt.NDArray[np.bool_], *, fresh_entry: bool = False
    ) -> Pnl:
        """Price two orders per active leg and optionally require an exact-minute entry bar."""
        structure = STRUCTURES[spec.structure]
        eligible = np.ones(int(mask.sum()), dtype=bool)
        positions, targets_bp, stress_bp = [], [], []
        for root, weight in structure.weights:
            source = ((root, 1.0),) if structure.independent else structure.weights
            forecast = self.signal(
                source, spec.predictor, spec.decision_clock, spec.sizing, spec.gate
            )
            positions.append(weight * ORDER_DV01_USD * forecast.to_numpy(dtype=float)[mask])
            target_bp, charge_bp = self.targets(root, spec.start, spec.end)
            targets_bp.append(target_bp[mask])
            stress_bp.append(charge_bp[mask])
            if fresh_entry:
                eligible &= self.markets[root].age_min[spec.start].eq(0).to_numpy()[mask]

        dv01_usd = np.array(positions)
        targets_array_bp = np.array(targets_bp)
        stress_array_bp = np.array(stress_bp)
        eligible &= np.isfinite(dv01_usd * targets_array_bp * stress_array_bp).all(axis=0)
        dv01_usd[:, ~eligible] = 0
        active_size = np.abs(dv01_usd) / 1_000
        blocked = np.zeros(len(eligible), dtype=bool)
        for size_k, (root, _) in zip(active_size, structure.weights, strict=True):
            cost = self.costs[root]
            blocked |= (size_k > 0) & ((size_k < cost.dv01_min_k) | (size_k > cost.dv01_max_k))
        dv01_usd[:, blocked] = 0
        active_size[:, blocked] = 0

        desk_usd = np.zeros(len(eligible))
        for sizes_k, (root, _) in zip(active_size, structure.weights, strict=True):
            active = sizes_k > 0
            amounts, indexes = np.unique(sizes_k[active], return_inverse=True)
            charges = np.array([self.round_trip(root, float(size_k)) for size_k in amounts])
            desk_usd[active] += 1_000 * sizes_k[active] * charges[indexes]
        gross_usd = (dv01_usd * targets_array_bp).sum(axis=0)
        net_desk_usd = gross_usd - desk_usd
        net_stress_usd = gross_usd - (np.abs(dv01_usd) * stress_array_bp).sum(axis=0)
        for series in (gross_usd, net_desk_usd, net_stress_usd):
            series[~eligible] = np.nan
        trading = eligible & (active_size > 0).any(axis=0)
        return Pnl(
            self.days[mask],
            gross_usd,
            net_desk_usd,
            net_stress_usd,
            trading,
            structure.base_dv01_usd,
        )


def finite_desk_bp(pnl: Pnl) -> Array:
    """Get the observed desk-net series in yield bp per unit of gross base DV01."""
    return pnl.desk_usd[np.isfinite(pnl.desk_usd)] / pnl.base_dv01_usd


def lag_size(n: int) -> int:
    """Registered Newey-West lag for a daily series of length n."""
    return math.floor(4 * float((n / 100) ** (2 / 9)))


def interval(values_bp: Array, mean_bp: float, t_value: float) -> list[float]:
    """Two-sided 95% HAC interval, including a valid zero-mean series."""
    if not math.isfinite(t_value):
        return [math.nan, math.nan]
    df = len(values_bp) - 1
    if t_value == 0:
        estimate = mean_test(values_bp)
        return cast(list[float], estimate["ci95_bp"])
    margin = abs(mean_bp / t_value) * stats.t.ppf(0.975, df)
    return [float(mean_bp - margin), float(mean_bp + margin)]


def concentration(bp: Array, days: pd.DatetimeIndex, base_dv01_usd: float) -> Json:
    """Tail contribution and Newey-West leave-one-date-out sensitivity in yield bp and USD."""
    if not len(bp):
        return {}
    lower, upper = np.quantile(bp, [0.05, 0.95])
    absolute = int(np.abs(bp).argmax())
    best = int(bp.argmax())
    deleted_t = [desk_cost.nw_t(np.delete(bp, i)) for i in range(len(bp))] if len(bp) > 10 else []
    finite_t = [value for value in deleted_t if math.isfinite(value)]

    def extremum(i: int) -> Json:
        counterfactual_bp = float((bp.sum() - bp[i]) / (len(bp) - 1)) if len(bp) > 1 else math.nan
        return {
            "date": day_text(days[i]),
            "pnl_bp": float(bp[i]),
            "pnl_usd": float(bp[i] * base_dv01_usd),
            "mean_without_bp": counterfactual_bp,
            "mean_without_usd": counterfactual_bp * base_dv01_usd,
        }

    median_bp = float(np.median(bp))
    winsor_bp = float(np.clip(bp, lower, upper).mean())
    return {
        "median_bp": median_bp,
        "median_usd": median_bp * base_dv01_usd,
        "winsor_5pct_mean_bp": winsor_bp,
        "winsor_5pct_mean_usd": winsor_bp * base_dv01_usd,
        "largest_abs_day": extremum(absolute),
        "largest_winning_day": extremum(best),
        "leave_one_out_nw_t_range": [min(finite_t), max(finite_t)] if finite_t else [None, None],
    }


def summary(pnl: Pnl, *, tails: bool = False) -> Json:
    """Summarize gross, desk-net and stress-net daily P&L, including genuine flats."""
    eligible = np.isfinite(pnl.desk_usd)
    traded = pnl.trading[eligible]
    result: Json = {
        "n_calendar": len(pnl.days),
        "n_eligible": int(eligible.sum()),
        "n_trade_days": int(traded.sum()),
        "n_flat_days": int((~traded).sum()),
        "base_gross_dv01_usd": pnl.base_dv01_usd,
    }
    for label, values_usd in (
        ("gross", pnl.gross_usd),
        ("desk", pnl.desk_usd),
        ("stress", pnl.stress_usd),
    ):
        values_bp = values_usd[eligible] / pnl.base_dv01_usd
        tm = desk_cost.trade_stats(values_bp, per_year=SESSIONS_PER_YEAR)
        mean_bp, t_value = tm.get("mean", math.nan), tm.get("nw_t", math.nan)
        block: Json = {
            "mean_bp_per_day": mean_bp,
            "mean_usd_per_day": mean_bp * pnl.base_dv01_usd,
            "nw_t": t_value,
            "nw_lag": lag_size(len(values_bp)),
            "p_greater": float(stats.t.sf(t_value, len(values_bp) - 1)),
            "hit_rate_per_day": tm.get("hit_rate", math.nan),
            "sharpe_annual": tm.get("sharpe_annual", math.nan),
        }
        if tails:
            block["ci95_mean_bp"] = interval(values_bp, mean_bp, t_value)
            block["mean_usd_per_trade_day"] = (
                float(values_usd[pnl.trading].mean()) if traded.any() else math.nan
            )
            block["hit_rate_per_trade_day"] = (
                float((values_bp[traded] > 0).mean()) if traded.any() else math.nan
            )
            block["concentration"] = concentration(values_bp, pnl.days[eligible], pnl.base_dv01_usd)
        result[label] = block
    return result


def mean_test(y: Array, group: npt.NDArray[np.bool_] | None = None) -> Json:
    """Fit a mean or a difference of means with the registered Bartlett HAC bandwidth."""
    design = np.ones((len(y), 1))
    if group is not None:
        design = np.column_stack((design, group.astype(float)))
    if len(y) < 10 or np.linalg.matrix_rank(design) < design.shape[1]:
        return {"n": len(y), "p_two_sided": math.nan}
    lag = lag_size(len(y))
    fit = sm.OLS(y, design).fit(cov_type="HAC", cov_kwds={"maxlags": lag}, use_t=True)
    return {
        "n": len(y),
        "estimate_bp": float(fit.params[-1]),
        "ci95_bp": fit.conf_int()[-1].tolist(),
        "nw_t": float(fit.tvalues[-1]),
        "nw_lag": lag,
        "p_two_sided": float(fit.pvalues[-1]),
    }


def paired_placebo(main: Pnl, placebo: Pnl) -> Json:
    """Compare H1 and its morning placebo on dates with both outcomes."""
    paired = np.isfinite(main.desk_usd) & np.isfinite(placebo.desk_usd)
    output = {}
    for label in ("gross", "desk", "stress"):
        h = getattr(main, f"{label}_usd")[paired]
        p = getattr(placebo, f"{label}_usd")[paired]
        output[label] = {
            "n_paired_days": int(paired.sum()),
            "placebo_mean_ge_h1": bool(p.mean() >= h.mean()),
            "h1_minus_placebo": mean_test((h - p) / main.base_dv01_usd),
        }
    return output


def conditioner_flags(evaluation: Evaluation, market: Market) -> pd.DataFrame:
    """Build the five registered groups, with missing warm-up rows kept unclassified."""
    days = evaluation.days
    position_data = pd.DataFrame({"entry": market.price[AT_1430], "previous": market.prev_close})
    rod_pbps = position_data["entry"].div(position_data["previous"]).sub(1).mul(10_000)
    state_inputs = pd.DataFrame({"rod_pbps": rod_pbps})
    decision_utc = (days + pd.Timedelta(minutes=AT_1430)).tz_localize(NY).tz_convert("UTC")
    assert_causal(rod_state, state_inputs.set_axis(decision_utc))
    assert_causal(volatility, evaluation.vol_inputs.set_axis(decision_utc))
    top_pbps = rod_state(state_inputs)["top_pbps"]
    vol_pbps = evaluation.vol["vol_pbps"]
    median_pbps = evaluation.vol["median_pbps"]
    month = pd.Series(days.to_period("M"), index=days)
    return pd.DataFrame(
        {
            "fomc_statement_day": days.isin(evaluation.events.realized_fomc),
            "payroll_or_cpi_0830": days.isin(evaluation.events.bls),
            "last_three_trading_days": month.groupby(month).cumcount(ascending=False).lt(3),
            "large_rod_top_tercile": rod_pbps.abs()
            .gt(top_pbps)
            .astype("boolean")
            .where(rod_pbps.notna() & top_pbps.notna()),
            "high_trailing_vol": vol_pbps.gt(median_pbps)
            .astype("boolean")
            .where(vol_pbps.notna() & median_pbps.notna()),
        },
        index=days,
    )


def condition_contrasts(pnl: Pnl, flags: pd.DataFrame, *, tails: bool) -> list[Json]:
    """Estimate each group's H1 mean minus the complement's mean on ordered sessions."""
    contrasts = []
    for key, full in flags.reindex(pnl.days).items():
        eligible = np.isfinite(pnl.desk_usd)
        known = eligible & full.notna().to_numpy()
        group = full.to_numpy(dtype=bool, na_value=False)
        estimates = {}
        for label in ("gross", "desk", "stress"):
            y_bp = getattr(pnl, f"{label}_usd")[known] / pnl.base_dv01_usd
            estimates[label] = mean_test(y_bp, group[known])
        contrasts.append(
            {
                "id": key,
                "test": "two-sided",
                "raw_p": estimates["desk"]["p_two_sided"],
                "n_unclassified_eligible_days": int((eligible & ~known).sum()),
                "difference_true_minus_false": estimates,
                "true": summary(pnl.take(known & group), tails=tails),
                "false": summary(pnl.take(known & ~group), tails=tails),
            }
        )
    return contrasts


def holm(records: list[Json], field: str = "holm_p") -> None:
    """Adjust the family jointly. A non-estimable cell keeps its place with p=1."""
    raw = np.array([row["raw_p"] for row in records])
    p = np.where(np.isfinite(raw), raw, 1)
    order = np.argsort(p, kind="stable")
    adjusted = np.minimum(1, np.maximum.accumulate(p[order] * np.arange(len(records), 0, -1)))
    for idx, adj in zip(order, adjusted, strict=True):
        records[idx][field] = float(adj)


def deflated_sharpe(sample_bp: Array, annual_sharpes: list[float], trials: int) -> Json:
    """Deflate Sharpe using the cross-sectional daily Sharpe variance and full trial count."""
    daily_sharpes = np.asarray(annual_sharpes) / math.sqrt(SESSIONS_PER_YEAR)
    finite = daily_sharpes[np.isfinite(daily_sharpes)]
    variance = float(finite.var(ddof=1)) if len(finite) > 1 else math.nan
    expected_max = math.sqrt(variance) * (
        (1 - np.euler_gamma) * stats.norm.ppf(1 - 1 / trials)
        + np.euler_gamma * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    sr = float(sample_bp.mean() / sample_bp.std(ddof=1))
    skew = float(stats.skew(sample_bp, bias=False))
    kurtosis = float(stats.kurtosis(sample_bp, fisher=False, bias=False))
    radicand = 1 - skew * sr + (kurtosis - 1) * sr**2 / 4
    dsr_z = (sr - expected_max) * math.sqrt(len(sample_bp) - 1) / math.sqrt(radicand)
    return {
        "probability": float(stats.norm.cdf(dsr_z)),
        "n_trials": trials,
        "n_strategy_sharpes_used_for_variance": len(finite),
        "n_eligible_days": len(sample_bp),
        "skew": skew,
        "pearson_kurtosis": kurtosis,
        "daily_sharpe": sr,
        "cross_sectional_daily_sharpe_variance": variance,
        "expected_max_daily_sharpe_under_null": float(expected_max),
    }


def family_specs() -> list[Strategy]:
    """The 126 registered strategy cells, including H1."""
    return [
        Strategy(structure, predictor, start, AT_15, sizing)
        for structure, predictor, start, sizing in itertools.product(
            (*ROOTS, "ZF+ZN+ZB+UB"),
            ("rod", "onfh", "agree"),
            REGISTERED_ENTRIES,
            ("sign", "signed_z"),
        )
    ]


def registered_family(
    evaluation: Evaluation, dev: npt.NDArray[np.bool_], contrasts: list[Json]
) -> tuple[list[Json], Strategy, Json]:
    """Score every cell, jointly correct the 131 raw p-values and describe the Sharpe leader."""
    specs = family_specs()
    records = []
    for spec in specs:
        row = summary(evaluation.evaluate(spec, dev))
        records.append(
            {**spec.specification(), "test": "greater", "raw_p": row["desk"]["p_greater"], **row}
        )
    assert len(records) == 126
    assert len(contrasts) == 5
    assert len(set(specs)) == 126
    holm(records + contrasts)
    sharpes = [row["desk"]["sharpe_annual"] for row in records]
    best = int(np.nanargmax(sharpes))
    pnl = evaluation.evaluate(specs[best], dev)
    leader = {
        "id": specs[best].key,
        "holm_p": records[best]["holm_p"],
        "development": summary(pnl, tails=True),
        "deflated_sharpe": deflated_sharpe(finite_desk_bp(pnl), sharpes, len(specs)),
    }
    return records, specs[best], leader


def search_specs() -> list[Strategy]:
    """Define a fixed development search, excluding duplicate registered and ancillary specs."""
    windows = {(start, AT_15) for start in SEARCH_ENTRIES}
    windows.update(
        (start, end)
        for start, end in itertools.product(NEIGHBOR_ENTRIES, SEARCH_ENDS)
        if 5 <= end - start <= 60
    )
    local = ("rod", "onfh", "agree", "rth", "overnight", "midday", "last_hour", "last_two_hours")
    overlay_predictors = ("rod", "onfh", "agree", "rth")
    filters = ("large_rod", "very_large_rod", "high_vol", "low_vol", "macro", "quiet")
    specs: set[Strategy] = set()
    for name, structure in STRUCTURES.items():
        predictors = list(local)
        if not structure.independent and structure.weights != STRIP:
            predictors.append("strip_rod")
        if not structure.independent and name != "ZN":
            predictors.append("zn_rod")
        if sum(weight for _, weight in structure.weights) == 0:
            predictors.append("fade_rod")
        specs.update(
            Strategy(name, predictor, start, end)
            for predictor, (start, end) in itertools.product(predictors, windows)
        )
        specs.update(
            Strategy(name, predictor, start, AT_15, sizing)
            for predictor, start, sizing in itertools.product(
                overlay_predictors, SEARCH_ENTRIES, ("signed_z", "vol_target")
            )
        )
        specs.update(
            Strategy(name, predictor, start, AT_15, gate=gate)
            for predictor, start, gate in itertools.product(
                overlay_predictors, SEARCH_ENTRIES, filters
            )
        )
        specs.update(
            Strategy(name, predictor, start, AT_15, sizing="signed_z", gate=gate)
            for predictor, start, gate in itertools.product(
                ("rod", "agree"), NEIGHBOR_ENTRIES, ("large_rod", "macro", "quiet")
            )
        )
    return sorted(specs.difference(family_specs(), (PLACEBO, DELAYED)), key=lambda spec: spec.key)


SELECTION_RULE = (
    "Highest desk-net annual daily Sharpe among additional specs with at least 600 scoreable "
    "development dates and 150 active development dates, including at least 50 active dates "
    "and positive mean desk-net P&L in each chronological half of its scoreable sample. "
    "Stable ID breaks exact ties."
)


def search_development(
    evaluation: Evaluation, mask: npt.NDArray[np.bool_]
) -> tuple[Strategy, list[Json], Json]:
    """Score the full fixed grid on development and freeze a single selection."""
    specs = search_specs()
    ledger = []
    for spec in specs:
        pnl = evaluation.evaluate(spec, mask)
        row = summary(pnl)
        eligible = np.isfinite(pnl.desk_usd)
        first, second = np.array_split(pnl.desk_usd[eligible], 2)
        trade_counts = [int(traded.sum()) for traded in np.array_split(pnl.trading[eligible], 2)]
        half_means_usd = [float(half.mean()) if len(half) else math.nan for half in (first, second)]
        qualified = (
            row["n_eligible"] >= 600
            and row["n_trade_days"] >= 150
            and min(trade_counts) >= 50
            and all(mean_usd > 0 for mean_usd in half_means_usd)
            and math.isfinite(row["desk"]["sharpe_annual"])
        )
        ledger.append(
            {
                **spec.specification(),
                **row,
                "raw_p": row["desk"]["p_greater"],
                "qualified_for_selection": qualified,
                "half_means_usd": half_means_usd,
                "half_trade_counts": trade_counts,
            }
        )
    ranked = sorted(
        (i for i, row in enumerate(ledger) if math.isfinite(row["desk"]["sharpe_annual"])),
        key=lambda i: (-ledger[i]["desk"]["sharpe_annual"], specs[i].key),
    )
    qualified = [i for i in ranked if ledger[i]["qualified_for_selection"]]
    if not qualified:
        msg = "No exploratory candidate meets the development selection rule"
        raise ValueError(msg)
    selected = qualified[0]
    return (
        specs[selected],
        ledger,
        {
            "n_finite": len(ranked),
            "n_qualified": len(qualified),
            "unrestricted_sharpe_leader": ledger[ranked[0]],
            "selected_development_half_means_usd": ledger[selected]["half_means_usd"],
            "selected_development_half_trade_counts": ledger[selected]["half_trade_counts"],
            "top_qualified": [ledger[i] for i in qualified[:5]],
        },
    )


def search_neighbors(winner: Strategy, registered: list[Json], extra: list[Json]) -> list[Json]:
    """Report nearest development entry and exit cells and available parent configurations."""
    rows = [*registered, *extra]
    same = [
        row
        for row in rows
        if row["structure"] == winner.structure
        and row["predictor"] == winner.predictor
        and row["sizing"] == winner.sizing
        and row["filter"] == winner.gate
    ]
    entry_et, exit_et = clock_label(winner.start), clock_label(winner.end)
    neighbors = []
    for varied, fixed, current, keep in (
        ("entry_et", "exit_et", entry_et, exit_et),
        ("exit_et", "entry_et", exit_et, entry_et),
    ):
        matches = [row for row in same if row[fixed] == keep]
        earlier = [row for row in matches if row[varied] < current]
        later = [row for row in matches if row[varied] > current]
        if earlier:
            neighbors.append(max(earlier, key=lambda row: row[varied]))
        if later:
            neighbors.append(min(later, key=lambda row: row[varied]))
    parents = {
        Strategy(winner.structure, winner.predictor, winner.start, winner.end).key,
        Strategy(winner.structure, "rod", winner.start, winner.end).key,
    } - {winner.key}
    neighbors.extend(row for row in rows if row["id"] in parents)
    return neighbors


def exact_mark_mask(
    evaluation: Evaluation, spec: Strategy, days: pd.DatetimeIndex
) -> npt.NDArray[np.bool_]:
    """Require a zero-age fill and zero-age marks for today's direct signal on each leg."""
    roots = [root for root, _ in STRUCTURES[spec.structure].weights]
    signal_roots = {"zn_rod": ["ZN"], "strip_rod": [root for root, _ in STRIP]}.get(
        spec.predictor, roots
    )
    kinds = {
        "agree": ("rod", "onfh"),
        "fade_rod": ("rod",),
        "zn_rod": ("rod",),
        "strip_rod": ("rod",),
    }.get(spec.predictor, (spec.predictor,))
    sources = list(itertools.product(signal_roots, kinds))
    if spec.sizing == "signed_z" or spec.gate in ("large_rod", "very_large_rod"):
        sources.extend((root, "rod") for root in roots)

    fresh = np.ones(len(days), dtype=bool)
    for root in roots:
        fills = evaluation.markets[root].age_min.loc[days, [spec.start, spec.end]]
        fresh &= fills.eq(0).all(axis=1).to_numpy()
    for root, kind in sources:
        market = evaluation.markets[root]
        top, bottom = evaluation.move_marks(
            market.age_min, market.prev_age_min, kind, spec.decision_clock
        )
        fresh &= top.loc[days].eq(0).to_numpy() & bottom.loc[days].eq(0).to_numpy()
    return fresh


def execution_marks(evaluation: Evaluation, winner: Strategy, pnl: Pnl) -> Json:
    """Report whether the selected rule used freshly completed entry and exit bars."""
    structure = STRUCTURES[winner.structure]
    ages = [evaluation.markets[root].age_min.loc[pnl.days] for root, _ in structure.weights]
    entry_age_min = np.max([leg[winner.start].to_numpy() for leg in ages], axis=0)
    exit_age_min = np.max([leg[winner.end].to_numpy() for leg in ages], axis=0)
    exact = (entry_age_min == 0) & (exit_age_min == 0)
    return {
        "n_trade_days_stale_entry": int((pnl.trading & (entry_age_min > 0)).sum()),
        "n_trade_days_stale_exit": int((pnl.trading & (exit_age_min > 0)).sum()),
        "exact_entry_and_exit": summary(pnl.take(exact), tails=True),
        "exact_all_required_marks": summary(
            pnl.take(exact_mark_mask(evaluation, winner, pnl.days)), tails=True
        ),
    }


def winner_sensitivities(winner: Strategy) -> dict[str, Strategy]:
    """Fix the selected forecast and perturb the fill clocks as post-selection diagnostics."""
    return {
        "entry_one_minute_later": replace(winner, start=winner.start + 1, decision=winner.start),
        "exit_one_minute_earlier": replace(winner, end=winner.end - 1),
        "exit_five_minutes_later": replace(winner, end=winner.end + 5),
    }


def by_year(pnl: Pnl) -> Json:
    """Keep each year within its assigned sample window."""
    return {
        str(year): summary(pnl.take(pnl.days.year == year), tails=True)
        for year in pnl.days.year.unique()
    }


def h1_robustness(h1: Pnl, evaluation: Evaluation, degraded: pd.DatetimeIndex) -> Json:
    """Date slices and fresh-mark, event, and vendor-quality sensitivity tests on fixed H1."""
    days = h1.days
    market_days = evaluation.days
    previous_day = pd.Series(market_days, index=market_days).shift(1).reindex(days)
    named = {
        "2010_2014": (days.year >= 2010) & (days.year <= 2014),
        "2015_2018": (days.year >= 2015) & (days.year <= 2018),
        "monday": days.day_of_week == 0,
        "friday": days.day_of_week == 4,
        "tuesday_to_thursday": (days.day_of_week >= 1) & (days.day_of_week <= 3),
        "mdp2_through_2015_11_19": days <= MDP2_LAST,
        "post_mdp2": days > MDP2_LAST,
        "exact_three_clock_marks": exact_mark_mask(evaluation, H1, days),
        "without_scheduled_fomc_payroll_cpi_days": ~evaluation.events.macro_filter(days),
        "without_vendor_degraded_dated_links": ~days.isin(degraded)
        & ~previous_day.isin(degraded).to_numpy(),
        "within_paper_sample_through_2020_05": days <= pd.Timestamp("2020-05-31"),
        "after_paper_sample_from_2020_06": days >= pd.Timestamp("2020-06-01"),
    }
    return {
        label: summary(h1.take(mask), tails=True) for label, mask in named.items() if mask.any()
    }


def predictor_comparison(market: Market, h1: Pnl) -> Json:
    """Gross ZN predictive regression in price bps for comparison to the paper's pooled result."""
    days = h1.days[np.isfinite(h1.desk_usd)]
    entry = market.price.loc[days, AT_1430]
    rod_pbps = entry.div(market.prev_close.loc[days]).sub(1).mul(10_000).to_numpy()
    target_pbps = market.price.loc[days, AT_15].div(entry).sub(1).mul(10_000).to_numpy()
    lag = lag_size(len(days))
    fit = sm.OLS(target_pbps, sm.add_constant(rod_pbps)).fit(
        cov_type="HAC", cov_kwds={"maxlags": lag}, use_t=True
    )
    return {
        "n_days": len(days),
        "slope": float(fit.params[1]),
        "nw_t": float(fit.tvalues[1]),
        "r2_in_sample": float(fit.rsquared),
        "spearman": float(stats.spearmanr(rod_pbps, target_pbps).statistic),
    }


def check_boundaries() -> None:
    """Exercise clock equality, missing marks, dated identity, and notice-calendar boundaries."""
    day = pd.Timestamp("2021-05-28")
    requested = pd.DataFrame([(day, 10, "ZNU1"), (day, 10, "ZNZ1")], columns=DATE_KEY)
    bars = pd.DataFrame(
        [
            (day, 10, "ZNU1", AT_1430 - 1, 100.0),
            (day, 10, "ZNU1", AT_1430, 200.0),
            (day, 10, "ZNU1", AT_15 - 1, 300.0),
            (day, 10, "ZNU1", AT_15, 400.0),
            (day, 11, "ZNZ1", AT_15 - 1, 800.0),
        ],
        columns=[*DATE_KEY, "local_minute", "close"],
    )
    prices, ages = mark_prices(requested, bars, (ONFH, AT_1430, AT_15))
    assert prices.iloc[0][AT_1430] == 100.0
    assert prices.iloc[0][AT_15] == 300.0
    assert ages.iloc[0][AT_1430] == ages.iloc[0][AT_15] == 0
    assert pd.isna(prices.iloc[0][ONFH])
    assert prices.iloc[1].isna().all()
    assert first_notice(pd.Timestamp("2021-06-21")) == day.date()
    assert first_notice(pd.Timestamp("2018-04-30")) == date(2018, 3, 29)


def check_regular_links() -> None:
    """Check that C1 skips a short session and links the new front's earlier second-role bar."""
    dates = pd.date_range("2021-05-26", periods=3)
    sessions = pd.DataFrame(
        {
            "session_date": dates,
            "n_bars": [480, 420, 480],
            "regular": [True, True, True],
            "last_hm_own_date": ["14:59", "14:58", "15:00"],
        }
    )
    previous, short, current = dates
    days = regular_days(sessions, pd.Timestamp("2023-01-01"))
    assert list(days) == [previous, current]
    picks = pd.DataFrame(
        [(previous, 10, "ZNM1", 0.5), (current, 11, "ZNU1", 0.5)],
        columns=[*DATE_KEY, "tick_points"],
    )
    bars = pd.DataFrame(
        [
            (previous, 10, "ZNM1", AT_15 - 1, 90.0),
            (previous, 11, "ZNU1", AT_15 - 1, 100.0),
            (previous, 11, "ZNU1", AT_15, 120.0),
            (short, 11, "ZNU1", AT_15 - 2, 200.0),
            (current, 11, "ZNU1", AT_1430 - 2, 101.0),
            (current, 11, "ZNU1", AT_1430 - 1, 102.0),
        ],
        columns=[*DATE_KEY, "local_minute", "close"],
    )
    book, _ = market_marks(days, picks, bars)
    assert pd.isna(book.prev_close.loc[previous])
    assert book.prev_close.loc[current] == 100.0
    assert book.price.loc[current, AT_1430 - 1] == 101.0
    assert book.price.loc[current, AT_1430] == 102.0
    assert book.age_min.loc[current, AT_1430] == 0


def degraded_days(extract: Path, start: pd.Timestamp, cutoff: pd.Timestamp) -> pd.DatetimeIndex:
    """Check the TN product split and identify vendor-flagged dates inside the sample."""
    quality = pd.read_csv(extract / "quality.csv")
    tn_flag = quality.loc[quality["root"].eq("TN") & quality["action"].eq("separate"), "date_to"]
    if len(tn_flag) != 1 or pd.Timestamp(tn_flag.iloc[0]) + pd.Timedelta(days=1) != TN_LAUNCH:
        msg = "Review TN product separation before running this study"
        raise ValueError(msg)
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet", columns=["date", "condition"]
    )
    dates = pd.to_datetime(condition["date"])
    sample = dates.between(start, cutoff, inclusive="left")
    return pd.DatetimeIndex(dates[sample & condition["condition"].eq("degraded")])


def load_study() -> tuple[Evaluation, Json, Json, pd.DatetimeIndex]:
    """Read only the authorized extract and calendar configurations, checking their bounds."""
    check_boundaries()
    check_regular_links()
    manifest = seas1.manifest()
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["seas1"]
    if manifest["windows"] != windows or tuple(manifest["roots"]) != ROOTS:
        msg = "SEAS-1 manifest disagrees with its held-out windows or roots"
        raise ValueError(msg)
    cutoff = pd.Timestamp(windows["holdout"][0])
    extract = seas1.study_dir()
    sessions = seas1.sessions()
    if len(sessions) != manifest["counts"]["sessions"]:
        msg = "Session count disagrees with the manifest"
        raise ValueError(msg)
    days = regular_days(sessions, cutoff)

    rolls = pd.read_parquet(extract / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"])
    if rolls["session_date"].ge(cutoff).any():
        msg = "Roll data extend into the absent holdout"
        raise ValueError(msg)
    definitions = pd.read_parquet(
        extract / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "root",
            "instrument_class",
            "first_seen",
            "last_seen",
            "min_price_increment",
            "expiration",
        ],
    )
    outright = definitions.loc[
        definitions["root"].isin(ROOTS) & definitions["instrument_class"].eq("F")
    ]
    terms = definition_map(outright)
    degraded = degraded_days(extract, pd.Timestamp(windows["development"][0]), cutoff)
    costs = desk_cost.load(seas1.study_dir() / "desk_cost.toml")
    for root in ROOTS:
        item = costs[root]
        if not item.dv01_min_k <= ORDER_DV01_USD / 1_000 <= item.dv01_max_k:
            msg = f"Base order size has no fitted desk cost for {root}"
            raise ValueError(msg)

    audit: Json = {
        "sessions_in_extract": len(sessions),
        "admitted_regular_sessions": len(days),
        "excluded_not_regular": int((~sessions["regular"]).sum()),
        "excluded_regular_but_before_1459": int(
            (sessions["regular"] & sessions["last_hm_own_date"].lt("14:59")).sum()
        ),
        "known_outage_in_calendar": KNOWN_OUTAGE in days,
        "regular_session_link_fixture_passed": True,
        "followup_scheduled_calendar_causality_passed": True,
        "n_dataset_dates_marked_degraded": len(degraded),
        "admitted_dates_marked_degraded": [day_text(day) for day in days.intersection(degraded)],
        "coverage_by_root": {},
        "followup_bar_causality": {},
    }
    markets = {}
    for root in ROOTS:
        root_rolls = rolls.loc[rolls["root"].eq(root)]
        bars = input_bars(seas1.bars_1m(root), root_rolls, cutoff)
        if len(bars) != manifest["counts"][f"bars_1m/{root}"]:
            msg = f"Bar count disagrees with the manifest for {root}"
            raise ValueError(msg)
        picks, counts = dated_contracts(days, root_rolls, terms, root)
        market, current = market_marks(days, picks, bars)
        if market.prev_close.notna().sum() == 0:
            msg = f"No same-contract close links for {root}"
            raise ValueError(msg)
        markets[root] = market
        audit["coverage_by_root"][root] = coverage(market, current, counts, len(bars))
        if root == "ZN":
            audit["causality"] = check_position_bars(bars, current, market, AT_1430)
        if root in ("UB", "ZB"):
            audit["followup_bar_causality"][root] = [
                check_position_bars(bars, current, market, entry - 1) for entry in FOLLOWUP_ENTRIES
            ]
        del bars
    evaluation = Evaluation(markets, costs, load_events())
    check_evaluation_signals(evaluation)
    return evaluation, audit, windows, degraded


def decision(
    primary: Json, development: str = "development", validation: str = "validation"
) -> Json:
    """Apply the H1 kill criteria in order, leaving the absent holdout closed."""
    dev, val = (primary[key]["desk"] for key in (development, validation))
    numbers = [dev["mean_bp_per_day"], dev["nw_t"], val["mean_bp_per_day"]]
    if not all(math.isfinite(value) for value in numbers):
        msg = "Insufficient data for a preregistered H1 kill test"
        raise ValueError(msg)
    dev_pass = dev["mean_bp_per_day"] > 0 and dev["nw_t"] >= 2.0
    val_pass = val["mean_bp_per_day"] > 0
    return {
        "status": "awaiting_owner_holdout" if dev_pass and val_pass else "reject",
        "development": {
            "rule": "Mean desk-net yield bp/day > 0 and Newey-West t >= 2.0",
            "status": "pass" if dev_pass else "triggered",
            "mean_bp_per_day": dev["mean_bp_per_day"],
            "nw_t": dev["nw_t"],
        },
        "validation": {
            "rule": "Mean desk-net yield bp/day > 0",
            "status": "pass" if val_pass else "triggered",
            "mean_bp_per_day": val["mean_bp_per_day"],
            "nw_t": val["nw_t"],
        },
        "holdout": {
            "rule": "Reject if mean <= 0, otherwise validated if t >= 1.5 or watch if t < 1.5",
            "status": "pending_owner" if dev_pass and val_pass else "not_eligible",
            "n_observations": 0,
        },
    }


def trial_row(row: Json, scope: str, window: str) -> Json:
    """Write one ledger row of aggregate results and selection or failure status."""
    desk = row["desk"]
    return {
        "signal": "SEAS-1b" if scope == "round2_followup" else "SEAS-1",
        "version": "v2" if scope == "round2_followup" else "v1",
        "trial": row["id"],
        "scope": scope,
        "window": window,
        "n_eligible": row["n_eligible"],
        "n_trade_days": row["n_trade_days"],
        "gross_mean_usd_per_day": row["gross"]["mean_usd_per_day"],
        "desk_mean_usd_per_day": desk["mean_usd_per_day"],
        "desk_nw_t": desk["nw_t"],
        "desk_annual_sharpe": desk["sharpe_annual"],
        "stress_mean_usd_per_day": row["stress"]["mean_usd_per_day"],
        "stress_nw_t": row["stress"]["nw_t"],
        "stress_annual_sharpe": row["stress"]["sharpe_annual"],
        "raw_p": row.get("raw_p", desk["p_greater"]),
        "holm_p": row.get("holm_p"),
        "study_wide_holm_p": None,
        "qualified_for_selection": row.get("qualified_for_selection"),
        "scored": math.isfinite(desk["sharpe_annual"]),
    }


def csv_contrast(row: Json) -> Json:
    """Represent a registered contrast in the same ledger schema as the strategy tests."""
    true, false = row["true"], row["false"]
    estimates = row["difference_true_minus_false"]
    leg = {}
    for label, estimate in estimates.items():
        difference_bp = estimate.get("estimate_bp", math.nan)
        leg[label] = {
            "mean_usd_per_day": difference_bp * ORDER_DV01_USD,
            "nw_t": estimate.get("nw_t", math.nan),
            "p_greater": math.nan,
            "sharpe_annual": math.nan,
        }
    record = trial_row(
        {
            **row,
            **leg,
            "n_eligible": true["n_eligible"] + false["n_eligible"],
            "n_trade_days": true["n_trade_days"] + false["n_trade_days"],
        },
        "registered_contrast",
        "development",
    )
    record["scored"] = math.isfinite(row["raw_p"])
    return record


def json_safe(value: Any) -> Any:
    """Use JSON null for genuinely non-estimable statistics."""
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def in_window(days: pd.DatetimeIndex, bounds: list[str]) -> npt.NDArray[np.bool_]:
    """Mask the inclusive session-date bounds of one declared window."""
    start, end = map(pd.Timestamp, bounds)
    return (days >= start) & (days <= end)


def check_evaluation_signals(evaluation: Evaluation) -> None:
    """Verify H1 and follow-up positions match the causal same-contract signal definitions."""

    def position(frame: pd.DataFrame) -> pd.Series:
        return h1_position(frame) * ~frame["scheduled_fomc"]

    zn = evaluation.markets["ZN"]
    as_run = evaluation.signal(STRUCTURES["ZN"].weights, "rod", AT_1430, "sign", "all")
    direct = h1_position(pd.DataFrame({"entry": zn.price[AT_1430], "previous": zn.prev_close}))
    pd.testing.assert_series_equal(as_run, direct, check_names=False)

    days = evaluation.days
    scheduled = days.isin(evaluation.events.scheduled_fomc)
    for root, entry in itertools.product(("UB", "ZB"), FOLLOWUP_ENTRIES):
        clock = entry - 1
        market = evaluation.markets[root]
        frame = pd.DataFrame(
            {
                "entry": market.price[clock],
                "previous": market.prev_close,
                "scheduled_fomc": scheduled,
                "fill": market.price[entry],
                "exit": market.price[AT_15],
            }
        )
        at_utc = (days + pd.Timedelta(minutes=clock)).tz_localize(NY).tz_convert("UTC")
        assert_causal(position, frame.set_axis(at_utc))
        for gate, expected in (
            ("all", h1_position(frame)),
            ("skip_scheduled_fomc", position(frame)),
        ):
            actual = evaluation.signal(STRUCTURES[root].weights, "rod", clock, "sign", gate)
            pd.testing.assert_series_equal(actual, expected, check_names=False)


def score_followup(
    evaluation: Evaluation, development: npt.NDArray[np.bool_]
) -> tuple[Strategy, list[Json], Pnl]:
    """Rank only the declared variants on development desk-net daily P&L."""
    assert len(FOLLOWUP_SPECS) == len(set(FOLLOWUP_SPECS)) <= 20
    pnls = [evaluation.evaluate(spec, development, fresh_entry=True) for spec in FOLLOWUP_SPECS]
    grid = []
    for spec, pnl in zip(FOLLOWUP_SPECS, pnls, strict=True):
        row = summary(pnl)
        grid.append({**spec.specification(), **row, "raw_p": row["desk"]["p_greater"]})
    holm(grid)
    finite = [i for i, row in enumerate(grid) if math.isfinite(row["desk"]["nw_t"])]
    if not finite:
        msg = "No declared SEAS-1b variant has a finite development t-statistic"
        raise ValueError(msg)
    best = min(finite, key=lambda i: (-grid[i]["desk"]["nw_t"], FOLLOWUP_SPECS[i].key))
    return FOLLOWUP_SPECS[best], grid, pnls[best]


def followup_metrics(row: Json) -> Json:
    """Flatten one fixed-size outright's aggregate economics in yield bp and USD."""
    desk, stress = row["desk"], row["stress"]
    n_days, n_trades = row["n_eligible"], row["n_trade_days"]
    return {
        "n_days": n_days,
        "n_trades": n_trades,
        "n_calendar_days": row["n_calendar"],
        "trades_per_day": n_trades / n_days if n_days else math.nan,
        "mean_gross_bp": row["gross"]["mean_bp_per_day"],
        "mean_net_bp": desk["mean_bp_per_day"],
        "nw_t": desk["nw_t"],
        "sharpe_annual": desk["sharpe_annual"],
        "usd_per_day_3k": desk["mean_usd_per_day"],
        "stress_mean_net_bp": stress["mean_bp_per_day"],
        "stress_nw_t": stress["nw_t"],
        "stress_sharpe_annual": stress["sharpe_annual"],
        "stress_usd_per_day_3k": stress["mean_usd_per_day"],
        "desk_hit_rate_per_day": desk["hit_rate_per_day"],
        "stress_hit_rate_per_day": stress["hit_rate_per_day"],
        "desk_usd_per_trade_3k": desk.get("mean_usd_per_trade_day"),
        "stress_usd_per_trade_3k": stress.get("mean_usd_per_trade_day"),
        "desk_ci95_mean_bp": desk.get("ci95_mean_bp"),
        "stress_ci95_mean_bp": stress.get("ci95_mean_bp"),
    }


def describe_followup(
    evaluation: Evaluation, spec: Strategy, grid: list[Json], pnls: dict[str, Pnl]
) -> tuple[Json, list[Json]]:
    """Describe the frozen SEAS-1b rule at both costs and apply the Amendment-2 gate."""
    stats_by_window = {window: summary(pnl, tails=True) for window, pnl in pnls.items()}
    metrics = {window: followup_metrics(row) for window, row in stats_by_window.items()}
    exact = {
        window: followup_metrics(
            summary(pnl.take(exact_mark_mask(evaluation, spec, pnl.days)), tails=True)
        )
        for window, pnl in pnls.items()
    }
    dev_t, val_mean_bp = metrics["development"]["nw_t"], metrics["validation"]["mean_net_bp"]
    passes = (
        math.isfinite(dev_t) and dev_t >= 2.5 and math.isfinite(val_mean_bp) and val_mean_bp > 0
    )
    trials = [trial_row(row, "round2_followup", "development") for row in grid]
    trials.append(
        trial_row(
            {"id": spec.key, **stats_by_window["validation"]}, "round2_followup", "validation"
        )
    )
    return {
        "spec": {
            **spec.specification(),
            "order_dv01_usd": ORDER_DV01_USD,
            "fixed_duration": DURATION[spec.structure],
            "decision_to_entry_min": 1,
            "signal": "Sign of simple prior-15:00-to-decision price return in the entry contract.",
            "session_and_contract": "C1 regular sessions and preceding eligible date. Use today's "
            "front, or today's second if the front has reached first notice. Never splice.",
            "marks": "Last close of a one-minute bar starting strictly before the clock. Entry "
            "must use the close of the bar starting at decision. Missing marks are unscoreable.",
            "calendar": "FOMC exclusions, if any, use the supplied scheduled statement flags. "
            "On otherwise eligible dates, zero moves and exclusions count as flat days.",
            "costs": "Two desk-priced orders at continuous DV01. Stress: one dated tick plus "
            "USD 2.50 per contract round trip. Use fixed duration to convert to yield bp.",
        },
        "declared_at_utc": FOLLOWUP_DECLARED_UTC,
        "variants_declared": [candidate.specification() for candidate in FOLLOWUP_SPECS],
        "n_variants": len(grid),
        "selection_rule": FOLLOWUP_SELECTION,
        "development_grid": [
            {
                "id": row["id"],
                **followup_metrics(row),
                "raw_p_one_sided": row["raw_p"],
                "holm_p_declared_grid": row["holm_p"],
            }
            for row in grid
        ],
        **metrics,
        "exact_minute": exact,
        "deflated_sharpe_declared_grid": deflated_sharpe(
            finite_desk_bp(pnls["development"]),
            [row["desk"]["sharpe_annual"] for row in grid],
            len(grid),
        ),
        "by_year": {window: by_year(pnl) for window, pnl in pnls.items()},
        "concentration": {
            window: {cost: row[cost]["concentration"] for cost in ("desk", "stress")}
            for window, row in stats_by_window.items()
        },
        "gate": "Amendment 2 at USD 3k DV01 per order: development desk-net NW t >= 2.5 "
        "and validation desk-net mean > 0. Validation was seen.",
        "passes_gate": passes,
        "why_a_desk_would_trade_it": "One scheduled long-bond round trip at fixed DV01 gives "
        "the desk a simple way to target potential closing hedging flow. The one-minute staging "
        "leaves time to submit the order. In this extract the desk-cost edge was positive with "
        "exact marks and the stress lost money in both windows. The case for trading depends on "
        "achieving desk-model costs through the closing minutes and confirming executable size.",
    }, trials


def study_wide_multiplicity(rows: list[Json], headline: dict[str, tuple[Strategy, Pnl]]) -> Json:
    """Apply C4 over distinct development tests and strategy Sharpes from both rounds."""
    development = [row for row in rows if row["window"] == "development"]
    by_id = {row["trial"]: row for row in development}
    assert len(by_id) == len(development)
    holm(development, "study_wide_holm_p")
    sharpes = [
        row["desk_annual_sharpe"] for row in development if row["scope"] != "registered_contrast"
    ]
    return {
        "n_holm_tests_including_contrasts": len(development),
        "n_strategy_trials_for_deflation": len(sharpes),
        "headlines": {
            name: {
                "id": spec.key,
                "holm_p": by_id[spec.key]["study_wide_holm_p"],
                "deflated_sharpe": deflated_sharpe(finite_desk_bp(pnl), sharpes, len(sharpes)),
            }
            for name, (spec, pnl) in headline.items()
        },
    }


def exact_headlines(
    evaluation: Evaluation, main: dict[str, Pnl], placebo: dict[str, Pnl], flags: pd.DataFrame
) -> tuple[Json, Json]:
    """Pair H1 and its placebo on fresh marks and repeat the realized contrasts descriptively."""
    exact_placebo, exact_conditioners = {}, {}
    for window, pnl in main.items():
        other = placebo[window]
        exact_h1 = exact_mark_mask(evaluation, H1, pnl.days)
        exact_morning = exact_mark_mask(evaluation, PLACEBO, other.days)
        both = exact_h1 & exact_morning
        exact_placebo[window] = {
            **summary(other.take(exact_morning), tails=True),
            "paired_h1_minus_placebo": paired_placebo(pnl.take(both), other.take(both)),
        }
        exact_conditioners[window] = condition_contrasts(pnl.take(exact_h1), flags, tails=False)
    return exact_placebo, exact_conditioners


def study() -> tuple[Json, list[Json]]:
    """Score development, freeze both exploratory selections, then score validation."""
    evaluation, audit, windows, degraded = load_study()
    market = evaluation.markets["ZN"]
    masks = {key: in_window(evaluation.days, windows[key]) for key in ("development", "validation")}
    flags = conditioner_flags(evaluation, market)
    dev = masks["development"]
    h1_dev = evaluation.evaluate(H1, dev)
    development_contrasts = condition_contrasts(h1_dev, flags, tails=True)
    family, family_spec, leader = registered_family(evaluation, dev, development_contrasts)
    winner, search_ledger, selection = search_development(evaluation, dev)
    followup, followup_grid, followup_dev = score_followup(evaluation, dev)

    validation = masks["validation"]
    followup_results, followup_trials = describe_followup(
        evaluation,
        followup,
        followup_grid,
        {
            "development": followup_dev,
            "validation": evaluation.evaluate(followup, validation, fresh_entry=True),
        },
    )
    pnls = {"development": h1_dev, "validation": evaluation.evaluate(H1, validation)}
    placebo = {key: evaluation.evaluate(PLACEBO, mask) for key, mask in masks.items()}
    delay = {key: evaluation.evaluate(DELAYED, mask) for key, mask in masks.items()}
    winner_development = evaluation.evaluate(winner, dev)
    winner_validation = evaluation.evaluate(winner, validation)
    family_pnls = {key: evaluation.evaluate(family_spec, mask) for key, mask in masks.items()}
    leader["validation_descriptive"] = summary(family_pnls["validation"], tails=True)
    leader["exact_minute"] = {
        key: summary(pnl.take(exact_mark_mask(evaluation, family_spec, pnl.days)), tails=True)
        for key, pnl in family_pnls.items()
    }
    primary = {key: summary(pnl, tails=True) for key, pnl in pnls.items()}
    placebo_metrics = {key: summary(pnl, tails=True) for key, pnl in placebo.items()}
    exact_placebo, exact_conditioners = exact_headlines(evaluation, pnls, placebo, flags)
    delay_metrics = {key: summary(pnl, tails=True) for key, pnl in delay.items()}
    winner_metrics = {
        "development": summary(winner_development, tails=True),
        "validation": summary(winner_validation, tails=True),
    }
    both = family + search_ledger
    known_ids = {row["id"] for row in both} | {PLACEBO.key, DELAYED.key}
    sensitivities = {
        label: {
            "specification": spec.specification(),
            **{
                key: summary(evaluation.evaluate(spec, mask), tails=True)
                for key, mask in masks.items()
            },
        }
        for label, spec in winner_sensitivities(winner).items()
    }
    new_diagnostics = {block["specification"]["id"] for block in sensitivities.values()} - known_ids
    assert not (known_ids | new_diagnostics).intersection(row["id"] for row in followup_grid)
    count = 131 + len(search_ledger) + 2 + len(new_diagnostics) + len(followup_grid)
    audit["fomc_regular_session_counts"] = {
        key: {
            "realized": int(pnl.days.isin(evaluation.events.realized_fomc).sum()),
            "scheduled": int(pnl.days.isin(evaluation.events.scheduled_fomc).sum()),
        }
        for key, pnl in pnls.items()
    }
    results: Json = {
        "signal": "SEAS-1",
        "windows": windows,
        "n_variants_evaluated": count,
        "trial_counts": {
            "registered_strategy_cells_including_h1": len(family),
            "registered_conditioner_contrasts": len(development_contrasts),
            "additional_exploratory_specs": len(search_ledger),
            "ancillary_strategy_specs": [PLACEBO.key, DELAYED.key, *sorted(new_diagnostics)],
            "round2_declared_followup_specs": len(followup_grid),
            "convention": "Distinct development tests and strategy specs. Same-spec validation, "
            "alternative cost, calendar subsample and concentration are repeated measurements.",
        },
        "h1": {"specification": H1.specification(), **primary},
        "kill_criteria": decision(primary),
        "by_year": {key: by_year(pnl) for key, pnl in pnls.items()},
        "placebo": {
            "specification": PLACEBO.specification(),
            **placebo_metrics,
            "exact_minute": exact_placebo,
            "paired_h1_minus_placebo": {
                key: paired_placebo(pnl, placebo[key]) for key, pnl in pnls.items()
            },
        },
        "family": {
            "n_tests": len(family) + len(development_contrasts),
            "n_holm_lt_0_05": sum(row["holm_p"] < 0.05 for row in family + development_contrasts),
            "h1_holm_p": next(row["holm_p"] for row in family if row["id"] == H1.key),
            "cells": family,
            "leader_by_desk_sharpe": leader,
        },
        "conditioners": {
            "development": development_contrasts,
            "validation_descriptive": condition_contrasts(pnls["validation"], flags, tails=True),
            "exact_minute_descriptive": exact_conditioners,
        },
        "robustness": {
            **{key: h1_robustness(pnl, evaluation, degraded) for key, pnl in pnls.items()},
            "one_minute_entry_delay": {"specification": DELAYED.specification(), **delay_metrics},
        },
        "paper_comparison_zn_gross_regression": {
            key: predictor_comparison(market, pnl) for key, pnl in pnls.items()
        },
        "exploratory": {
            "label": "EXPLORATORY",
            "n_variants_evaluated": len(search_ledger),
            "development_trial_ledger": "trials.csv",
            "selection_rule": SELECTION_RULE,
            **selection,
            "best": {
                "specification": winner.specification(),
                **winner_metrics,
                "by_year": {
                    "development": by_year(winner_development),
                    "validation": by_year(winner_validation),
                },
                "deflated_sharpe_including_registered_search": deflated_sharpe(
                    finite_desk_bp(winner_development),
                    [row["desk"]["sharpe_annual"] for row in both],
                    len(both),
                ),
                "development_neighbors": search_neighbors(winner, family, search_ledger),
                "execution_diagnostics_post_selection": {
                    "mark_freshness": {
                        "development": execution_marks(evaluation, winner, winner_development),
                        "validation": execution_marks(evaluation, winner, winner_validation),
                    },
                    "clock_perturbations": sensitivities,
                },
            },
        },
        "round2_followup": followup_results,
        "data_audit": audit,
    }
    rows = [trial_row(row, "registered_strategy", "development") for row in family]
    rows.extend(csv_contrast(row) for row in development_contrasts)
    rows.extend(trial_row(row, "exploratory_grid", "development") for row in search_ledger)
    for key in masks:
        rows.extend(
            [
                trial_row({"id": PLACEBO.key, **placebo_metrics[key]}, "placebo", key),
                trial_row({"id": DELAYED.key, **delay_metrics[key]}, "entry_latency", key),
            ]
        )
    rows.append(trial_row({"id": H1.key, **primary["validation"]}, "primary", "validation"))
    rows.append(
        trial_row(
            {"id": family_spec.key, **leader["validation_descriptive"]},
            "registered_leader",
            "validation",
        )
    )
    rows.append(
        trial_row(
            {"id": winner.key, **winner_metrics["validation"]}, "exploratory_selected", "validation"
        )
    )
    for block in sensitivities.values():
        for key in masks:
            spec_id = block["specification"]["id"]
            if key == "validation" or spec_id in new_diagnostics:
                rows.append(trial_row({"id": spec_id, **block[key]}, "exploratory_fill_check", key))
    rows.extend(followup_trials)
    results["study_wide_multiplicity"] = study_wide_multiplicity(
        rows,
        {
            "h1": (H1, h1_dev),
            "registered_leader": (family_spec, family_pnls["development"]),
            "round1_grid_leader": (winner, winner_development),
            "round2_followup": (followup, followup_dev),
        },
    )
    assert results["study_wide_multiplicity"]["n_holm_tests_including_contrasts"] == count
    return results, rows


def main() -> None:
    """Run the deterministic study and write the aggregate results and trial ledger."""
    results, rows = study()
    (OUT / "results.json").write_text(
        json.dumps(json_safe(results), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    with (OUT / "trials.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {
                key: format(value, ".10g") if isinstance(value, float) else value
                for key, value in row.items()
            }
            for row in json_safe(rows)
        )


if __name__ == "__main__":
    main()
