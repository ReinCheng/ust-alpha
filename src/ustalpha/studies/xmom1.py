"""Read the XMOM-1 study data: the REB-1 extract, unchanged (holdout rows are absent).

XMOM-1 tests equity-to-bond cross-asset momentum in Treasury futures
(``research/signals/XMOM-1/README.md``). It declares the same windows as REB-1 (``[xmom1]`` in
``configs/holdouts.toml``), so it reads ``data/studies/reb1``: sessions 2010-06-07..2023-03-17;
nothing from 2023-03-18 on. See ``ustalpha.studies.reb1`` for the tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import reb1

NAME = "xmom1"
EXTRACT = reb1.NAME
ROOTS = reb1.ROOTS
CROSS = reb1.CROSS


def study_dir() -> Path:
    """The extract directory (REB-1's)."""
    return reb1.study_dir()


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return reb1.manifest()


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract) of the rates ``root``, sorted by time."""
    return reb1.bars_1m(root)


def xbars_1m(root: str) -> pd.DataFrame:
    """1-minute bars of ES (one contract a day, 07:00-16:00 New York), sorted by time."""
    return reb1.xbars_1m(root)


def sessions() -> pd.DataFrame:
    """CME sessions with bar counts and the regular-session flag."""
    return reb1.sessions()
