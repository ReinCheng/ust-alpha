"""Session features shared by the two registered calendar variants."""

from dataclasses import dataclass

import numpy as np
from execution import Trade, first
from market import (
    CLOSE,
    IB,
    NAN,
    OPEN,
    OR15,
    Calendar,
    Floats,
    Session,
    aggregate,
    band,
    vwap_bands,
)
from patterns import Prior

type DayTrades = dict[int, tuple[Trade, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Day:
    """Bars and activity up to each RTH clock point and the completed sessions behind it."""

    session: Session
    prior: Prior
    calendar: Calendar
    five: Floats
    vwap: Floats
    sigma: Floats
    opening_minute: int | None
    opening: float
    ib_low: float
    ib_high: float
    or_low: float
    or_high: float


def prepare(session: Session, prior: Prior, calendar: Calendar) -> Day:
    """Compute five-minute OHLCV, VWAP and scheduled opening ranges in RTH time."""
    five = aggregate(session.rth, 5)
    vwap, sigma = vwap_bands(five)
    opening_minute = first(np.isfinite(session.rth[:, CLOSE]))
    opening = float(session.rth[opening_minute, OPEN]) if opening_minute is not None else NAN
    ib_low, ib_high = band(session.rth, 0, IB)
    or_low, or_high = band(session.rth, 0, OR15)
    return Day(
        session=session,
        prior=prior,
        calendar=calendar,
        five=five,
        vwap=vwap,
        sigma=sigma,
        opening_minute=opening_minute,
        opening=opening,
        ib_low=ib_low,
        ib_high=ib_high,
        or_low=or_low,
        or_high=or_high,
    )
