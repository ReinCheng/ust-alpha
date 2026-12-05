"""Read the ONI-1 study extract (``scripts/study_extract_oni1.py``); holdout rows are absent.

ONI-1 tests whether an extreme US-afternoon order imbalance reverses overnight
(``research/signals/ONI-1/README.md``). Extract: the CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars,
all hours, 2010-06-07..2022-12-31) plus OFI-1's tick-rule flow per minute (07:00-16:00 New York) for
ZT, ZF, ZN, ZB and UB, sessions before 2023. Flow rows cover the minute starting at ``ts`` (UTC).
See ``ustalpha.studies.carry1`` and ``ustalpha.studies.ofi1`` for the tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "oni1"
FLOW_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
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


def tickflow_1m(root: str) -> pd.DataFrame:
    """Tick-rule buy, sell and unsigned volume per minute and contract of ``root`` (07:00-16:00)."""
    _extract.check_root(root, FLOW_ROOTS)
    return _extract.root_table(study_dir(), "tickflow_1m", root)
