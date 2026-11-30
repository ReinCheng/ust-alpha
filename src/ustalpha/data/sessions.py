"""CME Globex session dates and data-era flags.

CME interest-rate, equity, FX and metals futures trade Sunday-Friday 17:00-16:00 Chicago time
(18:00-17:00 New York) with a daily halt 16:00-17:00 CT. A trade at 17:30 CT on Monday belongs to
Tuesday's session, and Sunday evening belongs to Monday. Research uses this session date, never
the UTC or New York calendar date, so a rolling window or a label never crosses the halt silently.
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

CME_TZ = "America/Chicago"
SESSION_OPEN_CT = 17  # hour (Chicago) at which the next session date starts
MDP2_END = pd.Timestamp(
    "2015-11-20", tz="UTC"
)  # MDP 3 settlement and trade-condition rules after this


def session_date(ts: pd.Series | pd.DatetimeIndex) -> pd.Series:
    """CME session date for UTC timestamps (17:00 CT rolls to the next session).

    Args:
        ts: tz-aware timestamps (any zone; converted to Chicago time).

    Returns:
        Series of ``datetime.date`` aligned to ``ts``. Saturday dates cannot occur for Globex data;
        a Sunday-evening timestamp maps to Monday.

    Raises:
        ValueError: if timestamps are naive.
    """
    s = pd.Series(ts)
    if getattr(s.dt, "tz", None) is None:
        msg = "session_date needs tz-aware timestamps"
        raise ValueError(msg)
    ct = s.dt.tz_convert(CME_TZ)
    shifted = ct + pd.Timedelta(hours=24 - SESSION_OPEN_CT)
    out = shifted.dt.date
    # a Sunday 17:00+ CT print maps to Monday already; Friday 17:00+ (no trading) would map to
    # Saturday: push it to Monday so it can never create a Saturday session
    sat = pd.Series([d.weekday() == 5 for d in out], index=out.index)
    if sat.any():
        out = out.where(~sat, out[sat].map(lambda d: d + dt.timedelta(days=2)))
    return pd.Series(out, index=s.index)


def in_halt(ts: pd.Series) -> pd.Series:
    """True for timestamps inside the daily 16:00-17:00 CT halt (no trading)."""
    ct = pd.Series(ts).dt.tz_convert(CME_TZ)
    return pd.Series(ct.dt.hour == SESSION_OPEN_CT - 1, index=ct.index, dtype=bool)


def mdp2_era(ts: pd.Series) -> pd.Series:
    """True before 2015-11-20 (MDP 2 rules: spread-leg prints in bars, different settle flags)."""
    s = pd.Series(ts)
    return pd.Series(s < MDP2_END, index=s.index, dtype=bool)
