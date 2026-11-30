#!/usr/bin/env python3
"""Build the local research data layer from raw Databento files (layout: docs/DATA_LAYOUT.md).

Usage:
    uv run --locked python scripts/data_build.py norm [--schema S] [--workers N] [--limit N]
    uv run --locked python scripts/data_build.py ref        # instruments, daily stats, volumes, rolls
    uv run --locked python scripts/data_build.py flow       # signed volume per minute from tbbo
    uv run --locked python scripts/data_build.py panel --version v1 [--root ZN ...]
    uv run --locked python scripts/data_build.py condition  # Databento day conditions (free call)
    uv run --locked python scripts/data_build.py all --version v1  # all of the above, in order

``norm`` decodes raw DBN files into ``data/norm/v1`` Parquet. Definitions are built first (they map
symbols to CME roots); every other schema follows. Files already built from the same bytes are
skipped, so the command can be re-run while downloads continue.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import databento as db
import pandas as pd

from ustalpha.data import features, panels, reference
from ustalpha.data.databento_ingest import load_key
from ustalpha.data.normalize import (
    DATA,
    NORM,
    SKIP,
    BuildLog,
    RawFile,
    asset_map,
    normalize_file,
    raw_files,
)

UST = ["ZT", "Z3N", "ZF", "ZN", "TN", "TWE", "ZB", "UB"]


def _one(f: RawFile, amap: dict[str, str]) -> tuple[str, int, int]:
    row = normalize_file(f, amap, BuildLog())
    return f.relpath, int(row["rows"]), int(row["unknown_root_rows"])


def run(files: list[RawFile], amap: dict[str, str], workers: int) -> int:
    log = BuildLog()
    todo = [f for f in files if f.schema not in SKIP and not log.is_current(f)]
    print(f"  {len(todo)} files to build ({len(files) - len(todo)} current or skipped)", flush=True)
    t0, n_rows, n_unknown, n_fail = time.time(), 0, 0, 0
    with ProcessPoolExecutor(workers) as ex:
        futs = {ex.submit(_one, f, amap): f for f in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                _, rows, unknown = fut.result()
                n_rows += rows
                n_unknown += unknown
            except Exception as e:  # report, continue; re-run retries
                n_fail += 1
                print(
                    f"  FAILED {futs[fut].relpath}: {type(e).__name__}: {str(e)[:200]}", flush=True
                )
            if i % 50 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)}  {n_rows:,} rows  {time.time() - t0:.0f}s", flush=True)
    if n_unknown:
        print(f"  {n_unknown:,} rows with an unknown root (definitions missing for their symbols)")
    return n_fail


def main() -> int:  # noqa: PLR0911, PLR0915  (CLI: one block per subcommand)
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("norm")
    n.add_argument("--schema")
    n.add_argument("--workers", type=int, default=6)
    n.add_argument("--limit", type=int, default=0)
    sub.add_parser("ref")
    sub.add_parser("flow")
    pn = sub.add_parser("panel")
    pn.add_argument("--version", required=True)
    pn.add_argument("--root", action="append")
    sub.add_parser("condition")
    al = sub.add_parser("all")
    al.add_argument("--version", required=True)
    al.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()

    if a.cmd == "all":
        steps = [
            ["condition"],
            ["norm", "--workers", str(a.workers)],
            ["ref"],
            ["flow"],
            ["panel", "--version", a.version],
        ]
        for step in steps:
            print(f"== {' '.join(step)}", flush=True)
            sys.argv = [sys.argv[0], *step]
            rc = main()
            if rc:
                print(f"step {step[0]} failed (rc={rc}); stopping")
                return rc
        return 0

    if a.cmd == "ref":
        inst = reference.build_instruments()
        print(f"instruments: {len(inst):,}")
        print(f"daily_stats: {reference.build_daily_stats():,} rows")
        print(f"session_volume: {reference.build_session_volume():,} rows")
        roots = sorted(
            r
            for p in (NORM / "ohlcv-1m").glob("root=*")
            if not (r := p.name.split("=", 1)[1]).startswith("_")
        )
        rolls = reference.build_rolls(roots)
        print(
            f"rolls: {len(rolls):,} rows for {rolls['root'].nunique() if len(rolls) else 0} roots"
        )
        return 0
    if a.cmd == "flow":
        tb = (p.name.split("=", 1)[1] for p in (NORM / "tbbo").glob("root=*"))
        for root in sorted(r for r in tb if not r.startswith("_")):
            print(f"flow_1m {root}: {features.build_flow_1m(root):,} rows", flush=True)
        return 0
    if a.cmd == "panel":
        for root in a.root or UST:
            print(f"rates_1m {a.version} {root}: {panels.build_rates_1m(root, a.version):,} rows")
        return 0
    if a.cmd == "condition":
        m = db.Historical(load_key()).metadata
        rows = m.get_dataset_condition(dataset="GLBX.MDP3", start_date="2010-06-06")
        df = pd.DataFrame(rows)
        df["checked_at"] = pd.Timestamp.now(tz="UTC")
        out = DATA / "meta" / "dataset_condition.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out, index=False)
        print(df["condition"].value_counts().to_string())
        return 0

    if a.cmd == "norm":
        fails = 0
        if a.schema in (None, "definition"):
            defs = raw_files("definition")[: a.limit or None]
            print(f"definition: {len(defs)} raw files")
            fails += run(defs, {}, a.workers)
        if a.schema != "definition":
            amap = asset_map()
            print(f"asset map: {len(amap):,} symbols")
            others = [f for f in raw_files(a.schema) if f.schema != "definition"][: a.limit or None]
            print(f"other schemas: {len(others)} raw files")
            fails += run(others, amap, a.workers)
        return 1 if fails else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
