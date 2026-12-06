"""Read the LIQ-1 study extract (``scripts/study_extract_liq1.py``); holdout rows are absent.

LIQ-1 sizes two survivors' liquidity-provision fades by the lagged VIX relative to its trailing
one-year median (``research/signals/LIQ-1/README.md``): H1 the ONI-1 overnight ZN fade, H2
(reported) the OFI-1b ten-minute ZF fade. Sessions 2010-06-07..2022-12-31 only; VIX closes and
FOMC calendar rows dated before 2023.

The top level is the ONI-1 extract unchanged (``ustalpha.studies.oni1`` reads it when
``USTALPHA_DATA_DIR`` points here), plus the VIX and the calendars. ``ofi1/`` is the OFI-1
extract cut to sessions before 2023 (point ``USTALPHA_DATA_DIR`` at it to run
``ustalpha.studies.ofi1`` code). OHLC prices are in contract points, volume in contracts; bar and
flow rows cover the minute starting at ``ts`` (UTC) and are complete at the minute's end.

- ``bars_1m(root)``: ZT, ZF, ZN, ZB 1-minute bars, front and second contract, ALL hours.
- ``tickflow_1m(root)``: tick-rule buy, sell and unsigned volume per minute, ZT-UB, 07:00-16:00.
- ``ofi1_bars_1m(root)``, ``ofi1_tickflow_1m(root)``, ``ofi1_sessions()``: the OFI-1 tables (ZT,
  ZF, ZN, ZB, UB; 07:00-16:00 New York).
- ``vix()``: the CBOE VIX close by observation date (FRED ``VIXCLS``, index points, 1990-2022).
  The close is after 16:00 New York: the value dated d is known only after 16:00 on d.
- ``fomc_events()``, ``fomc_dates()``, ``sessions()``, ``rolls()``, ``instruments()``,
  ``manifest()``; ``desk_cost.toml`` (here and in ``ofi1/``) holds the desk's cost per order at
  USD 3k DV01 for each root only (``ustalpha.eval.desk_cost.load``; it refuses any other size).
"""

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "liq1"
ROOTS = ("ZT", "ZF", "ZN", "ZB")
FLOW_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
OFI_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
COST_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def ofi1_dir() -> Path:
    """The OFI-1b sub-extract (``ofi1/``), a valid ``USTALPHA_DATA_DIR`` for OFI-1 code."""
    return study_dir() / "ofi1"


def manifest() -> dict[str, Any]:
    """Windows, sources, VIX span and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract, all hours) of ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def tickflow_1m(root: str) -> pd.DataFrame:
    """Tick-rule buy, sell and unsigned volume per minute and contract of ``root`` (07:00-16:00)."""
    _extract.check_root(root, FLOW_ROOTS)
    return _extract.root_table(study_dir(), "tickflow_1m", root)


def sessions() -> pd.DataFrame:
    """CME sessions (ZN) with bar counts and first- and last-hour flags."""
    return _extract.sessions(study_dir())


def rolls() -> pd.DataFrame:
    """Front and second contract per root and session (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """The instrument reference table (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


def vix() -> pd.DataFrame:
    """VIX close (index points) by observation date, dates before 2023; ``date`` is naive."""
    return pd.read_csv(study_dir() / "macro" / "vix.csv", parse_dates=["date"])


def fomc_events() -> pd.DataFrame:
    """FOMC statement events dated before 2023 (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_events.csv", dtype=str)


def fomc_dates() -> pd.DataFrame:
    """FOMC statement and minutes dates before 2023 (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_dates.csv", dtype=str)


def ofi1_bars_1m(root: str) -> pd.DataFrame:
    """OFI-1 1-minute bars (front and second contract, 07:00-16:00 New York) of ``root``."""
    _extract.check_root(root, OFI_ROOTS)
    return _extract.root_table(ofi1_dir(), "bars_1m", root)


def ofi1_tickflow_1m(root: str) -> pd.DataFrame:
    """OFI-1 tick-rule flow per minute and contract (07:00-16:00 New York) of ``root``."""
    _extract.check_root(root, OFI_ROOTS)
    return _extract.root_table(ofi1_dir(), "tickflow_1m", root)


def ofi1_sessions() -> pd.DataFrame:
    """OFI-1 sessions (ZN bar counts, regular-session flag), before 2023."""
    return _extract.sessions(ofi1_dir())
