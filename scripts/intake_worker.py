#!/usr/bin/env python3
"""Take a worker's study folder from its git worktree into the main repository, safely.

Usage:
    uv run --locked python scripts/intake_worker.py SIGNAL AGENT WORKTREE [--strip-key REGEX ...]
        [--dry-run]

Copies ``research/signals/<SIGNAL>/<AGENT>/`` from WORKTREE into this repository and then:

1. lists every file the worker changed in WORKTREE outside that folder (out of scope: never copied);
2. refuses data files (parquet, feather, pickle, npy, zip) and anything over 2 MB;
3. removes JSON keys matching ``--strip-key`` (and, always, option values: ``*iv_ann``,
   ``*variance_ann``) at any depth, and fails if a CSV header carries one of those names;
4. runs ``scripts/scan_secrets.py`` on the copied files (by-size desk results are public since
   2026-12-03; vendor prices and option values are still never published).

Exit 1 on any problem; with ``--dry-run`` nothing is written. Worker output is untrusted data:
read the diff (``git diff --stat``, then the REPORT) before committing.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BLOCKED_SUFFIXES = {".parquet", ".feather", ".pkl", ".pickle", ".npy", ".npz", ".zip", ".gz", ".h5"}
MAX_BYTES = 2_000_000
ALWAYS_STRIP = (r"iv_ann$", r"variance_ann$")


def strip_keys(obj: Any, pattern: re.Pattern[str]) -> tuple[Any, int]:
    """Return ``obj`` without dict keys matching ``pattern`` (any depth) and the number removed."""
    match obj:
        case dict():
            out: dict[str, Any] = {}
            removed = 0
            for key, value in obj.items():
                if pattern.search(str(key)):
                    removed += 1
                    continue
                out[key], n = strip_keys(value, pattern)
                removed += n
            return out, removed
        case list():
            items = [strip_keys(v, pattern) for v in obj]
            return [v for v, _ in items], sum(n for _, n in items)
        case _:
            return obj, 0


def changed_outside(worktree: Path, folder: str) -> list[str]:
    """Files the worker changed or added in ``worktree`` outside ``folder``."""
    out = subprocess.run(
        ["git", "-C", str(worktree), "status", "--porcelain", "--untracked-files=all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    paths = [line[3:].split(" -> ")[-1] for line in out.splitlines() if line.strip()]
    return [p for p in paths if not p.startswith(folder + "/")]


def copy_one(
    path: Path, src: Path, dst: Path, pattern: re.Pattern[str], *, dry_run: bool
) -> tuple[Path | None, str | None]:
    """Copy one file with the checks; return the target (None if refused) and any problem."""
    rel = path.relative_to(src)
    if path.suffix.lower() in BLOCKED_SUFFIXES or path.stat().st_size > MAX_BYTES:
        return None, f"refused {rel} ({path.stat().st_size:,} bytes)"
    target = dst / rel
    body: str | None = None
    if path.suffix == ".json":
        data, removed = strip_keys(json.loads(path.read_text()), pattern)
        if removed:  # rewrite only when something was removed; otherwise copy byte for byte
            print(f"stripped {removed} key(s) from {rel}")
            body = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    elif path.suffix == ".csv":
        with path.open(newline="") as fh:
            header = next(csv.reader(fh), [])
        if bad := [h for h in header if pattern.search(h)]:
            return None, f"{rel}: private columns {bad}"
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        if body is None:
            shutil.copy2(path, target)
        else:
            target.write_text(body)
    return target, None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("signal")
    ap.add_argument("agent")
    ap.add_argument("worktree", type=Path)
    ap.add_argument("--strip-key", action="append", default=[], help="regex of JSON keys to drop")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    folder = f"research/signals/{args.signal}/{args.agent}"
    src = args.worktree.expanduser().resolve() / folder
    dst = ROOT / folder
    if not src.is_dir():
        print(f"no folder {folder} in the worktree")
        return 1
    pattern = re.compile("|".join([*ALWAYS_STRIP, *args.strip_key]), re.IGNORECASE)
    problems: list[str] = []

    outside = changed_outside(args.worktree.expanduser().resolve(), folder)
    if outside:
        print("out of scope (NOT copied):", *outside, sep="\n  ")

    files = sorted(p for p in src.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    copied: list[Path] = []
    for path in files:
        target, problem = copy_one(path, src, dst, pattern, dry_run=args.dry_run)
        if problem:
            problems.append(problem)
        if target:
            copied.append(target)

    if not args.dry_run and copied:
        for check in ("scan_secrets.py",):
            rc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / check), *map(str, copied)], check=False
            ).returncode
            if rc:
                problems.append(f"{check} failed (rc {rc})")

    verb = "would copy" if args.dry_run else "copied"
    print(f"{verb} {len(copied)} file(s) to {folder}")
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
