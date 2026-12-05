"""Read the AUC-2 study extract (``scripts/study_extract_auc2.py``); holdout rows are absent.

AUC-2 tests the multi-day long-end auction concession: short UB (30-year auctions) or ZB (20-year
auctions) against ZN, DV01-neutral, from the 15:00 mark five sessions before the auction to the
15:00 mark of auction day (``research/signals/AUC-2/README.md``). Futures sessions
2010-06-07..2022-12-31 for ZT, ZF, ZN, ZB and UB; auction and FOMC calendar rows dated before 2023.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``rolls()``: front and second contract by root and session (all five roots).
- ``instruments()``: the instrument reference table (ticks, expirations, symbols).
- ``auctions()``: Treasury note and bond auction rows dated before 2023 (every tenor), as published
  (strings; ``closing_time_comp`` is a New York clock time on ``auction_date``).
- ``fomc_dates()``: FOMC statement and minutes dates before 2023 (``kind`` as in the config file).
- ``sessions()``, ``gsw()``, ``effr()``, ``manifest()``, ``study_dir()``; also ``quality.csv``,
  ``dataset_condition.parquet`` and ``desk_cost.toml`` (the desk's cost per order at USD 3k DV01 for
  each root only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k only).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "auc2"
ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")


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


def auctions() -> pd.DataFrame:
    """Note and bond auctions dated before 2023, as published (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)


def fomc_dates() -> pd.DataFrame:
    """FOMC statement and minutes dates before 2023 (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_dates.csv", dtype=str)


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the cut (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
