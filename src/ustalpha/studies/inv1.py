"""Read the INV-1 study data: the CARRY-1 extract, unchanged (holdout rows are absent).

INV-1 tests dealer inventory compensation after coupon settlement
(``research/signals/INV-1/README.md``). It declares the same windows as CARRY-1 (``[inv1]`` in
``configs/holdouts.toml``), so it reads ``data/studies/carry1``: sessions 2010-06-07..2022-12-31 for
ZT, ZF, ZN and ZB; nothing from 2023-01-01 on. See ``ustalpha.studies.carry1`` for the tables.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import carry1

NAME = "inv1"
EXTRACT = carry1.NAME
ROOTS = carry1.ROOTS


def study_dir() -> Path:
    """The extract directory (CARRY-1's)."""
    return carry1.study_dir()


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return carry1.manifest()


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract, all hours) of ``root``, sorted by time."""
    return carry1.bars_1m(root)


def sessions() -> pd.DataFrame:
    """CME sessions with bar counts and first- and last-hour flags."""
    return carry1.sessions()
