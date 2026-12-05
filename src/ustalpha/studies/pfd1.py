"""Read the PFD-1 study extract (``scripts/study_extract_pfd1.py``); holdout rows are absent.

PFD-1 tests post-FOMC drift: after each scheduled FOMC statement, hold ZN for 20 sessions in the
direction of the 2-year yield's move over the meeting, sized by its scale
(``research/signals/PFD-1/README.md``). Futures sessions 2010-06-07..2022-12-30 for ZT, ZF, ZN and
ZB (the CARRY-1 extract); FOMC calendar rows dated before 2023.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``rolls()``: front and second contract by root and session.
- ``instruments()``: the instrument reference table (ticks, expirations, symbols).
- ``fomc_events()``: FOMC statements before 2023 with ``statement_et`` (New York clock time on
  ``date``), ``scheduled``, ``sep`` and ``press_conference_et`` (strings, as published).
- ``fomc_dates()``: FOMC statement and minutes dates before 2023 (``kind`` as in the config file).
- ``sessions()``, ``gsw()``, ``effr()``, ``manifest()``, ``study_dir()``; also ``quality.csv``,
  ``dataset_condition.parquet`` and ``desk_cost.toml`` (the desk's cost per order at USD 3k DV01 for
  each root only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k only).
"""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract, carry1

NAME = "pfd1"
ROOTS = carry1.ROOTS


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


def fomc_events() -> pd.DataFrame:
    """FOMC statements before 2023 with release times and flags (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_events.csv", dtype=str)


def fomc_dates() -> pd.DataFrame:
    """FOMC statement and minutes dates before 2023 (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_dates.csv", dtype=str)


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the cut (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
