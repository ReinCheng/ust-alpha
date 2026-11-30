"""Recompute the preregistered EOM-1 study from its development and validation extract."""

from __future__ import annotations

import csv
import json
import math
import os
import tempfile
import tomllib
from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import eom1

type Json = dict[str, Any]
type FloatArray = npt.NDArray[np.float64]
type Contract = tuple[int, str]
type MarkKey = tuple[date, Contract, int]

# EOM-1 preregistration, 2026-11-30 (README.md and configs/holdouts.toml).
NY = "America/New_York"
MINUTE = pd.Timedelta(minutes=1)
CLOCKS = (15, 16)
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE_USD = {
    "ZT": 200_000,
    "ZF": 100_000,
    "ZN": 100_000,
    "TN": 100_000,
    "ZB": 100_000,
    "UB": 100_000,
}
FEE_USD = 2.50
TN_START = date(2016, 1, 12)
BASKET = ("ZF", "ZN", "ZB", "UB")
BASKET_DV01_USD = 100.0  # Per yield-equivalent bp, divided equally across four legs.
WINDOWS = ("development", "validation")
QUARTER_MONTHS = (3, 6, 9, 12)
ISSUANCE_PAR_YIELD = 0.04  # Fixed semiannual par-bond duration proxy for H-E1.
MIN_OFFERING_USD = 1_000_000_000
REFINEMENT_ROOTS = ("ZN", "ZF", "ZB")  # Primary benchmark and the paper's other quoted tenors.
REFINEMENT_FIELDS = (
    "n_months",
    "mean_net_pbps",
    "mean_net_bp",
    "nw_t",
    "sharpe_ann",
    "mean_cost_pbps",
)


@dataclass(frozen=True, slots=True)
class Roles:
    """The roll file's known front and the extract's same-day second contract."""

    front: Contract
    second: Contract | None


@dataclass(frozen=True, slots=True)
class TickTerm:
    """Dated reference terms with a tick in quoted price points and a scheduled notice day."""

    first: date
    last: date
    tick: float
    first_notice: date


@dataclass(frozen=True, slots=True)
class Mark:
    """Last trade close in price points from a pre-clock bar with a UTC start."""

    ts: pd.Timestamp
    price: float


@dataclass(frozen=True, slots=True)
class Book:
    """Clock prices and reference data for one futures root."""

    root: str
    roles: dict[date, Roles]
    marks: dict[MarkKey, Mark]
    ticks: dict[Contract, list[TickTerm]]


@dataclass(frozen=True, slots=True)
class Entry:
    """A calendar trade decision and its observed pre-clock fill proxy."""

    contract: Contract
    mark: Mark
    tick: float
    front_first_notice: date
    first_notice: date


@dataclass(frozen=True, slots=True)
class Exclusion:
    """An unavailable or inapplicable observation, with its source dates and contracts."""

    code: str
    root: str
    date: str
    contract: str | None = None
    front: str | None = None
    second: str | None = None


@dataclass(frozen=True, slots=True)
class Pnl:
    """Gross P&L and its cost components in price bps and US dollars."""

    gross_pbps: float
    tick_cost_pbps: float
    fee_pbps: float
    duration: float
    gross_usd: float
    tick_cost_usd: float
    fee_usd: float

    @property
    def cost_pbps(self) -> float:
        """Return the round-trip cost in price bps."""
        return self.tick_cost_pbps + self.fee_pbps

    @property
    def net_pbps(self) -> float:
        """Return net price bps, positive when the long position profits."""
        return self.gross_pbps - self.cost_pbps

    @property
    def gross_bp(self) -> float:
        """Return gross yield-equivalent bp, positive for falling yields."""
        return self.gross_pbps / self.duration

    @property
    def net_bp(self) -> float:
        """Return net yield-equivalent bp, positive when the long position profits."""
        return self.net_pbps / self.duration

    @property
    def net_usd(self) -> float:
        """Return net US dollars per contract or per basket risk allocation."""
        return self.gross_usd - self.tick_cost_usd - self.fee_usd


@dataclass(frozen=True, slots=True)
class Trade:
    """A priced same-contract trade with both bars timestamped in UTC."""

    entry: Entry
    exit: Mark
    pnl: Pnl


@dataclass(frozen=True, slots=True)
class Month:
    """The month label and its first and last indices in the regular-session calendar."""

    key: str
    first: int
    end: int


@dataclass(frozen=True, slots=True)
class Estimate:
    """A mean or contrast with Bartlett Newey-West standard error in the same units."""

    mean: float
    se: float
    lag: int
    n: int

    @property
    def t(self) -> float:
        """Return the t-statistic against a zero null."""
        return self.mean / self.se if self.se > 0 else math.nan

    def record(self, unit: str, *, two_sided: bool = False) -> Json:
        """Report effect, HAC interval, and directional or two-sided t-test."""
        critical = float(stats.t.ppf(0.975, self.n - 1)) if self.n > 1 else math.nan
        p = 2 * stats.t.sf(abs(self.t), self.n - 1) if two_sided else stats.t.sf(self.t, self.n - 1)
        return {
            "n_months": self.n,
            f"estimate_{unit}": self.mean,
            f"nw_se_{unit}": self.se,
            f"ci95_{unit}": [self.mean - critical * self.se, self.mean + critical * self.se],
            "nw_lag": self.lag,
            "nw_t": self.t,
            "raw_p": float(p),
            "alternative": "two-sided" if two_sided else "greater",
        }


@dataclass(frozen=True, slots=True)
class Trial:
    """One development family member, with its test and monthly net Sharpe stream."""

    key: str
    record: Json
    net_bp: FloatArray
    raw_p: float


def clock_utc(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    """Translate a New York wall clock to UTC using the applicable DST offset."""
    return pd.Timestamp(datetime.combine(day, time(hour, minute))).tz_localize(NY).tz_convert("UTC")


def regular_calendar(sessions: pd.DataFrame) -> tuple[list[date], list[Month]]:
    """Keep regular sessions whose last own-date New York bar starts at 13:00 or later."""
    if (
        sessions["session_date"].duplicated().any()
        or not sessions["regular"].eq(sessions["n_bars"].gt(300)).all()
    ):
        msg = "Session dates are duplicated or disagree with the >300-bar regular rule"
        raise ValueError(msg)
    qualifies = sessions["regular"] & sessions["last_hm_own_date"].ge("13:00")
    days = sorted(sessions.loc[qualifies, "session_date"].tolist())
    return days, month_spans(days)


def month_spans(days: list[date]) -> list[Month]:
    """Group ordered trading days into month labels with first and last session indices."""
    spans: dict[str, Month] = {}
    for idx, day in enumerate(days):
        key = day.isoformat()[:7]
        spans[key] = Month(key, spans[key].first if key in spans else idx, idx)
    return list(spans.values())


def parse_roles(frame: pd.DataFrame) -> dict[date, Roles]:
    """Index a root's top two contracts by local session date."""
    if frame["session_date"].duplicated().any():
        msg = "Duplicate session in root's roll file"
        raise ValueError(msg)
    cols = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    return {
        pd.Timestamp(day).date(): Roles(
            (int(front_id), str(front_symbol)),
            (int(second_id), str(second_symbol)) if pd.notna(second_id) else None,
        )
        for day, front_id, front_symbol, second_id, second_symbol in frame[cols].itertuples(
            index=False, name=None
        )
    }


def first_notice_day(expiration: pd.Timestamp, business_day: pd.offsets.CustomBusinessDay) -> date:
    """Find the scheduled business day before the expiration month, without using trade bars."""
    return (expiration.replace(day=1) - business_day).date()


def parse_ticks(
    frame: pd.DataFrame, business_day: pd.offsets.CustomBusinessDay
) -> dict[Contract, list[TickTerm]]:
    """Index dated ticks and first notice days by the joint vendor ID and actual symbol."""
    cols = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "min_price_increment",
        "expiration",
    ]
    out: dict[Contract, list[TickTerm]] = {}
    for ident, symbol, first, last, tick, expiration in frame[cols].itertuples(
        index=False, name=None
    ):
        if pd.isna(expiration):
            msg = f"Missing expiration for {ident} {symbol}"
            raise ValueError(msg)
        interval = TickTerm(
            pd.Timestamp(first).date(),
            pd.Timestamp(last).date(),
            float(tick),
            first_notice_day(expiration, business_day),
        )
        out.setdefault((int(ident), str(symbol)), []).append(interval)
    return out


def clock_marks(bars: pd.DataFrame) -> dict[MarkKey, Mark]:
    """Return each dated contract's last bar close strictly before each local clock."""
    keys = ["session_date", "instrument_id", "symbol"]
    if str(bars["ts"].dt.tz) != "UTC" or not bars["ts"].is_monotonic_increasing:
        msg = "Study bars must be sorted UTC timestamps"
        raise ValueError(msg)
    hours = bars["ts"].dt.tz_convert(NY).dt.hour
    marks: dict[MarkKey, Mark] = {}
    for hour in CLOCKS:
        last = bars.loc[hours.lt(hour), [*keys, "ts", "close"]].drop_duplicates(keys, keep="last")
        marks.update(
            {
                (day, (int(instrument_id), str(symbol)), hour): Mark(ts, float(close))
                for day, instrument_id, symbol, ts, close in last.itertuples(index=False, name=None)
            }
        )
    return marks


def terms_at(book: Book, contract: Contract, day: date) -> tuple[float, date]:
    """Return tick points and first notice day from the definition valid at entry."""
    terms = {
        (term.tick, term.first_notice)
        for term in book.ticks.get(contract, [])
        if term.first <= day <= term.last
    }
    if len(terms) != 1 or not all(math.isfinite(tick) and tick > 0 for tick, _ in terms):
        msg = f"Missing or conflicting dated terms for {book.root} {contract} on {day}: {terms}"
        raise ValueError(msg)
    return next(iter(terms))


def entry_at(book: Book, day: date, exit_day: date, hour: int) -> Entry | Exclusion:
    """Use the entry session's roles, scheduled first notice and a pre-clock mark."""
    if book.root == "TN" and day < TN_START:
        return Exclusion("tn_before_ultra_launch", book.root, day.isoformat())
    roles = book.roles.get(day)
    if roles is None:
        return Exclusion("no_entry_roll_row", book.root, day.isoformat())
    tick, front_notice = terms_at(book, roles.front, day)
    contract, notice = roles.front, front_notice
    if front_notice <= exit_day:
        if roles.second is None:
            return Exclusion(
                "no_entry_second_for_first_notice", book.root, day.isoformat(), front=roles.front[1]
            )
        contract = roles.second
        tick, notice = terms_at(book, contract, day)
        if notice <= exit_day:
            return Exclusion(
                "entry_second_reaches_first_notice", book.root, day.isoformat(), contract[1]
            )
    mark = book.marks.get((day, contract, hour))
    if mark is None:
        return Exclusion(
            "no_entry_bar_before_clock",
            book.root,
            day.isoformat(),
            contract[1],
            roles.front[1],
            roles.second[1] if roles.second else None,
        )
    return Entry(contract, mark, tick, front_notice, notice)


def exit_at(book: Book, contract: Contract, day: date, hour: int) -> Mark | Exclusion:
    """Observe a pre-clock exit for the exact entry contract, preserving missing outcomes."""
    roles = book.roles.get(day)
    mark = book.marks.get((day, contract, hour))
    if mark is not None:
        return mark
    code = "exit_contract_outside_front_second"
    if roles is None:
        code = "no_exit_roll_row"
    elif contract in (roles.front, roles.second):
        code = "no_exit_bar_before_clock"
    return Exclusion(
        code,
        book.root,
        day.isoformat(),
        contract[1],
        roles.front[1] if roles else None,
        roles.second[1] if roles and roles.second else None,
    )


def price_pnl(root: str, entry: Entry, exit_mark: Mark) -> Pnl:
    """Compute long P&L from one dated futures contract, using its entry tick."""
    usd_per_point = FACE_USD[root] / 100
    scale = 10_000 / entry.mark.price
    price_change = exit_mark.price - entry.mark.price
    return Pnl(
        price_change * scale,
        entry.tick * scale,
        FEE_USD / usd_per_point * scale,
        DURATION[root],
        price_change * usd_per_point,
        entry.tick * usd_per_point,
        FEE_USD,
    )


def trade_at(
    book: Book, start: date, end: date, start_hour: int, end_hour: int
) -> Trade | Exclusion:
    """Price the same entry-selected contract through the scheduled exit."""
    entry = entry_at(book, start, end, start_hour)
    if isinstance(entry, Exclusion):
        return entry
    exit_mark = exit_at(book, entry.contract, end, end_hour)
    if isinstance(exit_mark, Exclusion):
        return exit_mark
    if exit_mark.ts <= entry.mark.ts:
        return Exclusion("no_distinct_close_window", book.root, end.isoformat(), entry.contract[1])
    return Trade(entry, exit_mark, price_pnl(book.root, entry, exit_mark))


def average_pnl(pnls: list[Pnl]) -> Pnl:
    """Give each priced control within a month equal weight."""
    cols = [field for field in Pnl.__dataclass_fields__ if field != "duration"]
    components = {col: float(np.mean([getattr(pnl, col) for pnl in pnls])) for col in cols}
    return Pnl(duration=pnls[0].duration, **components)


def basket_pnl(legs: list[Pnl]) -> Pnl:
    """Equal dollar DV01 legs, fixed using entry prices; P&L on total entry notional."""
    duration = len(legs) / sum(1 / leg.duration for leg in legs)
    gross_bp = sum(leg.gross_bp for leg in legs) / len(legs)
    tick_cost_bp = sum(leg.tick_cost_pbps / leg.duration for leg in legs) / len(legs)
    fee_bp = sum(leg.fee_pbps / leg.duration for leg in legs) / len(legs)
    return Pnl(
        gross_bp * duration,
        tick_cost_bp * duration,
        fee_bp * duration,
        duration,
        gross_bp * BASKET_DV01_USD,
        tick_cost_bp * BASKET_DV01_USD,
        fee_bp * BASKET_DV01_USD,
    )


def pnl_values(pnls: list[Pnl], field: str) -> FloatArray:
    """Extract a chronological vector in the units named by the requested field."""
    return np.array([getattr(pnl, field) for pnl in pnls], dtype=np.float64)


def nw_lag(n: int) -> int:
    """Use the preregistered lag rule on the number of priced monthly observations."""
    return min(max(0, n - 1), int(4 * (n / 100) ** (2 / 9)))


def nw_se(scores: FloatArray, lag: int) -> float:
    """Compute Bartlett-HAC standard error for scores already scaled to the estimand."""
    variance = float(scores @ scores)
    for offset in range(1, lag + 1):
        variance += 2 * (1 - offset / (lag + 1)) * float(scores[offset:] @ scores[:-offset])
    return math.sqrt(max(0.0, variance))


def nw_mean(values: FloatArray) -> Estimate:
    """Estimate a chronological monthly mean and its HAC standard error."""
    n = len(values)
    mean = float(values.mean()) if n else math.nan
    lag = nw_lag(n)
    return Estimate(mean, nw_se((values - mean) / n, lag) if n > 1 else math.nan, lag, n)


def nw_contrast(values: FloatArray, high: npt.NDArray[np.bool_]) -> Estimate:
    """Estimate high minus other via HAC scores of an intercept/dummy regression."""
    n_high, n_other = int(high.sum()), int((~high).sum())
    n, lag = len(values), nw_lag(len(values))
    if min(n_high, n_other) == 0:
        return Estimate(math.nan, math.nan, lag, n)
    hi, lo = float(values[high].mean()), float(values[~high].mean())
    scores = np.where(high, (values - hi) / n_high, -(values - lo) / n_other)
    return Estimate(hi - lo, nw_se(scores, lag) if min(n_high, n_other) > 1 else math.nan, lag, n)


def sharpe(values: FloatArray) -> float:
    """Return the monthly Sharpe using the sample standard deviation."""
    return (
        float(values.mean() / values.std(ddof=1))
        if len(values) > 1 and np.ptp(values)
        else math.nan
    )


def summary(pnls: list[Pnl]) -> Json:
    """Report per-priced-month net and gross economics and sampling uncertainty."""
    net_bp = pnl_values(pnls, "net_bp")
    net_pbps = pnl_values(pnls, "net_pbps")
    gross_pbps = pnl_values(pnls, "gross_pbps")
    net, gross = nw_mean(net_bp), nw_mean(gross_pbps)
    n = len(pnls)
    critical = float(stats.t.ppf(0.975, n - 1)) if n > 1 else math.nan
    return {
        "n_months": n,
        "mean_net_pbps": float(net_pbps.mean()) if n else math.nan,
        "mean_net_bp": net.mean,
        "median_net_bp": float(np.median(net_bp)) if n else math.nan,
        "nw_t": net.t,
        "nw_lag": net.lag,
        "net_ci95_bp": [net.mean - critical * net.se, net.mean + critical * net.se],
        "hit_rate": float((net_bp > 0).mean()) if n else math.nan,
        "sharpe_ann": sharpe(net_bp) * math.sqrt(12),
        "mean_gross_pbps": gross.mean,
        "mean_gross_bp": mean_field(pnls, "gross_bp"),
        "gross_nw_t": gross.t,
        "mean_cost_pbps": mean_field(pnls, "cost_pbps"),
        "mean_net_usd": mean_field(pnls, "net_usd"),
    }


def mean_field(pnls: list[Pnl], field: str) -> float:
    """Return an equally weighted mean for a P&L field, with an empty sample undefined."""
    return float(pnl_values(pnls, field).mean()) if pnls else math.nan


def collect_cell(
    books: dict[str, Book],
    days: list[date],
    months: list[Month],
    root: str,
    *,
    hold: int,
    hour: int,
) -> tuple[dict[str, Pnl], dict[str, list[Exclusion]]]:
    """Price a registered cell and retain the reason for each unavailable month."""
    series: dict[str, Pnl] = {}
    missing: dict[str, list[Exclusion]] = {}
    for month in months:
        start, end = days[month.end - hold], days[month.end]
        results = [
            trade_at(books[leg], start, end, hour, hour)
            for leg in (BASKET if root == "DV01 basket" else (root,))
        ]
        failures = [result for result in results if isinstance(result, Exclusion)]
        if failures:
            missing[month.key] = failures
        else:
            legs = [result.pnl for result in results if isinstance(result, Trade)]
            series[month.key] = basket_pnl(legs) if len(legs) > 1 else legs[0]
    return series, missing


def exclusion_records(missing: dict[str, list[Exclusion]]) -> Json:
    """Make month-level exclusion reasons and dated contract identifiers serializable."""
    return {month: [asdict(issue) for issue in issues] for month, issues in missing.items()}


def secondary_family(books: dict[str, Book], days: list[date], months: list[Month]) -> list[Trial]:
    """Run the 70 development cells, including the single copy of the primary specification."""
    out: list[Trial] = []
    for root in (*eom1.ROOTS, "DV01 basket"):
        for hold in range(1, 6):
            for hour in CLOCKS:
                series, missing = collect_cell(books, days, months, root, hold=hold, hour=hour)
                pnls = list(series.values())
                values = pnl_values(pnls, "net_bp")
                test = nw_mean(values).record("bp")
                key = f"{root}/{hold}d/{hour:02}:00"
                row = {
                    "id": key,
                    "params": {"root": root, "hold_sessions": hold, "clock_ny": f"{hour:02}:00"},
                    **summary(pnls),
                    "p_value_positive": test["raw_p"],
                    "excluded_months": exclusion_records(missing),
                }
                out.append(Trial(key, row, values, test["raw_p"]))
    return out


def select_refinement(books: dict[str, Book], days: list[date], development: list[Month]) -> Json:
    """Select a lower-cost outright substitute on common development months alone."""
    samples = {
        root: collect_cell(books, days, development, root, hold=3, hour=15)
        for root in REFINEMENT_ROOTS
    }
    common_months = [
        month.key
        for month in development
        if all(month.key in series for series, _ in samples.values())
    ]
    variants = []
    for root, (series, missing) in samples.items():
        full = summary(list(series.values()))
        common = summary([series[month] for month in common_months])
        variants.append(
            {
                "id": f"{root}/3d/15:00",
                "params": {"root": root, "hold_sessions": 3, "clock_ny": "15:00"},
                "role": "benchmark" if root == "ZN" else "candidate",
                "development": {field: full[field] for field in REFINEMENT_FIELDS},
                "development_common_months": {field: common[field] for field in REFINEMENT_FIELDS},
                "common_mean_cost_bp": common["mean_cost_pbps"] / DURATION[root],
                "clears_development_gate": all(
                    record["mean_net_pbps"] > 0 and record["nw_t"] >= 2 for record in (full, common)
                ),
                "development_excluded_months": exclusion_records(missing),
            }
        )
    primary_cost_bp = variants[0]["common_mean_cost_bp"]
    eligible = [
        row
        for row in variants[1:]
        if row["clears_development_gate"] and row["common_mean_cost_bp"] < primary_cost_bp
    ]
    selected = min(
        eligible,
        key=lambda row: (
            row["common_mean_cost_bp"],
            -row["development_common_months"]["sharpe_ann"],
        ),
        default=None,
    )
    spec = None
    why = "Both outright substitutes had to clear the development and relative cost hurdles."
    if selected is not None:
        root = selected["params"]["root"]
        spec = {
            **selected["params"],
            "side": "long",
            "contracts": 1,
            "entry": "15:00 America/New_York on E-3",
            "exit": "15:00 America/New_York on E",
            "calendar": "ZN sessions with >300 bars and last own-date bar at or after 13:00",
            "contract": "entry front, or entry second if front first notice is on or before exit",
            "first_notice": "last scheduled business day of the month before expiry",
            "mark": "last close of a minute strictly before the clock, including an early close",
            "missing": "exclude and record any month with no selected-contract mark",
            "round_trip_cost": {"ticks": 1, "fee_usd": FEE_USD},
            "face_value_usd": FACE_USD[root],
            "duration": DURATION[root],
        }
        why = (
            f"A single {root} contract expresses the same three-session index-flow hypothesis "
            f"at lower modeled cost per unit of DV01 than ZN on common development months "
            f"({selected['common_mean_cost_bp']:.4f} versus "
            f"{primary_cost_bp:.4f} yield-equivalent bp). "
            "A desk with a long-end risk allocation can size ZB to its target DV01. "
            "Its yield-curve exposure differs from ZN."
        )
    development_stats = selected["development"] if selected is not None else summary([])
    return {
        "spec": spec,
        "variants_searched": variants,
        "n_variants_searched": len(variants),
        "common_development_months": common_months,
        "selection_rule": (
            "Compare ZF and ZB to ZN on their common priced development months. Require a positive "
            "mean and NW t >= 2 on both the full and common development samples and lower cost in "
            "yield-equivalent bp than ZN on the common sample. Choose the lowest common cost; "
            "break a tie with higher common annualized net Sharpe."
        ),
        "development": {field: development_stats[field] for field in REFINEMENT_FIELDS},
        "why_a_desk_would_trade_it": why,
        "validation_seen_in_round_1": True,
    }


def primary_window(
    book: Book, days: list[date], months: list[Month]
) -> tuple[Json, dict[str, Trade]]:
    """Price the 15:00 ZN E-3-to-E trade and retain the entry decision for every month."""
    priced: dict[str, Trade] = {}
    exclusions: dict[str, list[Exclusion]] = {}
    decisions: dict[str, Json] = {}
    for month in months:
        start, end = days[month.end - 3], days[month.end]
        entry = entry_at(book, start, end, 15)
        result = trade_at(book, start, end, 15, 15)
        row: Json = {"entry_date": start, "exit_date": end, "would_enter": isinstance(entry, Entry)}
        if isinstance(entry, Entry):
            at_entry = book.roles[start]
            at_exit = book.roles.get(end)
            row.update(
                entry_contract=entry.contract[1],
                entry_session_front=at_entry.front[1],
                entry_front_first_notice_day=entry.front_first_notice,
                entry_contract_first_notice_day=entry.first_notice,
                entry_selected_second=entry.contract != at_entry.front,
                instrument_id=entry.contract[0],
                entry_bar_start_utc=entry.mark.ts,
                entry_price=entry.mark.price,
                tick_points=entry.tick,
                entry_contract_is_exit_front=at_exit is not None
                and at_exit.front == entry.contract,
            )
        if isinstance(result, Exclusion):
            exclusions[month.key] = [result]
        else:
            priced[month.key] = result
            row.update(
                exit_bar_start_utc=result.exit.ts,
                exit_price=result.exit.price,
                gross_pbps=result.pnl.gross_pbps,
                cost_pbps=result.pnl.cost_pbps,
                net_pbps=result.pnl.net_pbps,
                net_bp=result.pnl.net_bp,
                net_usd=result.pnl.net_usd,
            )
        decisions[month.key] = row
    pnl = [trade.pnl for trade in priced.values()]
    return {
        **summary(pnl),
        "n_calendar_months": len(months),
        "n_entry_decisions_long": sum(row["would_enter"] for row in decisions.values()),
        "excluded_months": exclusion_records(exclusions),
        "monthly": decisions,
    }, priced


def month_offset_trade(
    book: Book, days: list[date], start: int, end: int, window_bounds: tuple[date, date]
) -> Trade | Exclusion:
    """Price a 15:00 profile or reversal move inside its own sample window."""
    if start < 0 or end >= len(days):
        return Exclusion("offset_outside_extract", book.root, days[-1].isoformat())
    window_start, window_end = window_bounds
    if days[start] < window_start:
        return Exclusion("offset_crosses_window_start", book.root, days[start].isoformat())
    if days[end] > window_end:
        return Exclusion("offset_crosses_window_end", book.root, days[end].isoformat())
    return trade_at(book, days[start], days[end], 15, 15)


def daily_profile(
    book: Book, days: list[date], months: list[Month], window_bounds: tuple[date, date]
) -> list[Json]:
    """Estimate gross close-to-close ZN returns on each relative regular session."""
    rows: list[Json] = []
    for offset in range(-9, 4):
        gross_pbps = []
        missing = {}
        for month in months:
            end = month.end + offset
            trade = month_offset_trade(book, days, end - 1, end, window_bounds)
            if isinstance(trade, Trade):
                gross_pbps.append(trade.pnl.gross_pbps)
            else:
                missing[month.key] = [trade]
        est = nw_mean(np.array(gross_pbps)).record("pbps", two_sided=True)
        rows.append(
            {
                "offset": offset,
                "label": f"E{offset:+}" if offset else "E",
                "n_months": len(gross_pbps),
                "mean_gross_pbps": est["estimate_pbps"],
                "mean_gross_bp": est["estimate_pbps"] / DURATION["ZN"],
                "gross_nw_t": est["nw_t"],
                "gross_ci95_pbps": est["ci95_pbps"],
                "excluded_months": exclusion_records(missing),
            }
        )
    return rows


def other_days(book: Book, days: list[date], month: Month) -> tuple[list[Pnl], list[Json]]:
    """Collect three-session ZN holds ending on each eligible non-month-end control date."""
    trades, failures = [], []
    for end in range(month.first + 5, month.end - 6 + 1):
        result = trade_at(book, days[end - 3], days[end], 15, 15)
        if isinstance(result, Trade):
            trades.append(result.pnl)
        else:
            failures.append({"end_date": days[end], **asdict(result)})
    return trades, failures


def placebo_window(
    book: Book,
    days: list[date],
    months: list[Month],
    window_bounds: tuple[date, date],
    primary: dict[str, Trade],
) -> Json:
    """Give each month equal weight for both placebo series and the paired contrast."""
    other: dict[str, Pnl] = {}
    reversal: list[Pnl] = []
    other_counts: dict[str, int] = {}
    other_failures: dict[str, list[Json]] = {}
    reversal_missing: dict[str, list[Exclusion]] = {}
    for month in months:
        traded, failures = other_days(book, days, month)
        other_counts[month.key] = len(traded)
        if traded:
            other[month.key] = average_pnl(traded)
        if failures:
            other_failures[month.key] = failures
        result = month_offset_trade(book, days, month.end, month.end + 3, window_bounds)
        if isinstance(result, Trade):
            reversal.append(result.pnl)
        else:
            reversal_missing[month.key] = [result]
    paired = np.array(
        [primary[m].pnl.net_bp - pnl.net_bp for m, pnl in other.items() if m in primary]
    )
    return {
        "other_days_3d": {
            **summary(list(other.values())),
            "n_holds": sum(other_counts.values()),
            "priced_holds_by_month": other_counts,
            "unavailable_holds": other_failures,
            "excluded_months": {
                month.key: "no_priced_control_hold" for month in months if month.key not in other
            },
        },
        "first_3d_of_next_month": {
            **summary(reversal),
            "excluded_months": exclusion_records(reversal_missing),
        },
        "primary_minus_other_days_paired": nw_mean(paired).record("bp", two_sided=True),
    }


def trailing_contract_vol(book: Book, days: list[date], entry_idx: int, entry: Entry) -> float:
    """Sample SD in price bps of the 20 same-contract daily moves ending before entry day."""
    if entry_idx < 21:
        return math.nan
    prices = [book.marks.get((day, entry.contract, 15)) for day in days[entry_idx - 21 : entry_idx]]
    if any(mark is None for mark in prices):
        return math.nan
    closes = np.array([mark.price for mark in prices if mark is not None])
    return float((10_000 * np.diff(closes) / closes[:-1]).std(ddof=1))


def prior_cut(values: pd.Series, history: int | None) -> pd.DataFrame:
    """Compare a month's entry feature with a rolling or expanding median of prior months."""
    prior = values.shift(1)
    cut = (
        prior.expanding(min_periods=1).median()
        if history is None
        else prior.rolling(history, min_periods=history).median()
    )
    return pd.DataFrame(
        {"cut": cut, "high": values.gt(cut).where(values.notna() & cut.notna()).astype(float)}
    )


def nominal_auctions(auctions: pd.DataFrame) -> pd.DataFrame:
    """Construct fixed-par DV01 in USD per bp for nominal offerings of at least USD 1bn."""
    nominal = auctions.loc[
        auctions["security_type"].isin(["Note", "Bond"])
        & auctions["inflation_index_security"].eq("No")
        & auctions["floating_rate"].eq("No")
        & auctions["offering_amt"].ge(MIN_OFFERING_USD)
    ].copy()
    years = pd.to_numeric(nominal["original_security_term"].str.extract(r"^(\d+)-Year$")[0])
    if years.isna().any():
        msg = "Nominal coupon record has no original term"
        raise ValueError(msg)
    duration = (1 - (1 + ISSUANCE_PAR_YIELD / 2) ** (-2 * years)) / ISSUANCE_PAR_YIELD
    nominal["offered_dv01_usd"] = nominal["offering_amt"] * duration / 10_000
    return nominal


def issuance_at_entry(nominal: pd.DataFrame, days: list[date], month: Month) -> tuple[float, Json]:
    """Sum settlement DV01 announced by E-3 under the registered E+1 auction cutoff."""
    if month.end < 5 or month.end + 1 >= len(days):
        return math.nan, {"reason": "issue_window_outside_calendar"}
    first, last = days[month.end - 5].isoformat(), days[month.end + 1].isoformat()
    in_window = nominal.loc[nominal["issue_date"].between(first, last)]
    known = in_window["auction_date"].le(last)
    return float(in_window.loc[known, "offered_dv01_usd"].sum()), {
        "first_settlement_date": first,
        "last_settlement_date": last,
        "last_eligible_auction_date": last,
        "n_offerings_known_at_entry": int(known.sum()),
        "n_offerings_auctioned_after_cutoff": int((~known).sum()),
    }


def issuance_features(
    nominal: pd.DataFrame,
    days: list[date],
    last_dev_month: str,
    business_day: pd.offsets.CustomBusinessDay,
) -> tuple[pd.DataFrame, dict[str, Json]]:
    """Build issuance features from Jan 2009 through development using no trading prices."""
    warmup_days = pd.date_range("2009-01-01", days[0] - timedelta(days=1), freq=business_day)
    calendar = [day.date() for day in warmup_days] + days
    rows, audit = [], {}
    for month in month_spans(calendar):
        if month.key > last_dev_month:
            break
        issuance, audit[month.key] = issuance_at_entry(nominal, calendar, month)
        rows.append(
            {
                "entry_utc": clock_utc(calendar[month.end - 3], 15),
                "month": month.key,
                "issuance_dv01_usd": issuance,
            }
        )
    return pd.DataFrame(rows).set_index("entry_utc"), audit


def group_conditioner(
    key: str,
    params: Json,
    groups: dict[str, bool],
    primary: dict[str, Trade],
    excluded: Json,
    *,
    test_field: str = "net_bp",
    two_sided: bool = False,
) -> Trial:
    """Test high-minus-low with monthly HAC and describe the illustrative long/flat stream."""
    paired = [(trade.pnl, groups[m]) for m, trade in primary.items() if m in groups]
    pnls = [pnl for pnl, _ in paired]
    high = np.array([flag for _, flag in paired], dtype=np.bool_)
    main_units = test_field.split("_", 1)[1]
    main = nw_contrast(pnl_values(pnls, test_field), high).record(main_units, two_sided=two_sided)
    yield_effect = nw_contrast(pnl_values(pnls, "net_bp"), high).record("bp", two_sided=two_sided)
    dollar_effect = nw_contrast(pnl_values(pnls, "net_usd"), high).record(
        "usd", two_sided=two_sided
    )
    net_bp = np.where(high, pnl_values(pnls, "net_bp"), 0.0)
    return Trial(
        key,
        {
            "id": key,
            "params": params,
            "test": main,
            "high_minus_other_net_bp": yield_effect["estimate_bp"],
            "high_minus_other_net_usd": dollar_effect["estimate_usd"],
            "high": summary([pnl for pnl, flag in paired if flag]),
            "other": summary([pnl for pnl, flag in paired if not flag]),
            "long_flat_sharpe_ann": sharpe(net_bp) * math.sqrt(12),
            "excluded_feature_months": excluded,
            "excluded_target_months": [m for m in groups if m not in primary],
        },
        net_bp,
        main["raw_p"],
    )


def volatility_features(book: Book, days: list[date], months: list[Month]) -> pd.DataFrame:
    """Gather prior-session volatility independently of the primary's future outcome."""
    rows = []
    for month in months:
        entry_idx = month.end - 3
        day = days[entry_idx]
        entry = entry_at(book, day, days[month.end], 15)
        vol = math.nan
        if isinstance(entry, Entry):
            vol = trailing_contract_vol(book, days, entry_idx, entry)
        rows.append(
            {
                "entry_utc": clock_utc(day, 15),
                "month": month.key,
                "vol_pbps": vol,
            }
        )
    return pd.DataFrame(rows).set_index("entry_utc")


def known_groups(
    features: pd.DataFrame, field: str, history: int | None, missing_reason: str
) -> tuple[dict[str, bool], Json]:
    """Keep months with both a feature and a causally determined threshold."""
    values = features[field]
    assert_causal(lambda frame: prior_cut(frame[field], history), features[[field]])
    result = features[["month", field]].join(prior_cut(values, history))
    groups, missing = {}, {}
    for month, value, cut, high in result.itertuples(index=False, name=None):
        if pd.isna(value):
            missing[month] = missing_reason
        elif pd.isna(cut):
            missing[month] = "insufficient_earlier_months_for_cut"
        else:
            groups[month] = bool(high)
    return groups, missing


def close_window_trial(book: Book, days: list[date], months: list[Month]) -> Trial:
    """Test a paired gross month-end 15:00-16:00 premium over other same-month sessions."""
    month_end, controls, missing = [], [], {}
    control_samples: dict[str, int] = {}
    for month in months:
        end = days[month.end]
        result = trade_at(book, end, end, 15, 16)
        if isinstance(result, Exclusion):
            missing[month.key] = result.code
            continue
        samples = []
        for day in days[month.first : month.end]:
            control = trade_at(book, day, day, 15, 16)
            if isinstance(control, Trade):
                samples.append(control.pnl)
        if samples:
            control_samples[month.key] = len(samples)
            month_end.append(result.pnl)
            controls.append(average_pnl(samples))
        else:
            missing[month.key] = "no_other_day_with_a_distinct_close_window"
    gross_diff = pnl_values(month_end, "gross_pbps") - pnl_values(controls, "gross_pbps")
    test = nw_mean(gross_diff).record("pbps", two_sided=True)
    return Trial(
        "H-E4",
        {
            "id": "H-E4",
            "params": {
                "clock_ny": ["15:00", "16:00"],
                "comparison": "other regular days same month",
            },
            "test": test,
            "month_end": summary(month_end),
            "other_days_monthly_mean": summary(controls),
            "n_other_days_by_month": control_samples,
            "excluded_months": missing,
        },
        pnl_values(month_end, "net_bp"),
        test["raw_p"],
    )


def conditioners(
    book: Book,
    days: list[date],
    months: list[Month],
    primary: dict[str, Trade],
    auctions: pd.DataFrame,
    *,
    business_day: pd.offsets.CustomBusinessDay,
) -> tuple[list[Trial], Json]:
    """Evaluate the four development hypotheses with earlier-only feature cut points."""
    issuance, issuance_audit = issuance_features(
        nominal_auctions(auctions), days, months[-1].key, business_day
    )
    issue_high, issue_missing = known_groups(
        issuance, "issuance_dv01_usd", 12, "no_issuance_feature"
    )
    dev_keys = {month.key for month in months}
    issue_high = {key: high for key, high in issue_high.items() if key in dev_keys}
    issue_missing = {key: reason for key, reason in issue_missing.items() if key in dev_keys}
    quarter = {m.key: days[m.end].month in QUARTER_MONTHS for m in months}
    vol = volatility_features(book, days, months)
    vol_high, vol_missing = known_groups(vol, "vol_pbps", None, "no_20_day_entry_contract_history")
    trials = [
        group_conditioner(
            "H-E1",
            {
                "feature": "offering DV01 for nominal notes and bonds settling E-5 to E+1",
                "auction_date_cutoff": "E+1 inclusive",
                "min_offering_usd": MIN_OFFERING_USD,
                "history_months": 12,
                "par_yield": ISSUANCE_PAR_YIELD,
            },
            issue_high,
            primary,
            issue_missing,
        ),
        group_conditioner("H-E2", {"months": QUARTER_MONTHS}, quarter, primary, {}, two_sided=True),
        group_conditioner(
            "H-E3",
            {
                "feature": "lagged same-contract daily return SD",
                "days": 20,
                "cut": "expanding median",
            },
            vol_high,
            primary,
            vol_missing,
            test_field="net_usd",
        ),
        close_window_trial(book, days, months),
    ]
    details = {
        "issuance_availability": issuance_audit,
        "issuance_dv01_usd_by_month": dict(
            zip(issuance["month"], issuance["issuance_dv01_usd"], strict=True)
        ),
        "issuance_warmup_months": [key for key in issuance["month"] if key < months[0].key],
        "trailing_vol_pbps_by_month": dict(zip(vol["month"], vol["vol_pbps"], strict=True)),
        "threshold_assert_causal": "passed for H-E1 and H-E3",
    }
    return trials, details


def adjust_family(trials: list[Trial]) -> None:
    """Attach Holm-adjusted p-values to the 74 distinct registered hypotheses."""
    p_values = np.array([trial.raw_p if math.isfinite(trial.raw_p) else 1.0 for trial in trials])
    order = np.argsort(p_values, kind="stable")
    adjusted = np.minimum(1, np.maximum.accumulate(p_values[order] * np.arange(len(order), 0, -1)))
    for idx, p in zip(order, adjusted, strict=True):
        trials[idx].record["holm_p"] = float(p)


def deflated_sharpe(cells: list[Trial], family_n: int) -> Json:
    """Deflate the best grid Sharpe using only grid variance and the full registered trial count."""
    sharpes = np.array([sharpe(trial.net_bp) for trial in cells])
    if not np.isfinite(sharpes).all():
        return {
            "probability": None,
            "family_n": family_n,
            "n_cell_sharpes": len(cells),
            "n_finite_sharpes": int(np.isfinite(sharpes).sum()),
        }
    best_idx = int(sharpes.argmax())
    best = cells[best_idx]
    sr, variance, sample = float(sharpes[best_idx]), float(sharpes.var(ddof=1)), best.net_bp
    gamma = np.euler_gamma
    expected_max = math.sqrt(variance) * (
        (1 - gamma) * stats.norm.ppf(1 - 1 / family_n)
        + gamma * stats.norm.ppf(1 - 1 / (family_n * math.e))
    )
    skew = float(stats.skew(sample, bias=False))
    kurtosis = float(stats.kurtosis(sample, fisher=False, bias=False))
    denominator = math.sqrt(1 - skew * sr + (kurtosis - 1) * sr**2 / 4)
    z = (sr - expected_max) * math.sqrt(len(sample) - 1) / denominator
    return {
        "id": best.key,
        "probability": float(stats.norm.cdf(z)),
        "n_months": len(sample),
        "sharpe_ann": sr * math.sqrt(12),
        "sharpe_monthly": sr,
        "cross_sectional_sharpe_variance_monthly": variance,
        "expected_null_max_sharpe_monthly": float(expected_max),
        "family_n": family_n,
        "n_cell_sharpes": len(cells),
        "skew": skew,
        "pearson_kurtosis": kurtosis,
        "holm_p": best.record["holm_p"],
    }


def event_exclusions(priced: dict[str, Trade], fomc: pd.DataFrame, bls: pd.DataFrame) -> Json:
    """Flag overlapping FOMC statement days and timestamped Employment Situation releases."""
    statements = fomc.loc[
        fomc["kind"].isin(["statement", "unscheduled_statement"]), ["date", "kind"]
    ]
    payrolls = bls.loc[bls["event"].eq("empsit"), ["date", "time_et"]]
    payroll_times = (
        pd.to_datetime(payrolls["date"] + " " + payrolls["time_et"], format="%Y-%m-%d %H:%M")
        .dt.tz_localize(NY)
        .dt.tz_convert("UTC")
    )
    out: Json = {}
    for month, trade in priced.items():
        start, end = trade.entry.mark.ts + MINUTE, trade.exit.ts + MINUTE
        start_day, end_day = start.tz_convert(NY).date(), end.tz_convert(NY).date()
        meetings = statements.loc[
            statements["date"].between(start_day.isoformat(), end_day.isoformat())
        ]
        releases = payroll_times.loc[payroll_times.gt(start) & payroll_times.le(end)]
        events = [
            {"date": day, "kind": kind, "entry_day": day == start_day.isoformat()}
            for day, kind in meetings.itertuples(index=False, name=None)
        ]
        events.extend({"release_utc": ts, "kind": "empsit"} for ts in releases)
        if events:
            out[month] = events
    return out


def robustness_window(
    primary: Json, priced: dict[str, Trade], fomc: pd.DataFrame, bls: pd.DataFrame
) -> Json:
    """Recompute the registered yearly, subperiod, calendar-roll, cost and event views."""
    excluded = primary["excluded_months"]

    def subset(months: list[str]) -> Json:
        pnls = [priced[m].pnl for m in months if m in priced]
        return {
            **summary(pnls),
            "n_calendar_months": len(months),
            "excluded_months": {m: excluded[m] for m in months if m in excluded},
        }

    months = list(primary["monthly"])
    years = sorted({m[:4] for m in months})
    roll = [m for m in months if int(m[5:]) in QUARTER_MONTHS]
    stress = [
        replace(
            t.pnl,
            tick_cost_pbps=1.5 * t.pnl.tick_cost_pbps,
            tick_cost_usd=1.5 * t.pnl.tick_cost_usd,
        )
        for t in priced.values()
    ]
    events = event_exclusions(priced, fomc, bls)
    out = {
        "by_year": {year: subset([m for m in months if m.startswith(year)]) for year in years},
        "roll_calendar_months": subset(roll),
        "other_calendar_months": subset([m for m in months if m not in roll]),
        "stress_1_5_ticks": {**summary(stress), "excluded_months": excluded},
        "without_fomc_or_payrolls": {
            **subset([m for m in months if m not in events]),
            "event_dropped_months": events,
        },
    }
    if years[-1] == "2018":
        out["development_subperiods"] = {
            "2010-2014": subset([m for m in months if m[:4] <= "2014"]),
            "2015-2018": subset([m for m in months if m[:4] >= "2015"]),
        }
    return out


def kill_criteria(primary: dict[str, Json], placebo: dict[str, Json]) -> Json:
    """Evaluate the registered gates and report the holdout as owner-only and unrun."""
    dev, val = (primary[window] for window in WINDOWS)
    dev_pass = dev["mean_net_pbps"] > 0 and dev["nw_t"] >= 2
    val_pass = val["mean_net_pbps"] > 0
    control: Json = {}
    for window in WINDOWS:
        other = placebo[window]["other_days_3d"]
        hurdle_pbps = primary[window]["mean_gross_pbps"] / 2
        control[window] = {
            "month_end_half_mean_gross_pbps": hurdle_pbps,
            "other_days_mean_gross_pbps": other["mean_gross_pbps"],
            "other_days_gross_nw_t": other["gross_nw_t"],
            "meets_kill_hurdle": other["mean_gross_pbps"] >= hurdle_pbps
            and other["gross_nw_t"] >= 2,
            "decides_gate": window == "development",
        }
    placebo_pass = not control["development"]["meets_kill_hurdle"]
    passes = bool(dev_pass and val_pass and placebo_pass)
    return {
        "1_development": {
            "verdict": "pass" if dev_pass else "reject",
            "mean_net_pbps": dev["mean_net_pbps"],
            "nw_t": dev["nw_t"],
        },
        "2_validation": {
            "verdict": "pass" if val_pass else "reject",
            "mean_net_pbps": val["mean_net_pbps"],
            "nw_t_descriptive": val["nw_t"],
        },
        "3_placebo": {"verdict": "pass" if placebo_pass else "reject", "by_window": control},
        "4_holdout": {
            "verdict": "pending_owner_holdout" if passes else "not_applicable",
            "evidence": "2022-07 onward prices absent from the worker extract",
        },
        "decision": "pending_owner_holdout" if passes else "reject",
    }


def check_boundaries(business_day: pd.offsets.CustomBusinessDay) -> None:
    """Verify the session cutoff, clocks, dated rolls, and gross placebo gate."""
    calendar_fixture = pd.DataFrame(
        {
            "session_date": [date(2021, 11, day) for day in (24, 25, 26, 29, 30)],
            "n_bars": [301, 500, 400, 300, 400],
            "last_hm_own_date": ["13:00", "12:59", "13:14", "16:59", "16:59"],
            "regular": [True, True, True, False, True],
        }
    )
    days, _ = regular_calendar(calendar_fixture)
    assert [day.day for day in days] == [24, 26, 30]

    start, end = date(2018, 10, 31), date(2018, 11, 5)
    a, b = (1, "ZNZ8"), (2, "ZNH9")
    start_clock, end_clock = clock_utc(start, 15), clock_utc(end, 15)
    rows = [
        (start, *a, start_clock - MINUTE, 120.0),
        (start, *a, start_clock, 220.0),
        (end, *a, clock_utc(end, 13) - MINUTE, 120.25),
        (end, *b, end_clock - MINUTE, 125.0),
        (end, *a, end_clock, 250.0),
    ]
    frame = pd.DataFrame(rows, columns=["session_date", "instrument_id", "symbol", "ts", "close"])
    ticks = {
        a: [
            TickTerm(start, end, 0.015625, date(2018, 11, 30)),
            TickTerm(date(2028, 9, 1), date(2028, 12, 1), 0.03125, date(2028, 11, 30)),
        ]
    }
    ticks[1, "ZNU8"] = [TickTerm(start, end, 0.0078125, date(2018, 8, 31))]
    book = Book("ZN", {start: Roles(a, None), end: Roles(b, a)}, clock_marks(frame), ticks)
    result = trade_at(book, start, end, 15, 15)
    assert (start_clock.hour, end_clock.hour) == (19, 20), "DST mapping"
    assert isinstance(result, Trade)
    assert result.entry.mark.price == 120.0
    assert result.exit.price == 120.25
    assert result.pnl.tick_cost_usd == 15.625
    assert result.pnl.net_usd == 231.875
    missing = replace(book, marks={key: mark for key, mark in book.marks.items() if key[0] < end})
    assert entry_at(missing, start, end, 15) == result.entry
    failure = trade_at(missing, start, end, 15, 15)
    assert isinstance(failure, Exclusion)
    assert failure.code == "no_exit_bar_before_clock"

    start, end = date(2021, 5, 25), date(2021, 5, 28)
    a, b = (1, "ZNM1"), (2, "ZNU1")
    notice = first_notice_day(pd.Timestamp("2021-06-21 17:01"), business_day)
    assert notice == end, "Memorial Day advances first notice to Friday"
    marks = {
        (start, a, 15): Mark(clock_utc(start, 15) - MINUTE, 120),
        (start, b, 15): Mark(clock_utc(start, 15) - MINUTE, 122),
        (end, b, 15): Mark(clock_utc(end, 15) - MINUTE, 123),
    }
    ticks = {
        a: [TickTerm(start, end, 0.015625, notice)],
        b: [TickTerm(start, end, 0.015625, date(2021, 8, 31))],
    }
    book = Book("ZN", {start: Roles(a, b), end: Roles(b, None)}, marks, ticks)
    before_notice = entry_at(book, start, notice - timedelta(days=1), 15)
    at_notice = trade_at(book, start, notice, 15, 15)
    assert isinstance(before_notice, Entry)
    assert before_notice.contract == a
    assert isinstance(at_notice, Trade)
    assert at_notice.entry.contract == b
    assert at_notice.exit.price == 123

    primary = {
        window: {"mean_net_pbps": 8.0, "mean_gross_pbps": 10.0, "nw_t": 3.0} for window in WINDOWS
    }
    placebo = {
        window: {"other_days_3d": {"mean_gross_pbps": mean, "gross_nw_t": 3.0}}
        for window, mean in zip(WINDOWS, (4.5, 5.5), strict=True)
    }
    gate = kill_criteria(primary, placebo)["3_placebo"]
    assert gate["by_window"]["validation"]["meets_kill_hurdle"]
    assert gate["verdict"] == "pass"


def check_entry_causality(
    bars: pd.DataFrame, book: Book, days: list[date], months: list[Month]
) -> list[Json]:
    """Test entry marks and decisions on full, corrupted and truncated panels."""
    checks = []
    for month in months:
        idx = month.end - 3
        day, exit_day, hour = days[idx], days[month.end], 15
        baseline = entry_at(book, day, exit_day, hour)
        assert isinstance(baseline, Entry), (
            f"Expected a real entry for causality fixture {month.key}"
        )
        future = bars["ts"].gt(baseline.mark.ts)
        corrupted = bars.copy()
        cols = ["open", "high", "low", "close"]
        corrupted.loc[future, cols] = bars.loc[future, cols] * 3.7 + 7.0
        corrupted.loc[future, "volume"] = bars.loc[future, "volume"] + 1
        corrupted.loc[future, "is_front"] = ~bars.loc[future, "is_front"]
        vol = trailing_contract_vol(book, days, idx, baseline)
        known_roles = {session: roles for session, roles in book.roles.items() if session <= day}
        for frame in (corrupted, bars.loc[~future]):
            altered = replace(book, marks=clock_marks(frame), roles=known_roles)
            assert entry_at(altered, day, exit_day, hour) == baseline
            altered_vol = trailing_contract_vol(altered, days, idx, baseline)
            assert vol == altered_vol or (math.isnan(vol) and math.isnan(altered_vol))
        checks.append(
            {
                "month": month.key,
                "root": book.root,
                "entry_bar_start_utc": baseline.mark.ts,
                "entry_price": baseline.mark.price,
                "entry_contract": baseline.contract[1],
                "scheduled_exit_date": exit_day,
                "entry_selected_second": baseline.front_first_notice <= exit_day,
                "would_enter": True,
                "n_later_bars_corrupted": int(future.sum()),
                "unchanged_after_corruption_and_truncation": True,
            }
        )
    return checks


def panel_audit(bars: pd.DataFrame, expected_rows: int, start: date, end: date) -> Json:
    """Validate root rows and confirm every observed local date lies inside the worker span."""
    local = bars["ts"].dt.tz_convert(NY)
    repeated = int(bars.duplicated(["ts", "instrument_id", "symbol"]).sum())
    invalid = int((~np.isfinite(bars["close"]) | bars["close"].le(0)).sum())
    misdated = int(local.dt.date.ne(bars["session_date"]).sum())
    after_end = int(bars["session_date"].gt(end).sum())
    before_start = int(bars["session_date"].lt(start).sum())
    non_minute = int(bars["ts"].ne(bars["ts"].dt.floor("min")).sum())
    if (
        any((repeated, invalid, misdated, after_end, before_start, non_minute))
        or len(bars) != expected_rows
    ):
        msg = "Panel failed timestamp, uniqueness, price, span or manifest count audit"
        raise ValueError(msg)
    return {
        "n_rows": len(bars),
        "first_session": bars["session_date"].min(),
        "last_session": bars["session_date"].max(),
        "duplicate_bar_keys": repeated,
        "date_mismatches": misdated,
        "invalid_close_prices": invalid,
    }


def coverage_notes(
    sessions: pd.DataFrame, days: list[date], primary: dict[str, Json], conditions: pd.DataFrame
) -> Json:
    """Summarize closed/outage sessions, contract coverage and missing outcomes."""
    regular = sessions.loc[sessions["regular"]].set_index("session_date")
    admitted = regular.loc[days]
    shortened = admitted.loc[admitted["last_hm_own_date"].lt("15:00")]
    regular_days = sorted(regular.index)
    original_ends = {month.key: regular_days[month.end] for month in month_spans(regular_days)}
    amended_ends = {month.key: days[month.end] for month in month_spans(days)}
    dev_val = {}
    for window, result in primary.items():
        rows = result["monthly"]
        priced = {month: row for month, row in rows.items() if "net_pbps" in row}
        failures = [issue for issues in result["excluded_months"].values() for issue in issues]
        n_missing = len(rows) - len(priced)
        dev_val[window] = {
            "exclusions_by_reason": dict(Counter(issue["code"] for issue in failures)),
            "unpriced_months_by_calendar_month": dict(
                Counter(k[5:] for k in rows if k not in priced)
            ),
            "n_entry_selected_second": sum(
                row.get("entry_selected_second", False) for row in rows.values()
            ),
            "n_entry_contract_not_exit_front": sum(
                row.get("entry_contract_is_exit_front") is False for row in rows.values()
            ),
            "n_priced_entry_contract_not_exit_front": sum(
                not row["entry_contract_is_exit_front"] for row in priced.values()
            ),
            "scheduled_exit_days_with_zn_session_ending_before_15_et": {
                month: shortened.loc[row["exit_date"], "last_hm_own_date"]
                for month, row in rows.items()
                if row["exit_date"] in shortened.index
            },
            "mean_missing_month_net_pbps_that_sets_full_mean_to_zero": (
                -sum(row["net_pbps"] for row in priced.values()) / n_missing if n_missing else None
            ),
        }
    return {
        "n_regular_sessions": len(regular),
        "n_amended_trading_days": len(days),
        "removed_under_amendment_1": regular.loc[regular["last_hm_own_date"].lt("13:00")]
        .reset_index()
        .to_dict("records"),
        "month_ends_moved_by_amendment_1": {
            key: {"original": old, "amended": amended_ends[key]}
            for key, old in original_ends.items()
            if old != amended_ends[key]
        },
        "nonregular_sessions": sessions.loc[~sessions["regular"]].to_dict("records"),
        "n_amended_trading_days_ending_before_15_et": len(shortened),
        "vendor_degraded_dates": conditions.loc[
            conditions["condition"].eq("degraded"), "date"
        ].tolist(),
        "known_2014_10_03_outage_in_regular_calendar": date(2014, 10, 3) in regular.index,
        "primary": dev_val,
    }


def read_books(
    days: list[date],
    samples: dict[str, list[Month]],
    data_span: tuple[date, date],
    counts: dict[str, int],
    business_day: pd.offsets.CustomBusinessDay,
) -> tuple[dict[str, Book], dict[str, Json], list[Json]]:
    """Build dated clock marks from the worker data and run entry causality probes."""
    data_start, data_end = data_span
    data_dir = eom1.study_dir()
    rolls = pd.read_parquet(data_dir / "rolls.parquet")
    instrument_cols = [
        "root",
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "min_price_increment",
        "expiration",
    ]
    instruments = pd.read_parquet(
        data_dir / "instruments.parquet",
        columns=instrument_cols,
        filters=[
            ("root", "in", list(eom1.ROOTS)),
            ("instrument_class", "=", "F"),
            ("first_seen", "<", pd.Timestamp(data_end + timedelta(days=1))),
            ("last_seen", ">=", pd.Timestamp(data_start)),
        ],
    )
    books, panels, checks = {}, {}, []
    for root in eom1.ROOTS:
        bars = eom1.bars_1m(root)
        panels[root] = panel_audit(bars, counts[f"bars_1m/{root}"], data_start, data_end)
        book = Book(
            root,
            parse_roles(rolls.loc[rolls["root"].eq(root)]),
            clock_marks(bars),
            parse_ticks(instruments.loc[instruments["root"].eq(root)], business_day),
        )
        books[root] = book
        if root in REFINEMENT_ROOTS:
            second_probe = next(
                month
                for month in samples["development"]
                if isinstance(
                    entry := entry_at(book, days[month.end - 3], days[month.end], 15), Entry
                )
                and entry.front_first_notice <= days[month.end]
            )
            probes = [samples[w][0] for w in WINDOWS] if root == "ZN" else []
            checks.extend(check_entry_causality(bars, book, days, [*probes, second_probe]))
        del bars
    return books, panels, checks


def build_results(repo: Path) -> tuple[Json, list[Trial]]:
    """Read only the registered extract and calendars, then evaluate the study."""
    manifest = eom1.manifest()
    configs = repo / "configs"
    declared = tomllib.loads((configs / "holdouts.toml").read_text())["eom1"]
    if manifest["study"] != "EOM-1" or manifest["windows"] != declared:
        msg = "The supplied data do not match the registered EOM-1 sample"
        raise ValueError(msg)
    bounds = {
        w: (date.fromisoformat(declared[w][0]), date.fromisoformat(declared[w][1])) for w in WINDOWS
    }
    data_start, data_end = bounds["development"][0], bounds["validation"][1]
    data_dir = eom1.study_dir()
    sessions = eom1.sessions()
    days, months = regular_calendar(sessions)
    samples = {
        w: [m for m in months if bounds[w][0] <= days[m.end] <= bounds[w][1]] for w in WINDOWS
    }
    if (
        [len(samples[w]) for w in WINDOWS] != [103, 42]
        or sessions["session_date"].max() != data_end
        or len(sessions) != manifest["counts"]["sessions"]
    ):
        msg = "The session file does not span the expected month-end calendar"
        raise ValueError(msg)
    business_day = pd.offsets.CustomBusinessDay(
        calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
    )
    check_boundaries(business_day)
    books, panels, checks = read_books(
        days, samples, (data_start, data_end), manifest["counts"], business_day
    )
    refinement = select_refinement(books, days, samples["development"])
    selected = refinement["spec"]
    valid_series: dict[str, Pnl] = {}
    valid_missing: dict[str, list[Exclusion]] = {}
    if selected is not None:
        valid_series, valid_missing = collect_cell(
            books, days, samples["validation"], selected["root"], hold=3, hour=15
        )
    validation_stats = summary(list(valid_series.values()))
    refinement["validation"] = {field: validation_stats[field] for field in REFINEMENT_FIELDS}
    refinement["validation_excluded_months"] = exclusion_records(valid_missing)
    auctions = pd.read_csv(configs / "calendars/treasury_auctions_notes_bonds.csv")
    fomc = pd.read_csv(configs / "calendars/fomc_dates.csv")
    bls = pd.read_csv(configs / "events/us_bls_0830_2009_2026.csv")
    conditions = pd.read_parquet(
        data_dir / "dataset_condition.parquet",
        columns=["date", "condition"],
        filters=[("date", ">=", data_start.isoformat()), ("date", "<=", data_end.isoformat())],
    )
    flags = pd.read_csv(data_dir / "quality.csv")
    relevant_flags = flags.loc[
        flags["date_to"].ge(data_start.isoformat())
        & flags["date_from"].le(data_end.isoformat())
        & flags["root"].isin([*eom1.ROOTS, "*"])
    ]
    primary, trades, placebos, profile, robustness = {}, {}, {}, {}, {}
    for window in WINDOWS:
        primary[window], trades[window] = primary_window(books["ZN"], days, samples[window])
        placebos[window] = placebo_window(
            books["ZN"], days, samples[window], bounds[window], trades[window]
        )
        profile[window] = daily_profile(books["ZN"], days, samples[window], bounds[window])
        robustness[window] = robustness_window(primary[window], trades[window], fomc, bls)
    cells = secondary_family(books, days, samples["development"])
    groups, features = conditioners(
        books["ZN"],
        days,
        samples["development"],
        trades["development"],
        auctions,
        business_day=business_day,
    )
    trials = cells + groups
    assert len({trial.key for trial in trials}) == len(trials) == 74
    adjust_family(trials)
    return {
        "study": "EOM-1",
        "manifest": manifest,
        "primary": primary,
        "daily_profile": profile,
        "placebo": placebos,
        "secondary": [trial.record for trial in cells],
        "conditioners": {trial.key: trial.record for trial in groups},
        "conditioner_feature_audit": features,
        "robustness": robustness,
        "kill_criteria": kill_criteria(primary, placebos),
        "n_variants_evaluated": len(trials),
        "n_exploratory_variants_evaluated": refinement["n_variants_searched"] - 1,
        "variant_count_note": "Round 2 comparisons reuse three registered development cells.",
        "deflated_sharpe_best": deflated_sharpe(cells, len(trials)),
        "round2_refinement": refinement,
        "causality": {
            "synthetic_boundary_check": "passed",
            "actual_entry_probes": checks,
            "calendar_assumption": "Fixed session schedule. The 13:00 cutoff can reflect outages.",
        },
        "data_quality": {
            "panels": panels,
            "source_quality_flags": relevant_flags.to_dict("records"),
            **coverage_notes(sessions, days, primary, conditions),
        },
    }, trials


def clean_json(value: Any) -> Any:
    """Represent undefined statistics as JSON null and dates with explicit ISO timestamps."""
    if isinstance(value, dict):
        return {key: clean_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_json(item) for item in value]
    if isinstance(value, (date, pd.Timestamp)):
        return value.isoformat()
    if isinstance(value, np.generic):
        return clean_json(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def ledger_rows(results: Json, trials: list[Trial]) -> list[Json]:
    """Log each registered test, diagnostics, and the selected refinement in validation."""
    rows = []
    refinement = results["round2_refinement"]
    compared = {row["id"]: row["role"] for row in refinement["variants_searched"]}
    selected = refinement["spec"]
    selected_key = f"{selected['root']}/3d/15:00" if selected else None
    if selected_key is not None:
        compared[selected_key] = "selected"
    for trial in trials:
        details = trial.record.get("test", trial.record)
        rows.append(
            {
                "id": trial.key,
                "window": "development",
                "in_family": True,
                "refinement_role": compared.get(trial.key),
                "params": json.dumps(trial.record["params"], sort_keys=True),
                "n_months": details["n_months"],
                "mean_net_bp": trial.record.get("mean_net_bp"),
                "nw_t": details["nw_t"],
                "sharpe_ann": sharpe(trial.net_bp) * math.sqrt(12),
                "raw_p": trial.raw_p,
                "holm_p": trial.record["holm_p"],
            }
        )
    diagnostics = {
        "development": {},
        "validation": {"ZN/3d/15:00": results["primary"]["validation"]},
    }
    if selected_key is not None:
        diagnostics["validation"][selected_key] = refinement["validation"]
    for window in WINDOWS:
        diagnostics[window].update(
            {key: row for key, row in results["placebo"][window].items() if "mean_net_bp" in row}
        )
        for key, row in results["robustness"][window].items():
            if "n_months" in row:
                diagnostics[window][key] = row
            else:
                diagnostics[window].update(
                    {f"{key}/{group}": stats for group, stats in row.items()}
                )
        rows.extend(
            {
                "id": key,
                "window": window,
                "in_family": False,
                "refinement_role": compared.get(key),
                **{col: summary[col] for col in ("n_months", "mean_net_bp", "nw_t", "sharpe_ann")},
            }
            for key, summary in diagnostics[window].items()
        )
    return rows


def write_results(output: Path, results: Json, trials: list[Trial]) -> None:
    """Write deterministic results and the scope-local study trial ledger."""
    rows = ledger_rows(results, trials)
    results["trial_ledger_rows"] = len(rows)
    payload = json.dumps(clean_json(results), indent=2, allow_nan=False) + "\n"
    (output / "results.json").write_text(payload)
    fields = (
        "id",
        "window",
        "in_family",
        "refinement_role",
        "params",
        "n_months",
        "mean_net_bp",
        "nw_t",
        "sharpe_ann",
        "raw_p",
        "holm_p",
    )
    with (output / "trials.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(clean_json(rows))


def plot_results(output: Path, results: Json) -> None:
    """Plot the close-to-close profile and window-reset cumulative net yield-equivalent bp."""
    with tempfile.TemporaryDirectory(prefix=".plot-", dir=output) as cache:
        os.environ["MPLCONFIGDIR"] = cache
        import matplotlib  # noqa: PLC0415 - direct the font cache inside the study directory

        matplotlib.use("Agg")
        import matplotlib.dates as mdates  # noqa: PLC0415 - cache must be set first
        import matplotlib.pyplot as plt  # noqa: PLC0415 - select the backend first

        colors = ("#204e73", "#9c4a24")
        fig, ax = plt.subplots(figsize=(9.2, 4.6), layout="constrained")
        ax.axhline(0, color="#626e79", lw=0.9, zorder=1)
        ax.axvspan(-2.5, 0.5, color="#dcebf4", alpha=0.72, label="Primary holding days")
        for i, window in enumerate(WINDOWS):
            rows = results["daily_profile"][window]
            x = np.array([row["offset"] for row in rows]) + (-0.1 if i == 0 else 0.1)
            y = np.array([row["mean_gross_pbps"] for row in rows])
            ci = np.array([row["gross_ci95_pbps"] for row in rows]).T
            ax.errorbar(
                x,
                y,
                yerr=[y - ci[0], ci[1] - y],
                fmt="o-",
                ms=4.5,
                lw=1.4,
                capsize=2.7,
                color=colors[i],
                label=window.capitalize(),
            )
        ax.set(
            title="ZN daily returns around month-end",
            xlabel="Regular trading days relative to month-end",
            ylabel="Mean gross return (price bps)",
            xticks=list(range(-9, 4)),
            xticklabels=[f"E{k:+}" if k else "E" for k in range(-9, 4)],
        )
        ax.legend(loc="best", frameon=False, fontsize=9)
        fig.savefig(output / "daily_profile.png", dpi=170)
        plt.close(fig)

        fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.3), sharey=True, layout="constrained")
        for ax, window, color in zip(axes, WINDOWS, colors, strict=True):
            priced = results["primary"][window]["monthly"]
            start = next(iter(priced.values()))["exit_date"].replace(day=1)
            dates = [start] + [row["exit_date"] for row in priced.values() if "net_bp" in row]
            net = [row["net_bp"] for row in priced.values() if "net_bp" in row]
            missing = [row["exit_date"] for row in priced.values() if "net_bp" not in row]
            ax.axhline(0, color="#626e79", lw=0.9, zorder=1)
            ax.plot(dates, np.cumsum([0, *net]), color=color, lw=2)
            ax.plot(
                missing,
                [0.04] * len(missing),
                "|",
                color="#626e79",
                ms=7,
                transform=ax.get_xaxis_transform(),
                label="Unpriced month",
            )
            ax.set(
                title=f"{window.capitalize()}  ({len(net)}/{len(priced)} priced)",
                xlabel="Month-end",
            )
            years = 2 if window == "development" else 1
            # These two Matplotlib date-axis constructors are missing type annotations.
            ax.xaxis.set_major_locator(mdates.YearLocator(years))  # type: ignore[no-untyped-call]
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))  # type: ignore[no-untyped-call]
            ax.grid(axis="y", alpha=0.2)
        axes[0].set_ylabel("Cumulative net P&L (yield-equivalent bp)")
        axes[1].legend(loc="upper left", frameon=False, fontsize=9)
        fig.suptitle("Three-session ZN month-end trade, after costs")
        fig.savefig(output / "cumulative_net_pnl.png", dpi=170)
        plt.close(fig)


def main() -> None:
    """Run the study from the worktree and write its outputs beside this script."""
    output = Path(__file__).resolve().parent
    results, trials = build_results(output.parents[3])
    write_results(output, results, trials)
    plot_results(output, results)


if __name__ == "__main__":
    main()
