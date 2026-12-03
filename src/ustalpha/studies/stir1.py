"""Read the STIR-1 study extract (``scripts/study_extract_stir1.py``); holdout rows are absent.

STIR-1 tests the SOFR-EFFR funding basis in SR1-ZQ futures (``research/signals/STIR-1/README.md``).
The extract holds daily settlements of outright one-month SOFR (SR1) and 30-day Fed funds (ZQ)
futures to 2024-11-29 and the final settlements of contract months to 2024-11.

Settlement prices are in contract points (100 minus the rate in percent). Dates label the trade or
observation date; a fixing for day d is published the next business day.

- ``settle(root)``: one row per contract and trade date (``is_final`` marks the final settlement).
- ``macro(series)``: ``effr`` and ``sofr`` (daily, percent) and ``rrp`` (overnight reverse repo
  balances, USD billion), cut at the holdout.
- ``manifest()``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "stir1"
ROOTS = ("SR1", "ZQ")
SERIES = ("effr", "sofr", "rrp")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows and row counts of the extract."""
    return _extract.manifest(NAME)


def settle(root: str) -> pd.DataFrame:
    """Daily and final settlements of ``root`` (SR1 or ZQ), sorted by expiration and date."""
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
