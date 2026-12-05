"""Read the OPX-1 study extract (``scripts/study_extract_opx1.py``); holdout rows are absent.

OPX-1 tests whether ZN is pulled toward the strike with the largest open interest of the expiring
option series between 10:00 and the 15:00 ET settlement (``research/signals/OPX-1/README.md``).
Futures sessions 2010-06-07..2022-12-31 (the CARRY-1 extract); option open interest of series that
expire before 2023-01-01.

OHLC prices are in contract points, volume and open interest in contracts, strikes in points.

- ``bars_1m(root)``: 1-minute bars of the session's front and second contract, ALL hours, with
  ``is_front``; ``ts`` = minute start, UTC; ``session_date`` = CME session (ZT, ZF, ZN, ZB).
- ``underlying_1m(family)``: 1-minute bars 09:00-15:30 New York of each expiring series' own
  underlying contract (which may be neither front nor second), on its expiry session and the
  sessions up to 16 calendar days after it; ``underlying_id`` and ``underlying`` name the contract.
- ``option_oi(family)``: open interest by strike and side of every expiring series on the trade
  dates of the 14 calendar days before its expiry date (never the expiry date itself), strikes
  within 1.5 points of that trade date's underlying settlement; first-received ``open_interest``
  with ``available_at``, and ``open_interest_last`` with ``last_changed_at``.
- ``expiries()``: one row per series (family, root, series, ``expiry_date``, underlying, weekday
  label, listed strikes, modal strike step).
- ``bls_0830()``, ``fomc_events()``, ``fomc_dates()``, ``auctions()``: the public calendars dated
  before 2023, as in ``configs/``.
- ``sessions()``, ``rolls()``, ``instruments()``, ``manifest()``, ``study_dir()``; also
  ``quality.csv``, ``dataset_condition.parquet``, ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "opx1"
ROOTS = ("ZT", "ZF", "ZN", "ZB")
FAMILIES = ("ZN", "ZF")


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, sources and row counts of the extract."""
    return _extract.manifest(NAME)


def _check_family(family: str) -> None:
    if family not in FAMILIES:
        msg = f"unknown option family {family!r}; have {FAMILIES}"
        raise ValueError(msg)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front and second contract, all hours) of ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def underlying_1m(family: str) -> pd.DataFrame:
    """1-minute bars of the expiring series' own underlying contracts (``family`` ZN or ZF)."""
    _check_family(family)
    return _extract.root_table(study_dir(), "underlying_1m", family)


def option_oi(family: str) -> pd.DataFrame:
    """Open interest by strike and side of the expiring series before expiry (ZN or ZF)."""
    _check_family(family)
    return _extract.root_table(study_dir(), "option_oi", family)


def expiries() -> pd.DataFrame:
    """The option series table (one row per family, root, series, expiry and underlying)."""
    return pd.read_parquet(study_dir() / "expiries.parquet")


def sessions() -> pd.DataFrame:
    """CME sessions (ZN) with bar counts and first- and last-hour flags."""
    return _extract.sessions(study_dir())


def rolls() -> pd.DataFrame:
    """Front and second contract per root and session (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """The instrument reference table (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


def _calendar(name: str, date_col: str = "date") -> pd.DataFrame:
    return pd.read_csv(study_dir() / "calendars" / name, parse_dates=[date_col])


def bls_0830() -> pd.DataFrame:
    """BLS 08:30 releases (CPI, PPI, employment, import prices, ECI) dated before 2023."""
    return _calendar("us_bls_0830.csv")


def fomc_events() -> pd.DataFrame:
    """FOMC statements (scheduled and unscheduled) with New York times, dated before 2023."""
    return _calendar("fomc_events.csv")


def fomc_dates() -> pd.DataFrame:
    """FOMC statement and minutes days (``kind``) dated before 2023."""
    return _calendar("fomc_dates.csv")


def auctions() -> pd.DataFrame:
    """Treasury note and bond auctions (Fiscal Data) dated before 2023."""
    return _calendar("treasury_auctions_notes_bonds.csv", "auction_date")
