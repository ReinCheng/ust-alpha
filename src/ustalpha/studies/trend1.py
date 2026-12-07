"""Read the frozen TREND-1 extract (``scripts/study_extract_trend1.py``).

Layout of an L0 extract: 1-minute bars per root, all hours, with ``session_date``,
``instrument_id`` and ``symbol`` (every listed contract for ZT ZF ZN TN ZB UB, the front only for
ES); ``rolls.parquet`` (front and second contract per session, by volume); ``desk_cost.toml``
(desk-v1 at USD 3k DV01 only) and ``MANIFEST.json``. Sessions from 2010-06-07 up to, not
including, the ``[trend1]`` holdout start (2023-01-01).
"""

from pathlib import Path
from typing import Any, Final

import pandas as pd

from ustalpha.studies import _extract

NAME: Final = "trend1"
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB", "ES")


def study_dir() -> Path:
    """Return the local or worker TREND-1 extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Return span, roots and row counts."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """Return the 1-minute bars of ``root`` (native points, UTC bar starts; see the module note)."""
    return _extract.bars_1m(NAME, ROOTS, root)


def rolls() -> pd.DataFrame:
    """Return the front and second contract of each root and session."""
    return pd.read_parquet(study_dir() / "rolls.parquet")
