"""Synthetic marks for the screen tests."""

from datetime import date

import numpy as np
import pandas as pd

from ustalpha.screen.engine import LegMarks

NY = "America/New_York"


def mark_times(days: list[date], hour: int = 15) -> np.ndarray:
    local = pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=hour) for d in days])
    return local.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8.astype(np.int64)


def leg(
    days: list[date],
    ret: list[float],
    *,
    roll: list[float] | None = None,
    cost: float = 0.1,
) -> LegMarks:
    n = len(days)
    return LegMarks(
        session_date=tuple(days),
        mark_ns=mark_times(days),
        long_ret_bp=np.asarray(ret, dtype=float),
        roll_fraction=np.asarray(roll if roll is not None else [0.0] * n, dtype=float),
        order_cost_bp=np.full(n, cost),
    )


def sessions(n: int, start: str = "2015-03-02") -> list[date]:
    return [d.date() for d in pd.bdate_range(start, periods=n)]
