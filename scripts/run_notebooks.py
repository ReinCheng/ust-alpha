#!/usr/bin/env python3
"""Execute notebooks top to bottom, failing on the first error.

Usage:
    uv run --locked python scripts/run_notebooks.py [--offline] [--check] NOTEBOOK...

A notebook declares what it needs in its metadata: ``{"ustalpha": {"requires": ["local_data",
"network"]}}``. ``local_data`` = the Databento panel in ``configs/data_sources.toml`` exists on
this machine; ``network`` = live web or vendor calls. With ``--offline`` (CI), notebooks that need
the network are skipped; notebooks that need local data are skipped when it is absent. Skips are
printed, never silent. A notebook marked ``{"ustalpha": {"archived": true}}`` (notebook 01, the
round-1 idea catalog) is left out of the batch unless ``--include-archived`` is given; run it on its
own to reproduce it. The last line counts executed notebooks and each kind of skip separately.

The result is written to a temporary file and only replaces the committed notebook after it ran
cleanly and is under the size limit. ``--check`` executes without writing anything.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

from ustalpha.data import databento_local

MAX_BYTES = 2_000_000


def requirements(nb: nbformat.NotebookNode) -> set[str]:
    return set(nb.metadata.get("ustalpha", {}).get("requires", []))


def skip_reason(req: set[str], offline: bool, *, archived: bool = False) -> str:
    if archived:
        return "archived (run it with --include-archived)"
    if offline and "network" in req:
        return "needs the network (--offline)"
    if "local_data" in req and not databento_local.available():
        return "needs the local Databento panel, which is not on this machine"
    return ""


def run(path: Path, *, offline: bool, check: bool, include_archived: bool = False) -> str:
    """Execute one notebook; return "" when it ran, else the reason it was skipped."""
    nb = nbformat.read(path, as_version=4)
    archived = bool(nb.metadata.get("ustalpha", {}).get("archived")) and not include_archived
    why = skip_reason(requirements(nb), offline, archived=archived)
    if why:
        print(f"SKIP {path}: {why}")
        return why
    t0 = time.time()
    NotebookClient(
        nb, timeout=1800, kernel_name="python3", resources={"metadata": {"path": str(path.parent)}}
    ).execute()
    with tempfile.NamedTemporaryFile("w", suffix=".ipynb", dir=path.parent, delete=False) as tmp:
        nbformat.write(nb, tmp)
    size = Path(tmp.name).stat().st_size
    if size > MAX_BYTES:
        Path(tmp.name).unlink()
        sys.exit(f"{path} would be {size / 1e6:.2f} MB > 2 MB limit; reduce outputs (not written)")
    if check:
        Path(tmp.name).unlink()
    else:
        Path(tmp.name).replace(path)
    verb = "ran" if check else "ok "
    print(f"{verb} {path}  {time.time() - t0:.1f}s  {size / 1e6:.2f} MB")
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("notebooks", nargs="*", type=Path)
    ap.add_argument("--offline", action="store_true", help="skip notebooks that need the network")
    ap.add_argument("--check", action="store_true", help="execute without writing")
    ap.add_argument("--include-archived", action="store_true", help="also run archived notebooks")
    a = ap.parse_args()
    if not a.notebooks:
        print("no notebooks given")
        return 0
    why = [
        run(p, offline=a.offline, check=a.check, include_archived=a.include_archived)
        for p in a.notebooks
    ]
    kinds = {"archived": 0, "network": 0, "local Databento": 0}
    for w in filter(None, why):
        kinds[next(k for k in kinds if k in w)] += 1
    print(
        f"{why.count('')} executed; skipped: {kinds['archived']} archived, "
        f"{kinds['network']} need the network, {kinds['local Databento']} need local data"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
