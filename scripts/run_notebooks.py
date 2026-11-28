#!/usr/bin/env python3
"""Execute notebooks in place, top to bottom, failing on the first error.

Usage: uv run --locked python scripts/run_notebooks.py notebooks/00_data_audit.ipynb [...]
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

MAX_BYTES = 2_000_000


def run(path: Path) -> None:
    nb = nbformat.read(path, as_version=4)
    t0 = time.time()
    NotebookClient(
        nb, timeout=1800, kernel_name="python3", resources={"metadata": {"path": str(path.parent)}}
    ).execute()
    nbformat.write(nb, path)
    size = path.stat().st_size
    print(f"ok  {path}  {time.time() - t0:.1f}s  {size / 1e6:.2f} MB")
    if size > MAX_BYTES:
        sys.exit(f"{path} is {size / 1e6:.2f} MB > 2 MB limit; reduce outputs")


def main() -> int:
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        print("no notebooks given")
        return 0
    for p in paths:
        run(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
