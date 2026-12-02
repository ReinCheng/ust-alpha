"""Read the AUC-1 study extract (``scripts/study_extract_auc1.py``); holdout rows are absent.

AUC-1 tests Treasury auction price pressure (``research/signals/AUC-1/README.md``). The extract
covers 2010-06-07..2024-07-31 (the holdout 2024-08-01..2026-11-20 is removed) and, for prices, only
09:45-16:30 New York on weekdays.

Bar timestamps are UTC interval starts, and bars are complete at interval end. OHLC prices are
in contract points and volume is in contracts. The auction calendar records ``close_utc``.

- ``auctions()``: every Treasury note and bond auction (nominal, TIPS, FRN) up to 2024-07-31 with
  closing time, tenor, reopening flag, results and awards by bidder class.
- ``fomc()``: FOMC statement days (scheduled, unscheduled) and minutes days.
- ``bars_1s(root, start, end)`` and ``bars_1s_windows(root, windows)``: front-contract 1-second
  trade bars, 09:45-16:30 New York, every weekday.
- ``bars_1m(root)``: front-contract 1-minute panel rows, 09:45-16:30 New York, with flags.
- ``manifest()``: windows and counts. Also in the extract: ``instruments.parquet``,
  ``rolls.parquet``, ``dataset_condition.parquet``, ``quality.csv``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "auc1"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def auctions() -> pd.DataFrame:
    """Note and bond auctions sorted by date and closing time, with ``close_utc``."""
    return pd.read_parquet(study_dir() / "auctions.parquet")


def fomc() -> pd.DataFrame:
    """FOMC statement and minutes days (``date``, ``kind``), holdout removed."""
    return pd.read_parquet(study_dir() / "fomc.parquet")


def bars_1s(root: str, start: str | pd.Timestamp, end: str | pd.Timestamp) -> pd.DataFrame:
    """Front-contract 1-second bars of ``root`` with ``start <= ts < end`` (tz-aware bounds)."""
    return _extract.bars_1s(NAME, ROOTS, root, start, end)


def bars_1s_windows(root: str, windows: pd.DataFrame) -> pd.DataFrame:
    """Front-contract 1-second bars in many ``[start, end)`` windows (columns key, start, end)."""
    return _extract.bars_1s_windows(NAME, ROOTS, root, windows)


def bars_1m(root: str) -> pd.DataFrame:
    """Front-contract 1-minute panel rows of ``root`` (09:45-16:30 New York)."""
    return _extract.bars_1m(NAME, ROOTS, root)
