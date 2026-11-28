"""Read-only access to the Databento GLBX.MDP3 data built by Signal_research.

Source layout and audit: ``docs/DATA.md``. Nothing here writes to that directory.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from ustalpha.config import DatabentoLocal, load_data_sources

PANEL_KEY_COLUMNS = ("symbol", "session_date", "contract", "bar_end_utc")


def source() -> DatabentoLocal:
    """Configured Databento source (paths expanded)."""
    return load_data_sources().databento_signal_research


def available(src: DatabentoLocal | None = None) -> bool:
    """True if the local panel file exists (lets tests and notebooks skip cleanly)."""
    s = src or source()
    return s.path("panel_1m").is_file()


def load_panel_1m(
    symbols: Sequence[str] | None = None,
    start: date | None = None,
    end: date | None = None,
    columns: Sequence[str] | None = None,
    panel: str = "panel_1m",
    src: DatabentoLocal | None = None,
) -> pd.DataFrame:
    """Load a 1-minute panel (long format) for a date range and symbols.

    Args:
        symbols: CME roots (default: all configured).
        start: first NY session date, inclusive (default: config start).
        end: last NY session date, inclusive (default: config end).
        columns: extra columns besides the key columns (default: all).
        panel: ``"panel_1m"`` or ``"panel_1m_micro"``.
        src: override the configured source.

    Returns:
        DataFrame sorted by (symbol, bar_end_utc) with tz-aware UTC timestamps.
        ``bar_end_utc`` is the time the bar's information is known.
    """
    s = src or source()
    path: Path = s.path(panel)
    if not path.is_file():
        msg = f"panel not found: {path}"
        raise FileNotFoundError(msg)
    syms = list(symbols or s.symbols)
    unknown = set(syms) - set(s.symbols)
    if unknown:
        msg = f"unknown symbols {sorted(unknown)}; configured: {list(s.symbols)}"
        raise ValueError(msg)
    cols = "*" if columns is None else ", ".join(dict.fromkeys([*PANEL_KEY_COLUMNS, *columns]))
    con = duckdb.connect()
    try:
        con.execute("SET TimeZone='UTC'")
        df = con.execute(
            f"SELECT {cols} FROM read_parquet(?) "  # noqa: S608 - cols validated by DuckDB binder
            "WHERE symbol IN (SELECT unnest(?)) AND session_date BETWEEN ? AND ? "
            "ORDER BY symbol, bar_end_utc",
            [str(path), syms, start or s.start, end or s.end],
        ).df()
    finally:
        con.close()
    for c in ("ts_utc", "bar_end_utc"):
        if c in df:
            df[c] = pd.to_datetime(df[c], utc=True)
    return df
