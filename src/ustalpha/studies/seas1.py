"""Read the SEAS-1 study extract (``scripts/study_extract_seas1.py``); holdout rows are absent.

SEAS-1 tests intraday momentum into the 15:00 close (``research/signals/SEAS-1/README.md``). The
extract covers 2010-06-07..2022-12-31 (everything from 2023-01-01 on is removed).

Bar timestamps are UTC interval starts. OHLC prices are in contract points and volume
is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, 07:00-16:00 New
  York, every weekday, with ``is_front``.
- ``sessions()``: CME sessions (ZN) with bar counts, first and last bar time on the session's own
  New York date, and ``regular``.
- ``manifest()``. Also in the extract: ``instruments.parquet``, ``rolls.parquet``,
  ``dataset_condition.parquet``, ``quality.csv``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "seas1"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract) of ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def sessions() -> pd.DataFrame:
    """CME sessions with bar counts and the regular-session flag."""
    return _extract.sessions(study_dir())
