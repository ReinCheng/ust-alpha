"""Read the GK-112 study extract (``scripts/study_extract_gk112.py``); holdout rows are absent.

In a worker workspace ``USTALPHA_DATA_DIR`` points at the extract itself. In the main repo it
lives at ``data/studies/gk112``. Trade bars are stamped at the UTC interval start and complete
at the end. Prices are in native contract points and volume is in contracts.
``session_date`` is the CME session.

- ``events()``: one row per 08:30 ET BLS release morning (session_date, time_utc, kinds).
- ``bars_1s(root, start, end)``: front-contract 1-second bars, 07:30-12:30 New York on weekdays.
- ``bars_1m(root)``: the front-contract 1-minute panel (full session, flags).
- ``bars_1s_windows(root, windows)``: 1-second bars in many [start, end) windows at once.
- ``spreads()``: front-contract quotes per second, 08:25-09:05 on release days from 2025-11-28.
- ``manifest()``: windows and counts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "gk112"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory (``DATA_DIR`` itself in a worker workspace)."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def events() -> pd.DataFrame:
    """08:30 release mornings (holdout removed), sorted."""
    return pd.read_parquet(study_dir() / "events.parquet").sort_values(
        "time_utc", ignore_index=True
    )


def bars_1s(root: str, start: str | pd.Timestamp, end: str | pd.Timestamp) -> pd.DataFrame:
    """Front-contract 1-second bars of ``root`` with ``start <= ts < end`` (tz-aware bounds)."""
    return _extract.bars_1s(NAME, ROOTS, root, start, end)


def bars_1m(root: str) -> pd.DataFrame:
    """Front-contract 1-minute panel of ``root`` (holdout removed)."""
    return _extract.root_table(study_dir(), "bars_1m", root)


def spreads() -> pd.DataFrame:
    """Front-contract quotes around 08:30 on release days (bbo-1s, from 2025-11-28)."""
    return pd.read_parquet(study_dir() / "spreads.parquet")


def bars_1s_windows(root: str, windows: pd.DataFrame) -> pd.DataFrame:
    """Front-contract 1-second bars inside many windows at once (one range join, fast).

    Args:
        root: one of ``ROOTS``.
        windows: columns ``key`` (any id), ``start``, ``end`` (tz-aware UTC); bars with
            ``start <= ts < end`` are returned with the window's ``key``.

    Returns:
        Bars sorted by (key, ts); a bar in two overlapping windows appears once per window.
    """
    return _extract.bars_1s_windows(NAME, ROOTS, root, windows)
