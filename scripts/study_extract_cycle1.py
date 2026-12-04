#!/usr/bin/env python3
"""Build the CYCLE-1 study extract: the CARRY-1 extract plus core CPI, holdout removed.

Usage: uv run --locked python scripts/study_extract_cycle1.py

CYCLE-1 declares the CARRY-1 windows (``[cycle1]`` = ``[carry1]`` dates). Writes
``data/studies/cycle1/`` (local, never committed):
- a copy of every file of ``data/studies/carry1/`` (bars, sessions, rolls, instruments, quality,
  dataset condition, desk cost, GSW rows available before 2023-01-01, EFFR before 2023-01-01);
- ``macro/core_cpi.csv``: CPI less food and energy (FRED ``CPILFESL``, from
  ``scripts/fetch_macro.py``) for observation months before December 2022, so that every value
  in the extract was published before the holdout starts (a month's CPI is released about the
  middle of the next month);
- ``MANIFEST.json`` with the windows, the source extract and the CPI span.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib

import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT

DATA = REPO_ROOT / "data"
SRC = DATA / "studies" / "carry1"
OUT = DATA / "studies" / "cycle1"
CPI = DATA / "macro" / "core_cpi.csv"


def main() -> int:
    """Write the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["cycle1"]
    carry = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["carry1"]
    if win["holdout"][0] != carry["holdout"][0]:
        sys.exit("cycle1 must share carry1's holdout start: the copied bars stop there")
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    cpi = pd.read_csv(CPI, comment="#", parse_dates=["date"])
    # Observation month m is published in month m + 1; keep months published before the holdout.
    last_month = pd.Timestamp(win["holdout"][0]) - pd.DateOffset(months=2)
    cpi = cpi[cpi["date"] <= last_month]
    (OUT / "macro").mkdir(exist_ok=True)
    cpi.to_csv(OUT / "macro" / "core_cpi.csv", index=False)
    manifest = json.loads((SRC / "MANIFEST.json").read_text())
    manifest.update(
        {
            "study": "CYCLE-1",
            "windows": win,
            "source_extract": "carry1 (copied unchanged)",
            "core_cpi": [str(cpi["date"].min().date()), str(cpi["date"].max().date())],
        }
    )
    manifest["counts"]["macro/core_cpi"] = len(cpi)
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {OUT}: core CPI {manifest['core_cpi']}, {len(cpi)} months")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
