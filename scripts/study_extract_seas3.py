#!/usr/bin/env python3
"""Build the SEAS-3 study extract: the CARRY-1 extract, every row before 2023-01-01.

Usage: uv run --locked python scripts/study_extract_seas3.py [--carry DIR] [--output DIR]

SEAS-3 (``research/signals/SEAS-3/README.md``) holds ZN through September-November and short through
March-May on 15:00 marks; development 2010-06..2018-12 and validation 2019-2022. Its holdout is the
forward window (2026-12..2028-11); 2023-2026 is unusable (read by other holdouts), so no bar, roll,
session, curve or EFFR row dated 2023 or later is kept. Writes ``data/studies/seas3/`` (local, never committed; refuses to overwrite an existing
extract, which is frozen once built):
- every file of ``data/studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours, front and second
  contract with ``is_front``; sessions, rolls, instruments, quality, dataset condition, GSW, EFFR)
  except its desk table, with every dated table cut again before 2023-01-01 as a guard (bars, rolls
  and sessions by ``session_date``; GSW rows by ``available_at``; EFFR by observation ``date``);
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for each of the four roots only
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
from ustalpha.studies.seas3 import ROOTS

START, CARRY_CUT = "2010-06-07", "2023-01-01"
CUT = CARRY_CUT  # validation ends 2022-12-31; 2023-2026 is unusable; holdout = forward window
DESK_TABLE = "desk_cost.toml"
BY_SESSION = ("rolls.parquet", "sessions.parquet")


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows that would put a holdout month inside the extract."""
    if win["development"][0] != START:
        raise ValueError(f"seas3 development must start on {START}")
    if win["validation"][1] >= CUT or win["holdout"][0] < CUT:
        raise ValueError(
            "seas3 windows must end validation before 2023 and start the holdout after it"
        )


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """A desk table holding only each root's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written.
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines, found = (
        ["# desk-v1 cost per order at USD 3k DV01 only (SEAS-3 extract); valid at 3k only"],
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


def _cut_parquet(con: Any, path: Path, where: str, order: str) -> int:
    """Rewrite ``path`` keeping the rows that satisfy ``where``; return the row count."""
    tmp = path.with_name(path.name + ".cut")
    con.execute(f"COPY (SELECT * FROM read_parquet({lit(path)}) WHERE {where} ORDER BY {order}) "
                f"TO {lit(tmp)} (FORMAT parquet, COMPRESSION zstd)")  # fmt: skip
    tmp.replace(path)
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(path)})").fetchone()
    return int(n[0]) if n else 0


def build(carry: Path, output: Path, *, win: dict[str, Any]) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    carry_manifest = json.loads((carry / "MANIFEST.json").read_text())
    if carry_manifest["study"] != "CARRY-1" or carry_manifest["span"] != [START, CARRY_CUT]:
        raise ValueError("source must be the frozen pre-2023 CARRY-1 extract")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    before = f"session_date < DATE '{CUT}'"
    with TemporaryDirectory(prefix=".seas3-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        shutil.copytree(carry, out, ignore=shutil.ignore_patterns(DESK_TABLE, "MANIFEST.json"))
        con = connect_utc()
        for part in sorted((out / "bars_1m").glob("root=*/*.parquet")):
            root = part.parent.name.removeprefix("root=")
            counts[f"bars_1m/{root}"] = counts.get(f"bars_1m/{root}", 0) + _cut_parquet(
                con, part, before, "ts"
            )
        for name in BY_SESSION:
            if (out / name).is_file():
                counts[name.removesuffix(".parquet")] = _cut_parquet(
                    con, out / name, before, "session_date"
                )
        gsw_path = out / "curves" / "gsw.parquet"
        if gsw_path.is_file():
            gsw = pd.read_parquet(gsw_path)
            gsw = gsw[gsw["available_at"] < pd.Timestamp(CUT, tz="UTC")]
            gsw.to_parquet(gsw_path, index=False)
            counts["curves/gsw"] = len(gsw)
        effr_path = out / "macro" / "effr.csv"
        if effr_path.is_file():
            effr = pd.read_csv(effr_path, dtype=str, keep_default_na=False)
            effr = effr[effr["date"] < CUT]
            effr.to_csv(effr_path, index=False)
            counts["macro/effr"] = len(effr)
        desk_roots: list[str] = []
        if (carry / DESK_TABLE).is_file():
            text, desk_roots = desk_at_decision_size((carry / DESK_TABLE).read_text())
            (out / DESK_TABLE).write_text(text)
        else:
            print("warning: desk_cost.toml missing from the CARRY-1 extract", file=sys.stderr)
        manifest = {
            "study": "SEAS-3",
            "windows": win,
            "span": [START, CUT],
            "roots": list(ROOTS),
            "hours_ny": "all (CME session)",
            "sources": {
                "futures": "CARRY-1 extract (Databento GLBX.MDP3 ohlcv-1m, rolls_volume), cut",
                "curves": "Federal Reserve GSW (CARRY-1 copy), rows available before the cut",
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
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "seas3")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["seas3"]
    counts = build(args.carry, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
