"""Read the CARRY-1 study extract (``scripts/study_extract_carry1.py``); holdout rows are absent.

CARRY-1 tests 2s10s futures curve carry (``research/signals/CARRY-1/README.md``). Futures sessions
2010-06-07..2022-12-31 (ZT, ZF, ZN, ZB); GSW curve rows available before 2023-01-01 00:00 UTC; EFFR
observations dated before 2023-01-01.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``sessions()``: ZN bar count, first and last bar (New York) and first- and last-hour flags.
- ``gsw()``: the Fed GSW curve as parsed by ``ustalpha.data.gsw.load_gsw_curve`` (use
  ``available_at`` for as-of joins; ``zero_yield`` and ``carry_rolldown_bp`` work on it).
- ``effr()``: EFFR in percent by observation date (usable from the next New York business day).
- ``manifest()``, ``study_dir()``; also ``instruments.parquet``, ``rolls.parquet``, ``quality.csv``,
  ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "carry1"
ROOTS = ("ZT", "ZF", "ZN", "ZB")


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


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the holdout (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
