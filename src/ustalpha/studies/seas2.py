"""Read the SEAS-2 study extract (``scripts/study_extract_seas2.py``); holdout rows are absent.

SEAS-2 tests time-of-day drift across the 23-hour CME session
(``research/signals/SEAS-2/README.md``).
Sessions 2010-06-07..2022-12-31; nothing from 2023-01-01 on.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``sessions()``: ZN bar count, first and last bar (New York) and first- and last-hour flags.
- ``manifest()``, ``study_dir()``; also ``instruments.parquet``, ``rolls.parquet``, ``quality.csv``,
  ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "seas2"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract, all hours) of ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def sessions() -> pd.DataFrame:
    """CME sessions (ZN) with bar counts and first- and last-hour flags."""
    return _extract.sessions(study_dir())
