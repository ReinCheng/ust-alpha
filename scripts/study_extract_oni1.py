#!/usr/bin/env python3
"""Build the ONI-1 study extract: CARRY-1 all-hours bars plus OFI-1 tick-rule flow, holdout removed.

Usage: uv run --locked python scripts/study_extract_oni1.py

ONI-1 declares the CARRY-1 windows (``[oni1]`` = ``[carry1]`` dates). Writes ``data/studies/oni1/``
(local, never committed):
- a copy of every file of ``data/studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours,
  2010-06-07..2022-12-31; sessions, rolls, instruments, quality, desk cost, GSW, EFFR);
- ``tickflow_1m/root=<R>/part.parquet`` for ZT, ZF, ZN, ZB and UB: OFI-1's tick-rule buy, sell and
  unsigned volume per minute (07:00-16:00 New York) for sessions before 2023-01-01 only (the OFI-1
  extract also holds a 2025-12..2026-11 calibration span, which falls in ONI-1's holdout and is
  dropped here);
- ``MANIFEST.json`` with the windows, sources and spans.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib

import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT

DATA = REPO_ROOT / "data"
CARRY = DATA / "studies" / "carry1"
OFI = DATA / "studies" / "ofi1"
OUT = DATA / "studies" / "oni1"
FLOW_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")


def main() -> int:
    """Write the extract."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    win, carry = cfg["oni1"], cfg["carry1"]
    if win["holdout"][0] != carry["holdout"][0]:
        sys.exit("oni1 must share carry1's holdout start: the copied bars stop there")
    cut = pd.Timestamp(win["holdout"][0]).date()
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(CARRY, OUT)
    spans: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    for root in FLOW_ROOTS:
        flow = pd.read_parquet(OFI / "tickflow_1m" / f"root={root}")
        flow = flow[pd.to_datetime(flow["session_date"]).dt.date < cut]
        if flow.empty:
            sys.exit(f"no flow kept for {root}")
        part = OUT / "tickflow_1m" / f"root={root}"
        part.mkdir(parents=True)
        flow.to_parquet(part / "part.parquet", index=False)
        spans[root] = [str(flow["session_date"].min())[:10], str(flow["session_date"].max())[:10]]
        counts[f"tickflow_1m/{root}"] = len(flow)
    manifest = json.loads((CARRY / "MANIFEST.json").read_text())
    manifest.update(
        {
            "study": "ONI-1",
            "windows": win,
            "source_extract": "carry1 (copied unchanged) + ofi1 tickflow_1m before 2023",
            "flow_spans": spans,
        }
    )
    manifest.setdefault("counts", {}).update(counts)
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {OUT}: flow spans {spans}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
