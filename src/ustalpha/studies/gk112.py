"""Read the GK-112 study extract (``scripts/study_extract_gk112.py``); holdout rows are absent.

In a worker workspace ``USTALPHA_DATA_DIR`` points at the extract itself; in the main repo the
extract lives at ``data/studies/gk112``. Timestamps are UTC; ``session_date`` is the CME session.

- ``events()``: one row per 08:30 ET BLS release morning (session_date, time_utc, kinds).
- ``bars_1s(root, start, end)``: front-contract 1-second bars, 07:30-12:30 New York on weekdays.
- ``bars_1m(root)``: the front-contract 1-minute panel (full session, flags).
- ``bars_1s_windows(root, windows)``: 1-second bars in many [start, end) windows at once.
- ``spreads()``: front-contract quotes per second, 08:25-09:05 on release days from 2025-11-28.
- ``manifest()``: windows and counts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.frames import utc_frame

ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def study_dir() -> Path:
    """The extract directory (``DATA_DIR`` itself in a worker workspace)."""
    return DATA_DIR if (DATA_DIR / "MANIFEST.json").is_file() else DATA_DIR / "studies" / "gk112"


def _lit(p: Path) -> str:
    return "'" + str(p).replace("'", "''") + "'"


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    out: dict[str, Any] = json.loads((study_dir() / "MANIFEST.json").read_text())
    return out


def events() -> pd.DataFrame:
    """08:30 release mornings (holdout removed), sorted."""
    return pd.read_parquet(study_dir() / "events.parquet").sort_values(
        "time_utc", ignore_index=True
    )


def bars_1s(root: str, start: str | pd.Timestamp, end: str | pd.Timestamp) -> pd.DataFrame:
    """Front-contract 1-second bars of ``root`` with ``start <= ts < end`` (tz-aware bounds)."""
    if root not in ROOTS:
        msg = f"unknown root {root!r}; have {ROOTS}"
        raise ValueError(msg)
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    if a.tzinfo is None or b.tzinfo is None:
        msg = "bounds must be tz-aware (UTC)"
        raise ValueError(msg)
    glob = study_dir() / "bars_1s" / f"root={root}" / "**" / "*.parquet"
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return utc_frame(
        con.execute(
            f"SELECT * EXCLUDE (year) FROM read_parquet({_lit(glob)}, hive_partitioning = true) "
            "WHERE ts >= ? AND ts < ? ORDER BY ts",
            [a.tz_convert("UTC"), b.tz_convert("UTC")],
        ).df()
    )


def bars_1m(root: str) -> pd.DataFrame:
    """Front-contract 1-minute panel of ``root`` (holdout removed)."""
    return pd.read_parquet(study_dir() / "bars_1m" / f"root={root}" / "part.parquet")


def spreads() -> pd.DataFrame:
    """Front-contract quotes around 08:30 on release days (bbo-1s, from 2025-11-28)."""
    return pd.read_parquet(study_dir() / "spreads.parquet")


def bars_1s_windows(root: str, windows: pd.DataFrame) -> pd.DataFrame:
    """Front-contract 1-second bars inside many windows at once (one range join, fast).

    Args:
        root: one of ``ROOTS``.
        windows: columns ``key`` (any id), ``start``, ``end`` (tz-aware UTC); bars with
            ``start <= ts < end`` are returned with the window's ``key``.

    Returns:
        Bars sorted by (key, ts); a bar in two overlapping windows appears once per window.
    """
    if root not in ROOTS:
        msg = f"unknown root {root!r}; have {ROOTS}"
        raise ValueError(msg)
    w = windows[["key", "start", "end"]].copy()
    for c in ("start", "end"):
        if getattr(w[c].dt, "tz", None) is None:
            msg = f"windows[{c!r}] must be tz-aware (UTC)"
            raise ValueError(msg)
        w[c] = w[c].dt.tz_convert("UTC")
    glob = study_dir() / "bars_1s" / f"root={root}" / "**" / "*.parquet"
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.register("w", w)
    return utc_frame(
        con.execute(
            f"SELECT w.key, b.* EXCLUDE (year) "
            f"FROM read_parquet({_lit(glob)}, hive_partitioning = true) b "
            "JOIN w ON b.ts >= w.start AND b.ts < w.end ORDER BY w.key, b.ts"
        ).df()
    )
