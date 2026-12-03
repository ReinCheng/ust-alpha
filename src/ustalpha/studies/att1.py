"""Read the ATT-1 study extract (``scripts/study_extract_att1.py``); holdout rows are absent.

ATT-1 tests pre-release attention and the days after BLS 08:30 releases
(``research/signals/ATT-1/README.md``). Sessions 2010-06-07..2023-12-31; nothing from 2024-01-01 on.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``sessions()``: ZN bar count, first and last bar (New York) and first- and last-hour flags.
- ``events()``: the BLS 08:30 calendar (event, name, date, time_et, source) up to the extract's end.
- ``manifest()``, ``study_dir()``; also ``instruments.parquet``, ``rolls.parquet``, ``quality.csv``,
  ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "att1"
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


def events() -> pd.DataFrame:
    """BLS 08:30 release calendar rows up to the extract's end; ``date`` as a date."""
    e = pd.read_csv(study_dir() / "events.csv")
    e["date"] = pd.to_datetime(e["date"]).dt.date
    return e
