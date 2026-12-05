"""Read the VVR-1 extract, including the copied CARRY-1 tables and equity futures inputs."""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract, carry1

NAME = "vvr1"
ROOTS = carry1.ROOTS
EQUITY_ROOTS = ("ES", "MES", "NQ", "YM", "RTY")


def study_dir() -> Path:
    """Directory of the VVR-1 extract."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Sources, windows and table coverage of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """Copied CARRY-1 front and second bars in contract points, with UTC minute starts."""
    return _extract.bars_1m(NAME, ROOTS, root)


def sessions() -> pd.DataFrame:
    """Copied CARRY-1 ZN session dates, coverage and last-hour flags."""
    return _extract.sessions(study_dir())


def gsw() -> pd.DataFrame:
    """Copied GSW curve in percent, with UTC publication time for as-of joins."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """Copied EFFR in percent by observation date, usable next New York business day."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])


def equity_daily(root: str) -> pd.DataFrame:
    """One row per equity session, with same-contract marks in points and volume in contracts.

    The volume covers 18:00 to 17:00 New York. The complete row is usable from
    ``available_at`` (UTC). The optional RTY root is included when held in the extract.
    """
    _extract.check_root(root, EQUITY_ROOTS)
    rows = pd.read_parquet(study_dir() / "equity" / "daily.parquet", filters=[("root", "=", root)])
    if rows.empty:
        msg = f"equity root {root!r} has no sessions in the VVR-1 extract"
        raise ValueError(msg)
    return rows.sort_values("session_date", ignore_index=True)
