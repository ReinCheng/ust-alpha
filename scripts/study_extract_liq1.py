#!/usr/bin/env python3
"""Build the LIQ-1 study extract: the ONI-1 extract, OFI-1b's tables and the VIX, before 2023.

Usage: uv run --locked python scripts/study_extract_liq1.py [--oni1 DIR] [--ofi1 DIR] [--output DIR]

LIQ-1 (``research/signals/LIQ-1/README.md``) sizes the ONI-1 overnight fade (H1) and the OFI-1b
ten-minute fade (H2, reported) by the lagged VIX relative to its trailing one-year median. It
reads development and validation only (sessions 2010-06-07..2022-12-31); the holdout (ONI-1's,
2023-01-01..2026-11-20) and OFI-1's calibration year are removed, so no bar, flow, session, roll,
VIX or calendar row dated 2023 or later is kept. Writes ``data/studies/liq1/`` (local, never
committed; refuses to overwrite an existing extract, which is frozen once built):
- a copy of every file of ``data/studies/oni1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours;
  tick-rule flow 07:00-16:00 for ZT, ZF, ZN, ZB, UB; sessions, rolls, instruments, quality,
  dataset condition, GSW, EFFR; all sessions before 2023) except its desk table and manifest, so
  ``ustalpha.studies.oni1`` and the published ONI-1 study code read it unchanged;
- ``macro/vix.csv``: the CBOE VIX close (FRED ``VIXCLS``, ``data/macro/vix.csv``) for observation
  dates before 2023-01-01, from 1990 (the trailing one-year median needs 2009);
- ``calendars/fomc_events.csv`` and ``calendars/fomc_dates.csv``: rows dated before 2023;
- ``ofi1/``: OFI-1's extract for the OFI-1b rule, sessions before 2023 only: ``bars_1m`` and
  ``tickflow_1m`` for ZT, ZF, ZN, ZB, UB (07:00-16:00 New York, front and second contract),
  ``sessions``, ``rolls``, ``instruments``, ``quality.csv``, ``dataset_condition.parquet``, its own
  ``MANIFEST.json`` and ``desk_cost.toml``. The true-flow table and the 2025-12..2026-11
  calibration rows (inside LIQ-1's holdout) are dropped. Point ``USTALPHA_DATA_DIR`` at this folder
  to run ``ustalpha.studies.ofi1`` code on it;
- ``desk_cost.toml`` (top level and in ``ofi1/``): the desk's cost per order at USD 3k DV01 for each
  of ZT, ZF, ZN, ZB, UB only (``PROCESS.md`` section 3: workers get the decision-size cost, not the
  table; valid at 3k only);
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
from ustalpha.studies.liq1 import COST_ROOTS, OFI_ROOTS

START, CUT = "2010-06-07", "2023-01-01"
DESK_TABLE = "desk_cost.toml"
CALENDARS = {"fomc_events.csv": "date", "fomc_dates.csv": "date"}
OFI_TABLES = ("bars_1m", "tickflow_1m")
OFI_COPY = ("instruments.parquet", "quality.csv", "dataset_condition.parquet")
OFI_DATED = ("sessions.parquet", "rolls.parquet")


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows that would put a holdout session inside the extract."""
    if win["development"][0] != START:
        raise ValueError(f"liq1 development must start on {START}")
    if win["validation"][1] >= CUT or win["holdout"][0] < CUT:
        raise ValueError(
            "liq1 windows must end validation before 2023 and start the holdout after it"
        )


def cut_csv(src: Path, dst: Path, date_col: str) -> int:
    """Copy a calendar keeping rows dated before ``CUT`` exactly as published; return the count."""
    rows = pd.read_csv(src, dtype=str, keep_default_na=False)
    rows = rows[rows[date_col] < CUT]
    dst.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(dst, index=False)
    return len(rows)


def cut_vix(src: Path, dst: Path) -> tuple[int, list[str]]:
    """Copy the FRED VIX close (``date,vix``; ``#`` comments) for dates before ``CUT``."""
    x = pd.read_csv(src, comment="#", dtype={"date": str})
    if list(x.columns) != ["date", "vix"]:
        raise ValueError(f"{src.name}: expected columns date,vix, got {list(x.columns)}")
    x = x[x["date"] < CUT].dropna(subset=["vix"])
    if x.empty:
        raise ValueError(f"{src.name}: no VIX row before {CUT}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    x.to_csv(dst, index=False)
    return len(x), [str(x["date"].min()), str(x["date"].max())]


def before_cut(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Rows whose ``session_date`` is before ``CUT``; raise if the column is missing."""
    if "session_date" not in df.columns:
        raise ValueError(f"{name}: no session_date column")
    keep = pd.to_datetime(df["session_date"]).dt.date < pd.Timestamp(CUT).date()
    return df.loc[keep].reset_index(drop=True)


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """A desk table holding only each root's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written.
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (LIQ-1 extract); valid at 3k only"]
    found: list[str] = []
    for root in COST_ROOTS:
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


def copy_ofi1(ofi: Path, out: Path, desk: str | None) -> dict[str, int]:
    """Write the OFI-1b sub-extract (sessions before ``CUT``) to ``out``; return the counts."""
    out.mkdir(parents=True)
    counts: dict[str, int] = {}
    for table in OFI_TABLES:
        for root in OFI_ROOTS:
            df = before_cut(pd.read_parquet(ofi / table / f"root={root}"), f"{table}/{root}")
            if df.empty:
                raise ValueError(f"ofi1 {table}/{root}: no row before {CUT}")
            dst = out / table / f"root={root}"
            dst.mkdir(parents=True)
            df.to_parquet(dst / "part.parquet", index=False, compression="zstd")
            counts[f"{table}/{root}"] = len(df)
    for name in OFI_DATED:
        df = before_cut(pd.read_parquet(ofi / name), name)
        df.to_parquet(out / name, index=False)
        counts[name.removesuffix(".parquet")] = len(df)
    for name in OFI_COPY:
        shutil.copy2(ofi / name, out / name)
    if desk is not None:
        (out / DESK_TABLE).write_text(desk)
    return counts


def build(
    oni: Path,
    ofi: Path,
    vix: Path,
    calendars: Path,
    output: Path,
    *,
    win: dict[str, Any],
) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    oni_manifest = json.loads((oni / "MANIFEST.json").read_text())
    if oni_manifest["study"] != "ONI-1" or oni_manifest["span"] != [START, CUT]:
        raise ValueError("source must be the frozen pre-2023 ONI-1 extract")
    ofi_manifest = json.loads((ofi / "MANIFEST.json").read_text())
    if ofi_manifest["study"] != "OFI-1":
        raise ValueError("ofi1 source must be the OFI-1 study extract")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = dict(oni_manifest["counts"])
    with TemporaryDirectory(prefix=".liq1-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        shutil.copytree(oni, out, ignore=shutil.ignore_patterns(DESK_TABLE, "MANIFEST.json"))
        counts["macro/vix"], vix_span = cut_vix(vix, out / "macro" / "vix.csv")
        for name, date_col in CALENDARS.items():
            counts[f"calendars/{name.removesuffix('.csv')}"] = cut_csv(
                calendars / name, out / "calendars" / name, date_col
            )
        desk: str | None = None
        desk_roots: list[str] = []
        if (oni / DESK_TABLE).is_file():
            desk, desk_roots = desk_at_decision_size((oni / DESK_TABLE).read_text())
            (out / DESK_TABLE).write_text(desk)
        else:
            print("warning: desk_cost.toml missing from the ONI-1 extract", file=sys.stderr)
        ofi_counts = copy_ofi1(ofi, out / "ofi1", desk)
        counts |= {f"ofi1/{k}": v for k, v in ofi_counts.items()}
        ofi_sub = {
            "study": "OFI-1",
            "note": "LIQ-1 copy: OFI-1L sessions before 2023 only; no true flow, no calibration",
            "windows": {k: ofi_manifest["windows"][k] for k in ("development", "validation")},
            "spans": [[START, CUT]],
            "roots": list(OFI_ROOTS),
            "hours_ny": ["07:00", "16:00"],
            "counts": ofi_counts,
        }
        (out / "ofi1" / "MANIFEST.json").write_text(json.dumps(ofi_sub, indent=1) + "\n")
        manifest = {
            "study": "LIQ-1",
            "windows": win,
            "span": [START, CUT],
            "roots": oni_manifest["roots"],
            "hours_ny": "all (CME session); ofi1/ 07:00-16:00",
            "vix_span": vix_span,
            "sources": {
                "oni1": "ONI-1 extract (CARRY-1 all-hours bars + OFI-1 tick-rule flow), unchanged",
                "ofi1": "OFI-1 extract, sessions before 2023 (OFI-1L), five strip roots",
                "vix": "FRED VIXCLS (CBOE VIX close), observation dates before 2023",
                "calendars": "configs/calendars FOMC rows dated before 2023",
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
    parser.add_argument("--oni1", type=Path, default=DATA_DIR / "studies" / "oni1")
    parser.add_argument("--ofi1", type=Path, default=DATA_DIR / "studies" / "ofi1")
    parser.add_argument("--vix", type=Path, default=DATA_DIR / "macro" / "vix.csv")
    parser.add_argument("--calendars", type=Path, default=CONFIG_DIR / "calendars")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "liq1")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["liq1"]
    counts = build(args.oni1, args.ofi1, args.vix, args.calendars, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
