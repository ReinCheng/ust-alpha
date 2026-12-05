"""Read the pre-holdout TAIL-1 input extract built by `study_extract_tail1.py`."""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract, carry1

NAME = "tail1"
ROOTS = carry1.ROOTS


def study_dir() -> Path:
    """Return the local TAIL-1 extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Return the windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """Return pre-holdout front and second contract bars, UTC, in contract points."""
    return _extract.bars_1m(NAME, ROOTS, root)


def sessions() -> pd.DataFrame:
    """Return CME session dates and bar counts from CARRY-1."""
    return _extract.sessions(study_dir())


def gsw() -> pd.DataFrame:
    """Return GSW curve yields in percent, with UTC `available_at` before the holdout."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """Return EFFR in percent by observation date, published the next Fed business day."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])


def es_tail() -> pd.DataFrame:
    """Return ES month ends with UTC availability, squared-log LJV, and annual decimal IVs."""
    return pd.read_parquet(study_dir() / "es_tail" / "monthly.parquet")
