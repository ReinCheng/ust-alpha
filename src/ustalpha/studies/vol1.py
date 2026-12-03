"""Read the VOL-1 study extract (``scripts/study_extract_vol1.py``); holdout rows are absent.

VOL-1 tests option-implied yield skewness against next-month ZN returns
(``research/signals/VOL-1/README.md``). Futures sessions 2010-06-07..2022-12-31 (ZF, ZN); option
rows available before 2023-01-01 00:00 UTC.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``sessions()``: ZN bar count, first and last bar (New York) and first- and last-hour flags.
- ``expiries()``, ``constant_maturity()``: the ZN option panel (see
  ``research/data_reports/zn_option_iv.md``); use ``available_at`` for as-of joins.
- ``manifest()``, ``study_dir()``; also ``instruments.parquet``, ``rolls.parquet``, ``quality.csv``,
  ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "vol1"
ROOTS = ("ZF", "ZN")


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


def expiries() -> pd.DataFrame:
    """Per trade date and option expiry: ATM, straddle and 25-delta smile (``options/expiries``)."""
    return pd.read_parquet(study_dir() / "options" / "expiries.parquet")


def constant_maturity() -> pd.DataFrame:
    """7- and 30-day constant-maturity ATM implied volatility (``options/constant_maturity``)."""
    return pd.read_parquet(study_dir() / "options" / "constant_maturity.parquet")
