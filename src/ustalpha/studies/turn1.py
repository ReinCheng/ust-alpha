"""Calendar decisions, realised SOFR fly and fixed-contract MTM for TURN-1."""

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from math import isclose
from typing import Final, cast

import numpy as np
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

from ustalpha.cashrv.windows import NY, ny_clock
from ustalpha.data.stir_strip import INDEX_POINTS_PER_BP
from ustalpha.screen.marks import stir_outright_order_cost_bp
from ustalpha.studies.roll2 import cbot_holidays

LISTING: Final = date(2018, 5, 7)
LEAD_SESSIONS: Final = 20
ROOT: Final = "SR1"
WEIGHTS: Final = (-0.5, 1.0, -0.5)
# The shortened Good Fridays are open in the repository's CME rates calendar (combo/panel.py).
_OPEN_GOOD_FRIDAYS: Final = frozenset((date(2021, 4, 2), date(2023, 4, 7)))
# SOFR dates excluded/included against the standard calendar (repo_rates.md, date coverage).
_SOFR_EXTRA_CLOSE: Final = date(2018, 12, 5)
_SOFR_EXTRA_OPEN: Final = frozenset((date(2021, 6, 18), date(2021, 12, 31)))
_MARK_COLUMNS: Final = (
    "trade_date",
    "contract_key",
    "contract_month",
    "definition_at",
    "last_trade_date",
    "settle_at",
    "settle_px",
    "tick_px",
)


def delivery_months(month: date) -> tuple[date, date, date]:
    """Return first-of-month labels for the earlier wing, body and later wing."""
    if month.day != 1:
        msg = "SR1 delivery months must be the first calendar day of the month"
        raise ValueError(msg)
    previous = (month - timedelta(days=1)).replace(day=1)
    following = (month + timedelta(days=32)).replace(day=1)
    return previous, month, following


def contract_key(month: date) -> str:
    """Return the strip's full dated SR1 identity for a delivery month."""
    return f"{ROOT}|{month:%Y-%m}"


def settlement_sessions(start: date, end: date) -> tuple[date, ...]:
    """Return pre-scheduled SR1 settlement dates in the inclusive span."""
    return tuple(
        day
        for day in pd.bdate_range(start, end).date
        if day not in cbot_holidays(day.year) or day in _OPEN_GOOD_FRIDAYS
    )


def scheduled_entry(month: date, sessions: Sequence[date]) -> date | None:
    """Take the 20th scheduled settlement session strictly before month start."""
    index = bisect_left(sessions, month)
    return sessions[index - LEAD_SESSIONS] if index >= LEAD_SESSIONS else None


def prepare_strip(rows: pd.DataFrame) -> pd.DataFrame:
    """Return unique settlement snapshots indexed by session and dated SR1 identity.

    Keep definitions for unmarked contracts. A settlement (IMM index points) is observable
    from its UTC receipt. A later-date receipt is unavailable for that trade day's execution
    proxy. Missing prices or ticks stay missing.
    """
    if rows.empty or not (rows["root"].eq(ROOT) & rows["family"].eq("monthly")).all():
        msg = "TURN-1 requires the nonempty monthly SR1 strip"
        raise ValueError(msg)
    frame = rows.loc[:, list(_MARK_COLUMNS)]
    if not frame["contract_key"].eq(frame["contract_month"].map(contract_key)).all():
        msg = "SR1 strip key and delivery month disagree"
        raise ValueError(msg)
    receipt = frame["settle_at"].dt.tz_convert(NY)
    usable = (
        receipt.dt.date.eq(frame["trade_date"])
        & np.isfinite(frame["settle_px"])
        & frame["settle_px"].gt(0.0)
    )
    indexed = frame.assign(settle_px=frame["settle_px"].where(usable)).set_index(
        ["trade_date", "contract_key"]
    )
    if not indexed.index.is_unique:
        msg = "duplicate SR1 session and dated contract key"
        raise ValueError(msg)
    return indexed.sort_index()


@dataclass(frozen=True, slots=True, kw_only=True)
class DatedLeg:
    """One leg identified by its delivery month and immutable contract key."""

    key: str
    weight: float
    last_trade_date: date


def known_legs(
    strip: pd.DataFrame, month: date, entry: date, decision_at: pd.Timestamp
) -> tuple[DatedLeg, ...]:
    """Return the three dated legs using definitions observable by the UTC decision time.

    A missing or expired leg returns an empty tuple. No prices, publication of prices or
    outcomes enter the calendar decision. The definition snapshot holds expiry terms.
    """
    if decision_at.tzinfo is None or decision_at.tz_convert(NY).date() != entry:
        msg = "decision must be tz-aware and on the entry session's New York date"
        raise ValueError(msg)
    keys = tuple(map(contract_key, delivery_months(month)))
    rows = strip.reindex([(entry, key) for key in keys])
    if not rows["definition_at"].le(decision_at).all():
        return ()
    ends = cast("list[date]", rows["last_trade_date"].tolist())
    if any(end <= entry for end in ends):
        return ()
    if not (ends[0] < ends[1] < ends[2]):
        msg = "SR1 leg expiries must increase by delivery month"
        raise ValueError(msg)
    return tuple(
        DatedLeg(key=key, weight=weight, last_trade_date=end)
        for key, weight, end in zip(keys, WEIGHTS, ends, strict=True)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class LegOrders:
    """Entry and exit costs of a fixed SR1 leg, in rate bp per USD 3k of body DV01."""

    leg: DatedLeg
    exit: date
    entry_cost_bp: float
    exit_cost_bp: float
    entry_stress_bp: float
    exit_stress_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class TradePlan:
    """Three complete dated orders with close known at entry and costs fixed before P&L."""

    entry: date
    exit: date
    orders: tuple[LegOrders, ...]

    @property
    def round_trip_bp(self) -> float:
        """Sum of entry and exit tick-v1 costs, per unit of body DV01."""
        return sum(order.entry_cost_bp + order.exit_cost_bp for order in self.orders)

    @property
    def stress_round_trip_bp(self) -> float:
        """Sum of entry and exit tick-1.5 costs, per unit of body DV01."""
        return sum(order.entry_stress_bp + order.exit_stress_bp for order in self.orders)


def price_plan(strip: pd.DataFrame, legs: tuple[DatedLeg, ...], entry: date) -> TradePlan | None:
    """Check fixed contract endpoints and compute tick-v1 costs without differencing prices.

    Returns None for an unfilled calendar entry. A missing required exit raises because a
    position opened with all three legs cannot be erased after entry.
    """
    if not legs or entry in _OPEN_GOOD_FRIDAYS or entry >= legs[0].last_trade_date:
        return None
    entry_rows = strip.reindex([(entry, leg.key) for leg in legs])
    if (
        entry_rows["settle_px"].isna().any()
        or entry_rows["settle_at"].le(decision_time(entry)).any()
    ):
        return None
    exit_day = legs[1].last_trade_date
    closes = (legs[0].last_trade_date, exit_day, exit_day)
    exit_rows = strip.reindex([(close, leg.key) for close, leg in zip(closes, legs, strict=True)])
    if exit_rows["settle_px"].isna().any():
        msg = f"missing required SR1 exit for entry {entry}, body close {exit_day}"
        raise ValueError(msg)
    entry_ticks = entry_rows["tick_px"].to_numpy(dtype=float) / INDEX_POINTS_PER_BP
    exit_ticks = exit_rows["tick_px"].to_numpy(dtype=float) / INDEX_POINTS_PER_BP
    if (
        not ((entry_ticks > 0) & np.isfinite(entry_ticks)).all()
        or not ((exit_ticks > 0) & np.isfinite(exit_ticks)).all()
    ):
        msg = f"missing dated SR1 tick for entry {entry}, body close {exit_day}"
        raise ValueError(msg)
    return TradePlan(
        entry=entry,
        exit=exit_day,
        orders=tuple(
            LegOrders(
                leg=leg,
                exit=close,
                entry_cost_bp=abs(leg.weight) * stir_outright_order_cost_bp(ROOT, float(a)),
                exit_cost_bp=abs(leg.weight) * stir_outright_order_cost_bp(ROOT, float(b)),
                entry_stress_bp=abs(leg.weight)
                * stir_outright_order_cost_bp(ROOT, float(a), tick_multiple=1.5),
                exit_stress_bp=abs(leg.weight)
                * stir_outright_order_cost_bp(ROOT, float(b), tick_multiple=1.5),
            )
            for leg, close, a, b in zip(legs, closes, entry_ticks, exit_ticks, strict=True)
        ),
    )


def fly_bp(rates_bp: Sequence[float]) -> float:
    """Value body-minus-wings from three rate-bp observations in delivery order."""
    if len(rates_bp) != len(WEIGHTS):
        msg = "a TURN-1 fly needs exactly three delivery months"
        raise ValueError(msg)
    return sum(rate * weight for rate, weight in zip(rates_bp, WEIGHTS, strict=True))


def implied_fly_bp(strip: pd.DataFrame, plan: TradePlan) -> float:
    """Return the entry fly in rate bp, observable after all entry settlements arrive."""
    keys = [(plan.entry, order.leg.key) for order in plan.orders]
    prices = strip.reindex(keys)["settle_px"].to_numpy(dtype=float)
    return fly_bp(((100.0 - prices) / INDEX_POINTS_PER_BP).tolist())


def settlement_pnl(strip: pd.DataFrame, plan: TradePlan, sessions: Sequence[date]) -> pd.DataFrame:
    """Book daily P&L in rate bp per USD 3k of body DV01, through each leg's own exit.

    Interior mark gaps bridge on the next same-contract mark. Cost is booked on the entry
    and liquidation sessions. The daily gross sum equals the weighted endpoint differences.
    """
    days = pd.Index([day for day in sessions if plan.entry <= day <= plan.exit])
    gross = pd.Series(0.0, index=days)
    cost = np.zeros(len(days), dtype=float)
    stress = np.zeros(len(days), dtype=float)
    endpoint = 0.0
    for order in plan.orders:
        leg_days = days[days <= order.exit]
        prices = strip.xs(order.leg.key, level="contract_key")["settle_px"].reindex(leg_days)
        if leg_days[0] != plan.entry or leg_days[-1] != order.exit:
            msg = "SR1 trade endpoints must be replayable settlement sessions"
            raise ValueError(msg)
        weight = order.leg.weight / INDEX_POINTS_PER_BP
        gross = gross.add(prices.ffill().diff().fillna(0.0) * weight, fill_value=0.0)
        endpoint += float(prices.iloc[-1] - prices.iloc[0]) * weight
        close = len(leg_days) - 1
        cost[0] += order.entry_cost_bp
        cost[close] += order.exit_cost_bp
        stress[0] += order.entry_stress_bp
        stress[close] += order.exit_stress_bp
    if not isclose(float(gross.sum()), endpoint, abs_tol=1e-10, rel_tol=0):
        msg = f"daily SR1 P&L does not reconcile for {plan.entry}"
        raise ValueError(msg)
    return pd.DataFrame(
        {
            "gross_bp": gross,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "stress_net_bp": gross - stress,
        },
        index=days,
    )


def realised_months_bp(
    fixings: pd.DataFrame, months: Sequence[date], *, known_before: pd.Timestamp
) -> dict[date, float]:
    """Compute unrounded, calendar-day-weighted SOFR rate bp for fully published months.

    Supply NY Fed effective dates, percent rates and UTC publication timestamps, with up to
    seven days of carry-in before the first month. A missing expected fixing propagates
    through its weekend/holiday days and leaves affected months undefined.
    """
    if known_before.tzinfo is None:
        msg = "the SOFR publication cut must be tz-aware"
        raise ValueError(msg)
    if not months:
        return {}
    first = min(months) - timedelta(days=7)
    last = delivery_months(max(months))[2] - timedelta(days=1)
    expected = pd.bdate_range(first, last)
    good_fridays = pd.DatetimeIndex(GoodFriday.dates(first, last))
    closed = USFederalHolidayCalendar().holidays(first, last).union(good_fridays)
    expected = expected.difference(closed.union(pd.DatetimeIndex([_SOFR_EXTRA_CLOSE])))
    restored = pd.DatetimeIndex(sorted(_SOFR_EXTRA_OPEN))
    expected = expected.union(
        restored[(restored >= pd.Timestamp(first)) & (restored <= pd.Timestamp(last))]
    )
    known = fixings.loc[fixings["available_at"].lt(known_before)]
    dates = pd.DatetimeIndex(known["date"]).tz_convert("UTC").tz_localize(None).normalize()
    levels = pd.Series(known["rate_pct"].to_numpy(dtype=float), index=dates)
    if not levels.index.is_unique or not np.isfinite(levels).all():
        msg = "expected unique SOFR fixing dates and finite percent rates"
        raise ValueError(msg)
    calendar = pd.date_range(first, last)
    rates_bp = levels.reindex(expected).reindex(calendar, method="ffill") / INDEX_POINTS_PER_BP
    complete = {
        month: rates_bp.loc[
            pd.Timestamp(month) : pd.Timestamp(delivery_months(month)[2]) - pd.Timedelta(days=1)
        ]
        for month in months
    }
    return {
        month: float(rates.mean())
        for month, rates in complete.items()
        if rates.notna().all() and pd.Timestamp(delivery_months(month)[2], tz=NY) <= known_before
    }


def fomc_flag(month: date, statements: set[date], through: date) -> bool | None:
    """Flag any official FOMC statement in the three delivery months, for reporting."""
    first, _, following = delivery_months(month)
    end = delivery_months(following)[2]
    if any(first <= day < end and day <= through for day in statements):
        return True
    return False if end - timedelta(days=1) <= through else None


def decision_time(entry: date) -> pd.Timestamp:
    """13:00 New York on the scheduled entry date, expressed in UTC."""
    return ny_clock((entry,), 13)[0]
