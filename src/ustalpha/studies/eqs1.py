"""Read the EQS-1 study extract (``scripts/study_extract_eqs1.py``); holdout rows are absent.

EQS-1 tests whether equity sell-offs predict unpriced Fed easing: after a month in which ES fell,
buy the STIR contract about four quarters out (eight at the zero lower bound), sized by the fall,
for three months (``research/signals/EQS-1/README.md``). Sessions 2010-06-01..2022-12-30; nothing
dated 2023 or later.

OHLC prices are in contract points and volume is in contracts. STIR prices are 100 minus a rate in
percent, so 0.01 point is 1 bp of rate.

- ``bars_1m(root)``: 1-minute bars starting 14:00-14:59 New York only. ES and ZT: the session's
  front and second contract with ``is_front``; GE, SR3 (quarterly) and ZQ (monthly): every outright
  contract. ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``settlements(root)``: CME daily settlements of the GE, SR3 and ZQ outrights (``trade_date``,
  ``settle_px``, ``settle_at``, ``settle_final``).
- ``rolls()``: front and second contract by session for ES and ZT.
- ``instruments()``: outright definitions of the five roots (ticks, expirations, first and last
  seen); match by id, symbol and date together.
- ``effr()``: EFFR observations (percent) dated before 2022-12-30, by observation date (published
  about 09:00 New York the next business day).
- ``core_cpi()``: core CPI index (FRED CPILFESL, latest vintage) for reference months to 2022-11.
- ``fomc_events()``, ``fomc_dates()``: FOMC calendar rows before 2023 (strings, as published).
- ``target_range()``: target-range changes effective before 2023 (Federal Reserve table).
- ``manifest()``, ``study_dir()``; also ``quality.csv`` and ``desk_cost.toml`` (the desk's cost per
  order at USD 3k DV01 for ZT only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k only).

The contract-map helpers encode the pre-registration's definition 7 so every study resolves the
same contract.
"""

import datetime as dt
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from ustalpha.studies import _extract

NAME = "eqs1"
FRONT_ROOTS = ("ES", "ZT")
STIR_ROOTS = ("GE", "SR3", "ZQ")
ROOTS = FRONT_ROOTS + STIR_ROOTS
#: The last decision session traded in GE; later decisions use SR3 (README definition 7).
LAST_GE_DECISION = dt.date(2022, 3, 31)
#: Month offsets of the IMM named month: four quarters out, and eight at EFFR below the floor.
FOUR_QUARTERS = (9, 10, 11)
EIGHT_QUARTERS = (21, 22, 23)
EFFR_FLOOR_PCT = 1.00
CORE_CPI_LIMIT_PCT = 3.0
IMM_MONTHS = (3, 6, 9, 12)


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars starting 14:00-14:59 New York of ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def settlements(root: str) -> pd.DataFrame:
    """CME daily settlements of the outright contracts of a STIR root (GE, SR3 or ZQ)."""
    _extract.check_root(root, STIR_ROOTS)
    s = pd.read_parquet(study_dir() / "settlements.parquet")
    return s[s["root"] == root].reset_index(drop=True)


def rolls() -> pd.DataFrame:
    """Front and second contract per session for ES and ZT (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """Outright definitions of the five roots (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])


def core_cpi() -> pd.DataFrame:
    """Core CPI index by reference month (``date`` = first day of the month)."""
    return pd.read_csv(study_dir() / "macro" / "core_cpi.csv", parse_dates=["date"])


def fomc_events() -> pd.DataFrame:
    """FOMC statements before 2023 with release times and flags (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_events.csv", dtype=str)


def fomc_dates() -> pd.DataFrame:
    """FOMC statement and minutes dates before 2023 (all columns strings)."""
    return pd.read_csv(study_dir() / "calendars" / "fomc_dates.csv", dtype=str)


def target_range() -> pd.DataFrame:
    """Fed funds target-range changes effective before 2023 (``effective_date`` and range, %)."""
    return pd.read_csv(
        study_dir() / "calendars" / "fed_target_range.csv", parse_dates=["effective_date"]
    )


def named_month(year: int, month: int, offsets: Sequence[int]) -> tuple[int, int]:
    """The IMM month (Mar, Jun, Sep, Dec) among ``month + offsets`` of ``year``.

    Args:
        year: year of the decision month.
        month: decision month, 1-12.
        offsets: three consecutive month offsets, e.g. ``FOUR_QUARTERS`` (9, 10, 11).

    Returns:
        ``(year, month)`` of the contract's named month (start of its reference quarter).

    Raises:
        ValueError: if the offsets do not contain exactly one IMM month.
    """
    if not 1 <= month <= 12:
        msg = f"month must be 1-12, got {month}"
        raise ValueError(msg)
    hits = [divmod(year * 12 + month - 1 + k, 12) for k in offsets]
    imm = [(y, m0 + 1) for y, m0 in hits if m0 + 1 in IMM_MONTHS]
    if len(imm) != 1:
        msg = f"offsets {tuple(offsets)} give {len(imm)} IMM months; need exactly one"
        raise ValueError(msg)
    return imm[0]


def stir_root(decision: dt.date) -> str:
    """The quarterly STIR root traded for a decision session: GE to 2022-03-31, SR3 after."""
    return "GE" if decision <= LAST_GE_DECISION else "SR3"


def expiry_month(root: str, named: tuple[int, int]) -> tuple[int, int]:
    """The (year, month) in which a contract named ``named`` expires.

    GE and ZQ expire in their named month; SR3 expires three months after it, at the end of its
    reference quarter. So GE and SR3 with the same named month cover the same reference quarter.
    """
    _extract.check_root(root, STIR_ROOTS)
    y, m = named
    if root == "SR3":
        y, m0 = divmod(y * 12 + m - 1 + 3, 12)
        return y, m0 + 1
    return y, m
