#!/usr/bin/env python3
"""Build the AUC-2 study extract: CARRY-1 plus UB bars, five-root rolls and the calendars, before 2023.

Usage: uv run --locked python scripts/study_extract_auc2.py [--carry DIR] [--output DIR]

AUC-2 (``research/signals/AUC-2/README.md``) uses 20- and 30-year auctions 2010-06..2022-12 for
development and validation; its holdout (auctions 2023-01-01..2026-11-20) is removed, so no bar,
roll or calendar row dated 2023 or later is kept. Writes ``data/studies/auc2/`` (local, never
committed; refuses to overwrite an existing extract, which is frozen once built):
- a copy of every file of ``data/studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions
  before 2023; sessions, instruments, quality, dataset condition, GSW, EFFR) except its desk table;
- ``bars_1m/root=UB`` on the CARRY-1 construction (front and second contract, all hours,
  ``is_front``);
- ``rolls.parquet`` rebuilt for ZT, ZF, ZN, ZB, UB;
- ``calendars/treasury_auctions_notes_bonds.csv`` and ``calendars/fomc_dates.csv``: the config
  calendars' rows dated before 2023-01-01 (every tenor and kind, as published);
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for each of the five roots only
  (``PROCESS.md`` section 3: workers get the decision-size cost, not the table; valid at 3k only);
- ``MANIFEST.json``.
"""

from __future__ import annotations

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
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost
from ustalpha.studies.auc2 import ROOTS

START, CUT = "2010-06-07", "2023-01-01"
NEW_ROOTS = ("UB",)
DESK_TABLE = "desk_cost.toml"
CALENDARS = {"treasury_auctions_notes_bonds.csv": "auction_date", "fomc_dates.csv": "date"}


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows that would put a holdout auction inside the extract."""
    if win["development"][0] != START:
        raise ValueError(f"auc2 development must start on {START}")
    if win["validation"][1] >= CUT or win["holdout"][0] < CUT:
        raise ValueError(
            "auc2 windows must end validation before 2023 and start the holdout after it"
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
    lines, found = (
        ["# desk-v1 cost per order at USD 3k DV01 only (AUC-2 extract); valid at 3k only"],
        [],
    )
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


def build(
    carry: Path,
    norm: Path,
    rolls_src: Path,
    calendars: Path,
    output: Path,
    *,
    win: dict[str, Any],
) -> dict[str, int]:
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
    with TemporaryDirectory(prefix=".auc2-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        shutil.copytree(carry, out, ignore=shutil.ignore_patterns(DESK_TABLE, "MANIFEST.json"))
        con = connect_utc()
        span = f"session_date >= DATE '{START}' AND session_date < DATE '{CUT}'"
        rolls = f"read_parquet({lit(rolls_src)})"
        roots = ",".join(lit(r) for r in ROOTS)
        (out / "rolls.parquet").unlink(missing_ok=True)
        con.execute(f"COPY (SELECT * FROM {rolls} WHERE root IN ({roots}) AND {span} "
                    f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(out / 'rolls.parquet')})"
        ).fetchone()
        counts["rolls"] = int(n[0]) if n else 0
        for root in NEW_ROOTS:
            src = norm / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
            dst = out / "bars_1m" / f"root={root}"
            dst.mkdir(parents=True, exist_ok=True)
            q = f"""
                SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
                       b.open, b.high, b.low, b.close, b.volume,
                       b.instrument_id = f.front_id AS is_front
                FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
                JOIN (SELECT * FROM {rolls} WHERE root = {lit(root)}) f
                  ON f.session_date = b.session_date
                 AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
                WHERE {span.replace("session_date", "b.session_date")}
                ORDER BY b.ts_event
            """
            part = dst / "part.parquet"
            con.execute(f"COPY ({q}) TO {lit(part)} (FORMAT parquet, COMPRESSION zstd)")
            n = con.execute(f"SELECT count(*) FROM read_parquet({lit(part)})").fetchone()
            counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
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
            "study": "AUC-2",
            "windows": win,
            "span": [START, CUT],
            "roots": list(ROOTS),
            "hours_ny": "all (CME session)",
            "sources": {
                "futures": "CARRY-1 construction (Databento GLBX.MDP3 ohlcv-1m, rolls_volume)",
                "calendars": "configs/calendars (Treasury FiscalData + TreasuryDirect; Fed FOMC)",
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
    parser.add_argument("--norm", type=Path, default=DATA_DIR / "norm" / "v1")
    parser.add_argument(
        "--rolls", type=Path, default=DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
    )
    parser.add_argument("--calendars", type=Path, default=CONFIG_DIR / "calendars")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "auc2")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["auc2"]
    counts = build(args.carry, args.norm, args.rolls, args.calendars, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
