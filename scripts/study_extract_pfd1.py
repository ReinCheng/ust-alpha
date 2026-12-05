#!/usr/bin/env python3
"""Build the PFD-1 study extract: the CARRY-1 extract plus the FOMC calendars, before 2023.

Usage: uv run --locked python scripts/study_extract_pfd1.py [--carry DIR] [--output DIR]

PFD-1 (``research/signals/PFD-1/README.md``) uses scheduled FOMC meetings 2010-06..2022-12 for
development and validation; its holdout (meetings 2023-01-01..2026-09-30) is removed, so no bar,
roll or calendar row dated 2023 or later is kept. Writes ``data/studies/pfd1/`` (local, never
committed; refuses to overwrite an existing extract, which is frozen once built):
- a copy of every file of ``data/studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions
  before 2023; rolls, sessions, instruments, quality, dataset condition, GSW, EFFR) except its desk
  table;
- ``calendars/fomc_dates.csv`` and ``calendars/fomc_events.csv``: the config calendars' rows dated
  before 2023-01-01 (every kind, scheduled or not, as published);
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for each of the four roots only
  (``PROCESS.md`` section 3: workers get the decision-size cost, not the table; valid at 3k only);
- ``MANIFEST.json``.
"""

import argparse
import json
import shutil
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies.pfd1 import ROOTS

START, CUT = "2010-06-07", "2023-01-01"
DESK_TABLE = "desk_cost.toml"
CALENDARS = {"fomc_dates.csv": "date", "fomc_events.csv": "date"}


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows that would put a holdout meeting inside the extract."""
    if win["development"][0] != START:
        raise ValueError(f"pfd1 development must start on {START}")
    if win["validation"][1] >= CUT or win["holdout"][0] < CUT:
        raise ValueError(
            "pfd1 windows must end validation before 2023 and start the holdout after it"
        )


def cut_csv(src: Path, dst: Path, date_col: str) -> int:
    """Copy a calendar keeping rows dated before ``CUT`` exactly as published; return the count."""
    rows = pd.read_csv(src, dtype=str, keep_default_na=False)
    rows = rows[rows[date_col] < CUT]
    dst.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(dst, index=False)
    return len(rows)


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """A desk table holding only each root's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written.
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (PFD-1 extract); valid at 3k only"]
    found: list[str] = []
    for root in ROOTS:
        m = models.get(root)
        if m is None or m.root != root:
            continue
        found.append(root)
        lines += [
            "",
            f"[instruments.{root}]",
            f'root = "{root}"',
            f"cost1 = {-m.order_cost_bp(k)!r}",
            "cost2 = 0.0",
            f"dv01_min_k = {k!r}",
            f"dv01_max_k = {k!r}",
        ]
    return "\n".join(lines) + "\n", found


def build(carry: Path, calendars: Path, output: Path, *, win: dict[str, Any]) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    carry_manifest = json.loads((carry / "MANIFEST.json").read_text())
    if carry_manifest["study"] != "CARRY-1" or carry_manifest["span"] != [START, CUT]:
        raise ValueError("source must be the frozen pre-2023 CARRY-1 extract")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = dict(carry_manifest["counts"])
    with TemporaryDirectory(prefix=".pfd1-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        shutil.copytree(carry, out, ignore=shutil.ignore_patterns(DESK_TABLE, "MANIFEST.json"))
        for name, date_col in CALENDARS.items():
            counts[f"calendars/{name.removesuffix('.csv')}"] = cut_csv(
                calendars / name, out / "calendars" / name, date_col
            )
        desk_roots: list[str] = []
        if (carry / DESK_TABLE).is_file():
            text, desk_roots = desk_at_decision_size((carry / DESK_TABLE).read_text())
            (out / DESK_TABLE).write_text(text)
        else:
            print("warning: desk_cost.toml missing from the CARRY-1 extract", file=sys.stderr)
        manifest = {
            "study": "PFD-1",
            "windows": win,
            "span": [START, CUT],
            "roots": list(ROOTS),
            "hours_ny": "all (CME session)",
            "sources": {
                "futures": "CARRY-1 extract (Databento GLBX.MDP3 ohlcv-1m, rolls_volume)",
                "calendars": "configs/calendars (Federal Reserve FOMC calendars; FRBSF USMPD times)",
                "desk_cost": f"desk-v1 cost per order at USD {desk_cost.DECISION_K:g}k DV01 only",
            },
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Parse the paths and write the extract."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--carry", type=Path, default=DATA_DIR / "studies" / "carry1")
    parser.add_argument("--calendars", type=Path, default=CONFIG_DIR / "calendars")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "pfd1")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["pfd1"]
    counts = build(args.carry, args.calendars, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
