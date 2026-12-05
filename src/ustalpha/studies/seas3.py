"""Read the SEAS-3 study extract (``scripts/study_extract_seas3.py``); holdout rows are absent.

SEAS-3 tests the annual Treasury return cycle: long ZN through September-November, short through
March-May, flat otherwise and over every month's last three sessions, on 15:00 marks
(``research/signals/SEAS-3/README.md``). Futures sessions 2010-06-07..2022-12-31 for ZT, ZF, ZN and
ZB (the CARRY-1 extract; the holdout is the forward window from 2026-12); GSW curve rows available
before 2023-01-01 00:00 UTC; EFFR observations dated before 2023-01-01.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``rolls()``: front and second contract by root and session.
- ``instruments()``: the instrument reference table (ticks, expirations, symbols).
- ``sessions()``, ``gsw()``, ``effr()``, ``manifest()``, ``study_dir()``; also ``quality.csv``,
  ``dataset_condition.parquet`` and ``desk_cost.toml`` (the desk's cost per order at USD 3k DV01 for
  each root only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k only).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "seas3"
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


def rolls() -> pd.DataFrame:
    """Front and second contract per root and session (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """The instrument reference table (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the cut (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
