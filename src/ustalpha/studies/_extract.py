"""Shared readers for study extracts (``data/studies/<name>/``, from ``scripts/study_extract_*``).

A study extract holds only the data one signal study may read, with its holdout rows physically
removed. In a worker workspace ``USTALPHA_DATA_DIR`` points at the extract itself; in the main repo
it lives at ``data/studies/<name>``. Timestamps are UTC; ``session_date`` is the CME session.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.frames import utc_frame


def study_dir(name: str) -> Path:
    """The extract directory of study ``name`` (``DATA_DIR`` itself in a worker workspace)."""
    if (DATA_DIR / "MANIFEST.json").is_file():
        return DATA_DIR
    return DATA_DIR / "studies" / name


def _lit(p: Path) -> str:
    return "'" + str(p).replace("'", "''") + "'"


def manifest(name: str) -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    out: dict[str, Any] = json.loads((study_dir(name) / "MANIFEST.json").read_text())
    return out


def _check_root(root: str, roots: Sequence[str]) -> None:
    if root not in roots:
        msg = f"unknown root {root!r}; have {tuple(roots)}"
        raise ValueError(msg)


def bars_1s(
    name: str,
    roots: Sequence[str],
    root: str,
    start: str | pd.Timestamp,
    end: str | pd.Timestamp,
) -> pd.DataFrame:
    """Front-contract 1-second bars of ``root`` with ``start <= ts < end`` (tz-aware bounds)."""
    _check_root(root, roots)
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    if a.tzinfo is None or b.tzinfo is None:
        msg = "bounds must be tz-aware (UTC)"
        raise ValueError(msg)
    glob = study_dir(name) / "bars_1s" / f"root={root}" / "**" / "*.parquet"
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return utc_frame(
        con.execute(
            f"SELECT * EXCLUDE (year) FROM read_parquet({_lit(glob)}, hive_partitioning = true) "
            "WHERE ts >= ? AND ts < ? ORDER BY ts",
            [a.tz_convert("UTC"), b.tz_convert("UTC")],
        ).df()
    )


def bars_1s_windows(
    name: str, roots: Sequence[str], root: str, windows: pd.DataFrame
) -> pd.DataFrame:
    """Front-contract 1-second bars inside many ``[start, end)`` windows in one range join.

    Args:
        name: study name.
        roots: roots present in the extract.
        root: one of ``roots``.
        windows: columns ``key`` (any id), ``start``, ``end`` (tz-aware UTC).

    Returns:
        Bars sorted by (key, ts) with the window's ``key``; a bar in two overlapping windows
        appears once per window.
    """
    _check_root(root, roots)
    w = windows[["key", "start", "end"]].copy()
    for c in ("start", "end"):
        if getattr(w[c].dt, "tz", None) is None:
            msg = f"windows[{c!r}] must be tz-aware (UTC)"
            raise ValueError(msg)
        w[c] = w[c].dt.tz_convert("UTC")
    glob = study_dir(name) / "bars_1s" / f"root={root}" / "**" / "*.parquet"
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


def bars_1m(name: str, roots: Sequence[str], root: str) -> pd.DataFrame:
    """Front-contract 1-minute panel rows of ``root`` kept in the extract."""
    _check_root(root, roots)
    return pd.read_parquet(study_dir(name) / "bars_1m" / f"root={root}" / "part.parquet")
