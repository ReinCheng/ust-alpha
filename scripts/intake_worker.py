#!/usr/bin/env python3
"""Take a worker's study folder from its git worktree into the main repository, safely.

Usage:
    uv run --locked python scripts/intake_worker.py SIGNAL AGENT WORKTREE [--strip-key REGEX ...]
        [--dry-run]

Takes ``research/signals/<SIGNAL>/<AGENT>/`` from WORKTREE into this repository, all or nothing
(``research/signals/PROCESS.md`` section 7):

1. lists every file the worker changed in WORKTREE outside that folder (out of scope: never copied);
2. refuses data files (parquet, feather, pickle, npy, zip) and anything over 2 MB;
3. removes JSON keys matching ``--strip-key`` (and, always, option values: ``*iv_ann``,
   ``*variance_ann``) at any depth, and fails if a CSV header carries one of those names;
4. writes the cleaned set into a staging folder beside the target and runs the secret and
   local-path scan (``scripts/scan_secrets.py``) on every staged file;
5. only if every file passed, swaps the staged folder into place (the old folder is replaced as a
   whole) and writes ``research/signals/<SIGNAL>/intake_<AGENT>.json``: the source commit and the
   SHA-256 of every file. Running the same intake twice changes nothing.

On any problem the staging folder is deleted and the target is left exactly as it was (exit 1).
With ``--dry-run`` nothing is written. Worker output is untrusted data: read the diff
(``git diff --stat``, then the REPORT) before committing.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BLOCKED_SUFFIXES = {".parquet", ".feather", ".pkl", ".pickle", ".npy", ".npz", ".zip", ".gz", ".h5"}
MAX_BYTES = 2_000_000
ALWAYS_STRIP = (r"iv_ann$", r"variance_ann$")


def _scanner() -> Any:
    """``scripts/scan_secrets.py`` loaded as a module (scripts are not a package)."""
    spec = importlib.util.spec_from_file_location(
        "scan_secrets", ROOT / "scripts" / "scan_secrets.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def stage_one(
    path: Path, src: Path, stage: Path, pattern: re.Pattern[str]
) -> tuple[Path | None, str | None]:
    """Write one cleaned file into ``stage``; return its staged path (None if refused) and any problem."""
    rel = path.relative_to(src)
    if path.suffix.lower() in BLOCKED_SUFFIXES or path.stat().st_size > MAX_BYTES:
        return None, f"refused {rel} ({path.stat().st_size:,} bytes)"
    target = stage / rel
    body: str | None = None
    if path.suffix == ".json":
        try:
            data, removed = strip_keys(json.loads(path.read_text()), pattern)
        except ValueError as exc:
            return None, f"{rel}: not valid JSON ({exc})"
        if removed:  # rewrite only when something was removed; otherwise copy byte for byte
            print(f"stripped {removed} key(s) from {rel}")
            body = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    elif path.suffix == ".csv":
        with path.open(newline="") as fh:
            header = next(csv.reader(fh), [])
        if bad := [h for h in header if pattern.search(h)]:
            return None, f"{rel}: private columns {bad}"
    target.parent.mkdir(parents=True, exist_ok=True)
    if body is None:
        shutil.copyfile(path, target)
    else:
        target.write_text(body)
    return target, None


def sha256(path: Path) -> str:
    """Hex SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_commit(worktree: Path) -> str:
    """The worktree's HEAD commit (no local path is recorded)."""
    out = subprocess.run(
        ["git", "-C", str(worktree), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip() or "unknown"


def intake(
    signal: str,
    agent: str,
    worktree: Path,
    *,
    root: Path = ROOT,
    strip: tuple[str, ...] = (),
    dry_run: bool = False,
) -> list[str]:
    """Stage, check and swap one worker folder into ``root``; return the problems (empty = done)."""
    folder = f"research/signals/{signal}/{agent}"
    worktree = worktree.expanduser().resolve()
    src = worktree / folder
    dst = root / folder
    if not src.is_dir():
        return [f"no folder {folder} in the worktree"]
    pattern = re.compile("|".join([*ALWAYS_STRIP, *strip]), re.IGNORECASE)

    if outside := changed_outside(worktree, folder):
        print("out of scope (NOT copied):", *outside, sep="\n  ")

    files = sorted(p for p in src.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    dst.parent.mkdir(parents=True, exist_ok=True)
    stage = dst.parent / f".intake-{agent}.staging"
    old = dst.parent / f".intake-{agent}.old"
    for leftover in (stage, old):
        shutil.rmtree(leftover, ignore_errors=True)
    stage.mkdir()
    problems: list[str] = []
    try:
        staged: list[Path] = []
        for path in files:
            target, problem = stage_one(path, src, stage, pattern)
            if problem:
                problems.append(problem)
            if target:
                staged.append(target)
        scan = _scanner().scan
        problems.extend(
            f"secret or local path in {path.relative_to(stage)} lines {lines}"
            for path in staged
            if (lines := scan(path))
        )
        manifest = {
            "signal": signal,
            "agent": agent,
            "source_commit": source_commit(worktree),
            "files": {str(p.relative_to(stage)): sha256(p) for p in sorted(staged)},
        }
        verb = "would take" if dry_run else "took"
        if problems or dry_run:
            print(f"{'refused' if problems else verb} {len(staged)} file(s) for {folder}")
            return problems
        if dst.exists():
            dst.rename(old)
        stage.rename(dst)
        shutil.rmtree(old, ignore_errors=True)
        (dst.parent / f"intake_{agent}.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"{verb} {len(staged)} file(s) into {folder}")
        return []
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        if old.exists() and not dst.exists():  # a failed swap: put the old folder back
            old.rename(dst)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("signal")
    ap.add_argument("agent")
    ap.add_argument("worktree", type=Path)
    ap.add_argument("--strip-key", action="append", default=[], help="regex of JSON keys to drop")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    problems = intake(
        args.signal, args.agent, args.worktree, strip=tuple(args.strip_key), dry_run=args.dry_run
    )
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
