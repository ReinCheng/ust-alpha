"""Read the frozen SUP-1 extract built from CARRY-1 and monthly supply."""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract, carry1

NAME = "sup1"
ROOTS = carry1.ROOTS


def study_dir() -> Path:
    """Return the local or worker SUP-1 extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Return source spans, sample windows and row counts."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """Return CARRY-1 one-minute bars in native points with UTC bar starts."""
    return _extract.bars_1m(NAME, ROOTS, root)


def sessions() -> pd.DataFrame:
    """Return the CARRY-1 CME session coverage metadata."""
    return _extract.sessions(study_dir())


def gsw() -> pd.DataFrame:
    """Return CARRY-1 GSW yields in percent with UTC availability times."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """Return CARRY-1 EFFR in percent by observation date."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])


def supply() -> pd.DataFrame:
    """Return monthly supply in USD with UTC release and observation dates.

    Each row's TYE uses a curve available at ``mspd_published``. The GDP and ratios
    are usable at the monthly study decision following MSPD publication.
    """
    return pd.read_parquet(study_dir() / "supply" / "monthly.parquet")
