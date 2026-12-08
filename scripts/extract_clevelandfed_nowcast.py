#!/usr/bin/env python3
"""Turn the Cleveland Fed inflation-nowcast chart files into release-level tables (local data).

Usage: uv run --locked python scripts/extract_clevelandfed_nowcast.py [--raw DIR]

Source: https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting (the page's chart
files ``nowcast_month.json``; owner-approved download 2026-12-08, saved under
``data/raw/clevelandfed/``). Each record is one target month: the daily nowcast vintages of
month-over-month CPI, core CPI, PCE and core PCE inflation (percent), and the actual value from
the day it was published. The actual values match the first prints (checked against BLS news
releases for 2014-01, 2019-03, 2021-11, 2022-06 and 2024-01), so they are real-time values.

Writes ``data/macro/clevelandfed_nowcast_vintages.csv`` (``target_month``, ``vintage_date``,
``measure``, ``nowcast_pct``) and ``data/macro/clevelandfed_nowcast_releases.csv`` with one row per
target month and measure: ``release_date`` (first vintage date that shows the actual),
``actual_pct``, ``nowcast_pct`` (last vintage strictly before the release date) and
``nowcast_date``. A study must treat ``release_date`` as the 08:30 New York release (CPI) and may
use ``nowcast_pct`` from before then. Labels carry no year: a label whose month is before the
target month belongs to the next year.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RAW = REPO / "data" / "raw" / "clevelandfed"
OUT = REPO / "data" / "macro"
MEASURES = {
    "CPI Inflation": ("cpi", False),
    "Core CPI Inflation": ("core_cpi", False),
    "PCE Inflation": ("pce", False),
    "Core PCE Inflation": ("core_pce", False),
    "Actual CPI Inflation": ("cpi", True),
    "Actual Core CPI Inflation": ("core_cpi", True),
    "Actual PCE Inflation": ("pce", True),
    "Actual Core PCE Inflation": ("core_pce", True),
}


def label_date(label: str, year: int, month: int) -> date:
    """The date of an ``MM/DD`` label in the window of target month ``year-month``."""
    m, d = (int(p) for p in label.split("/"))
    return date(year + (m < month), m, d)


def main() -> int:
    """Read the chart file and write both tables."""
    raw = Path(sys.argv[sys.argv.index("--raw") + 1]) if "--raw" in sys.argv else RAW
    records = json.loads((raw / "nowcast_month.json").read_text())
    vintages: list[tuple[str, str, str, str]] = []
    releases: list[tuple[str, str, str, str, str, str]] = []
    for rec in records:
        target = rec["chart"]["subcaption"]
        year, month = (int(p) for p in target.split("-"))
        tm = f"{year:04d}-{month:02d}"
        cats = [c["label"] for c in rec["categories"][0]["category"] if not c.get("vline")]
        days = [label_date(c, year, month) for c in cats]
        if days != sorted(days):
            raise ValueError(f"{tm}: vintage dates are not increasing")
        now: dict[str, list[tuple[date, str]]] = {}
        act: dict[str, list[tuple[date, str]]] = {}
        for series in rec["dataset"]:
            measure, is_actual = MEASURES[series["seriesname"]]
            if len(series["data"]) != len(days):
                raise ValueError(f"{tm} {measure}: {len(series['data'])} values, {len(days)} dates")
            points = [
                (d, p["value"]) for d, p in zip(days, series["data"], strict=True) if p["value"]
            ]
            (act if is_actual else now)[measure] = points
        for measure, points in now.items():
            vintages.extend((tm, d.isoformat(), measure, v) for d, v in points)
            seen = act.get(measure, [])
            if not seen:
                continue
            rel, actual = seen[0]
            before = [(d, v) for d, v in points if d < rel]
            if not before:
                continue
            nd, nv = before[-1]
            releases.append((tm, measure, rel.isoformat(), actual, nv, nd.isoformat()))
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "clevelandfed_nowcast_vintages.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["target_month", "vintage_date", "measure", "nowcast_pct"])
        w.writerows(vintages)
    with (OUT / "clevelandfed_nowcast_releases.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["target_month", "measure", "release_date", "actual_pct", "nowcast_pct", "nowcast_date"]
        )
        w.writerows(releases)
    print(f"vintages: {len(vintages)} rows; releases: {len(releases)} rows")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
