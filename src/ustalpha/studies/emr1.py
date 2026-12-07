"""Read the EMR-1 study extract (``scripts/study_extract_emr1.py``); holdout rows are absent.

EMR-1 tests the equity month-end reversal in Treasury futures: ZF from the mark on a month's last
session to the mark on the next session, signed against the month's ES return
(``research/signals/EMR-1/README.md``). Sessions 2010-06-07..2023-03-17 (the REB-1 extract's span);
nothing from 2023-03-18 on.

Bar timestamps are UTC interval starts (a bar starting at 16:00 New York opens at the first trade
at or after 16:00:00). OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of ZF or ZN, the session's front and second contract,
  07:00-17:00 New York on weekdays, with ``is_front``; ``session_date`` = CME session.
- ``xbars_1m("ES")``: 1-minute bars of the previous New York day's most traded ES outright,
  07:00-16:00 New York; ``session_date`` = New York date.
- ``rolls()``, ``instruments()``, ``sessions()``, ``manifest()``, ``study_dir()``; also
  ``quality.csv``, ``dataset_condition.parquet`` and ``desk_cost.toml`` (the desk's cost per order
  at USD 3k DV01 for ZF and ZN only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k only).
"""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "emr1"
ROOTS = ("ZF", "ZN")
CROSS = ("ES",)


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract, 07:00-17:00 New York) of ``root``, by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def xbars_1m(root: str) -> pd.DataFrame:
    """1-minute bars of ES (one contract a day, 07:00-16:00 New York), sorted by time."""
    _extract.check_root(root, CROSS)
    return _extract.root_table(study_dir(), "xbars_1m", root)


def sessions() -> pd.DataFrame:
    """CME sessions (ZN) with bar counts and the regular-session flag."""
    return _extract.sessions(study_dir())


def rolls() -> pd.DataFrame:
    """Front and second contract of ZF and ZN per session (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """The instrument reference table (``instruments.parquet``): ticks, expirations, symbols."""
    return pd.read_parquet(study_dir() / "instruments.parquet")
