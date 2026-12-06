"""Read the SEP-1 study extract (``scripts/study_extract_sep1.py``); holdout rows are absent.

SEP-1 tests whether STIR futures keep converging toward a fresh median dot after each Summary of
Economic Projections (H1), and DOT-1, its H2, whether they keep moving away from a dot that has
gone stale six weeks later (``research/signals/SEP-1/README.md``). Sessions 2010-06-01..2022-12-30;
nothing dated 2023 or later. The extract is the EQS-1 extract without ES and core CPI, plus the SEP
median table.

OHLC prices are in contract points and volume is in contracts. STIR prices are 100 minus a rate in
percent, so 0.01 point is 1 bp of rate.

- ``bars_1m(root)``: 1-minute bars starting 14:00-14:59 New York only. ZT: the session's front and
  second contract with ``is_front``; GE, SR3 (quarterly) and ZQ (monthly): every outright contract.
  ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``settlements(root)``: CME daily settlements of the GE, SR3 and ZQ outrights.
- ``rolls()``: front and second ZT contract by session (also the session grid of the study).
- ``instruments()``: outright definitions (ticks, expirations); match by id, symbol and date.
- ``effr()``: EFFR (percent) by observation date, dated before 2022-12-30.
- ``fomc_events()``, ``fomc_dates()``, ``target_range()``: as in ``ustalpha.studies.eqs1``.
- ``sep_medians()``: the SEP median table (``configs/calendars/sep_medians.csv``), releases
  before 2023.
- ``manifest()``, ``study_dir()``; also ``quality.csv`` and ``desk_cost.toml`` (ZT at USD 3k DV01
  only; secondary S4).

The helpers below encode the pre-registration's definitions 2-6 so every study resolves the same
events, dots and contracts.
"""

import datetime as dt
import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.studies import _extract, eqs1

NAME = "sep1"
FRONT_ROOTS = ("ZT",)
STIR_ROOTS = eqs1.STIR_ROOTS
ROOTS = FRONT_ROOTS + STIR_ROOTS
#: |gap| at which the position reaches one unit (USD 3k DV01), bp of rate (definition 5).
GAP_SCALE_BP = 25.0
#: DOT-1 (H2) decides this many sessions after the statement session (definition 6).
DOT_LAG_SESSIONS = 30
#: DOT-1 is skipped when fewer sessions than this remain to the exit (definition 6).
DOT_MIN_REMAINING = 10
#: Trailing window of the basis and EFFR adjustments, in settlement days (definition 4).
BASIS_DAYS = 60
BASIS_MIN_DAYS = 40
MEDIAN_COLUMNS = ("median_y0_pct", "median_y1_pct", "median_y2_pct")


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
    """Front and second ZT contract per session (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """Outright definitions of ZT, GE, SR3 and ZQ (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


def effr() -> pd.DataFrame:
    """EFFR (percent) by observation date (``macro/effr.csv``)."""
    return pd.read_csv(study_dir() / "macro" / "effr.csv", parse_dates=["date"])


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


def sep_medians() -> pd.DataFrame:
    """SEP median dots by release (``calendars/sep_medians.csv``; ``release_date`` as a date)."""
    return read_sep_medians(study_dir() / "calendars" / "sep_medians.csv")


def read_sep_medians(path: Path) -> pd.DataFrame:
    """Read a SEP median table (``#`` comment lines; one row per release, sorted by date).

    Raises:
        ValueError: if a median column is missing or release dates repeat.
    """
    x = pd.read_csv(path, comment="#", dtype={"release_date": str, "source": str})
    missing = {"release_date", "year0", *MEDIAN_COLUMNS} - set(x.columns)
    if missing:
        msg = f"{path.name}: columns {sorted(missing)} missing"
        raise ValueError(msg)
    x["release_date"] = pd.to_datetime(x["release_date"]).dt.date
    if x["release_date"].duplicated().any():
        msg = f"{path.name}: repeated release dates"
        raise ValueError(msg)
    return x.sort_values("release_date").reset_index(drop=True)


def dot_pct(medians: pd.DataFrame, release: dt.date, year: int) -> float | None:
    """The median dot (percent) published on ``release`` for the end of ``year``.

    Returns None when that release has no projection for ``year`` (beyond its last year, or
    before its first).
    """
    row = medians.loc[medians["release_date"] == release]
    if len(row) != 1:
        msg = f"no single SEP release on {release}"
        raise ValueError(msg)
    k = year - int(row["year0"].item())
    if not 0 <= k < len(MEDIAN_COLUMNS):
        return None
    v = row[MEDIAN_COLUMNS[k]].item()
    return None if pd.isna(v) else float(v)


def stale_dot_pct(medians: pd.DataFrame, release: dt.date, year: int) -> float | None:
    """The previous release's median dot for the end of ``year`` (benchmark (c)); None if absent."""
    earlier = medians.loc[medians["release_date"] < release, "release_date"]
    if earlier.empty:
        return None
    return dot_pct(medians, earlier.max(), year)


def target_contract(entry: dt.date, year: int) -> tuple[str, tuple[int, int], tuple[int, int]]:
    """Root, named month and expiry month of the quarterly contract for a year-end dot.

    The contract is named December of ``year`` (reference quarter from the third Wednesday of
    December to that of March); GE for entries to 2022-03-31 and SR3 after (EQS-1's splice).
    """
    root = eqs1.stir_root(entry)
    named = (year, 12)
    return root, named, eqs1.expiry_month(root, named)


def basis_named_month(day: dt.date) -> tuple[int, int]:
    """The quarterly contract used for the basis on ``day``: IMM month in month + 1..3."""
    return eqs1.named_month(day.year, day.month, (1, 2, 3))


def basis_zq_months(named: tuple[int, int]) -> tuple[tuple[int, int], tuple[int, int]]:
    """The two ZQ calendar months inside the reference quarter of a contract named ``named``."""
    y, m = named
    first = divmod(y * 12 + m, 12)
    second = divmod(y * 12 + m + 1, 12)
    return (first[0], first[1] + 1), (second[0], second[1] + 1)


def target_midpoint_pct(changes: pd.DataFrame, day: dt.date) -> float:
    """Midpoint (percent) of the target range in force on ``day`` (changes effective on or before).

    Raises:
        ValueError: if no change is effective on or before ``day``.
    """
    eff = pd.to_datetime(changes["effective_date"]).dt.date
    on = changes.loc[eff <= day]
    if on.empty:
        msg = f"no target range in force on {day}"
        raise ValueError(msg)
    last = on.sort_values("effective_date").iloc[-1]
    return (float(last["lower_pct"]) + float(last["upper_pct"])) / 2


def gap_weight(gap_bp: float) -> float:
    """Position in units (USD 3k DV01): clip(gap / 25 bp, -1, 1); positive = short futures."""
    return float(np.clip(gap_bp / GAP_SCALE_BP, -1.0, 1.0))


@dataclass(frozen=True, slots=True, kw_only=True)
class SepEvent:
    """Sessions of one SEP release on the session grid (definition 2)."""

    release: dt.date
    statement: dt.date
    pre: dt.date
    entry: dt.date
    exit: dt.date | None
    dot_decision: dt.date | None


def sep_events(sessions: Sequence[dt.date], releases: Sequence[dt.date]) -> list[SepEvent]:
    """Statement, pre-release, entry, exit and DOT-1 decision sessions of each SEP release.

    Args:
        sessions: the session grid (sorted, unique dates).
        releases: SEP release (statement) dates, sorted.

    Returns:
        One event per release. ``statement`` = the first session on or after the release date;
        ``pre`` = the session before it; ``entry`` = the session after it; ``exit`` = the session
        before the next release's statement session (None for the last release or past the
        grid); ``dot_decision`` = ``DOT_LAG_SESSIONS`` sessions after the statement session when
        at least ``DOT_MIN_REMAINING`` sessions remain to ``exit``, else None.

    Raises:
        ValueError: if the grid is not sorted and unique, or a release has no surrounding sessions.
    """
    grid = list(sessions)
    if any(b <= a for a, b in itertools.pairwise(grid)):
        msg = "sessions must be sorted and unique"
        raise ValueError(msg)
    pos = pd.Index(grid)

    def first_on_or_after(d: dt.date) -> int | None:
        i = int(pos.searchsorted(d, side="left"))
        return i if i < len(grid) else None

    out: list[SepEvent] = []
    for k, rel in enumerate(releases):
        t = first_on_or_after(rel)
        if t is None or t == 0 or t + 1 >= len(grid):
            msg = f"release {rel} has no pre-release or entry session on the grid"
            raise ValueError(msg)
        nxt = first_on_or_after(releases[k + 1]) if k + 1 < len(releases) else None
        exit_i = nxt - 1 if nxt is not None else None
        if exit_i is not None and exit_i <= t + 1:
            msg = f"release {rel}: next statement leaves no holding session"
            raise ValueError(msg)
        d = t + DOT_LAG_SESSIONS
        dot_ok = exit_i is not None and exit_i - d >= DOT_MIN_REMAINING
        out.append(
            SepEvent(
                release=rel,
                statement=grid[t],
                pre=grid[t - 1],
                entry=grid[t + 1],
                exit=grid[exit_i] if exit_i is not None else None,
                dot_decision=grid[d] if dot_ok else None,
            )
        )
    return out
