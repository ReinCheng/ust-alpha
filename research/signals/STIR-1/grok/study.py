"""STIR-1, the SOFR-EFFR funding basis in SR1-ZQ futures.

Recomputes the pre-registration in ``research/signals/STIR-1/README.md`` (Amendments 1 to 3)
from the study extract. Units are basis points of rate unless a name says otherwise. Session
dates are America/New_York dates. A decision at an entry uses settlements on or before that
session and the RRP print of the previous business day. Final values use the contract month's
fixings and are not known at entry.

The 17 secondary cells are the module constant ``SECONDARY``. Nothing in this file is chosen
from validation.
"""

from __future__ import annotations

import bisect
import calendar
import json
import math
import os
import shutil
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.studies import stir1

HERE = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(HERE / ".mplconfig"))

import matplotlib  # noqa: E402

matplotlib.use("Agg", force=True)
import matplotlib.pyplot as plt  # noqa: E402

FEE_BP = 0.06  # USD 2.50 / USD 41.67 per bp, the pre-registered rounding
USD_PER_BP = 41.67
CONTRACTS_AT_3K = 72
USD_PER_SPREAD_BP = USD_PER_BP * CONTRACTS_AT_3K
RRP_GATE_BN = 100.0
RRP_MAX_STALE_DAYS = 5
LISTING = date(2018, 5, 7)
DEV_START = date(2018, 5, 1)
DEV_END = date(2022, 11, 30)
VAL_START = date(2022, 12, 1)
VAL_END = date(2024, 11, 30)
HOLD_START = date(2024, 12, 1)
HOLD_END = date(2026, 10, 31)
SAMPLE_END = date(2024, 11, 29)
QUARTER_MONTHS = frozenset({3, 6, 9, 12})
TAX_MONTHS = (3, 4, 6, 9, 12)
EULER = 0.5772156649015329

# Declared before any window is scored. Holm uses this order.
SECONDARY: tuple[tuple[str, str], ...] = (
    ("H1_n1_all", "H1, enter at the end of m-1, every contract month"),
    ("H1_n1_quarter_end", "H1 n=1, March June September December contracts"),
    ("H1_n1_other", "H1 n=1, contracts that are not quarter-end months"),
    ("H1_n2_all", "H1, enter at the end of m-2, every contract month"),
    ("H1_n2_quarter_end", "H1 n=2, quarter-end contracts"),
    ("H1_n2_other", "H1 n=2, other contracts"),
    ("H1_n3_all", "H1, enter at the end of m-3, every contract month"),
    ("H1_n3_quarter_end", "H1 n=3, quarter-end contracts"),
    ("H1_n3_other", "H1 n=3, other contracts"),
    ("H2_k1", "H2, k>=1, no RRP gate, the primary rule"),
    ("H2_k1_rrp", "H2, k>=1, previous-day RRP below USD 100 billion"),
    ("H2_k2", "H2, k>=2, no RRP gate"),
    ("H2_k2_rrp", "H2, k>=2 and the RRP gate"),
    ("H3_x1", "H3, exit the next business day, no RRP gate, the primary rule"),
    ("H3_x1_rrp", "H3, exit the next business day, RRP gate"),
    ("H3_x3", "H3, exit three business days after the tax date, no gate"),
    ("H3_x3_rrp", "H3, exit three business days after the tax date, RRP gate"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Quote:
    """One daily settlement kept in memory. Delivered files never store ``price``."""

    price: float
    tick_bp: float
    zero_oi: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Extract viewed as of ``asof``. Dates after ``asof`` keep their keys; values are corrupt.

    ``asof`` is None on the real run. The causality check sets it to an entry date.
    """

    quotes: dict[tuple[str, date, date], Quote]
    expirations: dict[tuple[int, int], date]
    sr1_months: tuple[date, ...]
    business_days: tuple[date, ...]
    sofr: dict[date, float]
    effr: dict[date, float]
    rrp: dict[date, float]
    rrp_dates: tuple[date, ...]
    sr1_min_date: date
    asof: date | None
    n_pre_listing_rows: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One spread trade. Spreads and returns are in bp of rate. No settlement price is stored."""

    hypothesis: str
    contract_month: date
    event_month: date
    entry_date: date
    exit_date: date | None
    anchor_entry: date
    anchor_exit: date | None
    window: str
    side: int
    gross_bp: float
    tick_sr1_bp: float
    tick_zq_bp: float
    entry_spread_bp: float
    mark_spread_bp: float
    n_ahead: int | None
    k_days: int | None
    exit_lag: int | None
    rrp_prev_bn: float | None
    rrp_gap_days: int | None
    c1_entry: bool
    c1_exit: bool
    zero_oi: bool

    def cost_bp(self, tick_mult: float = 1.0) -> float:
        """One tick per leg, scaled by ``tick_mult``, plus 0.06 bp per leg."""
        return tick_mult * (self.tick_sr1_bp + self.tick_zq_bp) + 2.0 * FEE_BP

    def net_bp(self, tick_mult: float = 1.0) -> float:
        """Net bp of rate at the pre-registered cost. ``tick_mult`` 1.5 is the stress."""
        return self.gross_bp - self.cost_bp(tick_mult)


@dataclass(frozen=True, slots=True, kw_only=True)
class Exclusion:
    """A pre-registered event that was not scored."""

    hypothesis: str
    contract_month: str
    event_month: str
    window: str
    reason: str
    n_ahead: int | None = None
    exit_lag: int | None = None
    k_days: int | None = None


def as_date(value: object) -> date:
    """Coerce a parquet date to ``datetime.date``."""
    if isinstance(value, date) and not isinstance(value, pd.Timestamp):
        return value
    return pd.Timestamp(value).date()


def add_months(year: int, month: int, steps: int) -> tuple[int, int]:
    """Calendar month ``steps`` away from ``(year, month)``."""
    index = year * 12 + (month - 1) + steps
    return index // 12, index % 12 + 1


def month_key(day: date) -> date:
    """First calendar day of ``day``'s month, the contract-month key."""
    return date(day.year, day.month, 1)


def window_of_month(month: date) -> str:
    """Pre-registered window of a contract month or an entry month."""
    if DEV_START <= month <= DEV_END:
        return "development"
    if VAL_START <= month <= VAL_END:
        return "validation"
    if month >= HOLD_START:
        return "holdout"
    return "before_sample"


def window_of_event(entry_month: date, exit_day: date | None) -> str:
    """H2 and H3 window. An exit after the window's last day belongs to the next window."""
    window = window_of_month(entry_month)
    if exit_day is None:
        return window
    if window == "development" and exit_day > DEV_END:
        return "validation" if exit_day <= VAL_END else "holdout"
    if window == "validation" and exit_day > VAL_END:
        return "holdout"
    return window


def year_span(start: date, end: date) -> float:
    """Length of a window in years of 365.25 days."""
    return (end - start).days / 365.25


def _jsonable(value: object) -> object:
    """Replace non-finite floats with None and round finite floats to ten decimals."""
    result: object
    if isinstance(value, float):
        result = round(value, 10) if math.isfinite(value) else None
    elif isinstance(value, np.floating):
        result = _jsonable(float(value))
    elif isinstance(value, np.integer):
        result = int(value)
    elif isinstance(value, date):
        result = value.isoformat()
    elif isinstance(value, dict):
        result = {str(key): _jsonable(item) for key, item in value.items()}
    elif isinstance(value, list | tuple):
        result = [_jsonable(item) for item in value]
    else:
        result = value
    return result


def load_market() -> tuple[Market, dict[tuple[str, date], float]]:
    """Settlements, fixings and exchange finals. Final rows are not tradable quotes.

    Returns the market and the exchange final prices, keyed by root and expiration. Those
    prices are used only inside ``final_value_check`` and are not written out.
    """
    quotes: dict[tuple[str, date, date], Quote] = {}
    finals: dict[tuple[str, date], float] = {}
    expirations: dict[tuple[int, int], date] = {}
    sr1_exp: dict[tuple[int, int], date] = {}
    n_pre_listing = 0
    for root in ("SR1", "ZQ"):
        frame = stir1.settle(root)
        for row in frame.itertuples(index=False):
            expiration = as_date(row.expiration)
            trade_date = as_date(row.trade_date)
            key_month = (expiration.year, expiration.month)
            if root == "ZQ":
                previous = expirations.get(key_month)
                if previous is not None and previous != expiration:
                    msg = f"ZQ expiration clash {previous} vs {expiration}"
                    raise RuntimeError(msg)
                expirations[key_month] = expiration
            else:
                previous = sr1_exp.get(key_month)
                if previous is not None and previous != expiration:
                    msg = f"SR1 expiration clash {previous} vs {expiration}"
                    raise RuntimeError(msg)
                sr1_exp[key_month] = expiration
            if bool(row.is_final):
                finals[(root, expiration)] = float(row.settle_px)
                continue
            if root == "SR1" and trade_date < LISTING:
                n_pre_listing += 1
            quote = Quote(
                price=float(row.settle_px),
                tick_bp=round(float(row.tick) * 100.0, 6),
                zero_oi=pd.isna(row.open_interest) or float(row.open_interest) <= 0.0,
            )
            key = (root, expiration, trade_date)
            if key in quotes:
                msg = (
                    f"duplicate settlement {root} {expiration.isoformat()} {trade_date.isoformat()}"
                )
                raise RuntimeError(msg)
            quotes[key] = quote
    mismatches = [
        (month, sr1_exp[month], expirations[month])
        for month in sorted(sr1_exp)
        if month not in expirations or expirations[month] != sr1_exp[month]
    ]
    if mismatches:
        msg = f"SR1 and ZQ expirations differ: {mismatches[:5]}"
        raise RuntimeError(msg)
    sofr_frame = stir1.macro("sofr")
    effr_frame = stir1.macro("effr")
    rrp_frame = stir1.macro("rrp")
    sofr = {
        as_date(day): float(value)
        for day, value in zip(sofr_frame["date"], sofr_frame["value"], strict=True)
    }
    effr = {
        as_date(day): float(value)
        for day, value in zip(effr_frame["date"], effr_frame["value"], strict=True)
    }
    rrp = {
        as_date(day): float(value)
        for day, value in zip(rrp_frame["date"], rrp_frame["value"], strict=True)
    }
    missing_effr = [day for day in sofr if day not in effr]
    if missing_effr:
        msg = f"SOFR business day without an EFFR print, first {missing_effr[0].isoformat()}"
        raise RuntimeError(msg)
    business_days = tuple(sorted(sofr))
    sr1_months = tuple(sorted(date(year, month, 1) for year, month in sr1_exp))
    market = Market(
        quotes=quotes,
        expirations=expirations,
        sr1_months=sr1_months,
        business_days=business_days,
        sofr=sofr,
        effr=effr,
        rrp=rrp,
        rrp_dates=tuple(sorted(rrp)),
        sr1_min_date=LISTING,
        asof=None,
        n_pre_listing_rows=n_pre_listing,
    )
    return market, finals


def _rate(series: dict[date, float], day: date, asof: date | None) -> float:
    """Fixing for ``day``. A date after ``asof`` is the causality corruption, not a real rate."""
    if asof is not None and day > asof:
        return -100.0
    return series[day]


def _quote(market: Market, root: str, expiration: date, day: date) -> Quote | None:
    """Settlement on ``day``, or None when that session is not tradable under the listing rule."""
    if root == "SR1" and day < market.sr1_min_date:
        return None
    found = market.quotes.get((root, expiration, day))
    if found is None:
        return None
    if market.asof is not None and day > market.asof:
        return Quote(price=-100.0, tick_bp=found.tick_bp, zero_oi=found.zero_oi)
    return found


def month_average_pct(
    market: Market, series: dict[date, float], year: int, month: int
) -> float | None:
    """Calendar-day average in percent. Non-business days take the previous business day's rate.

    Business days are SOFR publication dates. A weekday after the last print is missing data.
    A weekend after the last print takes that print (the contract rule when the month ends
    on Saturday or Sunday).
    """
    n_days = calendar.monthrange(year, month)[1]
    start = date(year, month, 1)
    prior_idx = bisect.bisect_left(market.business_days, start) - 1
    last_rate = (
        _rate(series, market.business_days[prior_idx], market.asof) if prior_idx >= 0 else None
    )
    last_bd = market.business_days[-1]
    total = 0.0
    for day_n in range(1, n_days + 1):
        current = date(year, month, day_n)
        if current in market.sofr:
            if current not in series:
                return None
            last_rate = _rate(series, current, market.asof)
        elif current.weekday() < 5 and current > last_bd:
            return None
        if last_rate is None:
            return None
        total += last_rate
    return total / n_days


def final_spread_bp(market: Market, year: int, month: int) -> float | None:
    """Rebuilt S_final in bp: calendar-day average EFFR minus average SOFR, times 100."""
    effr = month_average_pct(market, market.effr, year, month)
    sofr = month_average_pct(market, market.sofr, year, month)
    if effr is None or sofr is None:
        return None
    return (effr - sofr) * 100.0


def inherited_days(market: Market, year: int, month: int) -> int | None:
    """k(month): calendar days of the next month before its first SOFR business day.

    When the next month is outside the extract and starts on a weekend, the weekend alone
    implies k >= 1 (a holiday would only raise it). A weekday start outside the extract is
    unknown, because a holiday could create inherited days, and is returned as None.
    """
    next_year, next_month = add_months(year, month, 1)
    first = next(
        (bd for bd in market.business_days if bd.year == next_year and bd.month == next_month),
        None,
    )
    if first is not None:
        return first.day - 1
    start = date(next_year, next_month, 1)
    if start <= market.business_days[-1]:
        return None
    if start.weekday() == 5:
        return 2
    if start.weekday() == 6:
        return 1
    return None


def _resolve(market: Market, anchor: date, expiration: date, *, forward: bool) -> date | None:
    """Convention C1. Entries take the latest common print within three business days back.

    Exits take the earliest common print within the next three business days. The anchor
    itself is included. A common print is a non-final SR1 and ZQ settlement of ``expiration``.
    """
    days = market.business_days
    if forward:
        start = bisect.bisect_left(days, anchor)
        order = range(start, min(start + 4, len(days)))
    else:
        start = bisect.bisect_right(days, anchor) - 1
        order = range(start, max(start - 4, -1), -1)
    for index in order:
        if index < 0 or index >= len(days):
            continue
        day = days[index]
        if _quote(market, "SR1", expiration, day) and _quote(market, "ZQ", expiration, day):
            return day
    return None


def _spread(market: Market, expiration: date, day: date) -> tuple[float, float, float, bool] | None:
    """S(day) in bp, both ticks in bp, and whether either leg has no open interest."""
    sr1 = _quote(market, "SR1", expiration, day)
    zq = _quote(market, "ZQ", expiration, day)
    if sr1 is None or zq is None:
        return None
    return (sr1.price - zq.price) * 100.0, sr1.tick_bp, zq.tick_bp, sr1.zero_oi or zq.zero_oi


def _rrp(market: Market, entry: date) -> tuple[float | None, int | None]:
    """RRP of the previous business day, in USD billion, and how many calendar days stale it is.

    The observation must be strictly before ``entry``. A print more than five calendar days
    before that business day is treated as missing. Dates after ``asof`` are corrupted.
    """
    days = market.business_days
    index = bisect.bisect_right(days, entry) - 1
    if index >= 0 and days[index] == entry:
        index -= 1
    if index < 0:
        return None, None
    previous = days[index]
    if previous >= entry:
        msg = f"RRP business day {previous.isoformat()} is not before {entry.isoformat()}"
        raise RuntimeError(msg)
    rrp_index = bisect.bisect_right(market.rrp_dates, previous) - 1
    if rrp_index < 0:
        return None, None
    observed = market.rrp_dates[rrp_index]
    if observed >= entry:
        msg = f"RRP observation {observed.isoformat()} is not before entry {entry.isoformat()}"
        raise RuntimeError(msg)
    gap = (previous - observed).days
    if gap > RRP_MAX_STALE_DAYS:
        return None, gap
    value = market.rrp[observed]
    if market.asof is not None and observed > market.asof:
        value = -1.0
    return value, gap


def _exclude(
    hypothesis: str,
    contract: date,
    event: date,
    window: str,
    reason: str,
    *,
    n_ahead: int | None = None,
    exit_lag: int | None = None,
    k_days: int | None = None,
) -> Exclusion:
    """One excluded event. Months are ISO year-month strings."""
    return Exclusion(
        hypothesis=hypothesis,
        contract_month=f"{contract.year:04d}-{contract.month:02d}",
        event_month=f"{event.year:04d}-{event.month:02d}",
        window=window,
        reason=reason,
        n_ahead=n_ahead,
        exit_lag=exit_lag,
        k_days=k_days,
    )


def build_h1(market: Market, n_ahead: int) -> tuple[list[Trade], list[Exclusion]]:
    """Long S(m) at the last trading day of month m-n, held to the rebuilt final.

    The window is the contract month. SR1 sessions before 2018-05-07 are not tradable
    (Amendment 2); ``market.sr1_min_date`` enforces that.
    """
    trades: list[Trade] = []
    excluded: list[Exclusion] = []
    for contract in market.sr1_months:
        if contract < DEV_START:
            continue
        window = window_of_month(contract)
        anchor_year, anchor_month = add_months(contract.year, contract.month, -n_ahead)
        anchor = market.expirations.get((anchor_year, anchor_month))
        expiration = market.expirations.get((contract.year, contract.month))
        if window == "holdout":
            excluded.append(
                _exclude("H1", contract, contract, window, "holdout_not_run", n_ahead=n_ahead)
            )
            continue
        if window not in {"development", "validation"}:
            continue
        if anchor is None or expiration is None:
            excluded.append(
                _exclude("H1", contract, contract, window, "no_expiration", n_ahead=n_ahead)
            )
            continue
        entry = _resolve(market, anchor, expiration, forward=False)
        if entry is None:
            reason = (
                "sr1_before_2018_05_07"
                if contract == date(2018, 5, 1)
                else "no_common_entry_settlement"
            )
            excluded.append(_exclude("H1", contract, contract, window, reason, n_ahead=n_ahead))
            continue
        mark = final_spread_bp(market, contract.year, contract.month)
        opened = _spread(market, expiration, entry)
        if mark is None or opened is None:
            excluded.append(
                _exclude(
                    "H1", contract, contract, window, "final_value_unavailable", n_ahead=n_ahead
                )
            )
            continue
        entry_spread, tick_sr1, tick_zq, zero_oi = opened
        rrp_bn, rrp_gap = _rrp(market, entry)
        trades.append(
            Trade(
                hypothesis="H1",
                contract_month=contract,
                event_month=contract,
                entry_date=entry,
                exit_date=None,
                anchor_entry=anchor,
                anchor_exit=None,
                window=window,
                side=1,
                gross_bp=mark - entry_spread,
                tick_sr1_bp=tick_sr1,
                tick_zq_bp=tick_zq,
                entry_spread_bp=entry_spread,
                mark_spread_bp=mark,
                n_ahead=n_ahead,
                k_days=None,
                exit_lag=None,
                rrp_prev_bn=rrp_bn,
                rrp_gap_days=rrp_gap,
                c1_entry=entry != anchor,
                c1_exit=False,
                zero_oi=zero_oi,
            )
        )
    known = set(market.sr1_months)
    year, month = 2018, 5
    while date(year, month, 1) <= date(HOLD_END.year, HOLD_END.month, 1):
        contract = date(year, month, 1)
        if contract not in known:
            excluded.append(
                _exclude(
                    "H1",
                    contract,
                    contract,
                    window_of_month(contract),
                    "contract_not_in_extract",
                    n_ahead=n_ahead,
                )
            )
        year, month = add_months(year, month, 1)
    return trades, excluded


def _second_business_day(market: Market, year: int, month: int) -> date | None:
    """Second SOFR business day of a month, or None when that month is not in the extract."""
    found = [bd for bd in market.business_days if bd.year == year and bd.month == month]
    if len(found) < 2:
        return None
    return found[1]


def _h2_entry_anchor(market: Market, event: date) -> tuple[date | None, str | None]:
    """Five SOFR business days before month m's last business day, or why it is missing."""
    month_bds = [
        bd for bd in market.business_days if bd.year == event.year and bd.month == event.month
    ]
    if not month_bds:
        return None, "no_business_day"
    last_index = bisect.bisect_left(market.business_days, month_bds[-1])
    if last_index < 5:
        return None, "entry_calendar_unavailable"
    return market.business_days[last_index - 5], None


def _h2_from_quotes(
    market: Market,
    *,
    contract: date,
    event: date,
    k_days: int,
    expiration: date,
    entry_anchor: date,
    exit_anchor: date,
) -> Trade | Exclusion:
    """Price one H2 event once both anchors and the expiration are known."""
    entry = _resolve(market, entry_anchor, expiration, forward=False)
    exit_day = _resolve(market, exit_anchor, expiration, forward=True)
    entry_month = month_key(entry) if entry is not None else month_key(entry_anchor)
    window = window_of_event(entry_month, exit_day or exit_anchor)
    if window == "holdout":
        return _exclude("H2", contract, event, window, "holdout_not_run", k_days=k_days)
    if window == "before_sample":
        return _exclude("H2", contract, event, window, "before_window", k_days=k_days)
    if entry is None:
        return _exclude("H2", contract, event, window, "no_common_entry_settlement", k_days=k_days)
    if exit_day is None:
        return _exclude("H2", contract, event, window, "no_common_exit_settlement", k_days=k_days)
    opened = _spread(market, expiration, entry)
    closed = _spread(market, expiration, exit_day)
    if opened is None or closed is None:
        return _exclude("H2", contract, event, window, "no_common_entry_settlement", k_days=k_days)
    entry_spread, tick_sr1, tick_zq, zero_oi = opened
    rrp_bn, rrp_gap = _rrp(market, entry)
    return Trade(
        hypothesis="H2",
        contract_month=contract,
        event_month=event,
        entry_date=entry,
        exit_date=exit_day,
        anchor_entry=entry_anchor,
        anchor_exit=exit_anchor,
        window=window,
        side=-1,
        gross_bp=entry_spread - closed[0],
        tick_sr1_bp=tick_sr1,
        tick_zq_bp=tick_zq,
        entry_spread_bp=entry_spread,
        mark_spread_bp=closed[0],
        n_ahead=None,
        k_days=k_days,
        exit_lag=None,
        rrp_prev_bn=rrp_bn,
        rrp_gap_days=rrp_gap,
        c1_entry=entry != entry_anchor,
        c1_exit=exit_day != exit_anchor,
        zero_oi=zero_oi,
    )


def build_h2(market: Market) -> tuple[list[Trade], list[Exclusion]]:
    """Short S(m+1) when k(m) >= 1. Entry is five business days before m's last business day.

    Exit is the second business day of month m+1. The window follows the entry month, then
    moves forward when the exit falls after the window's last day.
    """
    trades: list[Trade] = []
    excluded: list[Exclusion] = []
    year, month = 2018, 5
    # Through October 2026 so a weekend-fixed holdout k is listed. A weekday start
    # outside the extract stays None: a holiday could create inherited days, and
    # inventing that holiday would invent an event.
    while date(year, month, 1) <= date(HOLD_END.year, HOLD_END.month, 1):
        event = date(year, month, 1)
        k_days = inherited_days(market, year, month)
        next_year, next_month = add_months(year, month, 1)
        contract = date(next_year, next_month, 1)
        year, month = next_year, next_month
        if k_days is None or k_days < 1:
            continue
        provisional = window_of_month(event)
        exit_anchor = _second_business_day(market, contract.year, contract.month)
        if exit_anchor is None:
            reason = "holdout_not_run" if contract > VAL_END else "exit_calendar_unavailable"
            excluded.append(
                _exclude(
                    "H2",
                    contract,
                    event,
                    "holdout" if contract > VAL_END else provisional,
                    reason,
                    k_days=k_days,
                )
            )
            continue
        entry_anchor, anchor_reason = _h2_entry_anchor(market, event)
        if anchor_reason is not None or entry_anchor is None:
            excluded.append(
                _exclude(
                    "H2",
                    contract,
                    event,
                    provisional,
                    anchor_reason or "no_business_day",
                    k_days=k_days,
                )
            )
            continue
        expiration = market.expirations.get((contract.year, contract.month))
        if expiration is None:
            excluded.append(
                _exclude("H2", contract, event, provisional, "no_expiration", k_days=k_days)
            )
            continue
        outcome = _h2_from_quotes(
            market,
            contract=contract,
            event=event,
            k_days=k_days,
            expiration=expiration,
            entry_anchor=entry_anchor,
            exit_anchor=exit_anchor,
        )
        if isinstance(outcome, Exclusion):
            excluded.append(outcome)
        else:
            trades.append(outcome)
    return trades, excluded


def _tax_anchors(market: Market, year: int, month: int) -> tuple[date, date | None]:
    """Nominal 15th and the business day it moves to when the 15th is not a business day.

    A next print more than four calendar days later is not a holiday. SOFR begins on
    2018-04-03, so 15 March 2018 is outside the calendar rather than "moved" to 3 April.
    """
    nominal = date(year, month, 15)
    if nominal in market.sofr:
        return nominal, nominal
    index = bisect.bisect_left(market.business_days, nominal)
    if index >= len(market.business_days):
        return nominal, None
    moved = market.business_days[index]
    if (moved - nominal).days > 4:
        return nominal, None
    return nominal, moved


def build_h3(market: Market, exit_lag: int) -> tuple[list[Trade], list[Exclusion]]:
    """Short S(m) five business days before a tax date. ``exit_lag`` is 1 or 3 business days.

    Tax dates are 15 March, April, June, September and December, moved to the next business
    day when the 15th is not one. Holdout nominal dates through September 2026 are listed
    and not priced.
    """
    trades: list[Trade] = []
    excluded: list[Exclusion] = []
    nominals = [date(year, month, 15) for year in range(2018, 2027) for month in TAX_MONTHS]
    nominals = [day for day in nominals if date(2018, 3, 15) <= day <= date(2026, 9, 15)]
    for nominal in nominals:
        contract = month_key(nominal)
        if nominal > SAMPLE_END:
            excluded.append(
                _exclude("H3", contract, contract, "holdout", "holdout_not_run", exit_lag=exit_lag)
            )
            continue
        _nominal, adjusted = _tax_anchors(market, nominal.year, nominal.month)
        if adjusted is None:
            excluded.append(
                _exclude(
                    "H3",
                    contract,
                    contract,
                    window_of_month(contract),
                    "tax_date_not_in_extract",
                    exit_lag=exit_lag,
                )
            )
            continue
        index = bisect.bisect_left(market.business_days, adjusted)
        if index < 5 or index + exit_lag >= len(market.business_days):
            excluded.append(
                _exclude(
                    "H3",
                    contract,
                    contract,
                    window_of_month(contract),
                    "exit_calendar_unavailable",
                    exit_lag=exit_lag,
                )
            )
            continue
        entry_anchor = market.business_days[index - 5]
        exit_anchor = market.business_days[index + exit_lag]
        expiration = market.expirations.get((contract.year, contract.month))
        if expiration is None:
            excluded.append(
                _exclude(
                    "H3",
                    contract,
                    contract,
                    window_of_month(contract),
                    "no_expiration",
                    exit_lag=exit_lag,
                )
            )
            continue
        entry = _resolve(market, entry_anchor, expiration, forward=False)
        exit_day = _resolve(market, exit_anchor, expiration, forward=True)
        entry_month = month_key(entry) if entry is not None else month_key(entry_anchor)
        window = window_of_event(entry_month, exit_day or exit_anchor)
        if window in {"holdout", "before_sample"}:
            reason = "holdout_not_run" if window == "holdout" else "before_window"
            excluded.append(
                _exclude("H3", contract, entry_month, window, reason, exit_lag=exit_lag)
            )
            continue
        if entry is None:
            excluded.append(
                _exclude(
                    "H3",
                    contract,
                    entry_month,
                    window,
                    "no_common_entry_settlement",
                    exit_lag=exit_lag,
                )
            )
            continue
        if exit_day is None:
            excluded.append(
                _exclude(
                    "H3",
                    contract,
                    entry_month,
                    window,
                    "no_common_exit_settlement",
                    exit_lag=exit_lag,
                )
            )
            continue
        opened = _spread(market, expiration, entry)
        closed = _spread(market, expiration, exit_day)
        if opened is None or closed is None:
            excluded.append(
                _exclude(
                    "H3",
                    contract,
                    entry_month,
                    window,
                    "no_common_entry_settlement",
                    exit_lag=exit_lag,
                )
            )
            continue
        entry_spread, tick_sr1, tick_zq, zero_oi = opened
        rrp_bn, rrp_gap = _rrp(market, entry)
        trades.append(
            Trade(
                hypothesis="H3",
                contract_month=contract,
                event_month=entry_month,
                entry_date=entry,
                exit_date=exit_day,
                anchor_entry=entry_anchor,
                anchor_exit=exit_anchor,
                window=window,
                side=-1,
                gross_bp=entry_spread - closed[0],
                tick_sr1_bp=tick_sr1,
                tick_zq_bp=tick_zq,
                entry_spread_bp=entry_spread,
                mark_spread_bp=closed[0],
                n_ahead=None,
                k_days=None,
                exit_lag=exit_lag,
                rrp_prev_bn=rrp_bn,
                rrp_gap_days=rrp_gap,
                c1_entry=entry != entry_anchor,
                c1_exit=exit_day != exit_anchor,
                zero_oi=zero_oi,
            )
        )
    return trades, excluded


def nw_lag(n_obs: int) -> int:
    """Lag max(floor(4 (T/100)^(2/9)), 1), capped at T-1. Zero when T < 2."""
    if n_obs < 2:
        return 0
    automatic = math.floor(4.0 * (n_obs / 100.0) ** (2.0 / 9.0))
    return min(n_obs - 1, max(automatic, 1))


def nw_mean_t(values: np.ndarray) -> tuple[float, int]:
    """Newey-West t of the mean, Bartlett weights, and the lag used.

    The variance uses the classical divisor T. A non-positive kernel estimate returns a
    non-finite t so the kill criterion fails closed.
    """
    clean = np.asarray(values, dtype=np.float64)
    n_obs = int(clean.size)
    lag = nw_lag(n_obs)
    if n_obs < 2 or float(np.std(clean, ddof=1)) == 0.0:
        return math.nan, lag
    mean = float(clean.mean())
    error = clean - mean
    scale = float(error @ error) / n_obs
    for lag_k in range(1, lag + 1):
        weight = 1.0 - lag_k / (lag + 1.0)
        scale += 2.0 * weight * float(error[lag_k:] @ error[:-lag_k]) / n_obs
    if scale <= 0.0:
        return math.nan, lag
    return mean / math.sqrt(scale / n_obs), lag


def iid_t(values: np.ndarray) -> float:
    """Studentised mean with the usual iid standard error. Reported beside the Newey-West t."""
    n_obs = int(values.size)
    if n_obs < 2:
        return math.nan
    scale = float(np.std(values, ddof=1))
    if scale == 0.0 or not math.isfinite(scale):
        return math.nan
    return float(values.mean() / (scale / math.sqrt(n_obs)))


def one_sided_positive_p(t_stat: float) -> float:
    """Normal one-sided p for a rule whose sign is fixed to a positive mean."""
    if not math.isfinite(t_stat):
        return 1.0
    return float(stats.norm.sf(t_stat))


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    n_tests = len(p_values)
    order = sorted(range(n_tests), key=lambda i: p_values[i] if math.isfinite(p_values[i]) else 1.0)
    adjusted = [1.0] * n_tests
    running = 0.0
    for rank, index in enumerate(order):
        raw = p_values[index]
        raw = 1.0 if not math.isfinite(raw) else raw
        running = max(running, min(1.0, (n_tests - rank) * raw))
        adjusted[index] = running
    return adjusted


def per_trade_sharpe(values: np.ndarray) -> float:
    """Mean divided by the sample standard deviation. Not annualised. Needs three trades."""
    if int(values.size) < 3:
        return math.nan
    scale = float(np.std(values, ddof=1))
    if scale == 0.0 or not math.isfinite(scale):
        return math.nan
    return float(values.mean() / scale)


def sample_skew(values: np.ndarray) -> float:
    """Adjusted Fisher-Pearson skewness. Undefined below three trades."""
    if int(values.size) < 3:
        return math.nan
    return float(stats.skew(values, bias=False))


def _loo_t_range(values: np.ndarray) -> tuple[float, float]:
    """Minimum and maximum Newey-West t across leave-one-out samples."""
    found = []
    for index in range(int(values.size)):
        held = np.concatenate((values[:index], values[index + 1 :]))
        t_stat, _lag = nw_mean_t(held)
        if math.isfinite(t_stat):
            found.append(t_stat)
    if not found:
        return math.nan, math.nan
    return min(found), max(found)


def _extreme(trades: list[Trade], tick_mult: float, *, best: bool) -> Trade | None:
    """The best or worst trade by net bp. Ties keep the earliest contract month."""
    if not trades:
        return None
    ordered = sorted(trades, key=lambda trade: (trade.contract_month, trade.entry_date))
    nets = [trade.net_bp(tick_mult) for trade in ordered]
    index = int(np.argmax(nets) if best else np.argmin(nets))
    return ordered[index]


def _mean_without(values: np.ndarray, index: int) -> float:
    """Mean of ``values`` with one index removed. NaN when nothing remains."""
    if int(values.size) < 2:
        return math.nan
    held = np.concatenate((values[:index], values[index + 1 :]))
    return float(held.mean())


def summarise(trades: list[Trade], tick_mult: float, window_years: float) -> dict[str, object]:
    """Per-trade statistics for one window. Empty samples fail closed with n_trades 0."""
    ordered = sorted(
        trades, key=lambda trade: (trade.contract_month, trade.entry_date, trade.hypothesis)
    )
    nets = np.array([trade.net_bp(tick_mult) for trade in ordered], dtype=np.float64)
    gross = np.array([trade.gross_bp for trade in ordered], dtype=np.float64)
    costs = np.array([trade.cost_bp(tick_mult) for trade in ordered], dtype=np.float64)
    n_obs = int(nets.size)
    if n_obs == 0:
        return {"n_trades": 0, "tick_mult": tick_mult}
    t_stat, lag = nw_mean_t(nets)
    loo_min, loo_max = _loo_t_range(nets)
    best_i = int(np.argmax(nets))
    worst_i = int(np.argmin(nets))
    per_year = n_obs / window_years if window_years > 0 else math.nan
    sharpe = per_trade_sharpe(nets)
    both = np.concatenate((nets[: min(best_i, worst_i)], nets[min(best_i, worst_i) + 1 :]))
    if best_i != worst_i and both.size:
        drop_other = max(best_i, worst_i) - 1
        both = np.concatenate((both[:drop_other], both[drop_other + 1 :]))
    mean_ex_both = float(both.mean()) if both.size else math.nan

    def _trade_blob(trade: Trade) -> dict[str, object]:
        return {
            "contract_month": f"{trade.contract_month.year:04d}-{trade.contract_month.month:02d}",
            "event_month": f"{trade.event_month.year:04d}-{trade.event_month.month:02d}",
            "entry_date": trade.entry_date.isoformat(),
            "net_bp": trade.net_bp(tick_mult),
            "gross_bp": trade.gross_bp,
        }

    return {
        "n_trades": n_obs,
        "tick_mult": tick_mult,
        "mean_net_bp": float(nets.mean()),
        "mean_gross_bp": float(gross.mean()),
        "mean_cost_bp": float(costs.mean()),
        "median_net_bp": float(np.median(nets)),
        "nw_t": t_stat,
        "nw_lag": lag,
        "iid_t": iid_t(nets),
        "hit_rate": float(np.mean(nets > 0.0)),
        "skew": sample_skew(nets),
        "sd_net_bp": float(np.std(nets, ddof=1)) if n_obs > 1 else math.nan,
        "sharpe_per_trade": sharpe,
        "sharpe_annual": sharpe * math.sqrt(per_year)
        if math.isfinite(sharpe) and per_year > 0
        else math.nan,
        "annualised_mean_bp": float(nets.mean()) * per_year,
        "trades_per_year": per_year,
        "usd_per_trade": float(nets.mean()) * USD_PER_SPREAD_BP,
        "worst_trade": _trade_blob(ordered[worst_i]),
        "best_trade": _trade_blob(ordered[best_i]),
        "mean_net_ex_worst_bp": _mean_without(nets, worst_i),
        "mean_net_ex_best_bp": _mean_without(nets, best_i),
        "mean_net_ex_best_and_worst_bp": mean_ex_both,
        "loo_t_min": loo_min,
        "loo_t_max": loo_max,
    }


def by_year(trades: list[Trade], tick_mult: float = 1.0) -> list[dict[str, object]]:
    """One row per calendar year of the contract month.

    H2's contract is month m+1, so a December entry that trades January is counted in the
    next year. H3's contract month is the month of the tax date.
    """
    years = sorted({trade.contract_month.year for trade in trades})
    rows: list[dict[str, object]] = []
    for year in years:
        chosen = [trade for trade in trades if trade.contract_month.year == year]
        nets = np.array([trade.net_bp(tick_mult) for trade in chosen], dtype=np.float64)
        t_stat, lag = nw_mean_t(nets)
        rows.append(
            {
                "year": year,
                "n_trades": int(nets.size),
                "mean_net_bp": float(nets.mean()),
                "mean_gross_bp": float(np.mean([trade.gross_bp for trade in chosen])),
                "hit_rate": float(np.mean(nets > 0.0)),
                "nw_t": t_stat,
                "nw_lag": lag,
            }
        )
    return rows


def _dsr_prob(sr: float, hurdle: float, n_obs: int, skew: float, kurt: float) -> float:
    """Bailey and Lopez de Prado probability that the Sharpe exceeds the selection hurdle."""
    inside = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr**2
    if inside <= 0.0 or n_obs < 4 or not math.isfinite(sr) or not math.isfinite(hurdle):
        return math.nan
    z_stat = (sr - hurdle) * math.sqrt(n_obs - 1) / math.sqrt(inside)
    return float(stats.norm.cdf(z_stat))


def deflated_sharpe(trials: list[tuple[str, float, np.ndarray]]) -> dict[str, object]:
    """DSR of the best development Sharpe, using the cross-section of the 17 trial Sharpes.

    The 17 cells share trades, so this variance understates how correlated the trials are.
    The probability is not a substitute for the pre-registered kill criteria.
    """
    usable = [
        (name, sr, nets) for name, sr, nets in trials if math.isfinite(sr) and int(nets.size) >= 4
    ]
    if len(usable) < 2:
        return {"n_trials": len(usable), "dsr": math.nan}
    sharpes = np.array([sr for _name, sr, _nets in usable], dtype=np.float64)
    best_i = int(np.argmax(sharpes))
    best_name, best_sr, best_nets = usable[best_i]
    variance = float(np.var(sharpes, ddof=1))
    n_trials = int(sharpes.size)
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    weight = (1.0 - EULER) * z1 + EULER * z2
    sr0 = math.sqrt(max(variance, 0.0)) * weight
    n_obs = int(best_nets.size)
    skew = float(stats.skew(best_nets, bias=False))
    kurt = float(stats.kurtosis(best_nets, fisher=False, bias=False))
    named = {name: (sr, nets) for name, sr, nets in usable}

    def _one(cell: str) -> float:
        if cell not in named:
            return math.nan
        sr, nets = named[cell]
        return _dsr_prob(
            sr,
            sr0,
            int(nets.size),
            float(stats.skew(nets, bias=False)),
            float(stats.kurtosis(nets, fisher=False, bias=False)),
        )

    return {
        "best_variant": best_name,
        "best_sr_per_trade": best_sr,
        "sr0_cross_section": sr0,
        "dsr_best": _dsr_prob(best_sr, sr0, n_obs, skew, kurt),
        "variance_of_trial_sharpes": variance,
        "n_trials_with_sharpe": n_trials,
        "n_obs_best": n_obs,
        "skew_best": skew,
        "kurtosis_pearson_best": kurt,
        "primary_h1_dsr": _one("H1_n1_all"),
        "primary_h2_dsr": _one("H2_k1"),
        "primary_h3_dsr": _one("H3_x1"),
        "note": (
            "Per-trade Sharpe, T = number of development trades. Cells share trades, "
            "so the trial variance is not an independent-trial variance."
        ),
    }


def final_value_check(market: Market, finals: dict[tuple[str, date], float]) -> dict[str, object]:
    """Rebuilt rate versus the exchange final, in bp. Differences above 0.5 bp are listed.

    Amendment 1: the rebuilt fixing is the study's final value. The exchange print is a check.
    More than two contracts above 0.5 bp stops the study before returns are scored.
    """
    compared: list[dict[str, object]] = []
    breaches: list[dict[str, object]] = []
    outside = 0
    for (root, expiration), price in sorted(finals.items()):
        if expiration < DEV_START or expiration > VAL_END:
            outside += 1
            continue
        series = market.sofr if root == "SR1" else market.effr
        average = month_average_pct(market, series, expiration.year, expiration.month)
        if average is None:
            breaches.append(
                {
                    "root": root,
                    "contract_month": f"{expiration.year:04d}-{expiration.month:02d}",
                    "reason": "no_rebuild",
                }
            )
            continue
        diff_bp = (average - (100.0 - price)) * 100.0
        row = {
            "root": root,
            "contract_month": f"{expiration.year:04d}-{expiration.month:02d}",
            "diff_bp": diff_bp,
        }
        compared.append(row)
        if abs(diff_bp) > 0.5:
            breaches.append(row)
    spread_breaches: list[dict[str, object]] = []
    by_month: dict[str, dict[str, float]] = {}
    for row in compared:
        by_month.setdefault(str(row["contract_month"]), {})[str(row["root"])] = float(
            row["diff_bp"]
        )
    for contract_month, legs in sorted(by_month.items()):
        if "SR1" in legs and "ZQ" in legs:
            spread_diff = legs["ZQ"] - legs["SR1"]
            if abs(spread_diff) > 0.5:
                spread_breaches.append(
                    {"contract_month": contract_month, "spread_diff_bp": spread_diff}
                )
    abs_diffs = [abs(float(row["diff_bp"])) for row in compared]
    return {
        "rule": (
            "Rebuilt FRED averages are the final values. The exchange final is a check. "
            "A contract more than 0.5 bp away is listed; more than two stops the study."
        ),
        "n_exchange_finals": {
            "SR1": sum(root == "SR1" for root, _exp in finals),
            "ZQ": sum(root == "ZQ" for root, _exp in finals),
        },
        "n_outside_study_window": outside,
        "n_compared": len(compared),
        "max_abs_diff_bp": max(abs_diffs) if abs_diffs else math.nan,
        "n_diff_gt_0_5bp": len(breaches),
        "differences_gt_0_5bp": breaches,
        "n_spread_diff_gt_0_5bp": len(spread_breaches),
        "spread_differences_gt_0_5bp": spread_breaches,
        "stopped_for_review": len(breaches) > 2 or len(spread_breaches) > 2,
    }


def _as_mapping(value: object, label: str) -> dict[str, object]:
    """Narrow a JSON object. Raises when the study built the wrong shape."""
    if not isinstance(value, dict):
        msg = f"{label} is not a mapping"
        raise TypeError(msg)
    return value


def _as_float(value: object, label: str) -> float:
    """Narrow a statistic to float. Booleans are rejected."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        msg = f"{label} is not a number"
        raise TypeError(msg)
    return float(value)


def _mean_net(block: dict[str, object], key: str) -> float:
    """Mean net bp inside a window block's decision or stress row."""
    row = _as_mapping(block[key], key)
    return _as_float(row["mean_net_bp"], f"{key}.mean_net_bp")


def _verdict_of(payload: dict[str, object], hypothesis: str) -> str:
    """Kill-criterion verdict of one hypothesis."""
    block = _as_mapping(payload[hypothesis], hypothesis)
    kill = _as_mapping(block["kill_criteria"], "kill_criteria")
    verdict = kill["verdict"]
    if not isinstance(verdict, str):
        msg = f"{hypothesis} verdict is not text"
        raise TypeError(msg)
    return verdict


def _month_text(day: date) -> str:
    """``YYYY-MM`` for a contract or event month."""
    return f"{day.year:04d}-{day.month:02d}"


def _c1_shifts(market: Market, trades: list[Trade]) -> list[dict[str, object]]:
    """Sessions where convention C1 moved an entry or an exit. No prices.

    ``sr1_on_anchor`` and ``zq_on_anchor`` say which leg had a non-final settlement of that
    contract on the anchor date, under the same listing rule as the trade.
    """
    notes: list[dict[str, object]] = []
    for trade in trades:
        expiration = market.expirations.get((trade.contract_month.year, trade.contract_month.month))
        if expiration is None:
            continue
        pairs = (
            ("entry", trade.anchor_entry, trade.entry_date, trade.c1_entry),
            ("exit", trade.anchor_exit, trade.exit_date, trade.c1_exit),
        )
        for kind, anchor, used, shifted in pairs:
            if not shifted or anchor is None or used is None:
                continue
            notes.append(
                {
                    "hypothesis": trade.hypothesis,
                    "contract_month": _month_text(trade.contract_month),
                    "n_ahead": trade.n_ahead,
                    "exit_lag": trade.exit_lag,
                    "window": trade.window,
                    "kind": kind,
                    "anchor": anchor.isoformat(),
                    "used": used.isoformat(),
                    "sr1_on_anchor": _quote(market, "SR1", expiration, anchor) is not None,
                    "zq_on_anchor": _quote(market, "ZQ", expiration, anchor) is not None,
                }
            )
    return notes


def _gate(trade: Trade) -> bool:
    """True when the previous business day's RRP is strictly below USD 100 billion."""
    return trade.rrp_prev_bn is not None and trade.rrp_prev_bn < RRP_GATE_BN


def _subset(trades: list[Trade], kind: str) -> list[Trade]:
    """Quarter-end contracts, the other months, or every trade."""
    if kind == "all":
        return list(trades)
    if kind == "quarter_end":
        return [trade for trade in trades if trade.contract_month.month in QUARTER_MONTHS]
    return [trade for trade in trades if trade.contract_month.month not in QUARTER_MONTHS]


def secondary_cells(
    h1: dict[int, list[Trade]],
    h2: list[Trade],
    h3: dict[int, list[Trade]],
) -> list[dict[str, object]]:
    """The 17 development cells. Validation is not consulted here."""
    dev_years = year_span(DEV_START, DEV_END)
    specs: list[tuple[str, list[Trade]]] = []
    for n_ahead in (1, 2, 3):
        pool = [trade for trade in h1[n_ahead] if trade.window == "development"]
        for kind in ("all", "quarter_end", "other"):
            name = f"H1_n{n_ahead}_{kind}"
            specs.append((name, _subset(pool, kind)))
    h2_dev = [trade for trade in h2 if trade.window == "development"]
    for k_min, gate in ((1, False), (1, True), (2, False), (2, True)):
        chosen = [trade for trade in h2_dev if trade.k_days is not None and trade.k_days >= k_min]
        name = f"H2_k{k_min}" + ("_rrp" if gate else "")
        if gate:
            chosen = [trade for trade in chosen if _gate(trade)]
        specs.append((name, chosen))
    for exit_lag, gate in ((1, False), (1, True), (3, False), (3, True)):
        chosen = [trade for trade in h3[exit_lag] if trade.window == "development"]
        name = f"H3_x{exit_lag}" + ("_rrp" if gate else "")
        if gate:
            chosen = [trade for trade in chosen if _gate(trade)]
        specs.append((name, chosen))
    if [name for name, _rows in specs] != [name for name, _text in SECONDARY]:
        msg = "secondary cell order does not match the declared family"
        raise RuntimeError(msg)
    descriptions = dict(SECONDARY)
    rows: list[dict[str, object]] = []
    p_values: list[float] = []
    for name, chosen in specs:
        stats_row = summarise(chosen, 1.0, dev_years)
        t_stat = float(stats_row["nw_t"]) if "nw_t" in stats_row else math.nan
        p_value = one_sided_positive_p(t_stat)
        p_values.append(p_value)
        rows.append(
            {
                "name": name,
                "definition": descriptions[name],
                "cell": "strategy",
                "p_side": "one_sided_positive",
                "p_value": p_value,
                "counted_in_holm": True,
                **stats_row,
            }
        )
    for row, holm_p in zip(rows, holm_adjust(p_values), strict=True):
        row["holm_p"] = holm_p
    return rows


def _kill(
    development: dict[str, object],
    validation: dict[str, object],
    stress_mean: float,
    *,
    blocked: bool,
    block_reason: str | None,
) -> dict[str, object]:
    """Book E gates from the pre-registration. Holdout is not in the extract and is not run."""
    dev_mean = float(development["mean_net_bp"]) if "mean_net_bp" in development else math.nan
    dev_t = float(development["nw_t"]) if "nw_t" in development else math.nan
    val_mean = float(validation["mean_net_bp"]) if "mean_net_bp" in validation else math.nan
    dev_pass = math.isfinite(dev_mean) and dev_mean > 0.0 and math.isfinite(dev_t) and dev_t >= 1.0
    val_pass = math.isfinite(val_mean) and val_mean > 0.0
    stress_pass = math.isfinite(stress_mean) and stress_mean > 0.0
    reasons: list[str] = []
    if not dev_pass:
        reasons.append("development_mean_le_0_or_nw_t_lt_1")
    if not val_pass:
        reasons.append("validation_mean_le_0")
    if not stress_pass:
        reasons.append("development_stress_mean_le_0")
    if blocked:
        reasons.append(block_reason or "h1_cannot_validate")
    verdict = "reject" if reasons else "eligible_for_holdout"
    return {
        "development_mean_net_bp": dev_mean,
        "development_nw_t": dev_t,
        "development_pass": dev_pass,
        "validation_mean_net_bp": val_mean,
        "validation_pass": val_pass,
        "stress_development_mean_net_bp": stress_mean,
        "stress_pass": stress_pass,
        "holdout": "not_run",
        "h1_validation_blocked": blocked,
        "verdict": verdict,
        "reasons": reasons,
    }


def _trade_row(trade: Trade) -> dict[str, object]:
    """Public per-trade record. Derived spreads only."""
    return {
        "hypothesis": trade.hypothesis,
        "contract_month": f"{trade.contract_month.year:04d}-{trade.contract_month.month:02d}",
        "event_month": f"{trade.event_month.year:04d}-{trade.event_month.month:02d}",
        "entry_date": trade.entry_date.isoformat(),
        "exit_date": None if trade.exit_date is None else trade.exit_date.isoformat(),
        "window": trade.window,
        "side": trade.side,
        "n_ahead": trade.n_ahead,
        "k_days": trade.k_days,
        "exit_lag": trade.exit_lag,
        "gross_bp": trade.gross_bp,
        "cost_bp": trade.cost_bp(),
        "net_bp": trade.net_bp(),
        "stress_net_bp": trade.net_bp(1.5),
        "entry_spread_bp": trade.entry_spread_bp,
        "mark_spread_bp": trade.mark_spread_bp,
        "tick_sr1_bp": trade.tick_sr1_bp,
        "tick_zq_bp": trade.tick_zq_bp,
        "rrp_prev_bn": trade.rrp_prev_bn,
        "rrp_gap_days": trade.rrp_gap_days,
        "c1_entry": trade.c1_entry,
        "c1_exit": trade.c1_exit,
        "zero_oi": trade.zero_oi,
    }


def _exclusion_row(row: Exclusion) -> dict[str, object]:
    """Public exclusion record."""
    return {
        "hypothesis": row.hypothesis,
        "contract_month": row.contract_month,
        "event_month": row.event_month,
        "window": row.window,
        "reason": row.reason,
        "n_ahead": row.n_ahead,
        "exit_lag": row.exit_lag,
        "k_days": row.k_days,
    }


def _window_block(trades: list[Trade], start: date, end: date) -> dict[str, object]:
    """Headline, stress, and by-year block for one window."""
    span = year_span(start, end)
    base = summarise(trades, 1.0, span)
    stress = summarise(trades, 1.5, span)
    return {"decision": base, "stress": stress, "by_year": by_year(trades)}


def _era_stats(trades: list[Trade], start: date, end: date, years: set[int]) -> dict[str, object]:
    """Development slice. The year span is the slice's own calendar, not the full window."""
    chosen = [trade for trade in trades if trade.contract_month.year in years]
    return summarise(chosen, 1.0, year_span(start, end))


def _signature(trades: list[Trade]) -> tuple[tuple[object, ...], ...]:
    """Entry identity and entry spread. The mark after entry is intentionally absent."""
    rows = [
        (
            trade.hypothesis,
            trade.contract_month,
            trade.entry_date,
            trade.side,
            trade.window,
            round(trade.entry_spread_bp, 8),
            None if trade.rrp_prev_bn is None else round(trade.rrp_prev_bn, 6),
            trade.exit_lag,
            trade.n_ahead,
        )
        for trade in trades
    ]
    return tuple(sorted(rows))


def _info_date(trade: Trade) -> date:
    """Last date the trade's gross return may use.

    H2 and H3 mark to the exit settlement. H1 marks to the rebuilt final, whose fixings
    are the calendar days of the contract month.
    """
    if trade.exit_date is not None:
        return trade.exit_date
    last = calendar.monthrange(trade.contract_month.year, trade.contract_month.month)[1]
    return date(trade.contract_month.year, trade.contract_month.month, last)


def _pnl_signature(trades: list[Trade], asof: date) -> tuple[tuple[object, ...], ...]:
    """Gross return of every trade whose entry and information date are on or before ``asof``."""
    rows = [
        (
            trade.hypothesis,
            trade.contract_month,
            trade.n_ahead,
            trade.exit_lag,
            trade.entry_date,
            trade.exit_date,
            round(trade.gross_bp, 8),
            round(trade.mark_spread_bp, 8),
        )
        for trade in trades
        if trade.entry_date <= asof and _info_date(trade) <= asof
    ]
    return tuple(sorted(rows))


def _rebuild(market: Market) -> list[Trade]:
    """H1 at three horizons, H2, and both H3 exits. Exclusions are not part of the check."""
    rebuilt = [trade for n_ahead in (1, 2, 3) for trade in build_h1(market, n_ahead)[0]]
    rebuilt.extend(build_h2(market)[0])
    rebuilt.extend(trade for lag in (1, 3) for trade in build_h3(market, lag)[0])
    return rebuilt


def causality_self_check(
    market: Market,
    h1: dict[int, list[Trade]],
    h2: list[Trade],
    h3: dict[int, list[Trade]],
) -> dict[str, object]:
    """Corrupt settlements and fixings after each decision date. Two claims are checked.

    After an entry date, every earlier entry, side and entry spread is unchanged. After a
    trade's information date (the exit, or the end of the contract month for H1), that
    trade's gross return is unchanged. A trade that is not yet knowable may change.
    """
    baseline = [trade for n_ahead in (1, 2, 3) for trade in h1[n_ahead]]
    baseline.extend(h2)
    baseline.extend(trade for lag in (1, 3) for trade in h3[lag])
    scored = [trade for trade in baseline if trade.window in {"development", "validation"}]
    entries = sorted({trade.entry_date for trade in scored})
    info_dates = sorted({_info_date(trade) for trade in scored})
    base_sig = _signature(baseline)
    base_pnl = {asof: _pnl_signature(baseline, asof) for asof in info_dates}
    for asof in sorted(set(entries) | set(info_dates)):
        alt = _rebuild(replace(market, asof=asof))
        alt_sig = _signature(alt)
        kept = {row for row in base_sig if row[2] <= asof}
        found = {row for row in alt_sig if row[2] <= asof}
        if kept != found:
            msg = (
                f"lookahead at {asof.isoformat()}: "
                "entries or positions changed after corrupting later data"
            )
            raise RuntimeError(msg)
        if asof in base_pnl and _pnl_signature(alt, asof) != base_pnl[asof]:
            msg = (
                f"lookahead at {asof.isoformat()}: "
                "a gross return changed after its information date"
            )
            raise RuntimeError(msg)
    return {
        "passed": True,
        "n_entries_tested": len(entries),
        "n_information_dates_tested": len(info_dates),
        "pnl_locked_after_information_date": True,
    }


def _ltd_mismatches(market: Market) -> list[dict[str, str]]:
    """Months whose futures last trading day is not the last SOFR date of that month."""
    rows: list[dict[str, str]] = []
    for (year, month), expiration in sorted(market.expirations.items()):
        if expiration < DEV_START or expiration > VAL_END:
            continue
        month_bds = [bd for bd in market.business_days if bd.year == year and bd.month == month]
        if not month_bds or month_bds[-1] == expiration:
            continue
        rows.append(
            {
                "contract_month": f"{year:04d}-{month:02d}",
                "last_trading_day": expiration.isoformat(),
                "last_sofr_date": month_bds[-1].isoformat(),
            }
        )
    return rows


def _assert_calendar(market: Market) -> None:
    """Three inherited-day counts read off the SOFR calendar, including Labor Day 2018."""
    expected = {(2018, 6): 1, (2018, 8): 3, (2018, 11): 2, (2024, 8): 2, (2024, 11): 1}
    for (year, month), k_days in expected.items():
        found = inherited_days(market, year, month)
        if found != k_days:
            msg = f"k({year:04d}-{month:02d}) is {found}, expected {k_days}"
            raise RuntimeError(msg)


def _assert_counts(h1: list[Trade], h2: list[Trade], h3: list[Trade]) -> None:
    """The pre-registered event counts. A miss stops the study rather than publishing it."""
    counts = {
        "H1_development": sum(trade.window == "development" for trade in h1),
        "H1_validation": sum(trade.window == "validation" for trade in h1),
        "H2_development": sum(trade.window == "development" for trade in h2),
        "H2_validation": sum(trade.window == "validation" for trade in h2),
        "H3_development": sum(trade.window == "development" for trade in h3),
        "H3_validation": sum(trade.window == "validation" for trade in h3),
    }
    expected = {
        "H1_development": 54,
        "H1_validation": 24,
        "H2_development": 18,
        "H2_validation": 7,
        "H3_development": 22,
        "H3_validation": 10,
    }
    if counts != expected:
        msg = f"event counts {counts} != {expected}"
        raise RuntimeError(msg)


def _contrast(trades: list[Trade]) -> dict[str, object]:
    """Quarter-end minus other months. Descriptive, two-sided, not one of the 17 cells."""
    quarter = np.array(
        [trade.net_bp() for trade in trades if trade.contract_month.month in QUARTER_MONTHS],
        dtype=np.float64,
    )
    other = np.array(
        [trade.net_bp() for trade in trades if trade.contract_month.month not in QUARTER_MONTHS],
        dtype=np.float64,
    )
    if quarter.size < 2 or other.size < 2:
        return {
            "counted_in_holm": False,
            "n_quarter_end": int(quarter.size),
            "n_other": int(other.size),
        }
    difference = float(quarter.mean() - other.mean())
    se = math.sqrt(
        float(np.var(quarter, ddof=1)) / quarter.size + float(np.var(other, ddof=1)) / other.size
    )
    t_stat = difference / se if se > 0 else math.nan
    p_value = float(min(1.0, 2.0 * stats.norm.sf(abs(t_stat)))) if math.isfinite(t_stat) else 1.0
    return {
        "counted_in_holm": False,
        "p_side": "two_sided",
        "n_quarter_end": int(quarter.size),
        "n_other": int(other.size),
        "mean_quarter_end_net_bp": float(quarter.mean()),
        "mean_other_net_bp": float(other.mean()),
        "difference_bp": difference,
        "iid_t": t_stat,
        "p_value": p_value,
        "note": (
            "Unequal-variance two-sample t on per-trade net bp. "
            "Not Newey-West and not in the Holm family."
        ),
    }


def _h1_block(
    market: Market,
    trades: list[Trade],
    excluded_may: Exclusion | None,
) -> dict[str, object]:
    """Primary H1, the September 2019 and era diagnostics, and the 2018-05 sensitivity."""
    dev = [trade for trade in trades if trade.window == "development"]
    val = [trade for trade in trades if trade.window == "validation"]
    development = _window_block(dev, DEV_START, DEV_END)
    validation = _window_block(val, VAL_START, VAL_END)
    ex_sep = [trade for trade in dev if trade.contract_month != date(2019, 9, 1)]
    sep = next((trade for trade in dev if trade.contract_month == date(2019, 9, 1)), None)
    early = _era_stats(dev, DEV_START, date(2019, 12, 31), {2018, 2019})
    late = _era_stats(dev, date(2020, 1, 1), DEV_END, {2020, 2021, 2022})
    ex_stats = summarise(ex_sep, 1.0, year_span(DEV_START, DEV_END))
    dev_mean = _mean_net(development, "decision")
    late_mean = _as_float(late["mean_net_bp"], "late mean") if "mean_net_bp" in late else math.nan
    ex_mean = (
        _as_float(ex_stats["mean_net_bp"], "ex-sep mean") if "mean_net_bp" in ex_stats else math.nan
    )
    only_pre_2020 = dev_mean > 0.0 and (not math.isfinite(late_mean) or late_mean <= 0.0)
    only_ex_sep = ex_mean > 0.0 and dev_mean <= 0.0
    blocked = only_pre_2020 or only_ex_sep
    reason = None
    if only_pre_2020 and only_ex_sep:
        reason = "positive_only_pre_2020_and_only_without_2019_09"
    elif only_pre_2020:
        reason = "positive_only_because_of_months_before_2020"
    elif only_ex_sep:
        reason = "positive_only_after_removing_2019_09"
    stress_mean = _mean_net(development, "stress")
    sensitive = replace(market, sr1_min_date=date(2018, 4, 1))
    with_placeholder, _ignored = build_h1(sensitive, 1)
    may = next(
        (trade for trade in with_placeholder if trade.contract_month == date(2018, 5, 1)), None
    )
    dev_with = [trade for trade in with_placeholder if trade.window == "development"]
    sens_stats = summarise(dev_with, 1.0, year_span(DEV_START, DEV_END))
    return {
        "rule": (
            "Long one SR1 and short one ZQ of month m at the settlement on the last "
            "trading day of month m-1. Hold to the rebuilt final. Net bp is S_final "
            "minus S_entry minus one tick and 0.06 bp per leg."
        ),
        "development": development,
        "validation": validation,
        "september_2019": None if sep is None else _trade_row(sep),
        "development_ex_2019_09": ex_stats,
        "era_split": {
            "development_2018_2019": early,
            "development_2020_2022": late,
            "positive_only_because_of_months_before_2020": only_pre_2020,
            "positive_only_after_removing_2019_09": only_ex_sep,
        },
        "with_2018_05_placeholder": {
            "note": (
                "Amendment 2. The 2018-04-27 and 2018-05-04 SR1 rows have no open interest. "
                "They are not in the decision sample. This block is the development result "
                "if the May 2018 contract is kept."
            ),
            "trade": None if may is None else _trade_row(may),
            "development": sens_stats,
            "c1_shift": _c1_shifts(sensitive, [] if may is None else [may]),
            "may_2018_exclusion": None if excluded_may is None else _exclusion_row(excluded_may),
        },
        "quarter_end_vs_other": {
            "development": _contrast(dev),
            "validation": _contrast(val),
        },
        "kill_criteria": _kill(
            _as_mapping(development["decision"], "decision"),
            _as_mapping(validation["decision"], "decision"),
            stress_mean,
            blocked=blocked,
            block_reason=reason,
        ),
        "trades": [
            _trade_row(trade) for trade in sorted(trades, key=lambda row: row.contract_month)
        ],
    }


def _hypothesis_block(trades: list[Trade], rule: str) -> dict[str, object]:
    """Primary H2 or H3 block with both windows, stress and the kill verdict."""
    dev = [trade for trade in trades if trade.window == "development"]
    val = [trade for trade in trades if trade.window == "validation"]
    development = _window_block(dev, DEV_START, DEV_END)
    validation = _window_block(val, VAL_START, VAL_END)
    stress_mean = _mean_net(development, "stress")
    return {
        "rule": rule,
        "development": development,
        "validation": validation,
        "kill_criteria": _kill(
            _as_mapping(development["decision"], "decision"),
            _as_mapping(validation["decision"], "decision"),
            stress_mean,
            blocked=False,
            block_reason=None,
        ),
        "trades": [
            _trade_row(trade)
            for trade in sorted(trades, key=lambda row: (row.entry_date, row.contract_month))
        ],
    }


def _futures_not_sofr(market: Market) -> list[date]:
    """Futures sessions in the window that are not SOFR publication dates.

    Business days in this study are SOFR dates. Columbus Day, Veterans Day, Good Friday
    and the 2018 day of mourning can still have a CME settlement.
    """
    found = {
        trade_date
        for (_root, _expiration, trade_date) in market.quotes
        if LISTING <= trade_date <= SAMPLE_END and trade_date not in market.sofr
    }
    return sorted(found)


def _audit(
    market: Market,
    scored: list[Trade],
    family: list[Trade],
    check: dict[str, object],
) -> dict[str, object]:
    """Data facts that are not trading results.

    ``scored`` is the three primary rules. ``family`` also includes H1 at n=2 and n=3 and
    the three-day H3 exit, so a convention C1 shift in a secondary cell is listed too.
    """
    gaps = [
        (market.rrp_dates[i + 1] - market.rrp_dates[i]).days
        for i in range(len(market.rrp_dates) - 1)
        if market.rrp_dates[i] >= date(2018, 1, 1)
    ]
    non_sofr = _futures_not_sofr(market)
    non_sofr_set = set(non_sofr)
    touched = [
        {
            "hypothesis": trade.hypothesis,
            "contract_month": _month_text(trade.contract_month),
            "entry_date": trade.entry_date.isoformat(),
            "exit_date": None if trade.exit_date is None else trade.exit_date.isoformat(),
        }
        for trade in scored
        if trade.entry_date in non_sofr_set
        or trade.anchor_entry in non_sofr_set
        or (trade.exit_date is not None and trade.exit_date in non_sofr_set)
        or (trade.anchor_exit is not None and trade.anchor_exit in non_sofr_set)
    ]
    if touched:
        msg = "a scored session falls on a date that is not a SOFR business day"
        raise RuntimeError(msg)
    adjusted = []
    for year in range(2018, 2025):
        for month in TAX_MONTHS:
            nominal = date(year, month, 15)
            if nominal > SAMPLE_END:
                continue
            _nominal, moved = _tax_anchors(market, year, month)
            if moved is not None and moved != nominal:
                adjusted.append({"nominal": nominal.isoformat(), "adjusted": moved.isoformat()})
    return {
        "n_sr1_rows_before_2018_05_07": market.n_pre_listing_rows,
        "last_trading_day_not_last_sofr_date": _ltd_mismatches(market),
        "rrp_gap_days_max_from_2018": max(gaps) if gaps else None,
        "rrp_gaps_over_4_calendar_days_from_2018": sum(gap > 4 for gap in gaps),
        "n_c1_entry": sum(trade.c1_entry for trade in scored),
        "n_c1_exit": sum(trade.c1_exit for trade in scored),
        "n_zero_oi_entries": sum(trade.zero_oi for trade in scored),
        "c1_shifts": _c1_shifts(market, family),
        "futures_sessions_not_sofr_dates": [day.isoformat() for day in non_sofr],
        "scored_sessions_on_those_dates": touched,
        "h3_dates_moved_off_the_15th": adjusted,
        "final_value_check_stopped": check["stopped_for_review"],
        "multi_instrument_expiration": (
            "ZQ 2013-02 has two instrument ids and no overlapping session. "
            "It is before the study window and is not a traded month."
        ),
    }


def _forbid_prices(payload: object) -> None:
    """Delivered JSON must not carry a settlement price or a price-like field name."""
    banned = {"settle_px", "price", "settle", "raw_symbol", "instrument_id"}
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key in banned or "settle_px" in key:
                msg = f"delivered field {key}"
                raise RuntimeError(msg)
            _forbid_prices(value)
    elif isinstance(payload, list):
        for item in payload:
            _forbid_prices(item)


def save_figures(h1: list[Trade], h2: list[Trade], h3: list[Trade]) -> list[str]:
    """H1 net by contract month, and cumulative net of each rule inside each window."""
    ordered = sorted(h1, key=lambda trade: trade.contract_month)
    nets = [trade.net_bp() for trade in ordered]
    colors = [
        "#9a3412"
        if trade.contract_month == date(2019, 9, 1)
        else "#1d4e89"
        if trade.window == "development"
        else "#c2410c"
        for trade in ordered
    ]
    fig, ax = plt.subplots(figsize=(12.0, 4.8))
    ax.bar(range(len(ordered)), nets, color=colors, width=0.8)
    ax.axhline(0.0, color="#444444", linewidth=0.8)
    ax.margins(y=0.12)
    ax.set_ylabel("Net bp of rate")
    ax.set_xlabel("Contract month")
    ticks = list(range(0, len(ordered), 6))
    ax.set_xticks(ticks)
    ax.set_xticklabels(
        [
            f"{ordered[i].contract_month.year:04d}-{ordered[i].contract_month.month:02d}"
            for i in ticks
        ],
        rotation=45,
        ha="right",
    )
    ax.set_title("H1 long SR1-ZQ held to settlement. September 2019 is the loss in rust.")
    fig.tight_layout()
    h1_path = HERE / "h1_net_by_contract_month.png"
    fig.savefig(h1_path, dpi=140)
    plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(11.0, 8.5), sharex=False)
    panels = (
        ("H1 long to settlement", h1),
        ("H2 short the carry-over", h2),
        ("H3 short the tax dates", h3),
    )
    for ax, (title, trades) in zip(axes, panels, strict=True):
        for window, color in (("development", "#1d4e89"), ("validation", "#c2410c")):
            chosen = sorted(
                (trade for trade in trades if trade.window == window),
                key=lambda trade: trade.entry_date,
            )
            if not chosen:
                continue
            cumulative = np.cumsum([trade.net_bp() for trade in chosen])
            ax.plot(
                [trade.entry_date for trade in chosen],
                cumulative,
                marker="o",
                markersize=3.5,
                color=color,
                label=f"{window} (end {cumulative[-1]:+.2f} bp)",
            )
        ax.axhline(0.0, color="#444444", linewidth=0.8)
        ax.set_ylabel("Cumulative net bp")
        ax.set_title(title)
        ax.legend(frameon=False, fontsize=8)
    axes[-1].set_xlabel("Entry date")
    fig.suptitle("Cumulative net bp by window. Each window starts at zero.", y=1.01)
    fig.tight_layout()
    cum_path = HERE / "cumulative_net_by_window.png"
    fig.savefig(cum_path, dpi=140)
    plt.close(fig)
    return [h1_path.name, cum_path.name]


def _coverage_or_raise(h1: list[Trade], h2: list[Trade], h3: list[Trade]) -> None:
    """Stop when a scored trade would need a session after the extract's last day."""
    for trade in (*h1, *h2, *h3):
        if trade.entry_date > SAMPLE_END or (
            trade.exit_date is not None and trade.exit_date > SAMPLE_END
        ):
            msg = f"scored trade enters or exits after {SAMPLE_END.isoformat()}"
            raise RuntimeError(msg)
        if trade.window not in {"development", "validation"}:
            msg = f"scored trade in window {trade.window}"
            raise RuntimeError(msg)


def build_payload(market: Market, finals: dict[tuple[str, date], float]) -> dict[str, object]:
    """The whole study. Raises before scoring if the final-value check fails."""
    _assert_calendar(market)
    check = final_value_check(market, finals)
    if bool(check["stopped_for_review"]):
        msg = "more than two rebuilt finals differ from the exchange by over 0.5 bp"
        raise RuntimeError(msg)
    max_abs = float(check["max_abs_diff_bp"])
    if not math.isfinite(max_abs) or max_abs > 0.1:
        msg = f"rebuilt finals differ from the exchange by up to {max_abs} bp"
        raise RuntimeError(msg)
    h1_by_n = {n_ahead: build_h1(market, n_ahead) for n_ahead in (1, 2, 3)}
    h1 = {n_ahead: rows for n_ahead, (rows, _excluded) in h1_by_n.items()}
    h1_ex = [row for n_ahead, (_rows, excluded) in h1_by_n.items() for row in excluded]
    h2, h2_ex = build_h2(market)
    h3 = {lag: build_h3(market, lag)[0] for lag in (1, 3)}
    h3_ex = [row for lag in (1, 3) for row in build_h3(market, lag)[1]]
    _assert_counts(h1[1], h2, h3[1])
    _coverage_or_raise(h1[1], h2, h3[1])
    cells = secondary_cells(h1, h2, h3)
    dev_years = year_span(DEV_START, DEV_END)
    dsr_trials: list[tuple[str, float, np.ndarray]] = []
    for cell in cells:
        name = str(cell["name"])
        # Rebuild the development nets from the same filters used in secondary_cells.
        dsr_trials.append(
            (name, float(cell.get("sharpe_per_trade", math.nan)), _cell_nets(h1, h2, h3, name))
        )
    self_check = causality_self_check(market, h1, h2, h3)
    may = next((row for row in h1_ex if row.contract_month == "2018-05" and row.n_ahead == 1), None)
    scored = [*h1[1], *h2, *h3[1]]
    payload: dict[str, object] = {
        "signal": "STIR-1",
        "researcher": "grok",
        "pre_registration": "research/signals/STIR-1/README.md",
        "amendments_applied": [1, 2, 3],
        "cost": {
            "fee_usd_per_contract": 2.50,
            "fee_bp_per_leg": FEE_BP,
            "usd_per_bp_per_contract": USD_PER_BP,
            "contracts_per_leg_at_3k_dv01": CONTRACTS_AT_3K,
            "usd_per_spread_bp_at_3k": USD_PER_SPREAD_BP,
            "stress": "1.5 ticks per leg, fee unchanged",
            "note": (
                "A 1 bp move in S is USD 41.67 on a one-by-one spread. "
                "At 72 contracts a leg that is USD 3000.24 per bp."
            ),
        },
        "windows_years": {
            "development": year_span(DEV_START, DEV_END),
            "validation": year_span(VAL_START, VAL_END),
        },
        "final_value_check": check,
        "self_check": self_check,
        "n_variants_evaluated": len(SECONDARY),
        "variants_declared": [name for name, _text in SECONDARY],
        "variants_not_counted": [
            "stress_1_5_ticks",
            "h1_without_2019_09",
            "h1_with_2018_05_placeholder",
            "h1_2018_2019_versus_2020_2022",
            "h1_quarter_end_minus_other_descriptive_contrast",
        ],
        "n_exploratory_variants": 0,
        "data_audit": _audit(market, scored, [*h1[1], *h1[2], *h1[3], *h2, *h3[1], *h3[3]], check),
        "excluded": [_exclusion_row(row) for row in [*h1_ex, *h2_ex, *h3_ex]],
        "h1": _h1_block(market, h1[1], may),
        "h2": _hypothesis_block(
            h2,
            (
                "For month m with k(m) >= 1, short S(m+1) five business days before m's "
                "last business day. Exit on the second business day of month m+1. "
                "Net bp is S_entry minus S_exit minus one tick and 0.06 bp per leg."
            ),
        ),
        "h3": _hypothesis_block(
            h3[1],
            (
                "Short S(m) five business days before 15 March, April, June, September "
                "or December, moved to the next business day when the 15th is not one. "
                "Exit the next business day. Net bp is S_entry minus S_exit minus one "
                "tick and 0.06 bp per leg."
            ),
        ),
        "secondary": cells,
        "deflated_sharpe": deflated_sharpe(dsr_trials),
        "power": {
            "pre_registered_sd_guess_bp": 1.5,
            "development_sd_net_bp": {
                "H1": development_sd(h1[1]),
                "H2": development_sd(h2),
                "H3": development_sd(h3[1]),
            },
            "window_years_used_for_annualised_mean": dev_years,
        },
    }
    _forbid_prices(payload)
    save_figures(h1[1], h2, h3[1])
    return payload


def development_sd(trades: list[Trade]) -> float:
    """Sample standard deviation of development net bp."""
    nets = np.array(
        [trade.net_bp() for trade in trades if trade.window == "development"], dtype=np.float64
    )
    if nets.size < 2:
        return math.nan
    return float(np.std(nets, ddof=1))


def _cell_nets(
    h1: dict[int, list[Trade]],
    h2: list[Trade],
    h3: dict[int, list[Trade]],
    name: str,
) -> np.ndarray:
    """Development nets of one declared cell, in the same order ``summarise`` uses."""
    if name.startswith("H1_n"):
        n_ahead = int(name[4])
        kind = name.split("_", 2)[2]
        pool = [trade for trade in h1[n_ahead] if trade.window == "development"]
        chosen = _subset(pool, kind)
    elif name.startswith("H2_k"):
        k_min = int(name[4])
        chosen = [
            trade
            for trade in h2
            if trade.window == "development" and trade.k_days is not None and trade.k_days >= k_min
        ]
        if name.endswith("_rrp"):
            chosen = [trade for trade in chosen if _gate(trade)]
    else:
        exit_lag = int(name[4])
        chosen = [trade for trade in h3[exit_lag] if trade.window == "development"]
        if name.endswith("_rrp"):
            chosen = [trade for trade in chosen if _gate(trade)]
    ordered = sorted(
        chosen, key=lambda trade: (trade.contract_month, trade.entry_date, trade.hypothesis)
    )
    return np.array([trade.net_bp() for trade in ordered], dtype=np.float64)


def _clear_mpl_cache() -> None:
    """Remove the Matplotlib cache written beside the study."""
    cache = HERE / ".mplconfig"
    if cache.exists():
        shutil.rmtree(cache)


def main() -> None:
    """Recompute STIR-1 and write ``results.json`` plus the two figures."""
    try:
        market, finals = load_market()
        payload = build_payload(market, finals)
        text = json.dumps(_jsonable(payload), indent=1) + "\n"
        (HERE / "results.json").write_text(text)
        h1_kill = _verdict_of(payload, "h1")
        h2_kill = _verdict_of(payload, "h2")
        h3_kill = _verdict_of(payload, "h3")
        print(f"H1 {h1_kill}  H2 {h2_kill}  H3 {h3_kill}  self_check passed")
    finally:
        _clear_mpl_cache()


if __name__ == "__main__":
    main()
