#!/usr/bin/env python3
"""Build the POL-1 study extract: the CARRY-1 extract plus policy uncertainty and VIX, holdout removed.

Usage: uv run --locked python scripts/study_extract_pol1.py

POL-1 declares the CARRY-1 windows (``[pol1]`` = ``[carry1]`` dates). Writes ``data/studies/pol1/``
(local, never committed):
- a copy of every file of ``data/studies/carry1/``;
- ``epu/categorical_monthly.csv``: the Baker-Bloom-Davis US categorical news-based indices (from
  ``scripts/fetch_epu.py``) for observation months through November 2022 (POL-1 uses month m - 1 at
  the end of month m, so every month used before the holdout is kept and none after);
- ``epu/daily_news.csv``: the daily news-based EPU for dates before 2023-01-01;
- ``macro/vix.csv``: the VIX close (FRED ``VIXCLS``) for dates before 2023-01-01;
- ``MANIFEST.json`` with the windows, the source extract, the EPU download date and the spans.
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
OUT = DATA / "studies" / "pol1"


def vintage(path: str) -> str:
    """The download date written in a file's source comment."""
    first = (DATA / path).read_text().splitlines()[0]
    return first.rsplit("downloaded", 1)[-1].strip()


def main() -> int:
    """Write the extract."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    win, carry = cfg["pol1"], cfg["carry1"]
    if win["holdout"][0] != carry["holdout"][0]:
        sys.exit("pol1 must share carry1's holdout start: the copied bars stop there")
    start = pd.Timestamp(win["holdout"][0])
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    (OUT / "epu").mkdir()
    cat = pd.read_csv(DATA / "epu" / "categorical_monthly.csv", comment="#", parse_dates=["date"])
    cat = cat[cat["date"] < start - pd.DateOffset(months=1)]
    cat.to_csv(OUT / "epu" / "categorical_monthly.csv", index=False)
    day = pd.read_csv(DATA / "epu" / "daily_news.csv", comment="#", parse_dates=["date"])
    day = day[day["date"] < start]
    day.to_csv(OUT / "epu" / "daily_news.csv", index=False)
    vix = pd.read_csv(DATA / "macro" / "vix.csv", comment="#", parse_dates=["date"])
    vix = vix[vix["date"] < start]
    vix.to_csv(OUT / "macro" / "vix.csv", index=False)
    manifest = json.loads((SRC / "MANIFEST.json").read_text())
    span = {
        name: [str(t["date"].min().date()), str(t["date"].max().date())]
        for name, t in (("epu_categorical", cat), ("epu_daily", day), ("vix", vix))
    }
    manifest.update(
        {
            "study": "POL-1",
            "windows": win,
            "source_extract": "carry1 (copied unchanged)",
            "epu_downloaded": vintage("epu/categorical_monthly.csv"),
            "spans": span,
        }
    )
    manifest["counts"].update(
        {"epu/categorical_monthly": len(cat), "epu/daily_news": len(day), "macro/vix": len(vix)}
    )
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {OUT}: {span}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
