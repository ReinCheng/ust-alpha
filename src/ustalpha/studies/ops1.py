"""Read the OPS-1 study extract (``scripts/study_extract_ops1.py``); holdout rows are absent.

OPS-1 tests official purchase operations against a DV01-neutral futures pair
(``research/signals/OPS-1/README.md``). Futures sessions 2010-06-07..2022-12-31 for ZT, ZF, ZN, TN,
ZB and UB; the New York Fed's Treasury and agency MBS operation results dated before 2023.

OHLC prices are in contract points and volume is in contracts.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``rolls()``: front and second contract by root and session (all six roots).
- ``instruments()``: the instrument reference table (expirations, symbols).
- ``fed_tsy_ops()``, ``fed_ambs_ops()``: operation results as published (strings); times are New
  York clock times on ``operationDate``; par amounts in USD.
- ``sessions()``, ``gsw()``, ``effr()``, ``manifest()``, ``study_dir()``; also ``quality.csv``,
  ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "ops1"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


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


def rolls() -> pd.DataFrame:
    """Front and second contract per root and session (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """The instrument reference table (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


def fed_tsy_ops() -> pd.DataFrame:
    """The Desk's outright Treasury operations before 2023, as published (all columns strings)."""
    return pd.read_csv(study_dir() / "ops" / "fed_tsy_ops.csv", dtype=str)


def fed_ambs_ops() -> pd.DataFrame:
    """The Desk's agency MBS operations before 2023, as published (all columns strings)."""
    return pd.read_csv(study_dir() / "ops" / "fed_ambs_ops.csv", dtype=str)


def gsw() -> pd.DataFrame:
    """The GSW curve rows available before the cut (``curves/gsw.parquet``)."""
    return pd.read_parquet(study_dir() / "curves" / "gsw.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])
