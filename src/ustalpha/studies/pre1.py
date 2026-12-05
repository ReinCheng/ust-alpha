"""Read the PRE-1 study extract (``scripts/study_extract_pre1.py``); holdout rows are absent.

PRE-1 tests the ZN drift before 10:00 ET releases (``research/signals/PRE-1/README.md``). Extract:
the CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars with ``is_front``, all hours, 2010-06-07..
2022-12-31) plus every ZN and ZF 1-second bar and every ES 1-minute bar (all contracts) whose start
lies in 09:25-10:34:59 New York on weekdays before 2023, and the rule-based 10:00 release calendar.
``ts_event`` is the bar start (UTC). See ``ustalpha.studies.carry1`` for the copied tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "pre1"
SECOND_ROOTS = ("ZN", "ZF")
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


def bars_1s(root: str) -> pd.DataFrame:
    """1-second bars of ``root`` (ZN or ZF), all contracts, 09:25-10:35 New York, by start time."""
    _extract.check_root(root, SECOND_ROOTS)
    return _extract.root_table(study_dir(), "bars_1s", root)


def bars_es_1m() -> pd.DataFrame:
    """ES 1-minute bars, all contracts, 09:25-10:35 New York, by start time."""
    return pd.read_parquet(study_dir() / "bars_es_1m" / "part.parquet")


def events() -> pd.DataFrame:
    """The rule-based 10:00 release calendar (event, name, date, time_et, rule, rule_status)."""
    return pd.read_csv(study_dir() / "events" / "us_1000_rule_releases.csv", parse_dates=["date"])
