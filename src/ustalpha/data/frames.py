"""Frame conventions shared by every reader: UTC tz-aware timestamps, CME session dates as dates.

DuckDB returns ``TIMESTAMPTZ_NS`` columns to pandas as naive ``datetime64[ns]`` holding UTC values,
and ``DATE`` columns as ``datetime64``. ``utc_frame`` restores the project conventions.
"""

from __future__ import annotations

import pandas as pd

DATE_COLUMNS = ("session_date", "trade_date", "settle_date", "open_interest_date")


def utc_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return ``df`` with naive datetime columns as UTC tz-aware and date columns as dates."""
    out = df.copy()
    for c in out.columns:
        col = out[c]
        if c in DATE_COLUMNS and pd.api.types.is_datetime64_any_dtype(col):
            out[c] = col.dt.date
        elif pd.api.types.is_datetime64_any_dtype(col) and getattr(col.dt, "tz", None) is None:
            out[c] = col.dt.tz_localize("UTC")
    return out
