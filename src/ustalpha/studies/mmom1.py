"""Read the MMOM-1 study extract (``scripts/study_extract_mmom1.py``); holdout rows are absent.

MMOM-1 tests cross-tenor (maturity) momentum: each month, a DV01-neutral basket of ZT, ZF, ZN, ZB
and UB that is long the tenors whose raw (price) excess returns over months t-12..t-2 beat the
cross-section (Durham's ranking) and short the others, held one month
(``research/signals/MMOM-1/README.md``). Futures sessions 2010-06-07..2022-12-31 for the five roots;
GSW curve rows available before 2023-01-01 00:00 UTC; EFFR observations and FOMC calendar rows dated
before 2023.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``rolls()``: front and second contract by root and session (all five roots).
- ``instruments()``: the instrument reference table (ticks, expirations, symbols).
- ``fomc_dates()``: FOMC statement and minutes dates before 2023 (``kind`` as in the config file).
- ``gsw()``: the Fed GSW curve (use ``available_at`` for as-of joins); ``effr()``: EFFR in percent.
- ``sessions()``, ``manifest()``, ``study_dir()``; also ``quality.csv``,
  ``dataset_condition.parquet`` and ``desk_cost.toml`` (the desk's cost per order at USD 3k DV01 for
  each root only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k only).
"""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "mmom1"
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


def fomc_dates() -> pd.DataFrame:
    """FOMC statement and minutes dates before 2023 (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_dates.csv", dtype=str)


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the cut (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
