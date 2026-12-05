#!/usr/bin/env python3
"""Freeze the SPK-1 study extract: the CARRY-1 extract plus the Fed Board speech table before 2023.

Usage: uv run --locked python scripts/study_extract_spk1.py [--data-dir DIR] [--output DIR]

SPK-1 (``research/signals/SPK-1/README.md``) studies Federal Reserve Board speeches and testimony
outside FOMC blackout periods. Development and validation end on 2022-12-31; the holdout
(2023-01-01..2026-11-20) is removed: no bar and no speech or calendar row dated from 2023 on is
copied. Writes ``<data-dir>/studies/spk1/`` (local, never committed):

- every file of ``studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions before 2023;
  sessions, rolls, instruments, quality, desk cost, GSW, EFFR);
- ``speeches/fed_board.parquet``: ``speeches/fed_board_speeches.csv`` (``scripts/fetch_fed_speeches.py``)
  dated before the cut, typed (``ts_utc`` tz-aware UTC; flags boolean);
- ``speeches/board_calendar.parquet``: the Board calendar's speech and testimony rows before the cut;
- ``MANIFEST.json``.
A frozen extract is never rebuilt in place: an existing output directory is refused.
"""

import argparse
import json
import shutil
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR

BOOL_COLS = (
    "time_usable",
    "prerecorded",
    "listed_in_year_page",
    "in_blackout",
    "fomc_statement_day",
    "fomc_minutes_day",
)
SPEECH_COLS = (
    "kind",
    "date",
    "time_feed_et",
    "time_pdf",
    "tz_pdf",
    "time_pdf_et",
    "time_et",
    "time_source",
    "time_flag",
    "ts_utc",
    "role",
    "speaker",
    "title",
    "venue",
    "url",
    *BOOL_COLS,
    "blackout_meeting",
    "note",
)


def read_speeches(path: Path, cut: str) -> pd.DataFrame:
    """The fetcher's speech table, typed, with rows dated before ``cut`` (ISO date)."""
    raw = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)
    missing = sorted(set(SPEECH_COLS) - set(raw.columns))
    if missing:
        msg = f"speech table lacks columns {missing}"
        raise ValueError(msg)
    raw = raw.loc[raw["date"] < cut, list(SPEECH_COLS)]
    bad = sorted(set(raw[list(BOOL_COLS)].to_numpy().ravel()) - {"True", "False"})
    if bad:
        msg = f"flag columns hold values other than True/False: {bad}"
        raise ValueError(msg)
    flags = {c: raw[c] == "True" for c in BOOL_COLS}
    ts = pd.to_datetime(raw["ts_utc"].replace("", None), utc=True, format="ISO8601")
    out = raw.assign(**flags, ts_utc=ts).sort_values(["date", "time_et", "url"])
    if (out["time_usable"] != out["ts_utc"].notna()).any():
        msg = "time_usable must equal 'ts_utc is present' on every row"
        raise ValueError(msg)
    return out.reset_index(drop=True)


def build_extract(carry: Path, speeches: Path, calendar: Path, output: Path) -> int:
    """Copy CARRY-1 and add the speech and calendar rows before the SPK-1 holdout; return rows."""
    if output.exists() or output.is_symlink():
        msg = f"extract already exists at {output}. Use a new output directory."
        raise FileExistsError(msg)
    if output.resolve().is_relative_to(carry.resolve()):
        msg = "SPK-1 output must be outside the CARRY-1 extract"
        raise ValueError(msg)
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["spk1"]
    cut = windows["holdout"][0]
    if windows["validation"][1] >= cut:
        msg = "spk1 validation must end before the holdout starts"
        raise ValueError(msg)
    source = json.loads((carry / "MANIFEST.json").read_text())
    if (
        source["study"] != "CARRY-1"
        or source["span"][1] != cut
        or source["span"][0] > windows["development"][0]
    ):
        msg = "CARRY-1 manifest must cover SPK-1 development through the same exclusive cutoff"
        raise ValueError(msg)

    table = read_speeches(speeches, cut)
    if table.empty:
        msg = f"no speech rows dated before {cut}"
        raise ValueError(msg)
    cal = pd.read_csv(calendar, comment="#", dtype=str, keep_default_na=False)
    cal = cal.loc[cal["date"] < cut].reset_index(drop=True)

    manifest = {
        **source,
        "study": "SPK-1",
        "windows": windows,
        "source_extract": "carry1",
        "sources": {
            "carry1": "studies/carry1",
            "speeches/fed_board": "federalreserve.gov speech and testimony feeds and PDFs "
            "(scripts/fetch_fed_speeches.py)",
            "speeches/board_calendar": "federalreserve.gov /json/calendar.json (2017 on)",
        },
        "spans": {
            "carry1": source["span"],
            "speeches/fed_board": [table["date"].min(), table["date"].max()],
        },
        "counts": {
            **source["counts"],
            "speeches/fed_board": len(table),
            "speeches/board_calendar": len(cal),
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".spk1-", dir=output.parent) as stage:
        staged = Path(stage) / "extract"
        shutil.copytree(carry, staged)
        (staged / "speeches").mkdir()
        table.to_parquet(staged / "speeches" / "fed_board.parquet", index=False)
        cal.to_parquet(staged / "speeches" / "board_calendar.parquet", index=False)
        (staged / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        staged.rename(output)
    return len(table)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="root of the input data")
    parser.add_argument("--output", type=Path, help="defaults to studies/spk1")
    args = parser.parse_args()
    root: Path = args.data_dir
    count = build_extract(
        root / "studies" / "carry1",
        root / "speeches" / "fed_board_speeches.csv",
        root / "speeches" / "board_calendar.csv",
        args.output or root / "studies" / "spk1",
    )
    print(f"Wrote SPK-1 extract with {count} speech and testimony rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
