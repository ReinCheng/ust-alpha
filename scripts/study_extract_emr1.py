#!/usr/bin/env python3
"""Build the EMR-1 study extract: the frozen REB-1 extract's ES bars plus ZF and ZN bars to 17:00.

Usage: uv run --locked python scripts/study_extract_emr1.py [--reb1 DIR] [--norm DIR] [--output DIR]

EMR-1 (``research/signals/EMR-1/README.md``) trades ZF from the mark on a month's last session to
the mark on the next session (15:00 New York to 2020-12, 16:00 from 2021-01), signed against the
month's ES return. Development and validation only: sessions 2010-06-07..2023-03-17, the REB-1
extract's span; the holdout (2023-03-20..2026-11-20) and everything after it is absent. Writes
``data/studies/emr1/`` (local, never committed; refuses to overwrite an existing extract, which is
frozen once built):

- ``bars_1m/root=ZF`` and ``bars_1m/root=ZN``: 1-minute OHLCV of each session's front and second
  contract (the REB-1 extract's frozen ``rolls.parquet``), 07:00-17:00 New York on weekdays, with
  ``is_front``. The REB-1 extract stops at 16:00, before the 16:00 clock this study needs; the rows
  before 16:00 are checked equal to the REB-1 extract's (timestamp, contract and close), and the
  build refuses if they differ;
- ``xbars_1m/root=ES``, ``sessions.parquet``, ``instruments.parquet``, ``quality.csv`` and
  ``dataset_condition.parquet``: copied unchanged from the REB-1 extract (ES is the previous New
  York day's most traded outright, 07:00-16:00 New York);
- ``rolls.parquet``: the REB-1 extract's rows for ZF and ZN;
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for ZF and ZN only (``PROCESS.md``
  section 3: workers get the decision-size cost, not the table; valid at 3k only);
- ``MANIFEST.json``.

Do not run this on the main data until the pre-registration is committed and pushed.
"""

import argparse
import json
import shutil
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import duckdb

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost
from ustalpha.studies.emr1 import CROSS, ROOTS

START, CUT = "2010-06-07", "2023-03-20"  # the REB-1 extract's span: sessions in [START, CUT)
HOURS_NY = ("07:00", "17:00")
REB1_HOURS_END = "16:00"
NY = "America/New_York"
DESK_TABLE = "desk_cost.toml"
COPIED = ("sessions.parquet", "instruments.parquet", "quality.csv")
OPTIONAL = ("dataset_condition.parquet",)


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows that would put a holdout session inside the extract."""
    if win["development"][0] != START:
        raise ValueError(f"emr1 development must start on {START}")
    if not win["validation"][1] < CUT <= win["holdout"][0]:
        raise ValueError(
            f"emr1 windows must end validation before {CUT} and start the holdout on or after it"
        )
    if win["forward"][0] <= win["holdout"][1]:
        raise ValueError("emr1 forward window must start after the holdout")


def desk_at_decision_size(text: str, roots: Sequence[str]) -> tuple[str, list[str]]:
    """A desk table holding only each root's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written.
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (EMR-1 extract); valid at 3k only"]
    found: list[str] = []
    for root in roots:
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


def rebuild_bars(
    con: duckdb.DuckDBPyConnection, reb1: Path, norm: Path, out: Path, root: str
) -> int:
    """Write ``root``'s front and second bars 07:00-17:00 New York; return the row count.

    Raises if the rows before 16:00 differ from the frozen REB-1 extract (timestamp, contract, close).
    """
    rolls_in = f"read_parquet({lit(reb1 / 'rolls.parquet')})"
    src = norm / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    dst = out / "bars_1m" / f"root={root}"
    dst.mkdir(parents=True)
    hm = f"strftime(timezone('{NY}', b.ts_event), '%H:%M')"
    q = f"""
        SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
               b.open, b.high, b.low, b.close, b.volume,
               b.instrument_id = f.front_id AS is_front
        FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
        JOIN (SELECT * FROM {rolls_in} WHERE root = {lit(root)}) f
          ON f.session_date = b.session_date
         AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
        WHERE b.session_date >= DATE '{START}' AND b.session_date < DATE '{CUT}'
          AND dayofweek(timezone('{NY}', b.ts_event)) BETWEEN 1 AND 5
          AND {hm} >= '{HOURS_NY[0]}' AND {hm} < '{HOURS_NY[1]}'
        ORDER BY b.ts_event
    """
    part = dst / "part.parquet"
    con.execute(f"COPY ({q}) TO {lit(part)} (FORMAT parquet, COMPRESSION zstd)")
    old = f"read_parquet({lit(reb1 / 'bars_1m' / f'root={root}' / 'part.parquet')})"
    new = (
        f"(SELECT * FROM read_parquet({lit(part)}) WHERE "
        f"strftime(timezone('{NY}', ts), '%H:%M') < '{REB1_HOURS_END}')"
    )
    cols = "ts, instrument_id, close"
    diff = []
    for a, b in ((new, old), (old, new)):
        n = con.execute(
            f"SELECT count(*) FROM (SELECT {cols} FROM {a} EXCEPT ALL SELECT {cols} FROM {b})"
        ).fetchone()
        diff.append(int(n[0]) if n else 0)
    if any(diff):
        raise ValueError(
            f"{root}: the rebuilt bars before 16:00 differ from the frozen REB-1 extract "
            f"({diff[0]} rows only in the rebuild, {diff[1]} only in REB-1)"
        )
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(part)})").fetchone()
    return int(n[0]) if n else 0


def build(reb1: Path, norm: Path, output: Path, *, win: dict[str, Any]) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts.

    Args:
        reb1: the frozen REB-1 extract (``data/studies/reb1``).
        norm: the normalized Databento store (``data/norm/v1``), read for ZF and ZN 1-minute bars.
        output: the new extract directory.
        win: the ``[emr1]`` windows of ``configs/holdouts.toml``.
    """
    check_windows(win)
    reb1_manifest = json.loads((reb1 / "MANIFEST.json").read_text())
    if reb1_manifest.get("study") != "REB-1" or reb1_manifest.get("span") != [START, CUT]:
        raise ValueError("source must be the frozen REB-1 extract (sessions before 2023-03-20)")
    missing = [n for n in (*COPIED, "rolls.parquet") if not (reb1 / n).is_file()]
    missing += [
        f"xbars_1m/root={r}" for r in CROSS if not (reb1 / "xbars_1m" / f"root={r}").is_dir()
    ]
    if missing:
        raise FileNotFoundError(f"REB-1 extract lacks {missing}")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    con = connect_utc()

    def count(path: Path) -> int:
        n = con.execute(f"SELECT count(*) FROM read_parquet({lit(path)})").fetchone()
        return int(n[0]) if n else 0

    with TemporaryDirectory(prefix=".emr1-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        for name in COPIED + tuple(n for n in OPTIONAL if (reb1 / n).is_file()):
            shutil.copy2(reb1 / name, out / name)
        for root in CROSS:
            shutil.copytree(reb1 / "xbars_1m" / f"root={root}", out / "xbars_1m" / f"root={root}")
            counts[f"xbars_1m/{root}"] = count(out / "xbars_1m" / f"root={root}" / "part.parquet")
        rolls_in = f"read_parquet({lit(reb1 / 'rolls.parquet')})"
        roots = ",".join(lit(r) for r in ROOTS)
        con.execute(f"COPY (SELECT * FROM {rolls_in} WHERE root IN ({roots}) "
                    f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
        counts["rolls"] = count(out / "rolls.parquet")
        for root in ROOTS:
            counts[f"bars_1m/{root}"] = rebuild_bars(con, reb1, norm, out, root)
        desk_roots: list[str] = []
        if (reb1 / DESK_TABLE).is_file():
            text, desk_roots = desk_at_decision_size((reb1 / DESK_TABLE).read_text(), ROOTS)
            (out / DESK_TABLE).write_text(text)
        else:
            print("warning: desk_cost.toml missing from the REB-1 extract", file=sys.stderr)
        manifest = {
            "study": "EMR-1",
            "windows": win,
            "excluded": f"every row with session_date >= {CUT} (holdout and later)",
            "span": [START, CUT],
            "roots": list(ROOTS),
            "cross_roots": list(CROSS),
            "hours_ny": {"rates": list(HOURS_NY), "ES": ["07:00", REB1_HOURS_END]},
            "sources": {
                "rates": "Databento GLBX.MDP3 ohlcv-1m (norm v1), front and second contract from "
                "the frozen REB-1 rolls; rows before 16:00 New York equal to the REB-1 extract",
                "ES": "the frozen REB-1 extract, unchanged",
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
    parser.add_argument("--reb1", type=Path, default=DATA_DIR / "studies" / "reb1")
    parser.add_argument("--norm", type=Path, default=DATA_DIR / "norm" / "v1")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "emr1")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["emr1"]
    counts = build(args.reb1, args.norm, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
