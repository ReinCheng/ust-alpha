#!/usr/bin/env python3
"""Rebuild the ZQ-1 research results from the sealed development and validation extract."""

from __future__ import annotations

import json
import math
import os
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.studies import zq1

type Json = dict[str, Any]
type FloatArray = npt.NDArray[np.float64]
type DateArray = npt.NDArray[np.datetime64]

# ZQ-1 pre-registration sections 1 and 2, 2026-12-01. Development starts in December.
WINDOWS = {
    "development": (date(2010, 12, 1), date(2018, 12, 1)),
    "validation": (date(2019, 1, 1), date(2022, 12, 1)),
}
LAST_DAY = date(2022, 12, 30)
LAST_MONTH = WINDOWS["validation"][1]
FIRST_MONTH = WINDOWS["development"][0]
EARLY_HISTORY_START = date(2010, 6, 1)
OUTSIDE_ZLB_START = date(2016, 1, 1)
H1 = "ZQ_n06"
H2 = "ZQ_H2"
PRIMARY_HORIZON = 6
MINIMUM_TRAINING_TRADES = 36
FEE_USD = 2.50
USD_PER_BP = {"ZQ": 41.67, "SR3": 25.0}
DAY = timedelta(days=1)
QUARTER_END_MONTHS = (3, 6, 9, 12)
# The only release after the 15th in the study years, per the repo's BLS release calendar.
LATE_PAYROLL_RELEASE = {date(2013, 10, 1): date(2013, 10, 22)}
CONDITIONERS = {
    "H-Z1": "payroll growth below the median of earlier settled trades",
    "H-Z2": "f(6) above the median of earlier settled trades",
    "H-Z3": "f(6) above f(1)",
    "H-Z4": "f(1) below its level six month ends earlier",
    "H-Z5": "f(1) below 25 bp at entry",
}


@dataclass(frozen=True, slots=True)
class Tape:
    """Price points and tick sizes indexed by observation row, keyed by NY dates."""

    prices_px: FloatArray
    ticks_px: FloatArray
    dates: DateArray
    sessions: tuple[date, ...]
    quotes: Mapping[tuple[date, date], int]
    finals: Mapping[date, int]
    expiries: Mapping[date, date]


@dataclass(frozen=True, slots=True)
class DailyRates:
    """Effective-date rates in percent and a publication calendar for the benchmark."""

    rates_pct: Mapping[date, float]
    holidays: frozenset[date]
    first_observation: date
    last_observation: date


@dataclass(frozen=True, slots=True)
class Trade:
    """Unconditional long settlement trade, with the date its label is knowable."""

    month: date
    entry: date
    label_available: date
    entry_px: float
    tick_bp: float
    gross_bp: float

    @property
    def futures_rate_bp(self) -> float:
        """Return the futures-implied rate in bp at entry."""
        return (100 - self.entry_px) * 100


@dataclass(frozen=True, slots=True)
class Pnl:
    """Signed gross return and one-time cost, each in bp of rate."""

    month: date
    entry: date
    gross_bp: float
    cost_bp: float

    @property
    def net_bp(self) -> float:
        """Return signed gross return less costs, in bp of rate."""
        return self.gross_bp - self.cost_bp


@dataclass(frozen=True, slots=True)
class Regression:
    """An expanding as-of OLS fit on labels available by a NY settlement date."""

    asof: date
    first_training_month: date
    last_training_month: date
    latest_label_available: date
    n_train: int
    intercept_bp: float
    futures_rate_slope: float
    payroll_growth_slope: float


@dataclass(frozen=True, slots=True)
class Prediction:
    """Forecast in bp of a long return and the position it determines at entry."""

    fit: Regression
    forecast_bp: float
    position: int


def month_of(day: date) -> date:
    """Return the first day of the calendar month of a NY date."""
    return day.replace(day=1)


def add_months(month: date, count: int) -> date:
    """Shift a month key by a signed number of calendar months."""
    year, offset = divmod(month.year * 12 + month.month - 1 + count, 12)
    return date(year, offset + 1, 1)


def month_number(month: date) -> int:
    """Map a calendar month to an integer while preserving month gaps."""
    return month.year * 12 + month.month - 1


def months(start: date, end: date) -> Iterable[date]:
    """Yield inclusive calendar month keys in chronological order."""
    for offset in range(month_number(end) - month_number(start) + 1):
        yield add_months(start, offset)


def month_key(month: date) -> str:
    """Serialize a contract month without implying an observed day or time."""
    return month.isoformat()[:7]


def within[T: (Trade, Pnl)](rows: Sequence[T], window: str) -> list[T]:
    """Filter rows by the calendar month of the contract being settled."""
    start, end = WINDOWS[window]
    return [row for row in rows if start <= row.month <= end]


def tape_from(frame: pd.DataFrame, root: str) -> Tape:
    """Index dated outright contracts and construct the root's extract session calendar.

    Quote and final indices stop at December 2022 expiration. All observed daily sessions
    up to the cut can establish a product-wide trading date.
    """
    cols = ["expiration", "trade_date", "settle_px", "tick", "is_final"]
    keys: dict[tuple[date, date], int] = {}
    finals: dict[date, int] = {}
    expiries: dict[date, date] = {}
    sessions: set[date] = set()
    for idx, (expiry, day, price_px, tick_px, final) in enumerate(
        frame[cols].itertuples(index=False, name=None)
    ):
        month = month_of(expiry)
        if day > LAST_DAY or (final and month > LAST_MONTH):
            msg = f"{root}: unsealed settlement extract"
            raise ValueError(msg)
        if not final:
            sessions.add(day)
        if month > LAST_MONTH:
            continue
        if not math.isfinite(price_px) or tick_px not in (0.0025, 0.005):
            msg = f"{root}: invalid price or tick on {day} for contract month {month_key(month)}"
            raise ValueError(msg)
        if expiries.setdefault(month, expiry) != expiry:
            msg = f"{root}: multiple expirations for {month_key(month)}"
            raise ValueError(msg)
        if final:
            if month in finals:
                msg = f"{root}: duplicate final for {month_key(month)}"
                raise ValueError(msg)
            finals[month] = idx
        else:
            key = (month, day)
            if key in keys:
                msg = f"{root}: duplicate daily settlement at {key}"
                raise ValueError(msg)
            keys[key] = idx
    if not keys:
        msg = f"{root}: no eligible outright settlements"
        raise ValueError(msg)
    return Tape(
        frame["settle_px"].to_numpy(dtype=np.float64),
        frame["tick"].to_numpy(dtype=np.float64),
        np.array(frame["trade_date"].tolist(), dtype="datetime64[D]"),
        tuple(sorted(sessions)),
        keys,
        finals,
        expiries,
    )


def benchmark_holidays(series: str) -> frozenset[date]:
    """Return Fed-bank EFFR and government securities repo SOFR closures for this extract.

    Fed banks open on Friday for a Saturday holiday. SOFR has additional bond-market
    closures, including Good Friday and the 2018 national day of mourning.
    """
    federal = USFederalHolidayCalendar().holidays("2000-01-01", "2023-01-31")
    days = {ts.date() for ts in federal}
    if series == "effr":
        saturday_holidays = {(1, 1), (6, 19), (7, 4), (11, 11), (12, 25)}
        days = {
            day
            for day in days
            if day.weekday() != 4 or ((day + DAY).month, (day + DAY).day) not in saturday_holidays
        }
    else:
        days.difference_update({date(2021, 6, 18), date(2021, 12, 31)})
        days.update(
            date.fromisoformat(day)
            for day in ("2018-12-05", "2019-04-19", "2020-04-10", "2021-04-02", "2022-04-15")
        )
    return frozenset(days)


def macro_map(frame: pd.DataFrame, series: str) -> dict[date, float]:
    """Key by effective date for daily percent rates or reference month for payrolls."""
    days = frame["date"].dt.date
    values = frame["value"].to_numpy(dtype=np.float64)
    if len(days) == 0 or days.duplicated().any() or not np.isfinite(values).all():
        msg = f"{series}: empty, duplicated or nonfinite macro extract"
        raise ValueError(msg)
    last = date(2022, 11, 1) if series == "payems" else LAST_DAY
    if days.max() > last:
        msg = f"{series}: unsealed macro extract"
        raise ValueError(msg)
    return dict(zip(days, map(float, values), strict=True))


def daily_rates(frame: pd.DataFrame, series: str) -> DailyRates:
    """Prepare dated percent rates with a calendar for detecting missing business prints."""
    rates_pct = macro_map(frame, series)
    return DailyRates(rates_pct, benchmark_holidays(series), min(rates_pct), max(rates_pct))


def business_day(day: date, holidays: frozenset[date]) -> bool:
    """Return whether the benchmark is scheduled for the effective day."""
    return day.weekday() < 5 and day not in holidays


def next_publication(day: date, holidays: frozenset[date]) -> date:
    """Return the next business date, when the effective day's benchmark is published."""
    day += DAY
    while not business_day(day, holidays):
        day += DAY
    return day


def daily_accruals(
    rates: DailyRates, start: date, end_exclusive: date
) -> tuple[list[tuple[float, int]], date]:
    """Return percent rates with calendar-day weights and latest publication date.

    The previous business day's rate covers weekends and holidays. A missing business
    print fails closed. Days at or beyond the extract cut require a known prior print.
    """
    pieces: list[tuple[float, int]] = []
    start_rate_day = start
    while not business_day(start_rate_day, rates.holidays):
        start_rate_day -= DAY
    rate_day = start_rate_day
    while rate_day < end_exclusive:
        if not rates.first_observation <= rate_day <= rates.last_observation:
            msg = f"benchmark_effective_date_outside_extract:{rate_day}"
            raise ValueError(msg)
        if rate_day not in rates.rates_pct:
            msg = f"missing_benchmark_business_print:{rate_day}"
            raise ValueError(msg)
        publication = next_publication(rate_day, rates.holidays)
        days = (min(publication, end_exclusive) - max(start, rate_day)).days
        pieces.append((rates.rates_pct[rate_day], days))
        rate_day = publication
    return pieces, rate_day


def effr_average(rates: DailyRates, month: date) -> tuple[float, date]:
    """Return the calendar-day average EFFR in percent and when it is knowable."""
    end = add_months(month, 1)
    pieces, available = daily_accruals(rates, month, end)
    return math.fsum(rate_pct * weight for rate_pct, weight in pieces) / (
        end - month
    ).days, available


def third_wednesday(month: date) -> date:
    """Return the third Wednesday for a calendar month key."""
    return month + timedelta(days=(2 - month.weekday()) % 7 + 14)


def sofr_compound(rates: DailyRates, month: date) -> tuple[float, date]:
    """Return annualized ACT/360 compounded SOFR in percent and last publication date.

    The reference quarter ends just before the IMM Wednesday of the expiry month.
    A business print accrues simple interest across its calendar-day weight.
    """
    start = third_wednesday(add_months(month, -3))
    end = third_wednesday(month)
    pieces, available = daily_accruals(rates, start, end)
    accrual = math.fsum(math.log1p(rate_pct / 100 * weight / 360) for rate_pct, weight in pieces)
    return math.expm1(accrual) * 360 / (end - start).days * 100, available


def payroll_growth(raw: Mapping[date, float], lag_months: int) -> dict[date, float]:
    """Return the latest-vintage 12-month log change in bp keyed by entry month."""
    return {
        add_months(ref, lag_months): math.log(level / raw[base]) * 10_000
        for ref, level in raw.items()
        if (base := add_months(ref, -12)) in raw
    }


def entry_session(tape: Tape, anchor: date, *, strict: bool = False) -> date | None:
    """Return the last observed product-wide settlement date no later than the anchor.

    The search is confined to the anchor month. Strict mode uses a date before the anchor.
    """
    i = bisect_left(tape.sessions, anchor) if strict else bisect_right(tape.sessions, anchor)
    return (
        tape.sessions[i - 1]
        if i > 0 and month_of(tape.sessions[i - 1]) == month_of(anchor)
        else None
    )


def contract_months(validation: bool = True) -> Iterable[date]:
    """Yield ZQ contract months on the registered grid."""
    stop = LAST_MONTH if validation else WINDOWS["development"][1]
    yield from months(FIRST_MONTH, stop)


def excluded(cell: str, month: date, entry: date | None, reason: str, **extra: Any) -> Json:
    """Document a missing cell observation using NY dates and no settlement prices."""
    return {
        "id": cell,
        "window": "development" if month < WINDOWS["validation"][0] else "validation",
        "contract_month": month_key(month),
        "entry_date": entry.isoformat() if entry else None,
        "reason": reason,
        **extra,
    }


def build_trades(
    tape: Tape,
    rates: DailyRates,
    root: str,
    cell: str,
    *,
    targets: Iterable[date],
    horizon_months: int,
    midmonth: bool = False,
) -> tuple[list[Trade], list[Json]]:
    """Construct dated long positions, using only the designated session for each entry."""
    trades: list[Trade] = []
    missing: list[Json] = []
    for month in targets:
        origin = add_months(month, -horizon_months)
        if root == "SR3":
            entry = entry_session(tape, third_wednesday(origin), strict=True)
        else:
            anchor = origin.replace(day=15) if midmonth else add_months(origin, 1) - DAY
            entry = entry_session(tape, anchor)
        row = tape.quotes.get((month, entry)) if entry is not None else None
        if row is None or entry is None:
            reason = (
                "no_product_session_in_entry_month" if entry is None else "missing_dated_settlement"
            )
            missing.append(excluded(cell, month, entry, reason, entry_month=month_key(origin)))
            continue
        try:
            rate_pct, available = (
                effr_average(rates, month) if root == "ZQ" else sofr_compound(rates, month)
            )
        except ValueError as exc:
            missing.append(excluded(cell, month, entry, str(exc)))
            continue
        price_px = float(tape.prices_px[row])
        gross_bp = 100 * ((100 - rate_pct) - price_px)
        trades.append(
            Trade(month, entry, available, price_px, float(tape.ticks_px[row]) * 100, gross_bp)
        )
    return trades, missing


def position_pnl(trade: Trade, root: str, position: int = 1, ticks: float = 1.0) -> Pnl:
    """Value a nonzero position in bp with one cost at entry and cash settlement."""
    cost_bp = ticks * trade.tick_bp + FEE_USD / USD_PER_BP[root]
    return Pnl(trade.month, trade.entry, trade.gross_bp * position, cost_bp)


def mature_history(trades: Sequence[Trade], day: date) -> list[Trade]:
    """Filter earlier trades to labels available by the as-of settlement date."""
    return [
        trade
        for trade in trades
        if trade.entry < day and trade.month <= month_of(day) and trade.label_available <= day
    ]


def fit_ols(
    history: Sequence[Trade], growth_bp: Mapping[date, float], day: date
) -> Regression | None:
    """Fit gross long returns in bp on an intercept and two predictors in bp."""
    usable = [trade for trade in history if month_of(trade.entry) in growth_bp]
    if len(usable) < MINIMUM_TRAINING_TRADES:
        return None
    design = np.array(
        [(1.0, trade.futures_rate_bp, growth_bp[month_of(trade.entry)]) for trade in usable]
    )
    y = np.array([trade.gross_bp for trade in usable])
    coef, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    if rank != design.shape[1]:
        msg = f"rank-deficient H2 regression as of {day}"
        raise ValueError(msg)
    return Regression(
        day,
        usable[0].month,
        usable[-1].month,
        max(row.label_available for row in usable),
        len(usable),
        *map(float, coef),
    )


def predict(trade: Trade, fit: Regression, growth_bp: Mapping[date, float]) -> Prediction:
    """Apply the fixed sign rule using the entry futures rate and lagged payroll growth."""
    forecast_bp = (
        fit.intercept_bp
        + fit.futures_rate_slope * trade.futures_rate_bp
        + fit.payroll_growth_slope * growth_bp[month_of(trade.entry)]
    )
    return Prediction(fit, forecast_bp, int(np.sign(forecast_bp)))


def h2_positions(
    trades: Sequence[Trade], growth_bp: Mapping[date, float], cell: str, *, midmonth: bool = False
) -> tuple[dict[date, Prediction], list[Json]]:
    """Fit at each eligible entry and document any H2 warm-up, missing inputs or flat sign."""
    delayed = {
        origin: release
        for trade in trades
        if midmonth
        and (origin := month_of(trade.entry)) in LATE_PAYROLL_RELEASE
        and trade.entry < (release := LATE_PAYROLL_RELEASE[origin])
    }
    usable_growth_bp = {key: bp for key, bp in growth_bp.items() if key not in delayed}
    forecasts: dict[date, Prediction] = {}
    missing: list[Json] = []
    for trade in trades:
        origin = month_of(trade.entry)
        if origin in delayed:
            missing.append(
                excluded(
                    cell,
                    trade.month,
                    trade.entry,
                    "payroll_reference_not_yet_released",
                    payroll_release_date=delayed[origin].isoformat(),
                )
            )
            continue
        if origin not in usable_growth_bp:
            missing.append(excluded(cell, trade.month, trade.entry, "missing_payroll_input"))
            continue
        history = mature_history(trades, trade.entry)
        fit = fit_ols(history, usable_growth_bp, trade.entry)
        if fit is None:
            n_train = sum(month_of(past.entry) in usable_growth_bp for past in history)
            missing.append(
                excluded(
                    cell, trade.month, trade.entry, "fewer_than_36_settled_trades", n_train=n_train
                )
            )
            continue
        forecast = predict(trade, fit, usable_growth_bp)
        if forecast.position == 0:
            missing.append(excluded(cell, trade.month, trade.entry, "zero_forecast_flat"))
            continue
        forecasts[trade.month] = forecast
    return forecasts, missing


def quote_rate_bp(tape: Tape, day: date, horizon_months: int) -> float | None:
    """Return the exact dated ZQ quote in bp of implied rate, if supplied."""
    row = tape.quotes.get((add_months(month_of(day), horizon_months), day))
    return (100 - float(tape.prices_px[row])) * 100 if row is not None else None


def conditioner_flags(
    tape: Tape, trade: Trade, history: Sequence[Trade], growth_bp: Mapping[date, float]
) -> dict[str, bool | None]:
    """Compute all five flags from data and settled history known at the entry settlement."""
    current_growth_bp = growth_bp.get(month_of(trade.entry))
    prior_growth_bp = [
        growth_bp[month_of(past.entry)] for past in history if month_of(past.entry) in growth_bp
    ]
    front_bp = quote_rate_bp(tape, trade.entry, 1)
    prior_anchor = add_months(month_of(trade.entry), -5) - DAY
    prior_session = entry_session(tape, prior_anchor)
    prior_front_bp = quote_rate_bp(tape, prior_session, 1) if prior_session else None
    return {
        "H-Z1": (
            current_growth_bp < float(np.median(prior_growth_bp))
            if current_growth_bp is not None and prior_growth_bp
            else None
        ),
        "H-Z2": (
            trade.futures_rate_bp > float(np.median([past.futures_rate_bp for past in history]))
            if history
            else None
        ),
        "H-Z3": trade.futures_rate_bp > front_bp if front_bp is not None else None,
        "H-Z4": (
            front_bp < prior_front_bp
            if front_bp is not None and prior_front_bp is not None
            else None
        ),
        "H-Z5": front_bp < 25 if front_bp is not None else None,
    }


def nw_lag(n: int, horizon_periods: int) -> int:
    """Return the registered lag in sampling periods, including the overlap floor."""
    return int(max(math.floor(4 * (n / 100) ** (2 / 9)), horizon_periods - 1))


def hac(
    rows: Sequence[Pnl],
    horizon_months: int,
    group: Sequence[bool] | None = None,
    *,
    period_months: int = 1,
) -> tuple[float | None, float | None, int]:
    """Return a Newey-West t, SE in bp and lag for a mean or true-minus-false contrast.

    The Bartlett sandwich uses calendar-period scores. Empty periods contribute zero score
    without entering the OLS fit. The covariance is uncorrected for residual degrees of freedom.
    """
    n = len(rows)
    lag = nw_lag(n, horizon_months // period_months)
    p = 1 if group is None else 2
    if n <= p:
        return None, None, lag
    y = np.array([row.net_bp for row in rows])
    x = np.ones((n, p))
    if group is not None:
        x[:, 1] = group
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    residual = y - x @ beta
    if rank != p or np.allclose(residual, 0, rtol=0, atol=1e-12):
        return None, None, lag
    index = np.array([month_number(row.month) // period_months for row in rows])
    index -= index.min()
    scores = np.zeros((int(index.max()) + 1, p))
    np.add.at(scores, index, x * residual[:, None])
    meat = scores.T @ scores
    for k in range(1, min(lag, len(scores) - 1) + 1):
        covariance = scores[k:].T @ scores[:-k]
        meat += (1 - k / (lag + 1)) * (covariance + covariance.T)
    bread = np.linalg.inv(x.T @ x)
    variance = float((bread @ meat @ bread)[-1, -1])
    if variance <= 0:
        return None, None, lag
    se_bp = math.sqrt(variance)
    return float(beta[-1] / se_bp), se_bp, lag


def summarize(
    rows: Sequence[Pnl], horizon_months: int, *, concentrated: bool = False, period_months: int = 1
) -> Json:
    """Summarize one sample of settled trades and optionally its influence diagnostics."""
    n = len(rows)
    net_bp = np.array([row.net_bp for row in rows])
    t_value, se_bp, lag = hac(rows, horizon_months, period_months=period_months)
    mean_bp = float(net_bp.mean()) if n else None
    sd_bp = float(net_bp.std(ddof=1)) if n > 1 else None
    half_width_bp = float(stats.norm.ppf(0.975)) * se_bp if se_bp is not None else None
    out: Json = {
        "n_trades": n,
        "mean_net_bp": mean_bp,
        "median_net_bp": float(np.median(net_bp)) if n else None,
        "nw_t": t_value,
        "nw_lag": lag,
        "nw_se_bp": se_bp,
        "nw_ci_95_bp": (
            [mean_bp - half_width_bp, mean_bp + half_width_bp]
            if mean_bp is not None and half_width_bp is not None
            else None
        ),
        "hit_rate": float((net_bp > 0).mean()) if n else None,
        "mean_gross_bp": math.fsum(row.gross_bp for row in rows) / n if n else None,
        "mean_cost_bp": math.fsum(row.cost_bp for row in rows) / n if n else None,
        "annualized_net_bp": mean_bp * 12 / horizon_months if mean_bp is not None else None,
        "per_trade_sharpe": mean_bp / sd_bp if mean_bp is not None and sd_bp else None,
    }
    if concentrated:
        out["concentration"] = concentration(rows, horizon_months, period_months=period_months)
    return out


def trade_record(row: Pnl) -> Json:
    """Serialize dates and returns without publishing a quote, benchmark level or feature."""
    return {
        "contract_month": month_key(row.month),
        "entry_date": row.entry.isoformat(),
        "gross_bp": row.gross_bp,
        "cost_bp": row.cost_bp,
        "net_bp": row.net_bp,
    }


def concentration(rows: Sequence[Pnl], horizon_months: int, *, period_months: int = 1) -> Json:
    """Return winsorization and single-observation influence diagnostics in a fixed sample."""
    if not rows:
        return {}
    net_bp = np.array([row.net_bp for row in rows])
    lower, upper = np.quantile(net_bp, [0.05, 0.95])
    dropped = [list(rows[:i]) + list(rows[i + 1 :]) for i in range(len(rows))]
    loo = [
        (hac(keep, horizon_months, period_months=period_months)[0], row.month)
        for keep, row in zip(dropped, rows, strict=True)
    ]
    defined = [(value, month) for value, month in loo if value is not None]
    endpoints = (min(defined), max(defined)) if defined else ()
    largest = int(np.argmax(np.abs(net_bp)))
    winner = int(np.argmax(net_bp))
    return {
        "median_net_bp": float(np.median(net_bp)),
        "winsorized_5pct_mean_net_bp": float(np.clip(net_bp, lower, upper).mean()),
        "winsor_cut_points_bp": [float(lower), float(upper)],
        "largest_absolute_net_trade": trade_record(rows[largest]),
        "mean_without_largest_absolute_net_bp": (
            float(np.delete(net_bp, largest).mean()) if len(rows) > 1 else None
        ),
        "largest_net_gain": trade_record(rows[winner]),
        "mean_without_largest_net_gain_bp": (
            float(np.delete(net_bp, winner).mean()) if len(rows) > 1 else None
        ),
        "leave_one_out_nw_t_range": [value for value, _ in endpoints],
        "leave_one_out_endpoint_dropped_months": [month_key(month) for _, month in endpoints],
    }


def describe_groups(tagged: Sequence[tuple[Pnl, bool]], n_total: int, horizon_months: int) -> Json:
    """Describe the two arms and their arithmetic mean difference in bp."""
    positive = summarize([row for row, flag in tagged if flag], horizon_months)
    negative = summarize([row for row, flag in tagged if not flag], horizon_months)
    a, b = positive["mean_net_bp"], negative["mean_net_bp"]
    return {
        "true": positive,
        "false": negative,
        "n_untagged": n_total - len(tagged),
        "difference_net_bp": a - b if a is not None and b is not None else None,
    }


def contrast(rows: Sequence[Pnl], flags: Sequence[bool | None], horizon_months: int) -> Json:
    """Summarize each arm and test their mean difference (true minus false, two-sided)."""
    tagged = [(row, flag) for row, flag in zip(rows, flags, strict=True) if flag is not None]
    t_value, se_bp, lag = hac(
        [row for row, _ in tagged], horizon_months, [flag for _, flag in tagged]
    )
    return {
        **describe_groups(tagged, len(rows), horizon_months),
        "nw_t": t_value,
        "nw_se_bp": se_bp,
        "nw_lag": lag,
        "p": float(2 * stats.norm.sf(abs(t_value))) if t_value is not None else None,
    }


def holm(raw: Mapping[str, float | None]) -> dict[str, float | None]:
    """Return step-down Holm p values, retaining empty trials in the declared family size."""
    ordered = sorted((value, key) for key, value in raw.items() if value is not None)
    adjusted: dict[str, float | None] = dict.fromkeys(raw)
    maximum = 0.0
    for rank, (value, key) in enumerate(ordered):
        maximum = max(maximum, min(1.0, (len(raw) - rank) * value))
        adjusted[key] = maximum
    return adjusted


def dsr_best(horizons: Sequence[Json], pnls: Mapping[str, Sequence[Pnl]], family_n: int) -> Json:
    """Deflate the best tradable cell's Sharpe at the 17-cell selection penalty.

    Only the 12 strategies have return Sharpes. The five group contrasts still count
    toward the trial penalty. This standard DSR formula has no overlap correction.
    """
    trade_sharpes = {row["id"]: row["per_trade_sharpe"] for row in horizons}
    ranked = [(sr, key) for key, sr in trade_sharpes.items() if sr is not None]
    best_sr, best_key = max(ranked)
    sample_bp = np.array([row.net_bp for row in pnls[best_key]])
    dispersion = float(np.var([sr for sr, _ in ranked], ddof=1))
    gamma = float(np.euler_gamma)
    null_max = math.sqrt(dispersion) * (
        (1 - gamma) * stats.norm.ppf(1 - 1 / family_n)
        + gamma * stats.norm.ppf(1 - 1 / (family_n * math.e))
    )
    skew = float(stats.skew(sample_bp, bias=False))
    kurtosis = float(stats.kurtosis(sample_bp, fisher=False, bias=False))
    scale = math.sqrt(1 - skew * best_sr + (kurtosis - 1) * best_sr**2 / 4)
    z = (best_sr - null_max) * math.sqrt(len(sample_bp) - 1) / scale
    return {
        "id": best_key,
        "per_trade_sharpe": best_sr,
        "n_trials": family_n,
        "n_strategy_sharpes": len(ranked),
        "strategy_sharpes": trade_sharpes,
        "cross_sectional_sharpe_variance": dispersion,
        "expected_max_null_sharpe": float(null_max),
        "skew": skew,
        "pearson_kurtosis": kurtosis,
        "n_trades": len(sample_bp),
        "probability": float(stats.norm.cdf(z)),
        "holm_p": next(row["holm_p"] for row in horizons if row["id"] == best_key),
    }


def window_stats(
    pnls: Sequence[Pnl], horizon_months: int, *, concentrated: bool = False
) -> dict[str, Json]:
    """Report independent samples by contract month for the two unsealed windows."""
    return {
        window: summarize(within(pnls, window), horizon_months, concentrated=concentrated)
        for window in WINDOWS
    }


def pnl_series(
    trades: Sequence[Trade],
    root: str,
    forecasts: Mapping[date, Prediction] | None = None,
    *,
    ticks: float = 1.0,
) -> list[Pnl]:
    """Convert long or sign-strategy outcomes into eligible per-trade P&L."""
    return [
        position_pnl(
            trade, root, 1 if forecasts is None else forecasts[trade.month].position, ticks
        )
        for trade in trades
        if forecasts is None or trade.month in forecasts
    ]


def tag_exclusions(
    trades: Sequence[Trade], flags: Sequence[bool | None], cell: str, reason: str
) -> list[Json]:
    """Record every primary trade missing a conditioner rather than assigning false."""
    return [
        excluded(cell, trade.month, trade.entry, reason)
        for trade, flag in zip(trades, flags, strict=True)
        if flag is None
    ]


def secondary_family(
    tape: Tape,
    effr: DailyRates,
    primary: Sequence[Trade],
    flags: Mapping[date, Mapping[str, bool | None]],
) -> tuple[list[Json], dict[str, Json], Json, list[Json]]:
    """Evaluate the registered twelve long strategies and five development contrasts."""
    horizons: list[Json] = []
    missing: list[Json] = []
    pnls: dict[str, list[Pnl]] = {}
    for horizon in range(1, 13):
        cell = f"ZQ_n{horizon:02}"
        if horizon == PRIMARY_HORIZON:
            trades = list(primary)
        else:
            trades, skipped = build_trades(
                tape,
                effr,
                "ZQ",
                cell,
                targets=contract_months(validation=False),
                horizon_months=horizon,
            )
            missing.extend(skipped)
        pnls[cell] = pnl_series(trades, "ZQ")
        metrics = summarize(pnls[cell], horizon)
        t_value = metrics["nw_t"]
        horizons.append(
            {
                "id": cell,
                "horizon_months": horizon,
                **metrics,
                "p": float(stats.norm.sf(t_value)) if t_value is not None else None,
            }
        )
    conditioners: dict[str, Json] = {}
    for cell, rule in CONDITIONERS.items():
        tagged = [flags[trade.month][cell] for trade in primary]
        miss_reason = {
            "H-Z1": "unavailable_payroll_or_no_earlier_settled_history",
            "H-Z2": "no_earlier_settled_history",
            "H-Z3": "missing_f1_entry_settlement",
            "H-Z4": "missing_f1_entry_or_six_month_prior_settlement",
            "H-Z5": "missing_f1_entry_settlement",
        }[cell]
        missing.extend(tag_exclusions(primary, tagged, cell, miss_reason))
        conditioners[cell] = {
            "rule": rule,
            **contrast(pnls[H1], tagged, PRIMARY_HORIZON),
            "true_contract_year_counts": dict(
                sorted(
                    Counter(
                        str(trade.month.year)
                        for trade, tag in zip(primary, tagged, strict=True)
                        if tag
                    ).items()
                )
            ),
        }
    raw = {row["id"]: row["p"] for row in horizons} | {
        key: value["p"] for key, value in conditioners.items()
    }
    adjusted = holm(raw)
    for row in horizons:
        row["holm_p"] = adjusted[row["id"]]
    for cell, row in conditioners.items():
        row["holm_p"] = adjusted[cell]
    return horizons, conditioners, dsr_best(horizons, pnls, len(raw)), missing


def fit_record(fit: Regression | None) -> Json | None:
    """Serialize an as-of coefficient snapshot with a dated training boundary."""
    if fit is None:
        return None
    return {
        "asof_date": fit.asof.isoformat(),
        "first_training_contract_month": month_key(fit.first_training_month),
        "last_training_contract_month": month_key(fit.last_training_month),
        "latest_label_available_date": fit.latest_label_available.isoformat(),
        "n_train": fit.n_train,
        "intercept_bp": fit.intercept_bp,
        "futures_rate_slope": fit.futures_rate_slope,
        "payroll_growth_slope": fit.payroll_growth_slope,
    }


def fit_snapshots(
    tape: Tape,
    trades: Sequence[Trade],
    growth_bp: Mapping[date, float],
    forecasts: Mapping[date, Prediction],
) -> dict[str, Json]:
    """Return the last deployed fit and the refit using data by each window's calendar end."""
    out: dict[str, Json] = {}
    for window, (_, end) in WINDOWS.items():
        live = [row for row in within(trades, window) if row.month in forecasts]
        last = live[-1] if live else None
        asof = entry_session(tape, add_months(end, 1) - DAY)
        assert asof is not None
        out[window] = {
            "last_traded_contract_month": month_key(last.month) if last else None,
            "last_deployed_fit": fit_record(forecasts[last.month].fit) if last else None,
            "window_end_fit": fit_record(fit_ols(mature_history(trades, asof), growth_bp, asof)),
        }
    return out


def h2_metrics(
    pnls: Sequence[Pnl], forecasts: Mapping[date, Prediction], *, concentrated: bool = False
) -> dict[str, Json]:
    """Report H2 per-window signed P&L and the side counts of executed trades."""
    out = window_stats(pnls, PRIMARY_HORIZON, concentrated=concentrated)
    for window, metrics in out.items():
        signs = [forecasts[row.month].position for row in within(pnls, window)]
        metrics.update(n_long=signs.count(1), n_short=signs.count(-1))
    return out


def mirror_exclusions(rows: Sequence[Json], cell: str) -> list[Json]:
    """Track inherited exclusions for a variant using the same target or execution path."""
    return [{**row, "id": cell} for row in rows]


def robustness(
    tape: Tape,
    effr: DailyRates,
    primary: Sequence[Trade],
    forecasts: Mapping[date, Prediction],
    growth: Mapping[date, float],
    *,
    lagged_growth: Mapping[date, float],
    h1_missing: Sequence[Json],
    h2_missing: Sequence[Json],
) -> tuple[Json, Json, list[Json]]:
    """Report the fixed cost, sample, entry timing and lag checks for the applicable rules."""
    mid, h1_mid_missing = build_trades(
        tape,
        effr,
        "ZQ",
        "H1_midmonth",
        targets=contract_months(),
        horizon_months=PRIMARY_HORIZON,
        midmonth=True,
    )
    mid_sign, h2_mid_missing = h2_positions(mid, growth, "H2_midmonth", midmonth=True)
    lagged_sign, lagged_missing = h2_positions(primary, lagged_growth, "H2_payroll_t_minus_2")
    dev = within(primary, "development")
    dev_pnl = pnl_series(dev, "ZQ")
    lagged_tags = [
        conditioner_flags(tape, row, mature_history(primary, row.entry), lagged_growth)["H-Z1"]
        for row in dev
    ]
    h1_checks = {
        "H1_cost_1_5_ticks": window_stats(pnl_series(primary, "ZQ", ticks=1.5), PRIMARY_HORIZON),
        "H1_2016_2018_vs_2010_2015": contrast(
            dev_pnl, [row.month >= OUTSIDE_ZLB_START for row in dev], PRIMARY_HORIZON
        ),
        "H1_midmonth": window_stats(pnl_series(mid, "ZQ"), PRIMARY_HORIZON),
        "H-Z1_payroll_t_minus_2": contrast(dev_pnl, lagged_tags, PRIMARY_HORIZON),
    }
    h2_checks = {
        "H2_cost_1_5_ticks": h2_metrics(pnl_series(primary, "ZQ", forecasts, ticks=1.5), forecasts),
        "H2_midmonth": h2_metrics(pnl_series(mid, "ZQ", mid_sign), mid_sign),
        "H2_payroll_t_minus_2": h2_metrics(pnl_series(primary, "ZQ", lagged_sign), lagged_sign),
    }
    missing = (
        mirror_exclusions(h1_missing, "H1_cost_1_5_ticks")
        + list(h1_mid_missing)
        + mirror_exclusions(h2_missing, "H2_cost_1_5_ticks")
        + mirror_exclusions(h1_mid_missing, "H2_midmonth")
        + h2_mid_missing
        + mirror_exclusions(h1_missing, "H2_payroll_t_minus_2")
        + lagged_missing
        + tag_exclusions(dev, lagged_tags, "H-Z1_payroll_t_minus_2", "untaggable_lagged_payroll")
    )
    return h1_checks, h2_checks, missing


def sr3_validation(tape: Tape, rates: DailyRates) -> tuple[list[Json], list[Json]]:
    """Evaluate quarterly IMM settlement contracts in the declared validation window only."""
    targets = [
        month for month in months(*WINDOWS["validation"]) if month.month in QUARTER_END_MONTHS
    ]
    out: list[Json] = []
    missing: list[Json] = []
    for quarters in range(1, 5):
        cell = f"SR3_q{quarters}"
        horizon = 3 * quarters
        trades, skipped = build_trades(
            tape, rates, "SR3", cell, targets=targets, horizon_months=horizon
        )
        missing.extend(skipped)
        pnl = pnl_series(trades, "SR3")
        out.append(
            {
                "id": cell,
                "horizon_quarters": quarters,
                "nw_lag_unit": "quarters",
                **summarize(pnl, horizon, period_months=3),
            }
        )
    return out, missing


def evaluate_gates(
    h1: Mapping[str, Json], h2: Mapping[str, Json], outside: Json
) -> tuple[Json, Json]:
    """Apply the preregistered gates and leave the sealed holdout unscored."""
    h1_dev, h1_val = h1["development"], h1["validation"]
    h2_dev, h2_val = h2["development"], h2["validation"]
    h1_pass = (
        h1_dev["mean_net_bp"] is not None
        and h1_dev["mean_net_bp"] > 0
        and h1_dev["nw_t"] is not None
        and h1_dev["nw_t"] >= 1
    )

    def gate(summary: Json, passes: bool | None = None) -> Json:
        """Describe a fixed gate, including the statistic and the number of trades."""
        mean_bp = summary["mean_net_bp"]
        if passes is None:
            passes = mean_bp is not None and mean_bp > 0
        return {
            "result": "pass" if passes else "reject",
            "n_trades": summary["n_trades"],
            "mean_net_bp": mean_bp,
            "nw_t": summary["nw_t"],
        }

    def with_holdout(criteria: Json) -> Json:
        """Add the precondition and evaluation status of the unseen holdout."""
        rejected = any(row["result"] == "reject" for row in criteria.values())
        return {
            **criteria,
            "holdout": {
                "result": "not_run",
                "reason": "prerequisite_gate_failed" if rejected else "sealed_for_owner",
            },
            "decision": "reject" if rejected else "watch",
        }

    return (
        with_holdout(
            {
                "development": gate(h1_dev, h1_pass),
                "validation": gate(h1_val),
                "2016_2018": gate(outside),
            }
        ),
        with_holdout({"development": gate(h2_dev), "validation": gate(h2_val)}),
    )


def final_audit(tape: Tape, rates: DailyRates, root: str) -> Json:
    """Reconcile reconstructed rates with exchange finals using only derived differences."""
    differences: list[tuple[date, float]] = []
    for month, row in sorted(tape.finals.items()):
        rate_pct, available = (
            effr_average(rates, month) if root == "ZQ" else sofr_compound(rates, month)
        )
        if root == "SR3" and tape.expiries[month] != third_wednesday(month) - DAY:
            msg = f"SR3 expiry of {month_key(month)} does not match the reference-quarter rule"
            raise ValueError(msg)
        assert available <= date.fromisoformat(str(tape.dates[row]))
        differences.append((month, 100 * (float(tape.prices_px[row]) - (100 - rate_pct))))
    largest_month, largest_diff_bp = max(differences, key=lambda row: abs(row[1]))
    return {
        "n_finals_checked": len(differences),
        "first_contract_month": month_key(differences[0][0]),
        "last_contract_month": month_key(differences[-1][0]),
        "n_eligible_expiry_months_without_final": len(tape.expiries) - len(differences),
        "largest_absolute_difference_bp": abs(largest_diff_bp),
        "largest_difference_contract_month": month_key(largest_month),
        "n_differences_above_0_05_bp": sum(abs(bp) > 0.05 + 1e-9 for _, bp in differences),
    }


def quality(frame: pd.DataFrame, tape: Tape, rates: DailyRates, root: str) -> Json:
    """Report contract identity, macro calendar and final checks for the observed root."""
    bounded = frame[frame["expiration"] <= date(2022, 12, 31)]
    recycled = bounded.groupby("symbol")["expiration"].nunique().gt(1)
    first_day = max(EARLY_HISTORY_START, rates.first_observation)
    day_range = pd.date_range(first_day, rates.last_observation, freq="D")
    missing_rates = [
        d.isoformat()
        for ts in day_range
        if business_day(d := ts.date(), rates.holidays) and d not in rates.rates_pct
    ]
    unanticipated_rates = [
        d.isoformat()
        for d in sorted(rates.rates_pct)
        if d >= first_day and not business_day(d, rates.holidays)
    ]
    return {
        "duplicate_symbols_across_expirations": int(recycled.sum()),
        "missing_scheduled_benchmark_dates": missing_rates,
        "unscheduled_effective_dates_in_extract": unanticipated_rates,
        "exchange_final_check": final_audit(tape, rates, root),
    }


def synthetic_checks() -> None:
    """Check rate accrual, decision-time cutoffs, one-time costs and HAC on known inputs."""
    friday = date(2022, 9, 2)
    tuesday = date(2022, 9, 6)
    rates = DailyRates({friday: 2.0, tuesday: 6.0}, frozenset({date(2022, 9, 5)}), friday, tuesday)
    pieces, available = daily_accruals(rates, saturday := friday + DAY, tuesday + DAY)
    assert saturday.weekday() == 5
    assert pieces == [(2.0, 3), (6.0, 1)]
    assert available == date(2022, 9, 7)
    assert daily_accruals(rates, friday, tuesday) == ([(2.0, 4)], tuesday)
    try:
        daily_accruals(replace(rates, rates_pct={friday: 2.0}), friday, tuesday + DAY)
    except ValueError as exc:
        if str(exc) != "missing_benchmark_business_print:2022-09-06":
            raise
    else:
        raise AssertionError("a missing business print must fail closed")
    past = Trade(date(2022, 9, 1), date(2022, 3, 31), date(2022, 10, 3), 98.0, 0.5, 12.0)
    assert not mature_history([past], date(2022, 9, 30))
    assert mature_history([past], date(2022, 10, 3)) == [past]
    assert math.isclose(position_pnl(past, "ZQ", -1).net_bp, -12.0 - 0.5 - 2.50 / 41.67)
    base = date(2020, 1, 1)
    pnl = [Pnl(add_months(base, i), base, bp, 0) for i, bp in enumerate([1, 3, 2, 4])]
    t_value, se_bp, lag = hac(pnl, 3)
    assert lag == 2
    assert se_bp is not None
    assert t_value is not None
    assert math.isclose(se_bp, math.sqrt(11 / 48))
    assert math.isclose(t_value, 2.5 / se_bp)
    assert holm({"a": 0.01, "b": 0.03, "c": 0.04}) == {"a": 0.03, "b": 0.06, "c": 0.06}


def assert_causal(
    tape: Tape,
    effr: DailyRates,
    trades: Sequence[Trade],
    forecasts: Mapping[date, Prediction],
    flags: Mapping[date, Mapping[str, bool | None]],
    *,
    growth_bp: Mapping[date, float],
) -> Json:
    """Perturb every future settlement and unavailable input at each primary entry cut.

    Rebuild entry prices and labels from the shocked inputs via the production path.
    The current outcome must change, while the entry, forecast and flags must agree exactly.
    """
    publications = {day: next_publication(day, effr.holidays) for day in effr.rates_pct}
    n_changed = 0
    for expected in trades:
        day = expected.entry
        future = tape.dates > np.datetime64(day, "D")
        shock = 5.0 + np.arange(len(future), dtype=np.float64) / len(future)
        n_changed += int(future.sum())
        shocked_tape = replace(tape, prices_px=tape.prices_px + np.where(future, shock, 0.0))
        shocked_effr = replace(
            effr,
            rates_pct={
                d: rate + (0.271 if publications[d] > day else 0)
                for d, rate in effr.rates_pct.items()
            },
        )
        shocked_growth_bp = {
            key: value + (6_000 if key > month_of(day) else 0) for key, value in growth_bp.items()
        }
        prefix, _ = build_trades(
            shocked_tape,
            shocked_effr,
            "ZQ",
            H1,
            targets=months(FIRST_MONTH, expected.month),
            horizon_months=PRIMARY_HORIZON,
        )
        actual = prefix[-1]
        assert actual.month == expected.month
        assert actual.entry == day
        assert actual.entry_px == expected.entry_px
        assert actual.gross_bp != expected.gross_bp
        settled = mature_history(prefix, day)
        fit = fit_ols(settled, shocked_growth_bp, day)
        pred = (
            predict(actual, fit, shocked_growth_bp)
            if fit is not None and month_of(day) in shocked_growth_bp
            else None
        )
        assert (pred if pred and pred.position else None) == forecasts.get(expected.month)
        assert (
            conditioner_flags(shocked_tape, actual, settled, shocked_growth_bp)
            == flags[expected.month]
        )
    return {
        "status": "passed",
        "n_entry_cuts": len(trades),
        "n_nonflat_h2_positions_checked": len(forecasts),
        "n_future_settlement_perturbations": n_changed,
        "checked": [
            "dated entry settlement",
            "gross return changes under shock as a positive control",
            "H2 training boundary, coefficients, forecast and position",
            "H-Z1 to H-Z5",
        ],
    }


def registry(
    horizons: Sequence[Json], h1_checks: Json, h2_checks: Json, sr3: Sequence[Json]
) -> Json:
    """Record unique strategy and contrast cells, with nested output locations."""
    cells = [
        *[
            {"id": row["id"], "result_key": f"h1.secondary[{i}]", "family": "development_holm"}
            for i, row in enumerate(horizons)
        ],
        *[
            {"id": cell, "result_key": f"h1.conditioners.{cell}", "family": "development_holm"}
            for cell in CONDITIONERS
        ],
        {"id": H2, "result_key": "h2.primary", "family": "primary"},
        *[
            {"id": cell, "result_key": f"{hypothesis}.robustness.{cell}", "family": "robustness"}
            for hypothesis, checks in (("h1", h1_checks), ("h2", h2_checks))
            for cell in checks
        ],
        *[
            {"id": row["id"], "result_key": f"sr3_validation[{i}]", "family": "validation_sr3"}
            for i, row in enumerate(sr3)
        ],
    ]
    assert len({row["id"] for row in cells}) == len(cells)
    return {
        "count_rule": (
            "One row per unique strategy or contrast across windows. H1 n=6 and H-Z5 each "
            "count once. Year and window slices, coefficients and audit checks are descriptive."
        ),
        "n_exploratory": 0,
        "cells": cells,
    }


def run() -> tuple[Json, list[Pnl], list[Pnl]]:
    """Load the sealed extract and evaluate the registered study and audits."""
    manifest = zq1.manifest()
    if manifest["last_trade_date"] != LAST_DAY.isoformat():
        msg = "unexpected ZQ-1 extract cutoff"
        raise ValueError(msg)
    zq_frame, sr3_frame = zq1.settle("ZQ"), zq1.settle("SR3")
    zq_tape, sr3_tape = tape_from(zq_frame, "ZQ"), tape_from(sr3_frame, "SR3")
    effr, sofr = daily_rates(zq1.macro("effr"), "effr"), daily_rates(zq1.macro("sofr"), "sofr")
    payroll = macro_map(zq1.macro("payems"), "payems")
    growth_bp, lagged_growth_bp = payroll_growth(payroll, 1), payroll_growth(payroll, 2)
    primary, h1_missing = build_trades(
        zq_tape, effr, "ZQ", H1, targets=contract_months(), horizon_months=PRIMARY_HORIZON
    )
    signs, warmup = h2_positions(primary, growth_bp, H2)
    h2_missing = mirror_exclusions(h1_missing, H2) + warmup
    h1_pnl, h2_pnl = pnl_series(primary, "ZQ"), pnl_series(primary, "ZQ", signs)
    h1_main = window_stats(h1_pnl, PRIMARY_HORIZON, concentrated=True)
    h2_main = h2_metrics(h2_pnl, signs, concentrated=True)
    flags = {
        row.month: conditioner_flags(zq_tape, row, mature_history(primary, row.entry), growth_bp)
        for row in primary
    }
    secondary, conditioners, dsr, family_missing = secondary_family(
        zq_tape, effr, within(primary, "development"), flags
    )
    h1_checks, h2_checks, robustness_missing = robustness(
        zq_tape,
        effr,
        primary,
        signs,
        growth_bp,
        lagged_growth=lagged_growth_bp,
        h1_missing=h1_missing,
        h2_missing=h2_missing,
    )
    sr3, sr3_missing = sr3_validation(sr3_tape, sofr)
    h1_gates, h2_gates = evaluate_gates(
        h1_main, h2_main, h1_checks["H1_2016_2018_vs_2010_2015"]["true"]
    )
    trial_log = registry(secondary, h1_checks, h2_checks, sr3)
    zlb_validation = [flags[row.month]["H-Z5"] for row in within(primary, "validation")]
    h5_validation_missing = tag_exclusions(
        within(primary, "validation"),
        zlb_validation,
        "H1_zlb_validation",
        "missing_f1_entry_settlement",
    )
    by_year, zlb = h1_breakdowns(h1_pnl, conditioners["H-Z5"], zlb_validation)
    data_quality = {
        "ZQ": quality(zq_frame, zq_tape, effr, "ZQ"),
        "SR3": quality(sr3_frame, sr3_tape, sofr, "SR3"),
        **zq_entry_audit(zq_frame, zq_tape, primary),
    }
    proof = assert_causal(zq_tape, effr, primary, signs, flags, growth_bp=growth_bp)
    return (
        {
            "study": "ZQ-1",
            "decision": h1_gates["decision"],
            "windows_by_contract_month": {
                key: [month_key(d) for d in pair] for key, pair in WINDOWS.items()
            },
            "manifest": manifest,
            "holdout": {"status": "not_run", "reason": "sealed_for_owner"},
            "data_quality": data_quality,
            "causality_check": proof,
            "h1": {
                "primary": h1_main,
                "by_year": by_year,
                "zlb": zlb,
                "secondary": secondary,
                "conditioners": conditioners,
                "robustness": h1_checks,
                "kill_criteria": h1_gates,
                "deflated_sharpe_best": dsr,
                "trades": [trade_record(row) for row in h1_pnl],
            },
            "h2": {
                "primary": h2_main,
                "end_coefficients": fit_snapshots(zq_tape, primary, growth_bp, signs),
                "robustness": h2_checks,
                "kill_criteria": h2_gates,
                "trades": [trade_record(row) for row in h2_pnl],
            },
            "sr3_validation": sr3,
            "n_variants_evaluated": len(trial_log["cells"]),
            "trial_registry": trial_log,
            "excluded_trades": (
                h1_missing
                + h2_missing
                + family_missing
                + robustness_missing
                + sr3_missing
                + h5_validation_missing
            ),
        },
        h1_pnl,
        h2_pnl,
    )


def h1_breakdowns(
    pnl: Sequence[Pnl], development_zlb: Json, validation_flags: Sequence[bool | None]
) -> tuple[dict[str, Json], dict[str, Json]]:
    """Report contract-year and front-rate cohorts without counting duplicate family cells."""
    by_year = {
        str(year): summarize([row for row in pnl if row.month.year == year], PRIMARY_HORIZON)
        for year in sorted({row.month.year for row in pnl})
    }
    dev = {
        key: development_zlb[key] for key in ("true", "false", "n_untagged", "difference_net_bp")
    }
    val_pnl = within(pnl, "validation")
    tagged = [
        (row, flag) for row, flag in zip(val_pnl, validation_flags, strict=True) if flag is not None
    ]
    val = describe_groups(tagged, len(val_pnl), PRIMARY_HORIZON)
    keys = {"true": "below_25_bp", "false": "at_or_above_25_bp"}
    return by_year, {
        window: {keys.get(key, key): row[key] for key in dev}
        for window, row in (("development", dev), ("validation", val))
    }


def zq_entry_audit(zq_frame: pd.DataFrame, zq_tape: Tape, primary: Sequence[Trade]) -> Json:
    """Expose extract discontinuities and realized-label timing using dates and counts."""
    june_2020 = date(2020, 6, 1)
    by_month = {row.month: row for row in primary}
    same_month = [
        (row.entry, past.label_available)
        for row in primary
        if (past := by_month.get(month_of(row.entry))) is not None
        and past.label_available > row.entry
    ]
    volume = [
        zq_frame["cleared_volume"].iloc[zq_tape.quotes[(row.month, row.entry)]] for row in primary
    ]
    return {
        "ZQ_primary_entries": {
            "n_without_volume_observation": int(sum(pd.isna(item) for item in volume)),
            "n_with_zero_reported_volume": int(sum(item == 0 for item in volume if pd.notna(item))),
            "n_at_half_bp_tick": sum(row.tick_bp == 0.5 for row in primary),
        },
        "june_2020_zq": {
            "observed_entry_session": by_month[add_months(june_2020, 6)].entry.isoformat(),
            "recorded_front_expiration": zq_tape.expiries[june_2020].isoformat(),
            "n_zq_rows_on_front_expiration": int(
                (zq_frame["trade_date"] == zq_tape.expiries[june_2020]).sum()
            ),
        },
        "h2_same_month_unavailable_labels": {
            "n_decisions_with_an_unreleased_same_month_label": len(same_month),
            "first_entry_date": same_month[0][0].isoformat(),
            "first_label_available_date": same_month[0][1].isoformat(),
        },
    }


def save_figures(folder: Path, h1_pnl: Sequence[Pnl], h2_pnl: Sequence[Pnl]) -> None:
    """Render the trade surprises and expiry-booked cumulative net P&L in bp."""
    with TemporaryDirectory(prefix=".mpl-", dir=folder) as cache:
        os.environ["MPLCONFIGDIR"] = cache
        render_figures(folder, h1_pnl, h2_pnl)


def render_figures(folder: Path, h1_pnl: Sequence[Pnl], h2_pnl: Sequence[Pnl]) -> None:
    """Render PNGs after the cache has been confined to the study directory."""
    from matplotlib import pyplot as plt  # noqa: PLC0415

    for cumulative, filename, title in (
        (False, "excess_returns.png", "Six-month Fed funds futures excess returns"),
        (True, "cumulative_net.png", "Six-month Fed funds futures cumulative net P&L"),
    ):
        fig, axes = plt.subplots(2, 1, figsize=(10, 5.5), sharey=True, layout="constrained")
        fig.suptitle(title, x=0.06, ha="left", fontsize=16, fontweight="bold")
        for window, ax in zip(WINDOWS, axes, strict=True):
            h1 = within(h1_pnl, window)
            if cumulative:
                for label, rows, color in (
                    ("H1 · always long", h1, "#294d70"),
                    ("H2 · sign of forecast", within(h2_pnl, window), "#b8611b"),
                ):
                    changes_bp = np.array([row.net_bp for row in rows])
                    ax.step(
                        [rows[0].month - DAY, *(row.month for row in rows)],
                        np.append(0, changes_bp.cumsum()),
                        where="post",
                        color=color,
                        lw=1.8,
                        label=label,
                    )
                ax.legend(loc="upper left", frameon=False, ncols=2, fontsize=8)
            else:
                ax.bar(
                    [row.month for row in h1],
                    [row.gross_bp for row in h1],
                    width=21,
                    color=["#294d70" if row.gross_bp >= 0 else "#aa512c" for row in h1],
                )
            ax.set_title(window.capitalize(), loc="left", fontsize=11, fontweight="bold")
            ax.set_ylabel("Net P&L (bp)" if cumulative else "Gross return (bp)", fontsize=9)
            ax.axhline(0, color="#666666", linewidth=0.8)
            ax.grid(axis="y", color="#e5e7eb", linewidth=0.7)
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(labelsize=9)
            tick_years = range(h1[0].month.year + (h1[0].month.month != 1), h1[-1].month.year + 1)
            ax.set_xticks(
                [date(year, 1, 1) for year in tick_years], [str(year) for year in tick_years]
            )
            ax.set_xlim(h1[0].month - timedelta(days=20), h1[-1].month + timedelta(days=24))
        axes[-1].set_xlabel("Contract month", fontsize=9)
        fig.savefig(folder / filename, dpi=165)
        plt.close(fig)


def main() -> None:
    """Run checks and write deterministic JSON and PNG outputs beside this script."""
    synthetic_checks()
    results, h1_pnl, h2_pnl = run()
    folder = Path(__file__).resolve().parent
    save_figures(folder, h1_pnl, h2_pnl)
    (folder / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    print(f"ZQ-1 H1={results['decision']}, H2={results['h2']['kill_criteria']['decision']}")


if __name__ == "__main__":
    main()
