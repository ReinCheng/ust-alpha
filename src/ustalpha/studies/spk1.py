"""Read the SPK-1 study extract (``scripts/study_extract_spk1.py``); holdout rows are absent.

SPK-1 tests Treasury futures around Federal Reserve Board speeches and testimony outside FOMC
blackout periods (``research/signals/SPK-1/README.md``). Futures sessions 2010-06-07..2022-12-31
(ZT, ZF, ZN, ZB, the CARRY-1 extract); speech and calendar rows dated before 2023-01-01.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``speeches()``: one row per Board speech or testimony: ``date`` (New York calendar date, ISO
  string), ``time_et`` (release clock time, New York, ``HH:MM``; ``''`` if none), ``ts_utc``
  (tz-aware UTC instant of ``time_et``; NaT if none), ``time_source`` (``pdf``: the PDF cover's
  "For release on delivery" line with its zone; ``feed``: the site feed's clock, no zone given),
  ``time_flag``, ``time_usable``, ``role`` (Chair, Vice Chair, Vice Chair for Supervision, Governor,
  Staff), ``speaker``, ``title``, ``venue``, ``kind`` (speech, testimony), ``in_blackout``,
  ``blackout_meeting``, ``fomc_statement_day``, ``fomc_minutes_day``, ``prerecorded``, ``url``.
- ``board_calendar()``: the Board's public calendar rows (Speeches, Testimony; 2017 on): ``date``,
  ``time`` (as published, New York), ``type``, ``title``, ``description``, ``location``.
- ``sessions()``, ``rolls()``, ``instruments()``, ``gsw()``, ``effr()``, ``manifest()``,
  ``study_dir()``; also ``quality.csv``, ``dataset_condition.parquet``, ``desk_cost.toml``.
"""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract, carry1

NAME = "spk1"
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


def speeches() -> pd.DataFrame:
    """Board speeches and testimony before 2023 (``speeches/fed_board.parquet``), sorted."""
    return pd.read_parquet(study_dir() / "speeches" / "fed_board.parquet")


def board_calendar() -> pd.DataFrame:
    """The Board calendar's speech and testimony rows before 2023 (strings, New York times)."""
    return pd.read_parquet(study_dir() / "speeches" / "board_calendar.parquet")


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the cut (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
