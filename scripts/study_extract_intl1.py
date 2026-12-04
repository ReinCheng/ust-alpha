#!/usr/bin/env python3
"""Build the INTL-1 study extract: the CARRY-1 extract plus foreign 10-year yields and GDP.

Usage: uv run --locked python scripts/study_extract_intl1.py

INTL-1 declares the CARRY-1 windows (``[intl1]`` = ``[carry1]`` dates). Writes
``data/studies/intl1/`` (local, never committed):
- a copy of every file of ``data/studies/carry1/`` (bars, sessions, rolls, instruments, quality,
  dataset condition, desk cost, GSW rows available before 2023-01-01, EFFR before 2023-01-01);
- ``intl/bund10.csv``, ``intl/gilt10.csv``, ``intl/jgb10.csv``: German, UK and Japanese 10-year
  yields (``scripts/fetch_intl_yields.py``) dated before the holdout start;
- ``intl/gdp_usd.csv``: annual GDP in USD for years up to two before the holdout start (a year's
  GDP is published during the next year);
- ``MANIFEST.json`` with the windows, the source extract and each series' span.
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
OUT = DATA / "studies" / "intl1"
INTL = DATA / "intl"
YIELDS = ("bund10", "gilt10", "jgb10")


def main() -> int:
    """Write the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["intl1"]
    carry = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["carry1"]
    if win["holdout"][0] != carry["holdout"][0]:
        sys.exit("intl1 must share carry1's holdout start: the copied bars stop there")
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    start = pd.Timestamp(win["holdout"][0])
    (OUT / "intl").mkdir()
    spans: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    for name in YIELDS:
        df = pd.read_csv(INTL / f"{name}.csv", comment="#", parse_dates=["date"])
        df = df[df["date"] < start]
        df.to_csv(OUT / "intl" / f"{name}.csv", index=False)
        spans[name] = [str(df["date"].min().date()), str(df["date"].max().date())]
        counts[f"intl/{name}"] = len(df)
    gdp = pd.read_csv(INTL / "gdp_usd.csv", comment="#")
    gdp = gdp[gdp["year"] <= start.year - 2]
    gdp.to_csv(OUT / "intl" / "gdp_usd.csv", index=False)
    spans["gdp_usd"] = [str(gdp["year"].min()), str(gdp["year"].max())]
    counts["intl/gdp_usd"] = len(gdp)
    manifest = json.loads((SRC / "MANIFEST.json").read_text())
    manifest.update(
        {
            "study": "INTL-1",
            "windows": win,
            "source_extract": "carry1 (copied unchanged)",
            "intl_spans": spans,
        }
    )
    manifest["counts"].update(counts)
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {OUT}: {spans}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
