"""Read the INTL-1 study extract (``scripts/study_extract_intl1.py``); holdout rows are absent.

INTL-1 tests the US-foreign 10-year spread (``research/signals/INTL-1/README.md``). Extract: the
CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars, all hours, 2010-06-07..2022-12-31; GSW rows available
before 2023; EFFR before 2023) plus German, UK and Japanese 10-year yields dated before 2023 and
annual GDP in USD. See ``ustalpha.studies.carry1`` for the tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "intl1"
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


def foreign_yield(name: str) -> pd.DataFrame:
    """A foreign 10-year yield (percent) by date: ``bund10``, ``gilt10`` or ``jgb10``."""
    if name not in ("bund10", "gilt10", "jgb10"):
        raise ValueError(f"unknown series {name!r}")
    return pd.read_csv(study_dir() / "intl" / f"{name}.csv", parse_dates=["date"])


def gdp_usd() -> pd.DataFrame:
    """Annual nominal GDP in current USD (year, country, gdp_usd) for DEU, JPN, GBR."""
    return pd.read_csv(study_dir() / "intl" / "gdp_usd.csv")
