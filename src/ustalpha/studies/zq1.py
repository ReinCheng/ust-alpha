"""Read the ZQ-1 study extract (``scripts/study_extract_zq1.py``); holdout rows are absent.

ZQ-1 tests the risk premium in Fed funds futures (``research/signals/ZQ-1/README.md``). The extract
holds daily settlements of outright 30-day Fed funds (ZQ) and 3-month SOFR (SR3) futures to
2022-12-30 and the final settlements of contracts expiring by 2022-12-31.

Settlement prices are in contract points. Dates label the trade or observation period.

- ``settle(root)``: one row per contract and trade date (``is_final`` marks the final settlement).
- ``macro(series)``: ``effr`` and ``sofr`` (daily, percent) and ``payems`` (monthly, thousands,
  latest vintage), cut at the holdout.
- ``manifest()``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "zq1"
ROOTS = ("ZQ", "SR3")
SERIES = ("effr", "sofr", "payems")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows and row counts of the extract."""
    return _extract.manifest(NAME)


def settle(root: str) -> pd.DataFrame:
    """Daily and final settlements of ``root`` (ZQ or SR3), sorted by expiration and date."""
    _extract.check_root(root, ROOTS)
    s = pd.read_parquet(study_dir() / "settle.parquet")
    return s[s["root"] == root].reset_index(drop=True)


def macro(series: str) -> pd.DataFrame:
    """One macro series: columns ``date`` and ``value``."""
    if series not in SERIES:
        msg = f"unknown series {series!r}; have {SERIES}"
        raise ValueError(msg)
    m = pd.read_parquet(study_dir() / "macro.parquet")
    return m[m["series"] == series][["date", "value"]].reset_index(drop=True)
