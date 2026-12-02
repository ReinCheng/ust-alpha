"""Read the OFI-1 study extract (``scripts/study_extract_ofi1.py``); holdout rows are absent.

OFI-1 tests whether trade-flow imbalance predicts the next minutes' return of Treasury futures
(``research/signals/OFI-1/README.md``). Two spans: 2010-06-07..2022-12-31 (OFI-1L, tick-rule flow
from 1-second bars) and 2025-12-01..2026-11-27 (OFI-1F, true aggressor flow; seen by early quick
tests). Everything from 2023-01-01 to 2025-11-30 is removed.

OHLC prices are in contract points and volume is in contracts. Bar and flow rows cover
the minute starting at ``ts`` (UTC) and are complete at the minute's end.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, 07:00-16:00 New
  York, with ``is_front``; ``ts`` is the bar's start (UTC).
- ``tickflow_1m(root)``: tick-rule buy, sell and unsigned volume per minute and contract.
- ``flow_1m(root)``: true aggressor buy and sell volume per minute (calibration year only).
- ``sessions()``, ``manifest()``. Also in the extract: ``instruments.parquet``, ``rolls.parquet``,
  ``dataset_condition.parquet``, ``quality.csv``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "ofi1"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, spans, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def _table(name: str, root: str) -> pd.DataFrame:
    _extract.check_root(root, ROOTS)
    return _extract.root_table(study_dir(), name, root)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract) of ``root``, sorted by time."""
    return _table("bars_1m", root)


def tickflow_1m(root: str) -> pd.DataFrame:
    """Tick-rule signed volume per minute (front and second contract) of ``root``."""
    return _table("tickflow_1m", root)


def flow_1m(root: str) -> pd.DataFrame:
    """True aggressor volume per minute (front and second contract), calibration year only."""
    return _table("flow_1m", root)


def sessions() -> pd.DataFrame:
    """CME sessions with bar counts and the regular-session flag."""
    return _extract.sessions(study_dir())
