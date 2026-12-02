"""Read the XA-1 study extract (``scripts/study_extract_xa1.py``); holdout rows are absent.

XA-1 tests whether moves of equity, oil, gold and currency futures lead Treasury futures over the
next minutes (``research/signals/XA-1/README.md``). Sessions 2010-06-07..2022-12-31; nothing from
2023-01-01 on.

Bar timestamps are UTC interval starts. OHLC prices are in contract points and volume
is in contracts.

- ``bars_1m(root)``: 1-minute bars of the rates contracts' front and second (as in SEAS-1).
- ``xbars_1m(root)``: 1-minute bars of the previous day's most traded outright of ES, NQ, CL, GC,
  6E, 6J, 07:00-16:00 New York; ``ts`` = minute start, UTC.
- ``sessions()``, ``manifest()``, ``study_dir()``; also ``instruments.parquet``, ``rolls.parquet``,
  ``quality.csv``, ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "xa1"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
CROSS = ("ES", "NQ", "CL", "GC", "6E", "6J")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract) of the rates ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def xbars_1m(root: str) -> pd.DataFrame:
    """1-minute bars of the cross-asset ``root`` (one contract a day), sorted by time."""
    _extract.check_root(root, CROSS)
    return _extract.root_table(study_dir(), "xbars_1m", root)


def sessions() -> pd.DataFrame:
    """CME sessions with bar counts and the regular-session flag."""
    return _extract.sessions(study_dir())
