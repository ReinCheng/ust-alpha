#!/usr/bin/env python3
"""Build the SEP-1 study extract: the EQS-1 STIR and ZT tables plus the SEP median dots, before 2023.

Usage: uv run --locked python scripts/study_extract_sep1.py [--eqs1 DIR] [--output DIR]

SEP-1 and DOT-1 (``research/signals/SEP-1/README.md``) trade the STIR contract for the end of the
next year after each SEP release 2012-01..2022-09 for development and validation; the holdout
(releases 2023-01-01..2026-06-30) is removed, so no bar, settlement, macro or calendar row dated
2023 or later is kept. The source is the frozen EQS-1 extract (sessions 2010-06-01..2022-12-30,
nothing from 2023). Writes ``data/studies/sep1/`` (local, never committed; refuses to overwrite an
existing extract, which is frozen once built):
- a copy of the EQS-1 extract without ES bars, ES rolls, core CPI and its desk table: ZT (front and
  second) and every outright GE, SR3 and ZQ contract, 1-minute bars starting 14:00-14:59 New York;
  STIR settlements; ZT rolls; instruments (no ES); EFFR; the FOMC calendars; target-range changes;
  ``quality.csv``;
- ``calendars/sep_medians.csv``: ``configs/calendars/sep_medians.csv`` rows released before 2023,
  with its source note;
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for ZT only (``PROCESS.md`` section 3:
  workers get the decision-size cost, not the table; valid at 3k only);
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
from ustalpha.studies.sep1 import FRONT_ROOTS, ROOTS, read_sep_medians

START, CUT = "2010-06-01", "2023-01-01"
DEV_START, LAST_VALIDATION_RELEASE = "2012-01-01", "2022-09-30"
DESK_TABLE = "desk_cost.toml"
SEP_TABLE = "sep_medians.csv"
DROPPED = ("bars_1m/root=ES", "macro/core_cpi.csv", DESK_TABLE, "MANIFEST.json")


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows whose holds would need rows from the holdout period."""
    if win["development"][0] != DEV_START:
        raise ValueError(f"sep1 development must start on {DEV_START}")
    if win["validation"][1] > LAST_VALIDATION_RELEASE or win["holdout"][0] < CUT:
        raise ValueError(
            "sep1 validation releases must end by 2022-09-30 (holds end before the 2022-12 "
            "release) and the holdout must start in 2023"
        )


def cut_sep_table(src: Path, dst: Path) -> int:
    """Copy the SEP median table keeping its ``#`` note and the releases before ``CUT``."""
    text = src.read_text()
    note = [line for line in text.splitlines() if line.startswith("#")]
    rows = read_sep_medians(src)
    rows = rows[rows["release_date"] < pd.Timestamp(CUT).date()]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(note) + "\n" + rows.to_csv(index=False))
    return len(rows)


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """A desk table holding only ZT's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written. GE, SR3
    and ZQ have no desk entry (their decision cost is ``tick-v1``).
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (SEP-1 extract); valid at 3k only"]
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


def _drop(rel: str) -> bool:
    return any(rel == d or rel.startswith(d + "/") for d in DROPPED)


def build(eqs1: Path, sep_table: Path, output: Path, *, win: dict[str, Any]) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    src_manifest = json.loads((eqs1 / "MANIFEST.json").read_text())
    if src_manifest["study"] != "EQS-1" or src_manifest["span"] != [START, CUT]:
        raise ValueError("source must be the frozen pre-2023 EQS-1 extract")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {
        k: v
        for k, v in src_manifest["counts"].items()
        if k not in {"bars_1m/ES", "macro/core_cpi", "rolls", "instruments"}
    }
    with TemporaryDirectory(prefix=".sep1-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        shutil.copytree(
            eqs1,
            out,
            ignore=lambda d, names: [
                n for n in names if _drop((Path(d) / n).relative_to(eqs1).as_posix())
            ],
        )
        rolls = pd.read_parquet(out / "rolls.parquet")
        rolls = rolls[rolls["root"].isin(FRONT_ROOTS)].reset_index(drop=True)
        rolls.to_parquet(out / "rolls.parquet", index=False)
        counts["rolls"] = len(rolls)
        inst = pd.read_parquet(out / "instruments.parquet")
        inst = inst[inst["root"].isin(ROOTS)].reset_index(drop=True)
        inst.to_parquet(out / "instruments.parquet", index=False)
        counts["instruments"] = len(inst)
        counts["calendars/sep_medians"] = cut_sep_table(sep_table, out / "calendars" / SEP_TABLE)
        desk_roots: list[str] = []
        if (eqs1 / DESK_TABLE).is_file():
            text, desk_roots = desk_at_decision_size((eqs1 / DESK_TABLE).read_text())
            (out / DESK_TABLE).write_text(text)
        else:
            print("warning: desk_cost.toml missing from the EQS-1 extract; S4 has no cost", file=sys.stderr)  # fmt: skip
        manifest = {
            "study": "SEP-1",
            "windows": win,
            "span": [START, CUT],
            "roots": list(ROOTS),
            "hours_ny": "bars starting 14:00-14:59",
            "sources": {
                "base": "the EQS-1 extract (ES bars and rolls, core CPI and its desk table dropped)",
                "sep_medians": "configs/calendars/sep_medians.csv (Federal Reserve SEP pages; URL per row)",
                "desk_cost": f"desk-v1 cost per order at USD {desk_cost.DECISION_K:g}k DV01 only",
            },
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }  # fmt: skip
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Parse the paths and write the extract."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--eqs1", type=Path, default=DATA_DIR / "studies" / "eqs1")
    parser.add_argument("--sep", type=Path, default=CONFIG_DIR / "calendars" / SEP_TABLE)
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "sep1")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["sep1"]
    counts = build(args.eqs1, args.sep, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
