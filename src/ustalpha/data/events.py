"""Scheduled US macro events (BLS releases, FOMC) as UTC timestamps.

Source files: every CSV in ``configs/events/``:
- ``us_events_2025_2026.csv``, built 2026-11-28 from the BLS news-release archive pages and the Fed
  FOMC calendar;
- ``us_bls_0830_2009_2026.csv``, the 08:30 BLS releases since 2009 from the same archive pages,
  read 2026-11-30 and checked by SHA-256 against the page.
Each row carries its source URL. Duplicate (event, date) rows are dropped. Release times are the
scheduled times in America/New_York; DST is handled with zoneinfo.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pandas as pd

from ustalpha.config import CONFIG_DIR

EVENTS_DIR: Final = CONFIG_DIR / "events"
EVENTS_FILE: Final = EVENTS_DIR / "us_events_2025_2026.csv"
_NY: Final = "America/New_York"


def load_events(kinds: Sequence[str] | None = None, path: Path | None = None) -> pd.DataFrame:
    """Load scheduled events.

    Args:
        kinds: event codes to keep (e.g. ``["empsit", "cpi", "fomc"]``); default all.
        path: one CSV with columns event, name, date, time_et, source; default all CSVs in
            ``configs/events/``.

    Returns:
        DataFrame with ``event``, ``name``, ``source`` and ``time_utc`` (tz-aware UTC, the
        scheduled release time), sorted by time.

    Raises:
        ValueError: unknown event codes or missing columns.
    """
    files = [path] if path is not None else sorted(EVENTS_DIR.glob("*.csv"))
    df = pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True)
    df = df.drop_duplicates(["event", "date"], keep="first")
    need = {"event", "name", "date", "time_et", "source"}
    if missing := need - set(df.columns):
        msg = f"missing columns in {path}: {sorted(missing)}"
        raise ValueError(msg)
    if kinds is not None:
        unknown = set(kinds) - set(df["event"])
        if unknown:
            msg = f"unknown event kinds {sorted(unknown)}; have {sorted(set(df['event']))}"
            raise ValueError(msg)
        df = df[df["event"].isin(kinds)]
    local = pd.to_datetime(df["date"] + " " + df["time_et"], format="%Y-%m-%d %H:%M")
    df = df.assign(time_utc=local.dt.tz_localize(_NY).dt.tz_convert("UTC"))
    return df[["event", "name", "time_utc", "source"]].sort_values("time_utc", ignore_index=True)
